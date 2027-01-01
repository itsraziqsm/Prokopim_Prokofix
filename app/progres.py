"""PROGRES TOMBOL: persentase proses yang berjalan dalam SATU permintaan (buat Word/PDF, unggah, ZIP, cadangan, ...).

Cara kerja (sisi browser: app.js bagian 5):
1. Saat tombol diklik, browser membuat token acak lalu mengirimkannya bersama permintaan (isian `_progres` untuk
   formulir biasa, header X-Progres untuk unggahan/unduhan lewat fetch/XHR).
2. Selama proses berjalan, kode modul melaporkan tahapnya:
       progres.tahap("Membuat PDF…", 90, langkah=3)     # tahap ini berakhir di 90%, terdiri dari 3 langkah
       progres.maju(1)                                  # langkah ke-1 selesai
   Di luar permintaan bertoken (terminal, thread latar, uji) kedua fungsi ini tidak melakukan apa-apa.
3. Browser menanyakan GET /progres/<token> beberapa kali per detik dan mengisi tombolnya.

Batas tiap langkah SUNGGUHAN. Di dalam satu langkah (mis. Word/LibreOffice mengonversi satu berkas) tidak ada info
persentase, jadi nilainya merayap memakai lama langkah yang sama pada proses sebelumnya dan tidak pernah melewati
batas langkah itu.

Catatan disimpan di memori proses (aplikasi memakai satu proses, seperti pembatas percobaan masuk), tanpa database.
"""
import json
import math
import re
import threading
import time

from flask import Blueprint, Response, abort, current_app, g, has_request_context, jsonify, request

from .keamanan import csp_nonce

bp = Blueprint("progres", __name__, url_prefix="/progres")

POLA_TOKEN = re.compile(r"[A-Za-z0-9_-]{16,64}\Z")
UMUR_DETIK = 15 * 60
MAKS_CATATAN = 300
BATAS_TANPA_TAHAP = 90.0        # proses yang tidak melaporkan tahap: merayap paling jauh sampai sini
LAMA_BAWAAN = 2.5               # detik per langkah sebelum ada pengalaman
_kunci = threading.Lock()
_catatan = {}                   # token -> _Catatan
_lama = {}                      # (endpoint, tahap) -> rata-rata lama satu langkah pada proses terakhir (detik)


class _Catatan:
    def __init__(self, pengguna_id, endpoint):
        self.pengguna_id, self.endpoint = pengguna_id, endpoint
        self.dibuat = self.mulai = self.awal_tahap = time.monotonic()      # mulai = awal langkah yang berjalan
        self.tahap, self.langkah, self.ke = "", 1, 0
        self.dari, self.sampai = 0.0, BATAS_TANPA_TAHAP
        self.selesai = False
        self.lanjutan = None                        # (tujuan) atau (isi, status, header): lihat ubah_respons()

    def _ingat_lama(self):
        """Rata-rata lama satu langkah tahap yang baru selesai: perkiraan untuk proses berikutnya."""
        _lama[(self.endpoint, self.tahap)] = max((time.monotonic() - self.awal_tahap) / self.langkah, 0.05)

    def persen(self):
        if self.selesai:
            return 100.0
        lebar = (self.sampai - self.dari) / self.langkah
        perkiraan = _lama.get((self.endpoint, self.tahap), LAMA_BAWAAN)
        rayap = min(1 - math.exp(-1.6 * (time.monotonic() - self.mulai) / perkiraan), 0.97)
        return self.dari + lebar * (self.ke + (rayap if self.ke < self.langkah else 0))


def _kini():
    return g.get("progres") if has_request_context() else None


def tahap(teks, sampai, langkah=1):
    """Mulai tahap baru; tahap sebelumnya dianggap selesai (persennya melompat ke batasnya)."""
    c = _kini()
    if c is None:
        return
    with _kunci:
        if c.tahap:
            c._ingat_lama()
            c.dari = c.sampai
        c.tahap, c.sampai, c.langkah, c.ke = teks, max(float(sampai), c.dari), max(int(langkah), 1), 0
        c.mulai = c.awal_tahap = time.monotonic()


