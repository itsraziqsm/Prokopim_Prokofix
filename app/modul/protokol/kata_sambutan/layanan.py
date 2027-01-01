"""Data Kata Sambutan: tabel kata_sambutan + berkas di instance/data/kata_sambutan/<id>/.

Data BERSAMA seperti Jadwal Kegiatan: semua akun yang diberi fitur ini dan Admin; bentrok() mencegah perubahan orang lain
tertimpa diam-diam. Berkas dibuat dulu di folder kerja, lalu berkas lama diganti (terkunci -> GalatBerkas).
"""
import json
import shutil
import tempfile
from pathlib import Path

from flask import current_app
from pypdf import PdfReader

from .... import akses, progres
from ....cari import kueri as modul_kueri
from ....db import ambil_db
from ...pemecah_spt import pdf
from ...pemecah_spt.layanan import FORMAT_LABEL
from ...pemecah_spt.penamaan import bersihkan
from ..boarding_pass.layanan import GalatBerkas, _ganti_isi_folder
from ..jadwal_kegiatan.layanan import bentrok
from . import dokumen, naskah

MAKS_DAFTAR = 200
PENGATURAN = ("huruf", "ukuran", "spasi", "lanjutan")

__all__ = ["FORMAT_LABEL", "GalatBerkas", "bentrok"]


def folder_data():
    return Path(current_app.instance_path) / "data" / "kata_sambutan"


def folder_naskah(naskah_id):
    """instance/data/kata_sambutan/<id> — HANYA bila jalurnya persis di bawah folder data (tanpa symlink)."""
    akar = folder_data().resolve()
    folder = (folder_data() / str(int(naskah_id))).resolve()
    return folder if folder.parent == akar and folder.name == str(int(naskah_id)) else None


def _jalur_berkas(naskah_id, nama):
    folder = folder_naskah(naskah_id) if nama else None
    if folder is None:
        return None
    jalur = (folder / nama).resolve()
    return jalur if jalur.parent == folder and jalur.is_file() else None


# ---------- Baca ----------
def _ke_dict(baris):
    data = dict(baris)
    data["isi"] = json.loads(data["isi"] or "[]")
    data["jalur_docx"] = _jalur_berkas(data["id"], data["nama_docx"])
    data["jalur_pdf"] = _jalur_berkas(data["id"], data["nama_pdf"])
    return data


def daftar(q=""):
    """Semua naskah, yang terakhir diubah di atas. q dicari di nama & isi naskah."""
    sql, param = "SELECT * FROM kata_sambutan", []
    if q:
        syarat, param = modul_kueri.syarat_sql(modul_kueri.urai(q), "judul || ' ' || cuplikan")
        sql += f" WHERE {syarat}"
    sql += " ORDER BY diubah DESC, id DESC LIMIT ?"
    return [_ke_dict(b) for b in ambil_db().execute(sql, [*param, MAKS_DAFTAR])]


def ambil(naskah_id):
    baris = ambil_db().execute("SELECT * FROM kata_sambutan WHERE id = ?", (naskah_id,)).fetchone()
    return _ke_dict(baris) if baris else None


# ---------- Buat berkas ----------
def _folder_kerja():
    akar = Path(current_app.instance_path) / "tmp" / "kata_sambutan"
    akar.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="kerja-", dir=akar))


