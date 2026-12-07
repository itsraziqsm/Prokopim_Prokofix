"""Route (alamat halaman) aplikasi.

Blueprint = kumpulan route yang dikelompokkan, lalu didaftarkan di create_app().
"""
import math
from datetime import datetime

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from markupsafe import Markup, escape

from . import log_proses
from .modul.arsip_liputan import cari_berita
from .modules_registry import STATUS_LABEL, cari_modul, kelompok_alat
from .ringkasan import perlu_cadangan, ringkasan
from .waktu import BULAN, sapaan, tanggal_indonesia, waktu_singkat

bp = Blueprint("utama", __name__)

# Nama tampilan untuk sumber log yang bukan modul
NAMA_SUMBER_LOG = {"akun": "Akun", "sistem": "Sistem", "cadangan": "Cadangan"}


def nama_sumber(modul_id):
    m = cari_modul(modul_id)
    return m["nama"] if m else NAMA_SUMBER_LOG.get(modul_id, modul_id)


@bp.app_template_filter("waktu_singkat")
def _filter_waktu(teks):
    return waktu_singkat(teks)


@bp.app_template_filter("jalur")
def _filter_jalur(teks):
    """Sisipkan titik patah baris (<wbr>) setelah \\ dan / agar lokasi panjang patah di tempat yang wajar."""
    aman = escape(teks or "")
    return Markup(aman.replace("\\", Markup("\\<wbr>")).replace("/", Markup("/<wbr>")))


@bp.route("/")
def dashboard():
    """Halaman awal: sapaan + ringkasan data (dibuka lewat logo di sidebar)."""
    sekarang = datetime.now()
    return render_template(
        "dashboard.html",
        # Server berjalan di komputer pengguna, jadi jam server = jam pengguna
        sapaan=sapaan(sekarang.hour),
        tanggal=tanggal_indonesia(sekarang),
        nama_bulan=BULAN[sekarang.month - 1],
        data=ringkasan(g.pengguna["id"], sekarang),
        perlu_cadangan=perlu_cadangan(sekarang),
        nama_sumber=nama_sumber,
    )


@bp.route("/alat")
def alat():
    """Kartu semua alat; modul induk (mis. Berita, Podcast) menjadi judul kelompok di atas kartu anaknya."""
    kelompok = kelompok_alat()
    daftar = [m for k in kelompok for m in k["modul"]]
    return render_template(
        "alat.html",
        kelompok=kelompok,
        status_label=STATUS_LABEL,
        # Lencana hanya berguna bila status modul berbeda-beda
        status_campur=len({m["status"] for m in daftar}) > 1,
    )


PER_HALAMAN_LOG = 20


@bp.route("/log")
def log():
    """Tabel riwayat proses, termasuk lokasi simpan setiap proses."""
    uid = g.pengguna["id"]
    halaman = max(request.args.get("hal", 1, type=int), 1)
    baris, total = log_proses.per_halaman(uid, halaman, PER_HALAMAN_LOG)
    terakhir = log_proses.lokasi_terakhir(uid)
    return render_template(
        "log.html",
        log_list=baris,
        total=total,
        halaman=halaman,
        jumlah_halaman=max(math.ceil(total / PER_HALAMAN_LOG), 1),
        id_lokasi_terakhir=terakhir["id"] if terakhir else None,
        nama_sumber=nama_sumber,
    )


@bp.route("/log/<int:log_id>/buka", methods=["POST"])
def buka_lokasi(log_id):
    """Membuka lokasi simpan sebuah log di penjelajah file komputer ini.
    Lokasi diambil dari database milik pengguna (bukan isian bebas), jadi aman."""
    baris = log_proses.ambil(g.pengguna["id"], log_id)
    if baris is None or not baris["lokasi"]:
        abort(404)
    try:
        log_proses.buka_di_penjelajah(baris["lokasi"])
        flash("Lokasi dibuka di penjelajah file.", "sukses")
    except FileNotFoundError:
        flash("Lokasi tidak ditemukan. File mungkin sudah dipindah atau dihapus.", "galat")
    except OSError:
        flash("Lokasi tidak dapat dibuka di komputer ini.", "galat")
    return redirect(url_for("utama.log", hal=request.form.get("hal", 1, type=int)))


@bp.route("/modul/<modul_id>")
def modul(modul_id):
    data = cari_modul(modul_id)
    if data is None:
        abort(404)
    # Modul yang sudah siap punya halamannya sendiri; halaman "rencana fitur" hanya untuk yang belum siap
    if data["status"] == "siap" and data.get("url"):
        return redirect(data["url"])
    return render_template("modul_dev.html", modul=data, status_label=STATUS_LABEL)


def _halaman_pengaturan(galat=None, isian=None, status_kode=200):
    """Pengaturan: tema (disimpan di browser oleh app.js) + Cari berita (akun Instagram & sumber, di database)."""
    return render_template(
        "pengaturan.html",
        akun_ig=cari_berita.akun_ig(),
        penanda_sumber=cari_berita.penanda_sumber(),
        sumber=cari_berita.daftar_sumber(),
        penanda=cari_berita.PENANDA,
        galat=galat or {},
        isian=isian or {},
    ), status_kode


