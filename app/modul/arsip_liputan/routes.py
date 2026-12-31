"""Halaman web Arsip Liputan (alamat diawali /liputan). Semua pengguna yang masuk melihat seluruh arsip."""
import io
import math
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path

from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file,
                   url_for)

from ... import akses, cetak, log_proses, peran, progres
from ...db import ambil_db
from ...waktu import BULAN, tanggal_tanpa_hari
from ..pemecah_spt import layanan as layanan_spt
from . import buat_ulang, buka_word as salinan_word, cari_berita, layanan, tokoh as daftar_tokoh
from .ekspor import FOTO_PER_LEMBAR_MAKS, bagi_lembar
from .kelengkapan import daftar_kelengkapan, wajib_belum
from .teks import TAUTAN_MAKS, daftar_tautan, rapikan_tautan
from .foto import UKURAN_MAKS, GalatFoto

bp = Blueprint("arsip_liputan", __name__, url_prefix="/liputan")
MAKS_ZIP = 100        # batas kegiatan per unduhan ZIP


@bp.record_once
def _rapikan_folder_lama(keadaan):
    """Saat aplikasi dinyalakan: pindahkan folder berkas versi lama ke susunan per bulan kegiatan,
    isi sumber "Cari berita" awal, dan isi daftar tokoh dari arsip (masing-masing sekali saja; juga setelah memulihkan
    cadangan versi lama)."""
    with keadaan.app.app_context():
        layanan.rapikan_folder_lama()
        cari_berita.isi_awal()
        daftar_tokoh.isi_awal()
        daftar_tokoh.rapikan_tersimpan()     # tokoh lama HURUF BESAR SEMUA -> Kapital Di Awal
    # Salinan "Buka Word" sisa sesi sebelumnya: hapus yang sudah > 5 menit, sisanya dijadwalkan dicoba lagi
    akar = salinan_word.folder_akar(keadaan.app.instance_path)
    for folder in salinan_word.sapu(akar):
        salinan_word.jadwalkan_hapus(folder, akar)


@bp.after_request
def _tanpa_perujuk_ke_luar(respons):
    """Tab "Cari berita" dibuka dari halaman ini: alamat halaman (berisi id kegiatan) tidak dikirim sebagai
    perujuk (Referer) ke situs luar. Navigasi di dalam aplikasi tetap membawa perujuk."""
    respons.headers.setdefault("Referrer-Policy", "same-origin")
    return respons

ID_MODUL = "arsip_liputan"
BATAS_UNGGAH_FOTO = 260 * 1024 * 1024   # satu kiriman unggah foto (dipasang di create_app)


@bp.app_template_global()
def nama_bulan(nomor):
    return BULAN[int(nomor) - 1]


@bp.app_template_filter("tanggal_id")
def tanggal_id(teks):
    """'2026-10-13' -> '13 Oktober 2026'."""
    try:
        d = date.fromisoformat(teks)
    except (TypeError, ValueError):
        return teks or ""
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


# ---------- Bantuan ----------
def _spt_terlihat(spt_id):
    """SPT untuk Arsip Lembur: buatan anggota tim sendiri (Admin: semua), ATAU sudah tertaut ke kegiatan yang
    boleh dilihat (kegiatan bisa dipindah tim setelah SPT-nya dipilih). Selain itu None."""
    spt = layanan_spt.ambil_spt(spt_id, semua_pengguna=True)
    if spt is None or layanan_spt.spt_tim_terlihat(spt):
        return spt
    syarat, param = akses.syarat_tim("tim", ID_MODUL)
    tertaut = ambil_db().execute(f"SELECT 1 FROM liputan WHERE spt_id = ? AND {syarat} LIMIT 1",
                                 [spt_id, *param]).fetchone()
    return spt if tertaut else None


def _pilihan_spt(spt_terpilih):
    """Daftar pemilih SPT (tim sendiri); SPT yang sedang tertaut tetap dicantumkan walau dari tim lain."""
    daftar = layanan_spt.daftar_spt(semua_pengguna=True, per_tim=True)[:300]
    _st = str(spt_terpilih or "")
    spt_terpilih = int(_st) if _st.isascii() and _st.isdigit() else None
    if spt_terpilih and all(s["id"] != spt_terpilih for s in daftar):
        spt = _spt_terlihat(spt_terpilih)
        if spt is not None:
            daftar.insert(0, spt)
    return daftar


def _liputan_atau_404(liputan_id):
    """Kegiatan yang boleh dilihat pengguna (tim sendiri; Admin semua). Tim lain = 404 (tidak membocorkan ada)."""
    data = layanan.ambil(liputan_id)
    if not akses.boleh_tim(data, ID_MODUL):
        abort(404)
    return data


