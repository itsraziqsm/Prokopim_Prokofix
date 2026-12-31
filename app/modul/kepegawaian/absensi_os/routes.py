"""Halaman web Absensi OS (/kepegawaian/absensi-os). Alur: pilih bulan -> centang tanggal libur, isi yang tidak hadir,
nomor & tanggal nota -> Buat berkas. Satu rekaman per bulan, data bersama semua akun yang diberi fitur ini."""
import io
import re
import zipfile
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

from .... import akses, cetak, log_proses, progres
from ....waktu import BULAN
from ...buat_spt import pengaturan
from ...pemecah_spt import pdf
from ..presensi.teks import HARI_SURAT
from . import layanan, teks

bp = Blueprint("absensi_os", __name__, url_prefix="/kepegawaian/absensi-os")
ID_MODUL = "absensi_os"


def _ambil_atau_404(absensi_id):
    data = layanan.ambil(absensi_id)
    if data is None:
        abort(404)
    return data


@bp.route("")
def index():
    return render_template("kepegawaian/absensi_os/index.html", riwayat=layanan.daftar())


@bp.route("/baru", methods=["GET", "POST"])
def baru():
    """Bulan dipilih sekali di sini; bawaan = bulan berjalan (nota dibuat di akhir bulan)."""
    hari_ini, galat = date.today(), None
    tahun, bulan = hari_ini.year, hari_ini.month
    if request.method == "POST":
        nilai = f"{request.form.get('tahun', '').strip()}-{request.form.get('bulan', '').strip().zfill(2)}"
        if teks.POLA_BULAN.match(nilai):
            absensi_id, dibuat = layanan.buat(nilai, g.pengguna["id"])
            if dibuat:
                log_proses.catat(ID_MODUL, "Buat absensi OS", detail=teks.periode_teks(nilai))
            else:
                flash(f"Absensi {teks.periode_teks(nilai)} sudah ada, jadi dibuka yang itu.", "info")
            return redirect(url_for(".detail", absensi_id=absensi_id))
        galat = "Pilih bulan dan isi tahun 4 angka, mis. 2026."
        tahun = request.form.get("tahun", "")[:4]
    return render_template("kepegawaian/absensi_os/baru.html", nama_bulan_semua=BULAN, tahun=tahun, bulan=bulan,
                           galat=galat), 400 if galat else 200


# ---------- Formulir ----------
def _render(absensi, isian=None, galat=None, peringatan=None, versi=None, kode=200):
    berkas = layanan.daftar_berkas(absensi["id"])
    isian = {**absensi, **(isian or {"pegawai": layanan.baris_pegawai(absensi, bool(berkas))})}
    isian["hari_kerja"] = teks.hari_kerja(absensi["bulan"], isian["libur"])
    return render_template(
        "kepegawaian/absensi_os/detail.html", absensi=absensi, isian=isian, galat=galat or {}, peringatan=peringatan,
        versi=versi if versi is not None else absensi["diubah"], minggu=teks.minggu_kalender(absensi["bulan"]), hari_judul=HARI_SURAT,
        alasan=teks.ALASAN, tidak_hadir=teks.tidak_hadir, awalan=teks.AWALAN_NOMOR, berkas=berkas,
        ttd=[dict(b) for b in pengaturan.daftar_penandatangan()], pengonversi=pdf.pengonversi_tersedia(),
        keterangan_maks=layanan.KETERANGAN_MAKS), kode


def _baca_form(absensi):
    """(isian, galat {kolom: pesan}). Hanya pegawai yang memang ada di formulir absensi ini yang diterima."""
    f, galat = request.form, {}
    isian = {"libur": teks.libur_sah(f.getlist("libur"), absensi["bulan"])}
    nomor = re.sub(r"\s+", " ", f.get("nomor", "")).strip()[:100]
    isian["nomor"] = nomor.removeprefix(teks.AWALAN_NOMOR)              # nomor ditempel utuh
    isian["tanggal"] = f.get("tanggal", "").strip()[:10]
    try:
        isian["tanggal"] = layanan.tanggal_sah(isian["tanggal"])
    except ValueError:
        galat["tanggal"] = "Tanggal tidak valid."
    ttd = f.get("penandatangan_id", "")
    isian["penandatangan_id"] = int(ttd) if ttd.isascii() and ttd.isdigit() and len(ttd) < 10 else None
    kerja, ikut = teks.hari_kerja(absensi["bulan"], isian["libur"]), set(f.getlist("ikut"))
    isian["pegawai"] = []
    for o in layanan.baris_pegawai(absensi, bool(layanan.daftar_berkas(absensi["id"]))):
        if f"ada_{o['id']}" not in f:           # didaftarkan setelah formulir ini dibuka
            isian["pegawai"].append(o)
            continue
        o = {**o, "ikut": str(o["id"]) in ikut,
             "keterangan": re.sub(r"\s+", " ", f.get(f"keterangan_{o['id']}", "")).strip()[:layanan.KETERANGAN_MAKS]}
        for k in teks.ALASAN:
            nilai = f.get(f"{k}_{o['id']}", "").strip()
            if nilai and not (nilai.isascii() and nilai.isdigit() and len(nilai) < 3):
                galat[f"pegawai_{o['id']}"] = "Isi dengan angka."
                nilai = ""
            o[k] = int(nilai or 0)
        if o["ikut"] and teks.tidak_hadir(o) > kerja:
            galat[f"pegawai_{o['id']}"] = f"Tidak hadir {teks.tidak_hadir(o)} hari, melebihi {kerja} hari kerja."
        isian["pegawai"].append(o)
    return isian, galat


