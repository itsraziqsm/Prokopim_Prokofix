"""Halaman web Perkecil Berkas (alamat diawali /utilitas/perkecil). Sesi & hasil hanya milik pengguna yang masuk.

Alur: halaman awal (unggah + pilihan pengecilan) -> POST /unggah (simpan unggahan, mulai thread latar)
      -> /<token> (progres, lalu tabel hasil) -> unduh per berkas atau ZIP semua.
"""
import io
import zipfile

from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file,
                   url_for)

from .... import progres
from . import layanan, pekerja, pengecil

bp = Blueprint("perkecil_berkas", __name__, url_prefix="/utilitas/perkecil")
ID_MODUL = "perkecil_berkas"
# Batas satu kiriman unggah (dipasang di create_app, SEBELUM penjaga login): 200 MB berkas + formulir
BATAS_UNGGAH = layanan.MAKS_BYTE_SESI + 5 * 1024 * 1024
JENIS_LABEL = {"pdf": "PDF", "docx": "Word", "foto": "Foto"}


@bp.record_once
def _rapikan_saat_mulai(keadaan):
    """Saat aplikasi dinyalakan: hapus sesi > 24 jam dan tandai sesi yang terputus di tengah proses."""
    instance = keadaan.app.instance_path
    layanan.bersihkan_sesi_lama(instance)
    layanan.tandai_proses_terputus(instance)


def _instance():
    return current_app.instance_path


def _sesi_atau_404(token):
    sesi = layanan.baca_sesi(_instance(), token, g.pengguna["id"])
    if sesi is None:
        abort(404)
    return sesi


def _baca_pengaturan(form):
    """(Pengaturan, isian untuk dirender ulang, galat per field)."""
    isian = {k: form.get(k, "") for k in ("mode", "tingkat", "target", "target_angka", "target_satuan", "format_foto")}
    mode = isian["mode"] if isian["mode"] in ("tingkat", "target") else "tingkat"
    tingkat = isian["tingkat"] if isian["tingkat"] in pengecil.TINGKAT else pengecil.TINGKAT_BAWAAN
    format_foto = isian["format_foto"] if isian["format_foto"] in ("sama", "jpg") else "sama"
    galat, target = {}, 0
    if mode == "target":
        try:
            target = pengecil.target_dari_isian(isian["target"], isian["target_angka"],
                                                "MB" if isian["target_satuan"] == "MB" else "KB")
        except ValueError as e:
            galat["target_angka"] = str(e)
    return pengecil.Pengaturan(mode, tingkat, target, format_foto), isian, galat


def _render_index(isian=None, galat=None, status_kode=200):
    isian = isian or {"mode": "tingkat", "tingkat": pengecil.TINGKAT_BAWAAN, "target": "1m",
                      "target_satuan": "KB", "format_foto": "sama"}
    return render_template("utilitas/perkecil/index.html", isian=isian, galat=galat or {},
                           tingkat=pengecil.TINGKAT, maks_berkas=layanan.MAKS_BERKAS), status_kode


# ---------- Halaman awal ----------
@bp.route("")
def index():
    layanan.bersihkan_sesi_lama(_instance())
    return _render_index()


@bp.route("/unggah", methods=["POST"])
def unggah():
    pengaturan, isian, galat = _baca_pengaturan(request.form)
    if galat:
        flash("Periksa kembali pilihan pengecilan.", "galat")
        return _render_index(isian, galat, 400)
    berkas = [b for b in request.files.getlist("berkas") if b and b.filename]
    if not berkas:
        flash("Pilih minimal satu berkas.", "galat")
        return _render_index(isian, status_kode=400)
    instance = _instance()
    token, sesi = layanan.buat_sesi(instance, g.pengguna["id"], pengaturan)
    ditambah, ditolak = layanan.tambah_berkas(instance, token, sesi, berkas)
    for pesan in ditolak[:6]:
        flash(f"Ditolak — {pesan}", "galat")
    if len(ditolak) > 6:
        flash(f"{len(ditolak) - 6} berkas lain juga ditolak.", "galat")
    if not ditambah:
        layanan.hapus_sesi(instance, token)
        return redirect(url_for(".index"))
    # Status "proses" ditulis sebelum thread mulai, agar halaman hasil langsung menampilkan progres
    sesi.update(status="proses", progres=0, total=ditambah, tahap="Menyiapkan…")
    layanan.simpan_sesi(instance, token, sesi)
    pekerja.jalankan_latar(current_app._get_current_object(), token, g.pengguna["id"])
    return redirect(url_for(".hasil", token=token))


# ---------- Hasil ----------
@bp.route("/<token>")
def hasil(token):
    sesi = _sesi_atau_404(token)
    jumlah, asli, kecil = layanan.ringkasan(sesi)
    instance = _instance()
    tersedia = {b["id"] for b in sesi["berkas"] if layanan.jalur_hasil_aman(instance, token, b) is not None}
    return render_template("utilitas/perkecil/hasil.html", token=token, sesi=sesi, jumlah=jumlah, total_asli=asli,
                           total_hasil=kecil, tersedia=tersedia, status_label=pengecil.STATUS,
                           jenis_label=JENIS_LABEL, tingkat=pengecil.TINGKAT,
                           umur_jam=layanan.UMUR_SESI_DETIK // 3600)


@bp.route("/<token>/status")
def status(token):
    """Progres dalam JSON, ditanyakan halaman hasil tiap detik selama status "proses"."""
    sesi = _sesi_atau_404(token)
    total = max(sesi.get("total") or len(sesi["berkas"]), 1)
    jawaban = {
        "status": sesi["status"],
        "selesai": sesi["status"] != "proses",
        "progres": sesi.get("progres", 0),
        "total": total,
        "persen": min(100, round(sesi.get("progres", 0) * 100 / total)),
        "tahap": sesi.get("tahap") or "",
    }
    if jawaban["selesai"]:
        jawaban["pesan"], jawaban["jenis"] = pekerja.pesan_selesai(sesi)
    respons = jsonify(jawaban)
    respons.headers["Cache-Control"] = "no-store"
    return respons


@bp.route("/<token>/unduh/<id_berkas>")
def unduh(token, id_berkas):
    """Unduh satu hasil: hanya berkas yang tercatat di sesi milik pengguna, jalur divalidasi di <sesi>/hasil/."""
    sesi = _sesi_atau_404(token)
    berkas = next((b for b in sesi["berkas"] if b["id"] == id_berkas), None)
    jalur = layanan.jalur_hasil_aman(_instance(), token, berkas) if berkas else None
    if jalur is None:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/<token>/zip")
def unduh_zip(token):
    """Semua hasil dalam satu ZIP (dibuat di memori; tanpa kompresi ulang karena isinya sudah terkompres)."""
    sesi = _sesi_atau_404(token)
    instance = _instance()
    jalur = [j for j in (layanan.jalur_hasil_aman(instance, token, b) for b in sesi["berkas"]) if j is not None]
    if not jalur:
        abort(404)
    penyangga = io.BytesIO()
    with zipfile.ZipFile(penyangga, "w", zipfile.ZIP_STORED) as arsip:
        for j in progres.tiap(jalur, "Menyiapkan ZIP…", 50):
            arsip.write(j, arcname=j.name)
    penyangga.seek(0)
    return send_file(penyangga, as_attachment=True, download_name="Berkas diperkecil.zip",
                     mimetype="application/zip")