def _baca_form():
    """(data, galat) dari formulir kegiatan."""
    f = request.form
    data = {
        "tanggal": f.get("tanggal", "").strip(),
        # Cocok dengan tokoh terdaftar (abaikan huruf besar-kecil/spasi/titik) -> disimpan dengan penulisan terdaftar
        "tokoh": daftar_tokoh.penulisan_terdaftar(f.get("tokoh", "")),
        # "Tambah ke daftar" dipilih di formulir: berisi nama yang ditambahkan (diproses setelah kegiatan tersimpan)
        "_tokoh_tambah": f.get("tokoh_tambah", "")[:200],
        "kegiatan": f.get("kegiatan", "").strip()[:200],
        "judul": f.get("judul", "").strip()[:300],
        "isi": f.get("isi", "")[:200_000],
        "spt_id": None,
        "foto_per_lembar": f.get("foto_per_lembar", "3"),
        "status": f.get("status", "draf"),
    }
    # Tautan sumber berita: dirapikan (hanya http/https, tanpa duplikat, maks. TAUTAN_MAKS); yang dibuang diberitahukan
    tautan, bukan, lebih = rapikan_tautan(f.get("tautan_sumber", "")[:60_000])
    data["tautan_sumber"] = "\n".join(tautan)
    data["_tautan_dibuang"] = (bukan, lebih)
    galat = {}
    try:
        date.fromisoformat(data["tanggal"])
    except ValueError:
        galat["tanggal"] = "Isi tanggal kegiatan."
    if not data["judul"]:
        galat["judul"] = "Isi judul berita."
    data["foto_per_lembar"] = int(data["foto_per_lembar"]) if data["foto_per_lembar"] in ("1", "2", "3") else 3
    if data["status"] not in layanan.STATUS:
        data["status"] = "draf"
    # "Tanpa SPT" / "Dengan SPT": bila pakai_spt tidak dikirim, ditebak dari ada-tidaknya spt_id
    spt = f.get("spt_id", "")
    data["pakai_spt"] = f.get("pakai_spt") or ("ya" if spt.isdigit() else "tidak")
    if data["pakai_spt"] == "ya":
        if not spt.isdigit():
            galat["spt_id"] = "Pilih SPT dari daftar, atau pilih Tanpa SPT."
        elif _spt_terlihat(int(spt)) is None:
            galat["spt_id"] = "SPT yang dipilih tidak ditemukan."
        else:
            data["spt_id"] = int(spt)
    return data, galat


def _catat_tokoh(data):
    """Setelah kegiatan tersimpan: perbarui jumlah/terakhir dipakai, dan daftarkan tokoh baru bila diminta
    (hanya bila nama yang diminta masih sama dengan isian Tokoh)."""
    tambah = bool(data["tokoh"]) and daftar_tokoh.normal(data["_tokoh_tambah"]) == daftar_tokoh.normal(data["tokoh"])
    baru = tambah and daftar_tokoh.cari_terdaftar(data["tokoh"]) is None
    daftar_tokoh.catat_pakai(data["tokoh"], tambah=tambah)
    if baru:
        flash(f"“{data['tokoh']}” ditambahkan ke daftar tokoh.", "info")


def _beri_tahu_tautan(data):
    """Setelah tersimpan: beri tahu baris tautan yang tidak ikut disimpan."""
    bukan, lebih = data.get("_tautan_dibuang", (0, 0))
    if bukan:
        flash(f"{bukan} baris di Tautan sumber berita bukan tautan http/https dan tidak disimpan.", "info")
    if lebih:
        flash(f"Tautan sumber berita maksimal {TAUTAN_MAKS}; {lebih} tautan terakhir tidak disimpan.", "info")


def _render_form(liputan=None, isian=None, galat=None, status_kode=200):
    foto = layanan.daftar_foto(liputan["id"]) if liputan else []
    per_lembar = (isian or liputan or {}).get("foto_per_lembar", 2) if not liputan else liputan["foto_per_lembar"]
    lembar_ke = {f["id"]: n for n, isi in enumerate(bagi_lembar([dict(f) for f in foto], per_lembar), start=1)
                 for f in isi}
    perlu_ekspor_ulang = bool(liputan and liputan["diekspor"] and liputan["diubah"] > liputan["diekspor"])
    ada_ekspor = bool(liputan and layanan.jalur_ekspor(liputan))
    # Kegiatan baru: tanggal sengaja kosong agar diisi sesuai tanggal kegiatan, bukan tanggal input
    isian = dict(isian or (dict(liputan) if liputan else {"tanggal": "", "foto_per_lembar": 3, "status": "draf"}))
    isian.setdefault("pakai_spt", "ya" if isian.get("spt_id") else "tidak")
    daftar_cek = daftar_kelengkapan(isian, foto, ada_ekspor, perlu_ekspor_ulang)
    sumber_cari, akun_ig = cari_berita.data_untuk_formulir()
    return render_template(
        "arsip_liputan/form.html",
        liputan=liputan,
        isian=isian,
        kelengkapan=daftar_cek,
        tautan=daftar_tautan(liputan["tautan_sumber"]) if liputan else [],
        sumber_cari=sumber_cari,
        daftar_tokoh=daftar_tokoh.data_untuk_formulir(),
        akun_ig=akun_ig,
        maks_tab=cari_berita.MAKS_TAB,
        penanda_sumber=cari_berita.penanda_sumber(),
        bulan=BULAN,
        wajib_kurang=wajib_belum(daftar_cek),
        galat=galat or {},
        foto=foto,
        lembar_ke=lembar_ke,
        daftar_spt=_pilihan_spt(isian.get("spt_id")),
        status=layanan.STATUS,
        foto_maks=layanan.FOTO_MAKS,
        ukuran_maks_mb=UKURAN_MAKS // (1024 * 1024),
        per_lembar_maks=FOTO_PER_LEMBAR_MAKS,
        perlu_ekspor_ulang=perlu_ekspor_ulang,
        ada_ekspor=ada_ekspor,
        boleh_buka_word=_boleh_buka_word(),
        # Simpan otomatis hanya untuk kegiatan yang sudah tersimpan (halaman "Baru" perlu satu kali Simpan kegiatan)
        simpan_otomatis=bool(liputan) and layanan.simpan_otomatis_aktif(),
    ), status_kode


