"""Alat milik tiap pengguna: alat yang DISEMATKAN (pin) dan alat yang TERAKHIR DIPAKAI.

- Sematan disimpan di tabel alat_sematan, diatur lewat tombol pin di halaman Alat & Beranda.
- "Terakhir dipakai" dicatat setiap kali halaman sebuah alat dibuka (GET, halaman HTML berhasil) di tabel
  alat_kunjungan — satu baris per (pengguna, alat), jadi tabelnya tidak membesar.
Keduanya hanya untuk alat yang berupa KARTU (bukan judul kelompok seperti "Lembur" / "Utilitas").
"""
from flask import g, request

from . import fitur
from .db import ambil_db
from .modules_registry import anak_dari, cari_modul, semua_modul

MAKS_PRATINJAU = 5      # kartu per baris di Beranda


def bisa_disematkan(modul_id):
    """True bila modul_id adalah kartu alat (ada di registry, bukan judul kelompok) yang boleh dipakai akun ini."""
    m = cari_modul(modul_id)
    return m is not None and not anak_dari(modul_id) and fitur.boleh(modul_id)


def _modul_urut(baris, kolom_waktu=None):
    hasil = []
    for b in baris:
        m = cari_modul(b["modul_id"])
        if m and bisa_disematkan(m["id"]):       # fitur yang dicabut Admin ikut hilang
            hasil.append({**m, "waktu": b[kolom_waktu] if kolom_waktu else None})
    return hasil


def disematkan(pengguna_id):
    """Alat yang disematkan pengguna, urut waktu disematkan (yang pertama disematkan di depan)."""
    baris = ambil_db().execute("SELECT modul_id FROM alat_sematan WHERE pengguna_id = ? ORDER BY dibuat, rowid",
                               (pengguna_id,)).fetchall()
    return _modul_urut(baris)


def id_disematkan(pengguna_id):
    return {m["id"] for m in disematkan(pengguna_id)}


def atur_sematan(pengguna_id, modul_id, sematkan):
    db = ambil_db()
    if sematkan:
        db.execute("INSERT OR IGNORE INTO alat_sematan (pengguna_id, modul_id) VALUES (?, ?)", (pengguna_id, modul_id))
    else:
        db.execute("DELETE FROM alat_sematan WHERE pengguna_id = ? AND modul_id = ?", (pengguna_id, modul_id))
    db.commit()


def terakhir_dipakai(pengguna_id, batas=MAKS_PRATINJAU):
    baris = ambil_db().execute(
        "SELECT modul_id, terakhir FROM alat_kunjungan WHERE pengguna_id = ? ORDER BY terakhir DESC, rowid DESC LIMIT ?",
        (pengguna_id, len(_ID_KARTU))).fetchall()     # disaring dulu (id lama, fitur yang dicabut), baru dipotong
    return _modul_urut(baris, "terakhir")[:batas]


# Blueprint yang namanya sama dengan id modul registry = halaman alat itu
_ID_KARTU = {m["id"] for m in semua_modul()}


def catat_kunjungan(respons):
    """after_request: catat alat yang halamannya dibuka. Hanya GET halaman HTML yang berhasil (bukan unduhan,
    bukan JSON progres), dan hanya untuk pengguna yang masuk."""
    try:
        bp_nama = request.blueprint
        if (request.method != "GET" or respons.status_code != 200 or respons.mimetype != "text/html"
                or bp_nama not in _ID_KARTU or not bisa_disematkan(bp_nama) or not getattr(g, "pengguna", None)):
            return respons
        db = ambil_db()
        db.execute("""INSERT INTO alat_kunjungan (pengguna_id, modul_id) VALUES (?, ?)
                      ON CONFLICT (pengguna_id, modul_id)
                      DO UPDATE SET terakhir = datetime('now', 'localtime'), jumlah = jumlah + 1""",
                   (g.pengguna["id"], bp_nama))
        db.commit()
    except Exception:   # noqa: BLE001 — pencatatan ringan tidak boleh menggagalkan halaman
        pass
    return respons
