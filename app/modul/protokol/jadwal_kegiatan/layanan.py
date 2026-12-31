"""Data Jadwal Kegiatan: tabel jadwal_kegiatan + berkas di instance/data/jadwal_kegiatan/<id>/.

Data BERSAMA: semua akun yang diberi fitur ini (penjaga app/fitur.py) dan Admin melihat, mengubah, & menghapus jadwal
yang sama. Karena bisa dibuka beberapa orang sekaligus, simpan memeriksa apakah jadwal sudah diubah orang lain (bentrok).
Berkas dibuat dulu di folder kerja sementara, lalu berkas lama diganti (terkunci -> GalatBerkas, tidak ada yang berubah).
"""
import json
import shutil
import tempfile
from pathlib import Path

from flask import current_app

from .... import akses, progres
from ....cari import kueri as modul_kueri
from ....db import ambil_db
from ...pemecah_spt import pdf
from ...pemecah_spt.layanan import FORMAT_LABEL
from ...pemecah_spt.penamaan import bersihkan
from ..boarding_pass.layanan import GalatBerkas, _ganti_isi_folder
from . import dokumen, teks

NAMA_TEMPLAT = "jadwal_kegiatan.docx"       # di app/templat_docx (FOLDER_TEMPLAT; ikut Cadangan)
MAKS_DAFTAR = 200

__all__ = ["FORMAT_LABEL", "GalatBerkas"]


def jalur_templat():
    return Path(current_app.config["FOLDER_TEMPLAT"]) / NAMA_TEMPLAT


def folder_data():
    return Path(current_app.instance_path) / "data" / "jadwal_kegiatan"


def folder_jadwal(jadwal_id):
    """instance/data/jadwal_kegiatan/<id> — HANYA bila jalurnya persis di bawah folder data (tanpa symlink)."""
    akar = folder_data().resolve()
    folder = (folder_data() / str(int(jadwal_id))).resolve()
    return folder if folder.parent == akar and folder.name == str(int(jadwal_id)) else None


def _jalur_berkas(jadwal_id, nama):
    folder = folder_jadwal(jadwal_id) if nama else None
    if folder is None:
        return None
    jalur = (folder / nama).resolve()
    return jalur if jalur.parent == folder and jalur.is_file() else None


# ---------- Baca ----------
def _ke_dict(baris):
    data = dict(baris)
    data["hari"] = json.loads(data["hari"] or "[]")
    data["rentang"] = teks.rentang([data["tanggal_awal"], data["tanggal_akhir"]])
    data["jumlah_kegiatan"] = sum(len(h["kegiatan"]) for h in data["hari"])
    data["jalur_docx"] = _jalur_berkas(data["id"], data["nama_docx"])
    data["jalur_pdf"] = _jalur_berkas(data["id"], data["nama_pdf"])
    return data


def daftar(q=""):
    """Semua jadwal, tanggal terbaru dulu. q dicari di judul, tanggal, dan semua isian."""
    sql, param = "SELECT * FROM jadwal_kegiatan", []
    if q:
        syarat, param = modul_kueri.syarat_sql(modul_kueri.urai(q), "cuplikan")
        sql += f" WHERE {syarat}"
    sql += " ORDER BY tanggal_awal DESC, id DESC LIMIT ?"
    return [_ke_dict(b) for b in ambil_db().execute(sql, [*param, MAKS_DAFTAR])]


def ambil(jadwal_id):
    baris = ambil_db().execute("SELECT * FROM jadwal_kegiatan WHERE id = ?", (jadwal_id,)).fetchone()
    return _ke_dict(baris) if baris else None


def bentrok(rekaman, versi, pengguna_id):
    """Jadwal sudah diubah ORANG LAIN sejak formulir dibuka (versi = kolom diubah saat itu)?"""
    return bool(versi) and versi != rekaman["diubah"] and rekaman["diubah_oleh"] not in (None, pengguna_id)


# ---------- Buat berkas ----------
def _folder_kerja():
    akar = Path(current_app.instance_path) / "tmp" / "jadwal_kegiatan"
    akar.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="kerja-", dir=akar))