def _boleh_buka_word():
    """Bendera yang SAMA dengan "Buka folder": di branch Deploy (mode server) bernilai False, sehingga tombol
    Buka Word tersembunyi dan rutenya 404 (aplikasi di server tidak boleh membuka berkas di komputer server)."""
    return bool(current_app.config.get("IZINKAN_BUKA_FOLDER", True))


# ---------- Daftar arsip ----------
@bp.route("")
def index():
    q = request.args.get("q", "").strip()[:100]
    tahun = request.args.get("tahun", "")
    bulan = request.args.get("bulan", "")
    status = request.args.get("status", "")
    tokoh = daftar_tokoh.rapikan_nama(request.args.get("tokoh", ""))
    tahun = tahun if tahun.isascii() and tahun.isdigit() else ""
    bulan = bulan if bulan.isascii() and bulan.isdigit() and 1 <= int(bulan) <= 12 else ""
    halaman = max(request.args.get("hal", 1, type=int), 1)
    tim = request.args.get("tim", "")      # disaring akses.syarat_tim: hanya tim yang boleh dilihat
    tim_lihat = akses.pilihan_tim_lihat(ID_MODUL)
    tim = tim if tim in dict(tim_lihat) else ""
    daftar, total, per_bulan = layanan.cari(q, tahun, bulan, status, halaman, tokoh=tokoh, tim=tim)
    # Kelompokkan baris halaman ini per bulan kegiatan (urutan sudah dari tanggal terbaru)
    kelompok = []
    for baris in daftar:
        kunci = baris["tanggal"][:7]
        if not kelompok or kelompok[-1]["kunci"] != kunci:
            tahun_k, bulan_k = kunci.split("-") if len(kunci) == 7 else ("", "")
            kelompok.append({"kunci": kunci, "jumlah": per_bulan.get(kunci, 0), "baris": [],
                             "label": f"{BULAN[int(bulan_k) - 1]} {tahun_k}" if bulan_k.isdigit() else "Tanpa tanggal"})
        kelompok[-1]["baris"].append(baris)
    return render_template(
        "arsip_liputan/index.html", kelompok=kelompok, daftar=daftar, total=total, halaman=halaman,
        jumlah_halaman=max(math.ceil(total / layanan.PER_HALAMAN), 1),
        q=q, tahun=tahun, bulan=bulan, status_pilih=status, tim_pilih=tim, tim_lihat=tim_lihat, pilihan_tim=akses.pilihan_tim(), daftar_tahun=layanan.daftar_tahun(),
        tokoh_pilih=tokoh, pilihan_tokoh=[b["nama"] for b in daftar_tokoh.daftar("nama")],
        status=layanan.STATUS)


# ---------- Kegiatan ----------
@bp.route("/baru")
def baru():
    """Kegiatan baru. Boleh diisi awal lewat alamat (tombol "Buat kegiatan Lembur dari SPT ini" di Buat SPT):
    ?tokoh=&tanggal=YYYY-MM-DD&kegiatan=&spt_id= — nilai yang tidak valid diabaikan."""
    a = request.args
    if not any(k in a for k in ("tokoh", "tanggal", "kegiatan", "spt_id")):
        return _render_form()
    isian = {"tanggal": "", "foto_per_lembar": 3, "status": "draf",
             "tokoh": daftar_tokoh.penulisan_terdaftar(a.get("tokoh", "")),
             "kegiatan": a.get("kegiatan", "").strip()[:200]}
    try:
        isian["tanggal"] = date.fromisoformat(a.get("tanggal", "")).isoformat()
    except ValueError:
        pass
    spt = a.get("spt_id", "")
    if spt.isdigit() and _spt_terlihat(int(spt)) is not None:
        isian.update(spt_id=int(spt), pakai_spt="ya")
    return _render_form(isian=isian)


