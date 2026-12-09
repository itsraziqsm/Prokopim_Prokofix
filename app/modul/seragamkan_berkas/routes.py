"""Halaman web Seragamkan Berkas (alamat /seragamkan; kelompok Lembur). Sesi hanya milik pengguna yang mengunggah.

Alur: halaman awal (unggah Word lama) -> POST /unggah (urai, simpan sesi) -> /<token> pratinjau (periksa tanggal,
tokoh, kegiatan, judul; pilih berkas) -> POST /<token>/proses (thread latar) -> /<token> progres lalu hasil.
"""
import io
from datetime import date

from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file,
                   url_for)
from PIL import Image

from ..arsip_liputan import tokoh as daftar_tokoh
from . import impor, layanan, pengurai

bp = Blueprint("seragamkan_berkas", __name__, url_prefix="/seragamkan")
ID_MODUL = "seragamkan_berkas"
# Batas satu kiriman unggah (dipasang di create_app, SEBELUM penjaga login)
BATAS_UNGGAH = layanan.MAKS_BYTE_SESI + 5 * 1024 * 1024
SISI_PRATINJAU = 360


@bp.record_once
def _rapikan_saat_mulai(keadaan):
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


# ---------- Halaman awal ----------
@bp.route("")
def index():
    layanan.bersihkan_sesi_lama(_instance())
    return render_template("seragamkan_berkas/index.html", maks_berkas=layanan.MAKS_BERKAS)


@bp.route("/unggah", methods=["POST"])
def unggah():
    berkas = [b for b in request.files.getlist("berkas") if b and b.filename]
    if not berkas:
        flash("Pilih minimal satu berkas Word (.docx).", "galat")
        return redirect(url_for(".index"))
    instance = _instance()
    token, sesi, ditolak = layanan.buat_sesi(instance, g.pengguna["id"], berkas)
    for pesan in ditolak[:6]:
        flash(f"Ditolak — {pesan}", "galat")
    if len(ditolak) > 6:
        flash(f"{len(ditolak) - 6} berkas lain juga ditolak.", "galat")
    if not sesi["berkas"]:
        layanan.hapus_sesi(instance, token)
        return redirect(url_for(".index"))
    impor.tandai_duplikat(sesi)
    layanan.simpan_sesi(instance, token, sesi)
    return redirect(url_for(".sesi", token=token))


# ---------- Pratinjau / progres / hasil ----------
def _render_pratinjau(token, sesi, galat=None, status_kode=200):
    terdaftar = {b["id"]: daftar_tokoh.cari_terdaftar(b["tokoh"]) is not None for b in sesi["berkas"]}
    return render_template("seragamkan_berkas/pratinjau.html", token=token, sesi=sesi, galat=galat or {},
                           terdaftar=terdaftar, pilihan_tokoh=[t["nama"] for t in daftar_tokoh.daftar("pakai")]), \
        status_kode


@bp.route("/<token>")
def sesi(token):
    data = _sesi_atau_404(token)
    if data["status"] == "pratinjau":
        return _render_pratinjau(token, data)
    berhasil, sebagian, gagal = impor.hitung(data)
    return render_template("seragamkan_berkas/hasil.html", token=token, sesi=data, berhasil=berhasil,
                           sebagian=sebagian, gagal=gagal)


@bp.route("/<token>/proses", methods=["POST"])
def proses(token):
    instance = _instance()
    sesi = _sesi_atau_404(token)
    if sesi["status"] != "pratinjau":          # klik ganda / kembali ke halaman lama
        return redirect(url_for(".sesi", token=token))
    f = request.form
    sesi["status_kegiatan"] = "draf" if f.get("status_kegiatan") == "draf" else "final"
    galat = {}
    for b in sesi["berkas"]:
        i = b["id"]
        b["pilih"] = f.get(f"pilih_{i}") == "1"
        b["tanggal"] = f.get(f"tanggal_{i}", b["tanggal"]).strip()
        b["tokoh"] = f.get(f"tokoh_{i}", b["tokoh"]).strip()[:pengurai.TOKOH_MAKS]
        b["kegiatan"] = f.get(f"kegiatan_{i}", b["kegiatan"]).strip()[:pengurai.KEGIATAN_MAKS]
        b["judul"] = " ".join(f.get(f"judul_{i}", b["judul"]).split())[:pengurai.JUDUL_MAKS]
        if not b["pilih"]:
            continue
        try:
            date.fromisoformat(b["tanggal"])
        except ValueError:
            galat[f"tanggal_{i}"] = "Isi tanggal kegiatan."
        if not b["kegiatan"]:
            galat[f"kegiatan_{i}"] = "Isi nama kegiatan."
        if not b["judul"]:
            galat[f"judul_{i}"] = "Isi judul berita."
    layanan.simpan_sesi(instance, token, sesi)
    terpilih = sum(1 for b in sesi["berkas"] if b["pilih"])
    if not terpilih:
        flash("Pilih minimal satu berkas untuk dimasukkan.", "galat")
        return _render_pratinjau(token, sesi, status_kode=400)
    if galat:
        flash("Periksa kembali isian yang ditandai.", "galat")
        return _render_pratinjau(token, sesi, galat, 400)
    sesi.update(status="proses", progres=0, total=terpilih, tahap="Menyiapkan…")
    layanan.simpan_sesi(instance, token, sesi)
    impor.jalankan_latar(current_app._get_current_object(), token, g.pengguna["id"])
    return redirect(url_for(".sesi", token=token))


@bp.route("/<token>/status")
def status(token):
    sesi = _sesi_atau_404(token)
    total = max(sesi.get("total") or 1, 1)
    jawaban = {"status": sesi["status"], "selesai": sesi["status"] not in ("proses", "pratinjau"),
               "progres": sesi.get("progres", 0), "total": total,
               "persen": min(100, round(sesi.get("progres", 0) * 100 / total)), "tahap": sesi.get("tahap", "")}
    if jawaban["selesai"]:
        jawaban["pesan"], jawaban["jenis"] = impor.pesan_selesai(sesi)
    respons = jsonify(jawaban)
    respons.headers["Cache-Control"] = "no-store"
    return respons


@bp.route("/<token>/foto/<int:bid>/<int:n>")
def foto(token, bid, n):
    """Pratinjau kecil foto dari Word lama (JPEG, dibuat di memori)."""
    sesi = _sesi_atau_404(token)
    jalur = layanan.jalur_foto(_instance(), token, sesi, bid, n)
    if jalur is None:
        abort(404)
    try:
        with Image.open(jalur) as g_asli:
            gambar = g_asli.convert("RGB")
            gambar.thumbnail((SISI_PRATINJAU, SISI_PRATINJAU))
    except (OSError, ValueError, Image.DecompressionBombError):
        abort(404)
    keluaran = io.BytesIO()
    gambar.save(keluaran, "JPEG", quality=80)
    keluaran.seek(0)
    respons = send_file(keluaran, mimetype="image/jpeg")
    respons.headers["Cache-Control"] = "private, max-age=3600"
    return respons
