"""Cetak langsung (Ctrl+P, app.js bagian 29): PDF SEMENTARA untuk pratinjau cetak browser.

Alur: rute "cetak" milik modul membuat ulang Word-nya (isian terbaru) -> siapkan() mengubahnya menjadi PDF lewat
Microsoft Word / LibreOffice (pemecah_spt/pdf.py, tata letak sama dengan Word) di instance/tmp/cetak/<token>/ ->
browser memuat PDF itu di iframe tersembunyi lalu memanggil print().

"Buka Pratinjau" (app.js bagian 45) memakai penyimpanan yang sama: rute "pratinjau" modul menyusun dokumen dari isian yang
dikirim di folder kerja sementara (jawab_pratinjau), TANPA menyimpan isian dan tanpa menyentuh berkas hasil.

- Token acak terikat pengguna (pemilik.json); hanya pemilik yang boleh membuka PDF-nya (lainnya 404).
- Folder lebih dari UMUR_DETIK dihapus setiap kali siapkan() dipanggil. Tidak ada tabel DB -> Cadangan tidak terdampak.
"""
import json
import re
import secrets
import shutil
import tempfile
import time
from pathlib import Path

from flask import current_app, jsonify, url_for

from . import progres
from .modul.pemecah_spt import pdf

UMUR_DETIK = 60 * 60          # PDF cetak disimpan maks. 1 jam
POLA_TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


class GalatCetak(Exception):
    """Pesan untuk pengguna (mis. Word/LibreOffice tidak ada)."""


def akar():
    return Path(current_app.instance_path) / "tmp" / "cetak"


def sapu(sekarang=None):
    """Hapus folder cetak yang sudah lebih dari satu jam."""
    folder = akar()
    if not folder.is_dir():
        return
    batas = (sekarang or time.time()) - UMUR_DETIK
    for anak in folder.iterdir():
        try:
            if anak.is_dir() and not anak.is_symlink() and anak.stat().st_mtime < batas:
                shutil.rmtree(anak, ignore_errors=True)
        except OSError:
            pass


def siapkan(sumber, pengguna_id):
    """Buat PDF cetak dari sumber (.docx dikonversi, .pdf disalin). Mengembalikan token."""
    sumber = Path(sumber)
    if not sumber.is_file():
        raise GalatCetak("Berkas untuk dicetak tidak ditemukan.")
    sapu()
    token = secrets.token_urlsafe(18)
    folder = akar() / token
    folder.mkdir(parents=True)
    try:
        if sumber.suffix.lower() == ".pdf":
            shutil.copyfile(sumber, folder / "cetak.pdf")
        else:
            salinan = folder / "cetak.docx"
            shutil.copyfile(sumber, salinan)
            progres.tahap("Membuat PDF…", 95)
            hasil = pdf.konversi_ke_pdf([salinan], folder)
            salinan.unlink(missing_ok=True)
            if not (folder / "cetak.pdf").is_file():
                raise GalatCetak(hasil.galat or "PDF untuk dicetak gagal dibuat.")
        (folder / "pemilik.json").write_text(json.dumps({"pengguna_id": pengguna_id, "nama": sumber.stem}), encoding="utf-8")
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return token


def nama_unduhan(token):
    """Nama PDF di penampil browser; hanya dipanggil setelah jalur_pdf() mengizinkan."""
    data = json.loads((akar() / token / "pemilik.json").read_text(encoding="utf-8"))
    return f"{data.get('nama') or 'cetak'}.pdf"


def jalur_pdf(token, pengguna_id):
    """Jalur PDF cetak milik pengguna ini, atau None (token salah/kedaluwarsa/milik orang lain)."""
    if not POLA_TOKEN.match(token or ""):
        return None
    folder = akar() / token
    try:
        pemilik = json.loads((folder / "pemilik.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    jalur = folder / "cetak.pdf"
    if pemilik.get("pengguna_id") != pengguna_id or not jalur.is_file() or jalur.is_symlink():
        return None
    return jalur


def jawab(ok, pesan="", kode=200, **lain):
    """Jawaban JSON rute cetak (no-store)."""
    respons = jsonify(ok=ok, pesan=pesan, **lain)
    respons.status_code = kode
    respons.headers["Cache-Control"] = "no-store"
    return respons


def jawab_pdf(sumber, pengguna_id, pesan=""):
    """siapkan() lalu jawab {ok, url}; galat -> {ok: false, pesan} 409."""
    try:
        token = siapkan(sumber, pengguna_id)
    except GalatCetak as e:
        return jawab(False, str(e), 409)
    return jawab(True, pesan, url=url_for("utama.cetak_pdf", token=token))


def jawab_pratinjau(susun, pengguna_id):
    """susun(folder kerja) -> [(label, jalur .pdf | .docx)]; dijawab {ok, dokumen: [{label, url}]}.
    Galat apa pun saat menyusun (templat/foto rusak, tidak ada Word/LibreOffice, disk penuh) -> {ok: false, pesan} 409."""
    induk = Path(current_app.instance_path) / "tmp" / "pratinjau"
    induk.mkdir(parents=True, exist_ok=True)
    kerja = Path(tempfile.mkdtemp(prefix="kerja-", dir=induk))
    try:
        dokumen = [{"label": label, "url": url_for("utama.cetak_pdf", token=siapkan(jalur, pengguna_id))}
                   for label, jalur in susun(kerja)]
    except Exception as e:  # noqa: BLE001 — satu dokumen gagal tidak boleh menjadi halaman galat 500 di dalam fetch
        current_app.logger.warning("Pratinjau gagal dibuat", exc_info=True)
        return jawab(False, f"Pratinjau gagal dibuat: {e}", 409)
    finally:
        shutil.rmtree(kerja, ignore_errors=True)
    return jawab(True, dokumen=dokumen)


def tolak_pratinjau(galat):
    """Isian belum bisa disusun menjadi dokumen. galat = {kolom: pesan} atau daftar pesan."""
    pesan = list(galat.values() if isinstance(galat, dict) else galat)
    lebih = f" (+{len(pesan) - 3} lagi)" if len(pesan) > 3 else ""
    return jawab(False, "Pratinjau belum bisa dibuka. " + " ".join(f"{p.rstrip('.')}." for p in pesan[:3]) + lebih, 422)