@bp.route("/baru", methods=["POST"])
def buat():
    data, galat = _baca_form()
    if galat:
        flash("Periksa kembali isian yang ditandai.", "galat")
        return _render_form(isian=data, galat=galat, status_kode=400)
    liputan_id = layanan.simpan(None, data, g.pengguna["id"])
    _catat_tokoh(data)
    log_proses.catat(ID_MODUL, "Simpan kegiatan", detail=f"Baru: {data['judul']}")
    _beri_tahu_tautan(data)
    flash("Kegiatan disimpan. Sekarang Anda dapat menambahkan foto.", "sukses")
    return redirect(url_for(".detail", liputan_id=liputan_id) + "#bagian-foto")


@bp.route("/<int:liputan_id>")
def detail(liputan_id):
    return _render_form(_liputan_atau_404(liputan_id))


def _simpan_dari_form(liputan):
    data, galat = _baca_form()
    if galat:
        flash("Perubahan belum disimpan. Periksa isian yang ditandai.", "galat")
        return None, _render_form(liputan, isian=data, galat=galat, status_kode=400)
    try:
        layanan.simpan(liputan["id"], data, None)
    except OSError:
        # Tanggal pindah bulan tetapi folder berkas tidak bisa dipindah (mis. Word sedang membuka berkasnya)
        flash("Perubahan belum disimpan: folder berkas tidak dapat dipindah ke bulan yang baru. "
              "Tutup berkas Word/foto kegiatan ini lalu coba lagi.", "galat")
        return None, _render_form(liputan, isian=data, status_kode=409)
    _catat_tokoh(data)
    log_proses.catat(ID_MODUL, "Simpan kegiatan", detail=data["judul"])
    _beri_tahu_tautan(data)
    return data, None


@bp.route("/<int:liputan_id>/simpan", methods=["POST"])
def simpan(liputan_id):
    liputan = _liputan_atau_404(liputan_id)
    _, respons = _simpan_dari_form(liputan)
    if respons:
        return respons
    flash("Perubahan disimpan.", "sukses")
    return redirect(url_for(".detail", liputan_id=liputan_id))


# Sebab singkat untuk indikator "Belum tersimpan: <sebab>" (kunci galat _baca_form)
SEBAB_GALAT = {"judul": "judul kosong", "tanggal": "tanggal salah", "spt_id": "SPT belum dipilih"}


@bp.route("/<int:liputan_id>/simpan-otomatis", methods=["POST"])
def simpan_otomatis(liputan_id):
    """Simpan otomatis (app.js bagian 25): validasi & penyimpanan SAMA dengan simpan (_baca_form + layanan.simpan),
    tetapi menjawab JSON: tanpa redirect, tanpa flash, tanpa log tiap kali, dan TANPA _catat_tokoh (tokoh yang masih
    setengah diketik tidak didaftarkan/dihitung; itu tetap hanya saat Simpan manual). Hanya bila pengaturan aktif."""
    liputan = _liputan_atau_404(liputan_id)

    def jawab(ok, sebab="", kode=200, **lain):
        respons = jsonify(ok=ok, sebab=sebab, **lain)
        respons.status_code = kode
        respons.headers["Cache-Control"] = "no-store"
        return respons

    if not layanan.simpan_otomatis_aktif():
        return jawab(False, "simpan otomatis tidak aktif", 409)
    data, galat = _baca_form()
    if galat:
        return jawab(False, ", ".join(SEBAB_GALAT.get(k, v) for k, v in galat.items()), 422)
    try:
        layanan.simpan(liputan["id"], data, None)
    except OSError:
        # Tanggal pindah bulan tetapi folder tidak bisa dipindah (Word/foto kegiatan ini sedang dibuka)
        return jawab(False, "folder terkunci", 409)
    return jawab(True, waktu=datetime.now().strftime("%H.%M"))


@bp.route("/<int:liputan_id>/cetak", methods=["POST"])
def cetak_word(liputan_id):
    """Ctrl+P (app.js bagian 29): simpan isian formulir yang dikirim, BUAT ULANG Word, lalu PDF sementara untuk
    pratinjau cetak. Jawaban JSON {ok, pesan, url}."""
    liputan = _liputan_atau_404(liputan_id)
    if "judul" in request.form:
        data, galat = _baca_form()
        if galat:
            return cetak.jawab(False, "Belum dapat dicetak: " + ", ".join(SEBAB_GALAT.get(k, v) for k, v in galat.items())
                               + ".", 422)
        try:
            layanan.simpan(liputan["id"], data, None)
        except OSError:
            return cetak.jawab(False, "Belum dapat dicetak: folder kegiatan terkunci. Tutup Word/foto kegiatan ini.", 409)
        _catat_tokoh(data)
        liputan = layanan.ambil(liputan_id)
    kurang = wajib_belum(daftar_kelengkapan(dict(liputan), layanan.daftar_foto(liputan_id)))
    if kurang:
        return cetak.jawab(False, f"Belum dapat dicetak. Lengkapi dulu: {', '.join(kurang).lower()}.", 422)
    try:
        jalur, info = layanan.ekspor(liputan)
    except PermissionError:
        return cetak.jawab(False, "Word lama sedang dibuka. Tutup dulu lalu tekan Ctrl+P lagi.", 409)
    except Exception as e:  # noqa: BLE001 — templat/foto rusak, disk penuh
        log_proses.catat(ID_MODUL, "Ekspor Word", status="gagal", detail=f"{liputan['judul']}: {e}")
        return cetak.jawab(False, f"Word gagal dibuat: {e}", 409)
    log_proses.catat(ID_MODUL, "Ekspor Word (cetak)", detail=f"{jalur.name} ({info['lembar']} lembar foto)",
                     lokasi=str(jalur.parent))
    return cetak.jawab_pdf(jalur, g.pengguna["id"], "Word dibuat ulang.")