def _simpan(absensi):
    """Simpan isian. Respons (halaman galat/bentrok) atau None bila berhasil."""
    isian, galat = _baca_form(absensi)
    versi = request.form.get("versi", "")
    if galat:
        flash("Belum disimpan. Periksa isian yang ditandai.", "galat")
        return _render(absensi, isian, galat, versi=versi, kode=400)
    if layanan.bentrok(absensi, versi, g.pengguna["id"]):
        # Dirender dengan versi terbaru: kiriman berikutnya = keputusan sadar untuk menimpa
        nama = akses.nama_pengguna(absensi["diubah_oleh"]) or "pengguna lain"
        return _render(absensi, isian, peringatan=f"Absensi ini baru saja diubah oleh {nama} saat Anda mengisi formulir. "
                       "Simpan lagi untuk menimpanya, atau muat ulang halaman untuk melihat perubahannya.", kode=409)
    layanan.simpan(absensi, isian)
    return None


@bp.route("/<int:absensi_id>")
def detail(absensi_id):
    return _render(_ambil_atau_404(absensi_id))


@bp.route("/<int:absensi_id>/simpan", methods=["POST"])
def simpan(absensi_id):
    gagal = _simpan(_ambil_atau_404(absensi_id))
    if gagal:
        return gagal
    flash("Absensi disimpan.", "sukses")
    return redirect(url_for(".detail", absensi_id=absensi_id))


@bp.route("/<int:absensi_id>/proses", methods=["POST"])
def proses(absensi_id):
    """Simpan isian, lalu buat semua berkas."""
    progres.tahap("Menyimpan isian…", 5)
    gagal = _simpan(_ambil_atau_404(absensi_id))
    if gagal:
        return gagal
    absensi = _ambil_atau_404(absensi_id)
    kurang = layanan.kekurangan(absensi)
    if kurang:
        flash("Berkas belum dibuat: " + ", ".join(kurang).lower() + ".", "galat")
        return redirect(url_for(".detail", absensi_id=absensi_id))
    try:
        catatan = layanan.buat_berkas(absensi)
    except (layanan.GalatTemplat, layanan.GalatBerkas) as e:
        log_proses.catat(ID_MODUL, "Buat berkas absensi OS", status="gagal", detail=f"{absensi['periode']}: {e}")
        flash(str(e), "galat")
        return redirect(url_for(".detail", absensi_id=absensi_id))
    log_proses.catat(ID_MODUL, "Buat berkas absensi OS", lokasi=str(layanan.folder_absensi(absensi_id)),
                     detail=f"{absensi['periode']} · {sum(o['ikut'] for o in absensi['pegawai'])} pegawai")
    flash(f"Berkas dibuat, dengan catatan: {catatan}" if catatan else "Berkas absensi dibuat.", "info" if catatan else "sukses")
    return redirect(url_for(".detail", absensi_id=absensi_id) + "#hasil")


@bp.route("/<int:absensi_id>/pratinjau", methods=["POST"])
def pratinjau(absensi_id):
    """Buka Pratinjau (app.js bagian 45): nota dinas & daftar hadir dari isian yang dikirim, TANPA menyimpan."""
    absensi = _ambil_atau_404(absensi_id)
    isian, galat = _baca_form(absensi)
    absensi = layanan.dengan_isian(absensi, isian)
    nama = {f"pegawai_{o['id']}": o["nama"] + ": " for o in isian["pegawai"]}
    kurang = [nama.get(k, "") + pesan for k, pesan in galat.items()] or layanan.kekurangan(absensi)
    if kurang:
        return cetak.tolak_pratinjau(kurang)
    return cetak.jawab_pratinjau(lambda kerja: layanan.susun_pratinjau(absensi, kerja), g.pengguna["id"])


# ---------- Unduh & hapus ----------
@bp.route("/unduh/<int:berkas_id>/<jenis>")
def unduh(berkas_id, jenis):
    """jenis: asli (Word/Excel) | pdf."""
    berkas = layanan.ambil_berkas(berkas_id) if jenis in ("asli", "pdf") else None
    jalur = berkas and berkas[f"jalur_{jenis}"]
    if not jalur:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/<int:absensi_id>/zip")
def unduh_zip(absensi_id):
    absensi = _ambil_atau_404(absensi_id)
    jalur = [j for b in layanan.daftar_berkas(absensi_id) for j in (b["jalur_asli"], b["jalur_pdf"]) if j]
    if not jalur:
        abort(404)
    memori = io.BytesIO()
    with zipfile.ZipFile(memori, "w", zipfile.ZIP_DEFLATED) as z:
        for j in jalur:
            z.write(j, j.name)
    memori.seek(0)
    return send_file(memori, as_attachment=True, mimetype="application/zip",
                     download_name=f"Absensi OS {absensi['periode']}.zip")


@bp.route("/hapus", methods=["POST"])
def hapus():
    terhapus, galat = 0, []
    for id_ in sorted({int(i) for i in request.form.getlist("absensi") if i.isascii() and i.isdigit() and len(i) < 10}):
        absensi = layanan.ambil(id_)
        if absensi is None:
            continue
        try:
            layanan.hapus(absensi)
        except layanan.GalatBerkas as e:
            galat.append(f"{absensi['periode']}: {e}")
            continue
        terhapus += 1
        log_proses.catat(ID_MODUL, "Hapus absensi OS", detail=absensi["periode"])
    if terhapus:
        flash(f"{terhapus} absensi beserta berkasnya dihapus.", "sukses")
    for pesan in galat:
        flash(pesan, "galat")
    if not terhapus and not galat:
        flash("Pilih minimal satu absensi untuk dihapus.", "galat")
    return redirect(url_for(".index"))
