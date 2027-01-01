"""Bagian halaman inti yang tetap dikerjakan Python: filter & data kerangka untuk templat, PDF sementara untuk cetak, dan impor Excel
Pengaturan. Halamannya sendiri (Beranda, Alat, Arsip, Cari, Log, Panduan, Pengaturan) ada di program inti Go; lihat app/alamat_inti.py.

Blueprint = kumpulan route yang dikelompokkan, lalu didaftarkan di create_app().
"""
import io

from flask import Blueprint, abort, flash, g, redirect, request, send_file, url_for
from markupsafe import Markup, escape

from . import akses, alat_pengguna, berkas as berkas_hasil, cetak, fitur, katalog, log_proses
from .modul.buat_spt import impor_excel, pengaturan as pengaturan_spt
from .modul.kepegawaian.absensi_os import impor as impor_os, pegawai as daftar_os
from .modules_registry import DIALOG_BUAT_BARU, cari_modul, tersedia
from .peran import PERAN, adalah_admin, label as label_peran
from .waktu import waktu_singkat

bp = Blueprint("utama", __name__)


@bp.app_template_filter("waktu_singkat")
def _filter_waktu(teks):
    return waktu_singkat(teks)


@bp.app_template_filter("per_baris")
def per_baris(teks):
    return str(teks or "").split("\n")


@bp.app_template_filter("inisial")
def _filter_inisial(nama):
    """'budi santoso putra' -> 'BS' (profil di sidebar)."""
    return "".join(k[0] for k in nama.split()[:2]).upper()


@bp.app_template_filter("jalur")
def _filter_jalur(teks):
    """Sisipkan titik patah baris (<wbr>) setelah \\ dan / agar lokasi panjang patah di tempat yang wajar."""
    aman = escape(teks or "")
    return Markup(aman.replace("\\", Markup("\\<wbr>")).replace("/", Markup("/<wbr>")))


# "Terakhir dipakai": dicatat setiap kali halaman alat dibuka (lihat alat_pengguna.catat_kunjungan)
bp.after_app_request(alat_pengguna.catat_kunjungan)


@bp.app_context_processor
def _konteks():
    """Data kerangka halaman (sidebar, dialog, breadcrumb) untuk halaman alat. Padanannya untuk halaman inti: kerangka() di inti/halaman.go."""
    def buat_baru():
        """(url konteks | None, [modul pilihan dialog]) untuk pintasan Alt+Shift+N (base.html, app.js bagian 28).
        Di halaman alat yang punya url_baru: langsung ke sana; di halaman lain: dialog berisi DIALOG_BUAT_BARU."""
        modul = cari_modul(request.blueprint or "")
        return (modul or {}).get("url_baru"), [cari_modul(i) for i in DIALOG_BUAT_BARU if fitur.boleh(i)]
    return {"sematan_sidebar": alat_pengguna.disematkan, "akar_direktori": berkas_hasil.akar_direktori, "buat_baru": buat_baru,
            "di_alamat": request.path.startswith, "remah_pengaturan": katalog.remah_pengaturan, "adalah_admin": adalah_admin,
            "pilihan_tim": list(PERAN.items()), "ikon_hasil_cari": katalog.IKON_HASIL}


@bp.app_template_filter("nama_pengguna")
def _filter_nama_pengguna(pengguna_id):
    """Nama akun untuk jejak "Dibuat/Diubah oleh"; akun tak dikenal -> "akun tak dikenal"."""
    return akses.nama_pengguna(pengguna_id) or "akun tak dikenal"


@bp.app_template_filter("label_peran")
def _filter_label_peran(kunci):
    return label_peran(kunci)


@bp.route("/cetak/<token>")
def cetak_pdf(token):
    """PDF sementara untuk Ctrl+P & Buka Pratinjau (app/cetak.py), ditampilkan INLINE agar bisa dicetak dari iframe. Hanya pemiliknya."""
    jalur = cetak.jalur_pdf(token, g.pengguna["id"])
    if jalur is None:
        abort(404)
    respons = send_file(jalur, mimetype="application/pdf", download_name=cetak.nama_unduhan(token))
    respons.headers["Cache-Control"] = "no-store"
    return respons


BATAS_IMPOR_PETUGAS = 5 * 1024 * 1024       # berkas Excel/CSV daftar petugas (dipasang di create_app: batas_khusus)
RINCIAN_IMPOR_MAKS = 5                       # baris dilewati/catatan yang disebut di notifikasi