@bp.route("/<int:liputan_id>/pratinjau", methods=["POST"])
def pratinjau(liputan_id):
    """Buka Pratinjau (app.js bagian 45): PDF sementara dari isian yang dikirim + foto tersimpan, TANPA menyimpan. Butir wajib
    selain tanggal & judul boleh belum lengkap."""
    liputan = _liputan_atau_404(liputan_id)
    data, galat = _baca_form()
    if galat:
        return cetak.tolak_pratinjau(galat)
    return cetak.jawab_pratinjau(lambda kerja: layanan.susun_pratinjau({**dict(liputan), **data}, kerja), g.pengguna["id"])


@bp.route("/<int:liputan_id>/ekspor", methods=["POST"])
def ekspor(liputan_id):
    """Simpan isian formulir (bila dikirim bersama), lalu buat Word terbaru."""
    liputan = _liputan_atau_404(liputan_id)
    if "judul" in request.form:
        _, respons = _simpan_dari_form(liputan)
        if respons:
            return respons
        liputan = layanan.ambil(liputan_id)
    # Pengaman: Word hanya dibuat bila semua butir wajib terpenuhi (isian di atas tetap tersimpan)
    kurang = wajib_belum(daftar_kelengkapan(dict(liputan), layanan.daftar_foto(liputan_id)))
    if kurang:
        flash(f"Word belum dapat dibuat. Lengkapi dulu: {', '.join(kurang).lower()}.", "galat")
        return redirect(url_for(".detail", liputan_id=liputan_id) + "#panel-laporan")
    try:
        jalur, info = layanan.ekspor(liputan)
    except Exception as e:  # berkas foto/templat rusak, disk penuh, dsb.
        log_proses.catat(ID_MODUL, "Ekspor Word", status="gagal", detail=f"{liputan['judul']}: {e}")
        flash(f"Word gagal dibuat: {e}", "galat")
        return redirect(url_for(".detail", liputan_id=liputan_id))
    detail = f"{jalur.name} ({info['lembar']} lembar foto)"
    if info["templat_sementara"]:
        detail += "; templat sementara"
    log_proses.catat(ID_MODUL, "Ekspor Word", detail=detail, lokasi=str(jalur.parent))
    flash(f"Word dibuat: {jalur.name}", "sukses")
    return redirect(url_for(".detail", liputan_id=liputan_id) + "#bagian-ekspor")


@bp.route("/<int:liputan_id>/unduh")
def unduh(liputan_id):
    jalur = layanan.jalur_ekspor(_liputan_atau_404(liputan_id))
    if jalur is None:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/<int:liputan_id>/buka-word", methods=["POST"])
def buka_word(liputan_id):
    """Buka SALINAN sementara Word hasil ekspor di aplikasi bawaan .docx (berkas asli tidak pernah dibuka).
    Jalur hanya dari layanan.jalur_ekspor() (rekaman DB), tidak pernah dari input."""
    if not _boleh_buka_word():
        abort(404)
    liputan = _liputan_atau_404(liputan_id)
    if not liputan["berkas_ekspor"]:
        abort(404)
    tujuan = url_for(".detail", liputan_id=liputan_id) + "#panel-laporan"
    akar = salinan_word.folder_akar(current_app.instance_path)
    salinan_word.sapu(akar)                           # sapuan: hapus salinan lama yang sudah ditutup
    asli = layanan.jalur_ekspor(liputan)
    if asli is None:
        log_proses.catat(ID_MODUL, "Buka Word", status="gagal", detail=f"{liputan['judul']}: berkas tidak ditemukan")
        flash("Berkas Word tidak ditemukan. Buat ulang Word lalu coba lagi.", "galat")
        return redirect(tujuan)
    try:
        salinan, dipakai_ulang = salinan_word.siapkan_salinan(akar, liputan_id, asli)
        if not dipakai_ulang:                         # salinan baru selalu dijadwalkan dihapus, juga bila gagal dibuka
            salinan_word.jadwalkan_hapus(salinan.parent, akar)
        salinan_word.buka_berkas(salinan)
    except salinan_word.TidakAdaAplikasi:
        log_proses.catat(ID_MODUL, "Buka Word", status="gagal", detail=f"{asli.name}: tidak ada aplikasi untuk .docx")
        flash("Tidak ada aplikasi untuk membuka berkas Word di komputer ini. Pakai Unduh Word.", "galat")
        return redirect(tujuan)
    except (salinan_word.GagalMembuka, OSError) as e:
        log_proses.catat(ID_MODUL, "Buka Word", status="gagal", detail=f"{asli.name}: {e}")
        flash("Word gagal dibuka. Coba lagi, atau pakai Unduh Word.", "galat")
        return redirect(tujuan)
    # Tanpa lokasi: salinan sementara tidak boleh menjadi "lokasi terakhir" di Log
    log_proses.catat(ID_MODUL, "Buka Word", detail=asli.name)
    flash("Salinan dibuka. Ini salinan sementara; simpan hasil edit lewat Simpan Sebagai.", "sukses")
    return redirect(tujuan)