def _galat_sumber(nama, templat, kunci_nama, kunci_templat):
    """Galat per kolom untuk isian sumber pencarian ({} bila valid)."""
    galat = {}
    for kunci, periksa, nilai in ((kunci_nama, cari_berita.periksa_nama, nama),
                                  (kunci_templat, cari_berita.periksa_templat, templat)):
        try:
            periksa(nilai)
        except cari_berita.GalatSumber as e:
            galat[kunci] = str(e)
    return galat


def _ke_cari_berita(fokus=None):
    return redirect(url_for(".pengaturan", **({"fokus": fokus} if fokus else {})) + "#cari-berita")


@bp.route("/pengaturan")
def pengaturan():
    return _halaman_pengaturan()


@bp.route("/pengaturan/cari-berita", methods=["POST"])
def simpan_pengaturan_cari():
    """Akun Instagram Prokopim + Kata penanda sumber (satu formulir; galat per kolom, tidak ada yang disimpan
    bila salah satu tidak valid)."""
    isian = {"akun_ig": request.form.get("akun_ig", "")[:300],
             "penanda_sumber": request.form.get("penanda_sumber", "")[:300]}
    galat, hasil = {}, {}
    for kunci, periksa in (("akun_ig", cari_berita.normalkan_akun_ig),
                           ("penanda_sumber", cari_berita.normalkan_penanda)):
        try:
            hasil[kunci] = periksa(isian[kunci])
        except cari_berita.GalatSumber as e:
            galat[kunci] = str(e)
    if galat:
        flash("Pengaturan Cari berita belum disimpan. Periksa isian yang ditandai.", "galat")
        return _halaman_pengaturan(galat=galat, isian=isian, status_kode=400)
    cari_berita.simpan_akun_ig(hasil["akun_ig"])
    cari_berita.simpan_penanda_sumber(hasil["penanda_sumber"])
    log_proses.catat("arsip_liputan", "Ubah pengaturan Cari berita",
                     detail=f"akun: {'@' + hasil['akun_ig'] if hasil['akun_ig'] else '-'}; "
                            f"penanda: {hasil['penanda_sumber'] or '-'}")
    flash("Pengaturan Cari berita disimpan.", "sukses")
    return _ke_cari_berita()


@bp.route("/pengaturan/sumber-cari", methods=["POST"])
def tambah_sumber_cari():
    nama, templat = request.form.get("nama_baru", "")[:300], request.form.get("templat_baru", "")[:2000]
    centang = request.form.get("centang_baru") == "1"
    galat = _galat_sumber(nama, templat, "nama_baru", "templat_baru")
    if not galat:
        try:
            cari_berita.tambah_sumber(nama, templat, centang)
        except cari_berita.GalatSumber as e:      # mis. batas jumlah sumber
            galat = {"nama_baru": str(e)}
    if galat:
        flash("Sumber belum ditambahkan. Periksa isian yang ditandai.", "galat")
        isian = {"nama_baru": nama, "templat_baru": templat, "centang_baru": centang}
        return _halaman_pengaturan(galat=galat, isian=isian, status_kode=400)
    log_proses.catat("arsip_liputan", "Tambah sumber pencarian", detail=" ".join(nama.split())[:80])
    flash("Sumber pencarian ditambahkan.", "sukses")
    return _ke_cari_berita()


@bp.route("/pengaturan/sumber-cari/<int:sumber_id>", methods=["POST"])
def aksi_sumber_cari(sumber_id):
    """aksi = simpan | aktif | nonaktif | naik | turun | hapus (satu rute untuk semua tombol baris sumber)."""
    sumber = cari_berita.ambil_sumber(sumber_id)
    if sumber is None:
        abort(404)
    aksi = request.form.get("aksi", "")
    if aksi == "simpan":
        nama = request.form.get(f"nama_{sumber_id}", "")[:300]
        templat = request.form.get(f"templat_{sumber_id}", "")[:2000]
        centang = request.form.get(f"centang_{sumber_id}") == "1"
        galat = _galat_sumber(nama, templat, f"nama_{sumber_id}", f"templat_{sumber_id}")
        if galat:
            flash(f"Perubahan sumber \"{sumber['nama']}\" belum disimpan.", "galat")
            return _halaman_pengaturan(galat={**galat, "baris": sumber_id},
                                       isian={f"nama_{sumber_id}": nama, f"templat_{sumber_id}": templat,
                                              f"centang_{sumber_id}": centang},
                                       status_kode=400)
        cari_berita.ubah_sumber(sumber_id, nama, templat, centang)
        log_proses.catat("arsip_liputan", "Ubah sumber pencarian", detail=" ".join(nama.split())[:80])
        flash("Sumber pencarian disimpan.", "sukses")
    elif aksi in ("aktif", "nonaktif"):
        cari_berita.atur_aktif(sumber_id, aksi == "aktif")
        flash(f"Sumber \"{sumber['nama']}\" " + ("diaktifkan." if aksi == "aktif" else "dinonaktifkan."), "sukses")
    elif aksi in ("naik", "turun"):
        cari_berita.geser_sumber(sumber_id, aksi)
        return _ke_cari_berita(fokus=f"{aksi}-sumber-{sumber_id}")
    elif aksi == "hapus":
        cari_berita.hapus_sumber(sumber_id)
        log_proses.catat("arsip_liputan", "Hapus sumber pencarian", detail=sumber["nama"])
        flash(f"Sumber \"{sumber['nama']}\" dihapus.", "sukses")
    else:
        abort(400)
    return _ke_cari_berita()