def buat_berkas(isian, kerja):
    """Word (+ PDF) di folder kerja. Mengembalikan (nama_docx|None, nama_pdf|None, status, catatan)."""
    nama = bersihkan(teks.nama_dasar(isian["judul"], [h["tanggal"] for h in isian["hari"]]), "Jadwal Kegiatan")
    jalur_docx = kerja / f"{nama}.docx"
    dengan_pdf = isian["format_keluaran"] in ("pdf", "keduanya")
    progres.tahap("Menyusun Word…", 20 if dengan_pdf else 90)
    dokumen.buat_word(jalur_templat(), jalur_docx, isian["judul"], isian["hari"])
    nama_docx, nama_pdf, status, catatan = jalur_docx.name, None, "sukses", None
    if dengan_pdf:
        progres.tahap("Membuat PDF…", 92)
        hasil = pdf.konversi_ke_pdf([jalur_docx], kerja)
        if (kerja / f"{nama}.pdf").is_file():
            nama_pdf = f"{nama}.pdf"
            if isian["format_keluaran"] == "pdf":
                jalur_docx.unlink()
                nama_docx = None
        else:
            status = "sebagian"
            catatan = (hasil.galat or "PDF tidak dapat dibuat.") + " Hasil tersedia dalam bentuk Word."
    return nama_docx, nama_pdf, status, catatan


def susun_pratinjau(isian, kerja):
    """[(label, jalur)] PDF untuk Buka Pratinjau (Word bila PDF gagal: dicoba lagi & dijelaskan app/cetak.py). Tidak menyimpan."""
    nama_docx, nama_pdf, *_ = buat_berkas({**isian, "format_keluaran": "keduanya"}, kerja)
    return [("Jadwal", kerja / (nama_pdf or nama_docx))]


def simpan_dan_buat(jadwal_id, isian, pengguna_id):
    """Simpan isian lalu buat berkasnya. jadwal_id None = jadwal baru. Mengembalikan rekaman tersimpan.
    Templat rusak -> dokumen.GalatTemplat; berkas lama terkunci -> GalatBerkas (isian tidak disimpan)."""
    db = ambil_db()
    kerja = _folder_kerja()
    folder_baru = None
    try:
        nama_docx, nama_pdf, status, catatan = buat_berkas(isian, kerja)
        progres.tahap("Menyimpan…", 98)
        tanggal = [h["tanggal"] for h in isian["hari"]]
        nilai = (isian["judul"], json.dumps(isian["hari"], ensure_ascii=False), min(tanggal), max(tanggal),
                 teks.cuplikan(isian["judul"], isian["hari"]), isian["format_keluaran"], nama_docx, nama_pdf, status, catatan)
        if jadwal_id is None:
            jadwal_id = db.execute(
                "INSERT INTO jadwal_kegiatan (judul, hari, tanggal_awal, tanggal_akhir, cuplikan, format_keluaran, "
                "nama_docx, nama_pdf, status, catatan, pengguna_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (*nilai, pengguna_id)).lastrowid
            folder_baru = folder = folder_jadwal(jadwal_id)
        else:
            folder = folder_jadwal(jadwal_id)
            db.execute("UPDATE jadwal_kegiatan SET judul = ?, hari = ?, tanggal_awal = ?, tanggal_akhir = ?, cuplikan = ?, "
                       "format_keluaran = ?, nama_docx = ?, nama_pdf = ?, status = ?, catatan = ?, "
                       "diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?",
                       (*nilai, akses.pengubah() or pengguna_id, jadwal_id))
        if folder is None:
            raise GalatBerkas("Folder berkas jadwal ini tidak valid.")
        _ganti_isi_folder(folder, kerja)
        db.commit()
    except Exception:
        db.rollback()
        if folder_baru is not None:
            shutil.rmtree(folder_baru, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(kerja, ignore_errors=True)
    return ambil(jadwal_id)


# ---------- Hapus ----------
def hapus(rekaman):
    """Hapus folder berkas lalu rekamannya. Berkas terkunci -> GalatBerkas dan rekaman dipertahankan."""
    folder = folder_jadwal(rekaman["id"])
    if folder is not None and folder.is_dir():
        try:
            shutil.rmtree(folder)
        except OSError:
            raise GalatBerkas("Berkas jadwal sedang dibuka (mis. di Word atau pembaca PDF). Tutup berkasnya lalu coba lagi.")
    db = ambil_db()
    db.execute("DELETE FROM jadwal_kegiatan WHERE id = ?", (rekaman["id"],))
    db.commit()