@bp.route("/<int:liputan_id>/paket")
def paket(liputan_id):
    """ZIP berisi Word terbaru + berkas SPT terhubung (.docx/.pdf)."""
    liputan = _liputan_atau_404(liputan_id)
    word = layanan.jalur_ekspor(liputan)
    if word is None:
        flash("Buat Word terlebih dahulu.", "galat")
        return redirect(url_for(".detail", liputan_id=liputan_id))
    penyangga = io.BytesIO()
    with zipfile.ZipFile(penyangga, "w", zipfile.ZIP_DEFLATED) as arsip:
        _isi_paket(arsip, liputan, word)
    penyangga.seek(0)
    return send_file(penyangga, as_attachment=True, download_name=f"{word.stem}.zip", mimetype="application/zip")


def _isi_paket(arsip, liputan, word, folder=""):
    """Tulis Word kegiatan + berkas SPT terhubung (.docx/.pdf) ke ZIP, di dalam `folder` (kosong = akar ZIP)."""
    arsip.write(word, arcname=f"{folder}{word.name}")
    if liputan["spt_id"]:
        spt = layanan_spt.ambil_spt(liputan["spt_id"], semua_pengguna=True)
        for jalur in (spt["jalur_docx"], spt["jalur_pdf"]) if spt else ():
            if jalur is not None:
                arsip.write(jalur, arcname=f"{folder}SPT/{jalur.name}")


def _id_terpilih():
    """Id kegiatan yang dicentang (GET atau POST), unik dan berurutan; selain angka diabaikan."""
    ids = []
    for nilai in request.values.getlist("id"):
        if nilai.isdigit() and int(nilai) not in ids:
            ids.append(int(nilai))
    return ids


@bp.route("/zip", methods=["GET", "POST"])
def unduh_zip():
    """Beberapa kegiatan sekaligus (centang di halaman arsip): satu folder per kegiatan berisi Word terbaru + SPT.
    Hanya id dari database; kegiatan tanpa Word dilewati. ZIP ditulis ke berkas sementara (bisa besar karena foto).
    Formulir arsip mengirim POST (satu formulir dengan tombol Buat ulang yang wajib bertoken CSRF); GET tetap bisa."""
    ids = _id_terpilih()
    if len(ids) > MAKS_ZIP:
        flash(f"Pilih paling banyak {MAKS_ZIP} kegiatan sekaligus.", "galat")
        return redirect(url_for(".index"))
    paket, dilewati = [], 0
    for liputan_id in ids:
        liputan = layanan.ambil(liputan_id)
        if not akses.boleh_tim(liputan, ID_MODUL):
            continue
        word = layanan.jalur_ekspor(liputan)
        if word is None:
            dilewati += 1
        else:
            paket.append((liputan, word))
    if not paket:
        flash("Tidak ada kegiatan terpilih yang sudah punya Word. Buat Word di halaman kegiatannya dulu.", "galat")
        return redirect(url_for(".index"))
    penyangga = tempfile.TemporaryFile()          # dihapus otomatis setelah dikirim
    dipakai = set()
    with zipfile.ZipFile(penyangga, "w", zipfile.ZIP_STORED) as arsip:   # Word & PDF sudah terkompresi
        for liputan, word in progres.tiap(paket, "Menyiapkan ZIP…", 50):
            folder, n = word.stem, 1
            while folder.lower() in dipakai:
                n += 1
                folder = f"{word.stem} ({n})"
            dipakai.add(folder.lower())
            _isi_paket(arsip, liputan, word, f"{folder}/")
    penyangga.seek(0)
    log_proses.catat(ID_MODUL, "Unduh ZIP", detail=f"{len(paket)} kegiatan"
                     + (f", {dilewati} dilewati (belum ada Word)" if dilewati else ""))
    return send_file(penyangga, as_attachment=True, mimetype="application/zip",
                     download_name=f"Arsip Lembur {tanggal_tanpa_hari()}.zip")