def buat_berkas(isian, kerja):
    """Word (+ PDF) di folder kerja -> (nama_docx|None, nama_pdf|None, jumlah halaman|None, status, catatan)."""
    nama = bersihkan(isian["judul"], "Kata Sambutan")
    jalur_docx, jalur_pdf = kerja / f"{nama}.docx", kerja / f"{nama}.pdf"
    dengan_pdf = isian["format_keluaran"] in ("pdf", "keduanya")
    progres.tahap("Menyusun Word…", 20 if dengan_pdf else 90)
    dokumen.buat_word(jalur_docx, isian["judul"], isian["isi"], *(isian[k] for k in PENGATURAN))
    nama_docx, nama_pdf, halaman, status, catatan = jalur_docx.name, None, None, "sukses", None
    if dengan_pdf:
        progres.tahap("Membuat PDF…", 92)
        hasil = pdf.konversi_ke_pdf([jalur_docx], kerja)
        if jalur_pdf.is_file():
            nama_pdf = jalur_pdf.name
            try:
                halaman = len(PdfReader(jalur_pdf).pages)
            except Exception:       # hanya angka untuk tampilan
                halaman = None
            if isian["format_keluaran"] == "pdf":
                jalur_docx.unlink()
                nama_docx = None
        else:
            status = "sebagian"
            catatan = (hasil.galat or "PDF tidak dapat dibuat.") + " Hasil tersedia dalam bentuk Word."
    return nama_docx, nama_pdf, halaman, status, catatan


def susun_pratinjau(isian, kerja):
    """[(label, jalur)] PDF untuk Buka Pratinjau (Word bila PDF gagal: dicoba lagi & dijelaskan app/cetak.py). Tidak menyimpan."""
    nama_docx, nama_pdf, *_ = buat_berkas({**isian, "format_keluaran": "keduanya"}, kerja)
    return [("Naskah", kerja / (nama_pdf or nama_docx))]


def simpan_dan_buat(naskah_id, isian, pengguna_id):
    """Simpan isian lalu buat berkasnya. naskah_id None = naskah baru. Berkas lama terkunci -> GalatBerkas (tidak disimpan)."""
    db = ambil_db()
    kerja = _folder_kerja()
    folder_baru = None
    try:
        nama_docx, nama_pdf, halaman, status, catatan = buat_berkas(isian, kerja)
        progres.tahap("Menyimpan…", 98)
        kolom = {"judul": isian["judul"], "isi": json.dumps(isian["isi"], ensure_ascii=False),
                 "cuplikan": naskah.teks_polos(isian["isi"]), **{k: isian[k] for k in PENGATURAN},
                 "format_keluaran": isian["format_keluaran"], "nama_docx": nama_docx, "nama_pdf": nama_pdf,
                 "halaman": halaman, "status": status, "catatan": catatan}
        if naskah_id is None:
            naskah_id = db.execute(f"INSERT INTO kata_sambutan ({', '.join(kolom)}, pengguna_id) "
                                   f"VALUES ({', '.join('?' * len(kolom))}, ?)", (*kolom.values(), pengguna_id)).lastrowid
            folder_baru = folder = folder_naskah(naskah_id)
        else:
            folder = folder_naskah(naskah_id)
            db.execute(f"UPDATE kata_sambutan SET {', '.join(f'{k} = ?' for k in kolom)}, "
                       "diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?",
                       (*kolom.values(), akses.pengubah() or pengguna_id, naskah_id))
        if folder is None:
            raise GalatBerkas("Folder berkas naskah ini tidak valid.")
        _ganti_isi_folder(folder, kerja)
        db.commit()
    except Exception:
        db.rollback()
        if folder_baru is not None:
            shutil.rmtree(folder_baru, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(kerja, ignore_errors=True)
    return ambil(naskah_id)


# ---------- Hapus ----------
def hapus(rekaman):
    """Hapus folder berkas lalu rekamannya. Berkas terkunci -> GalatBerkas dan rekaman dipertahankan."""
    folder = folder_naskah(rekaman["id"])
    if folder is not None and folder.is_dir():
        try:
            shutil.rmtree(folder)
        except OSError:
            raise GalatBerkas("Berkas naskah sedang dibuka (mis. di Word atau pembaca PDF). Tutup berkasnya lalu coba lagi.")
    db = ambil_db()
    db.execute("DELETE FROM kata_sambutan WHERE id = ?", (rekaman["id"],))
    db.commit()