def maju(ke):
    """`ke` langkah dari tahap ini sudah selesai (dihitung dari 1; angka yang sama/lebih kecil diabaikan)."""
    c = _kini()
    if c is None or ke <= c.ke:
        return
    with _kunci:
        c.ke, c.mulai = min(ke, c.langkah), time.monotonic()


def tiap(daftar, teks, sampai):
    """Untuk perulangan: `for x in progres.tiap(daftar, "Mengolah foto…", 90)` = satu langkah per butir."""
    daftar = list(daftar)
    if daftar:
        tahap(teks, sampai, len(daftar))
    for n, butir in enumerate(daftar, 1):
        yield butir
        maju(n)


# ---------- Pemasangan (create_app) ----------
def _sapu():
    batas = time.monotonic() - UMUR_DETIK
    for t in [t for t, c in _catatan.items() if c.dibuat < batas]:
        del _catatan[t]
    while len(_catatan) >= MAKS_CATATAN:
        del _catatan[min(_catatan, key=lambda t: _catatan[t].dibuat)]


def mulai():
    """before_request (SETELAH penjaga login): daftarkan token permintaan ini bila ada."""
    token = request.headers.get("X-Progres") or (request.form.get("_progres") if request.method == "POST" else None)
    if not token or not POLA_TOKEN.match(token) or g.get("pengguna") is None:
        return
    if request.blueprint == "alamat_lama":          # hanya meneruskan: tokennya milik permintaan di alamat baru
        return
    with _kunci:
        _sapu()
        if token not in _catatan:                   # token milik permintaan lain tidak pernah ditimpa
            g.progres = _catatan[token] = _Catatan(g.pengguna["id"], request.endpoint)


def ubah_respons(respons):
    """after_request. Permintaan lewat fetch/XHR (berheader X-Progres) tidak bisa memindahkan halaman sendiri: pengalihan
    dan halaman HTML dititipkan di memori, lalu browser membukanya lewat /progres/<token>/lanjut. Pesan flash tidak
    hilang karena pengalihannya baru dijalankan di sana. Berkas unduhan & JSON diteruskan apa adanya."""
    c = g.get("progres")
    if c is None:
        return respons
    with _kunci:
        c.selesai = True
        c._ingat_lama()
        if "X-Progres" not in request.headers:
            return respons
        if 300 <= respons.status_code < 400 and respons.location:
            c.lanjutan = (respons.location,)
        elif respons.mimetype == "text/html":
            c.lanjutan = (respons.get_data(), respons.status_code,
                          {k: v for k, v in respons.headers if k.lower() not in ("content-length", "set-cookie")} | {"X-Inti-Nonce": csp_nonce()})
        else:
            return respons
    respons.set_data(json.dumps({"lanjut": f"/progres/{request.headers['X-Progres']}/lanjut"}))
    respons.status_code = 200
    respons.mimetype = "application/json"
    respons.headers.pop("Location", None)
    respons.headers["Cache-Control"] = "no-store"
    return respons


def _milik_sendiri(token):
    c = _catatan.get(token)
    return c if c is not None and g.pengguna is not None and c.pengguna_id == g.pengguna["id"] else None


@bp.route("/<token>")
def status(token):
    """{persen, tahap, selesai}. Token belum/tidak dikenal (mis. unggahan masih dikirim) = persen null, bukan galat."""
    c = _milik_sendiri(token)
    with _kunci:
        isi = {"persen": None} if c is None else {"persen": round(c.persen(), 1), "tahap": c.tahap, "selesai": c.selesai}
    r = jsonify(isi)
    r.headers["Cache-Control"] = "no-store"
    return r


@bp.route("/<token>/lanjut")
def lanjut(token):
    """Buka hasil permintaan fetch/XHR: dialihkan, atau halaman HTML yang dititipkan (mis. formulir dengan galat). Sekali pakai."""
    c = _milik_sendiri(token)
    if c is None or c.lanjutan is None:
        abort(404)
    with _kunci:
        titipan, c.lanjutan = c.lanjutan, None
    if titipan is None:
        abort(404)
    if len(titipan) == 1:
        return current_app.redirect(titipan[0])
    isi, kode, header = titipan
    return Response(isi, status=kode, headers=header)