# ---------- Pindahkan ke tim (Admin) ----------
@bp.route("/pindah-tim", methods=["POST"])
def pindah_tim():
    """Admin: pindahkan kegiatan yang dicentang ke tim lain (data lama awalnya milik tim Admin)."""
    peran.tolak_bukan_admin()
    tim = request.form.get("tim_tujuan", "")
    ids = _id_terpilih()
    # kembali=detail: formulir "Tim pemilik" di halaman satu kegiatan
    kembali = (url_for(".detail", liputan_id=ids[0]) if request.form.get("kembali") == "detail" and len(ids) == 1
               else url_for(".index"))
    if tim not in peran.PERAN:
        flash("Pilih tim tujuan dulu.", "galat")
        return redirect(kembali)
    if not ids:
        flash("Pilih dulu kegiatan yang akan dipindahkan.", "galat")
        return redirect(kembali)
    n = layanan.pindahkan_tim(ids, tim)
    if n:
        log_proses.catat(ID_MODUL, "Pindahkan ke tim", detail=f"{n} kegiatan → {peran.label(tim)}")
    flash(f"{n} kegiatan dipindahkan ke tim {peran.label(tim)}." if n else
          f"Kegiatan sudah berada di tim {peran.label(tim)}.", "sukses" if n else "info")
    return redirect(kembali)


# ---------- Buat ulang Word massal ----------
@bp.route("/buat-ulang", methods=["POST"])
def buat_ulang_massal():
    """Mulai membuat ulang Word kegiatan yang dicentang di thread latar, lalu buka halaman progres."""
    ids = _id_terpilih()
    if not ids:
        flash("Pilih dulu kegiatan yang Word-nya akan dibuat ulang.", "galat")
        return redirect(url_for(".index"))
    if len(ids) > buat_ulang.MAKS_KEGIATAN:
        flash(f"Pilih paling banyak {buat_ulang.MAKS_KEGIATAN} kegiatan sekaligus.", "galat")
        return redirect(url_for(".index"))
    # Kegiatan tim lain dibuang diam-diam; id yang tidak ada tetap diteruskan (dilaporkan "sudah dihapus")
    ids = [i for i in ids if (b := layanan.ambil(i)) is None or akses.boleh_tim(b, ID_MODUL)]
    token = buat_ulang.mulai(current_app._get_current_object(), ids, g.pengguna["id"])
    return redirect(url_for(".buat_ulang_hasil", token=token))


def _pekerjaan_atau_404(token):
    data = buat_ulang.baca(current_app.instance_path, token, g.pengguna["id"])
    if data is None:
        abort(404)
    return data


@bp.route("/buat-ulang/<token>")
def buat_ulang_hasil(token):
    data = _pekerjaan_atau_404(token)
    berhasil, dilewati, gagal = buat_ulang.hitung(data)
    return render_template("arsip_liputan/buat_ulang.html", token=token, data=data,
                           berhasil=berhasil, dilewati=dilewati, gagal=gagal)


@bp.route("/buat-ulang/<token>/status")
def buat_ulang_status(token):
    """Progres dalam JSON; ditanyakan halaman progres tiap detik (makro progres di ui.html)."""
    data = _pekerjaan_atau_404(token)
    total = max(data.get("total") or len(data["hasil"]), 1)
    jawaban = {"status": data["status"], "selesai": data["status"] != "proses", "progres": data.get("progres", 0),
               "total": total, "persen": min(100, round(data.get("progres", 0) * 100 / total)),
               "tahap": data.get("tahap") or ""}
    if jawaban["selesai"]:
        jawaban["pesan"], jawaban["jenis"] = buat_ulang.pesan_selesai(data)
    respons = jsonify(jawaban)
    respons.headers["Cache-Control"] = "no-store"
    return respons


@bp.route("/<int:liputan_id>/hapus", methods=["POST"])
def hapus(liputan_id):
    liputan = _liputan_atau_404(liputan_id)
    try:
        layanan.hapus(liputan)
    except OSError:
        flash("Sebagian berkas tidak dapat dihapus, mungkin sedang dibuka. Tutup berkasnya lalu coba lagi.", "galat")
        log_proses.catat(ID_MODUL, "Hapus kegiatan", status="gagal", detail=f"{liputan['judul']}: berkas terkunci")
        return redirect(url_for(".detail", liputan_id=liputan_id))
    daftar_tokoh.segarkan_hitungan()
    log_proses.catat(ID_MODUL, "Hapus kegiatan", detail=f"{liputan['judul']} ({liputan['jumlah_foto']} foto)")
    flash("Kegiatan beserta foto dan berkasnya dihapus.", "sukses")
    return redirect(url_for(".index"))