def _rincian(daftar):
    """[(no baris, alasan)] -> "baris 5 (jabatan kosong); baris 9 (...) dan 3 lainnya"."""
    teks = "; ".join(f"baris {no} ({alasan})" for no, alasan in daftar[:RINCIAN_IMPOR_MAKS])
    sisa = len(daftar) - RINCIAN_IMPOR_MAKS
    return teks + (f" dan {sisa} lainnya" if sisa > 0 else "")


@bp.route("/pengaturan/petugas/impor", methods=["POST"])
def impor_petugas():
    """Impor Daftar petugas dari Excel (.xlsx) / CSV (lembar pertama). Nama yang sudah ada dilewati, atau diperbarui
    bila bila_ada=perbarui. Berkas tidak disimpan (dibaca di memori)."""
    berkas = request.files.get("berkas")
    kembali = url_for(".pengaturan_petugas", impor=1)
    if berkas is None or not berkas.filename:
        flash("Pilih berkas Excel (.xlsx) atau CSV.", "galat")
        return redirect(kembali)
    try:
        tabel = impor_excel.baca_tabel(berkas.read(BATAS_IMPOR_PETUGAS + 1), berkas.filename)
        baris = impor_excel.baris_petugas(tabel)
    except impor_excel.GalatImpor as e:
        flash(str(e), "galat")
        return redirect(kembali)
    hasil = pengaturan_spt.impor_petugas(baris, perbarui=request.form.get("bila_ada") == "perbarui")
    ringkas = f"{len(hasil['ditambah'])} ditambah · {len(hasil['diperbarui'])} diperbarui · {len(hasil['dilewati'])} dilewati"
    log_proses.catat("buat_spt", "Impor petugas", detail=ringkas)
    berubah = hasil["ditambah"] or hasil["diperbarui"]
    flash(("Impor selesai: " if berubah else "Tidak ada petugas yang berubah: ") + ringkas + ".",
          "sukses" if berubah else "info")
    if hasil["dilewati"]:
        flash("Dilewati: " + _rincian(hasil["dilewati"]) + ".", "info")
    if hasil["catatan"]:
        flash("Periksa NIP: " + _rincian(hasil["catatan"]), "info")
    return redirect(url_for(".pengaturan_petugas"))


@bp.route("/pengaturan/petugas/templat.xlsx")
def templat_petugas():
    """Templat Excel kosong untuk impor (kolom NIP berformat Teks)."""
    return send_file(io.BytesIO(impor_excel.templat_xlsx()), as_attachment=True,
                     download_name="Templat daftar petugas.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---------- Daftar pegawai OS (dipakai alat Absensi OS; ikut mati bersama alatnya selama masih beta) ----------
def _pegawai_os_tersedia():
    if not tersedia("absensi_os"):
        abort(404)


@bp.route("/pengaturan/pegawai-os/impor", methods=["POST"])
def impor_pegawai_os():
    """Impor dari Excel (.xlsx)/CSV (lembar pertama), pola sama dengan impor petugas. Berkas tidak disimpan."""
    _pegawai_os_tersedia()
    berkas = request.files.get("berkas")
    kembali = url_for(".pengaturan_pegawai_os", impor=1)
    if berkas is None or not berkas.filename:
        flash("Pilih berkas Excel (.xlsx) atau CSV.", "galat")
        return redirect(kembali)
    try:
        baris, dilewati = impor_os.baris_pegawai(impor_os.baca_tabel(berkas.read(BATAS_IMPOR_PETUGAS + 1), berkas.filename))
    except impor_os.GalatImpor as e:
        flash(str(e), "galat")
        return redirect(kembali)
    hasil = daftar_os.impor(baris, perbarui=request.form.get("bila_ada") == "perbarui")
    dilewati = sorted(dilewati + hasil["dilewati"])
    ringkas = f"{len(hasil['ditambah'])} ditambah · {len(hasil['diperbarui'])} diperbarui · {len(dilewati)} dilewati"
    log_proses.catat("absensi_os", "Impor pegawai OS", detail=ringkas)
    berubah = hasil["ditambah"] or hasil["diperbarui"]
    flash(("Impor selesai: " if berubah else "Tidak ada pegawai yang berubah: ") + ringkas + ".", "sukses" if berubah else "info")
    if dilewati:
        flash("Dilewati: " + _rincian(dilewati) + ".", "info")
    return redirect(url_for(".pengaturan_pegawai_os"))


@bp.route("/pengaturan/pegawai-os/templat.xlsx")
def templat_pegawai_os():
    _pegawai_os_tersedia()
    return send_file(io.BytesIO(impor_os.templat()), as_attachment=True, download_name="Templat daftar pegawai OS.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