# ---------- Foto ----------
@bp.route("/<int:liputan_id>/foto", methods=["POST"])
def unggah_foto(liputan_id):
    liputan = _liputan_atau_404(liputan_id)
    berkas = [b for b in request.files.getlist("foto") if b and b.filename]
    if not berkas:
        flash("Pilih, seret, atau tempel foto terlebih dahulu.", "galat")
        return redirect(url_for(".detail", liputan_id=liputan_id) + "#bagian-foto")
    sisa = layanan.FOTO_MAKS - liputan["jumlah_foto"]
    ditolak, berhasil, diolah = [], 0, 0
    for i, b in enumerate(progres.tiap(berkas, "Mengolah foto…", 95)):
        nama = Path(b.filename.replace("\\", "/")).name[:200] or "foto"
        if i >= sisa:
            ditolak.append(f"{nama}: melebihi batas {layanan.FOTO_MAKS} foto per kegiatan")
            continue
        data = b.stream.read(UKURAN_MAKS + 1)
        try:
            hasil = layanan.tambah_foto(liputan_id, data, nama)
        except GalatFoto as e:
            ditolak.append(f"{nama}: {e}")
            continue
        berhasil += 1
        diolah += hasil.diolah
    if berhasil:
        layanan.tandai_diubah(liputan_id)
        log_proses.catat(ID_MODUL, "Unggah foto", detail=f"{liputan['judul']}: {berhasil} foto ({diolah} diolah)")
        flash(f"{berhasil} foto ditambahkan" + (f", {diolah} di antaranya dikompres." if diolah else "."), "sukses")
    if ditolak:
        log_proses.catat(ID_MODUL, "Unggah foto", status="gagal", detail="; ".join(ditolak)[:500])
        for pesan in ditolak[:5]:
            flash(f"Ditolak — {pesan}", "galat")
        if len(ditolak) > 5:
            flash(f"{len(ditolak) - 5} berkas lain juga ditolak.", "galat")
    return redirect(url_for(".detail", liputan_id=liputan_id) + "#bagian-foto")


@bp.route("/<int:liputan_id>/foto/<int:foto_id>")
def tampil_foto(liputan_id, foto_id):
    """Foto ditampilkan lewat rute yang wajib login, bukan dari folder statis."""
    if not akses.boleh_tim(layanan.ambil(liputan_id), ID_MODUL):
        abort(404)
    foto = layanan.ambil_foto(liputan_id, foto_id)
    jalur = layanan.jalur_aman(liputan_id, "foto", foto["nama_berkas"]) if foto else None
    if jalur is None:
        abort(404)
    return send_file(jalur, max_age=3600)


def _simpan_semua_foto(liputan_id):
    """Simpan keterangan/sumber/lembar baru semua foto dari formulir foto (dipakai tombol mana pun)."""
    for foto in layanan.daftar_foto(liputan_id):
        if f"keterangan_{foto['id']}" in request.form:
            layanan.perbarui_foto(liputan_id, foto["id"],
                                  request.form.get(f"keterangan_{foto['id']}", "").strip()[:500],
                                  request.form.get(f"sumber_{foto['id']}", "").strip()[:200],
                                  request.form.get(f"lembar_baru_{foto['id']}") == "1")


@bp.route("/<int:liputan_id>/foto/simpan", methods=["POST"])
def simpan_semua_foto(liputan_id):
    _liputan_atau_404(liputan_id)
    _simpan_semua_foto(liputan_id)
    layanan.tandai_diubah(liputan_id)
    flash("Keterangan foto disimpan.", "sukses")
    return redirect(url_for(".detail", liputan_id=liputan_id) + "#bagian-foto")


@bp.route("/<int:liputan_id>/foto/<int:foto_id>/simpan", methods=["POST"])
def simpan_foto(liputan_id, foto_id):
    _liputan_atau_404(liputan_id)
    if layanan.ambil_foto(liputan_id, foto_id) is None:
        abort(404)
    _simpan_semua_foto(liputan_id)
    layanan.tandai_diubah(liputan_id)
    flash("Keterangan foto disimpan.", "sukses")
    return redirect(url_for(".detail", liputan_id=liputan_id) + f"#foto-{foto_id}")


@bp.route("/<int:liputan_id>/foto/<int:foto_id>/geser", methods=["POST"])
def geser_foto(liputan_id, foto_id):
    _liputan_atau_404(liputan_id)
    if layanan.ambil_foto(liputan_id, foto_id) is None:
        abort(404)
    _simpan_semua_foto(liputan_id)
    layanan.geser_foto(liputan_id, foto_id, request.form.get("arah", ""))
    layanan.tandai_diubah(liputan_id)
    return redirect(url_for(".detail", liputan_id=liputan_id) + f"#foto-{foto_id}")


@bp.route("/<int:liputan_id>/foto/<int:foto_id>/hapus", methods=["POST"])
def hapus_foto(liputan_id, foto_id):
    _liputan_atau_404(liputan_id)
    foto = layanan.ambil_foto(liputan_id, foto_id)
    if foto is None:
        abort(404)
    _simpan_semua_foto(liputan_id)
    layanan.hapus_foto(liputan_id, foto)
    layanan.tandai_diubah(liputan_id)
    flash("Foto dihapus.", "sukses")
    return redirect(url_for(".detail", liputan_id=liputan_id) + "#bagian-foto")


# ---------- SPT ----------
@bp.route("/spt/<int:spt_id>/<jenis>")
def unduh_spt(spt_id, jenis):
    """Unduh berkas SPT (hasil Pemecah SPT) dari pemilih SPT; jalur divalidasi oleh layanan SPT."""
    if jenis not in ("docx", "pdf"):
        abort(404)
    spt = _spt_terlihat(spt_id)
    jalur = spt and spt["jalur_docx" if jenis == "docx" else "jalur_pdf"]
    if not jalur:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)
