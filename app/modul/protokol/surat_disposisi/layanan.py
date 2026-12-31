"""Data Surat Disposisi: tabel surat_disposisi + berkas di instance/data/surat_disposisi/<id>/.

Data BERSAMA seperti Jadwal Kegiatan: semua akun yang diberi fitur ini dan Admin; bentrok() mencegah perubahan orang lain
tertimpa diam-diam. Berkas dibuat dulu di folder kerja, lalu berkas lama diganti (terkunci -> GalatBerkas).
"""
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
from ..jadwal_kegiatan.layanan import bentrok
from . import dokumen, lembar

MAKS_DAFTAR = 200
PENGATURAN = ("huruf", "ukuran")
ISIAN = (*lembar.KOLOM, *PENGATURAN)
SYARAT_CARI = " || ' ' || ".join(lembar.KOLOM)      # semua isi kolom

__all__ = ["FORMAT_LABEL", "GalatBerkas", "bentrok"]


def folder_data():
    return Path(current_app.instance_path) / "data" / "surat_disposisi"


def folder_disposisi(disposisi_id):
    """instance/data/surat_disposisi/<id> — HANYA bila jalurnya persis di bawah folder data (tanpa symlink)."""
    akar = folder_data().resolve()
    folder = (folder_data() / str(int(disposisi_id))).resolve()
    return folder if folder.parent == akar and folder.name == str(int(disposisi_id)) else None


def _jalur_berkas(disposisi_id, nama):
    folder = folder_disposisi(disposisi_id) if nama else None
    if folder is None:
        return None
    jalur = (folder / nama).resolve()
    return jalur if jalur.parent == folder and jalur.is_file() else None


# ---------- Baca ----------
def _ke_dict(baris):
    data = dict(baris)
    data["nama"] = lembar.nama(data)
    data["jalur_docx"] = _jalur_berkas(data["id"], data["nama_docx"])
    data["jalur_pdf"] = _jalur_berkas(data["id"], data["nama_pdf"])
    return data


def daftar(q=""):
    """Semua lembar, yang terakhir diubah di atas. q dicari di semua kolom."""
    sql, param = "SELECT * FROM surat_disposisi", []
    if q:
        syarat, param = modul_kueri.syarat_sql(modul_kueri.urai(q), SYARAT_CARI)
        sql += f" WHERE {syarat}"
    sql += " ORDER BY diubah DESC, id DESC LIMIT ?"
    return [_ke_dict(b) for b in ambil_db().execute(sql, [*param, MAKS_DAFTAR])]


def ambil(disposisi_id):
    baris = ambil_db().execute("SELECT * FROM surat_disposisi WHERE id = ?", (disposisi_id,)).fetchone()
    return _ke_dict(baris) if baris else None


# ---------- Buat berkas ----------
def _folder_kerja():
    akar = Path(current_app.instance_path) / "tmp" / "surat_disposisi"
    akar.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="kerja-", dir=akar))


def buat_berkas(isian, kerja):
    """Word (+ PDF) di folder kerja -> (nama_docx|None, nama_pdf|None, status, catatan)."""
    nama = bersihkan(lembar.nama(isian), "Surat Disposisi")
    jalur_docx, jalur_pdf = kerja / f"{nama}.docx", kerja / f"{nama}.pdf"
    dengan_pdf = isian["format_keluaran"] in ("pdf", "keduanya")
    progres.tahap("Menyusun Word…", 20 if dengan_pdf else 90)
    dokumen.buat_word(jalur_docx, isian)
    nama_docx, nama_pdf, status, catatan = jalur_docx.name, None, "sukses", None
    if dengan_pdf:
        progres.tahap("Membuat PDF…", 92)
        hasil = pdf.konversi_ke_pdf([jalur_docx], kerja)
        if jalur_pdf.is_file():
            nama_pdf = jalur_pdf.name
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
    return [("Lembar", kerja / (nama_pdf or nama_docx))]


def simpan_dan_buat(disposisi_id, isian, pengguna_id):
    """Simpan isian lalu buat berkasnya. disposisi_id None = lembar baru. Berkas lama terkunci -> GalatBerkas (tidak disimpan)."""
    db = ambil_db()
    kerja = _folder_kerja()
    folder_baru = None
    try:
        nama_docx, nama_pdf, status, catatan = buat_berkas(isian, kerja)
        progres.tahap("Menyimpan…", 98)
        kolom = {**{k: isian[k] for k in ISIAN},
                 "format_keluaran": isian["format_keluaran"], "nama_docx": nama_docx, "nama_pdf": nama_pdf,
                 "status": status, "catatan": catatan}
        if disposisi_id is None:
            disposisi_id = db.execute(f"INSERT INTO surat_disposisi ({', '.join(kolom)}, pengguna_id) "
                                   f"VALUES ({', '.join('?' * len(kolom))}, ?)", (*kolom.values(), pengguna_id)).lastrowid
            folder_baru = folder = folder_disposisi(disposisi_id)
        else:
            folder = folder_disposisi(disposisi_id)
            db.execute(f"UPDATE surat_disposisi SET {', '.join(f'{k} = ?' for k in kolom)}, "
                       "diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?",
                       (*kolom.values(), akses.pengubah() or pengguna_id, disposisi_id))
        if folder is None:
            raise GalatBerkas("Folder berkas lembar ini tidak valid.")
        _ganti_isi_folder(folder, kerja)
        db.commit()
    except Exception:
        db.rollback()
        if folder_baru is not None:
            shutil.rmtree(folder_baru, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(kerja, ignore_errors=True)
    return ambil(disposisi_id)


# ---------- Hapus ----------
def hapus(rekaman):
    """Hapus folder berkas lalu rekamannya. Berkas terkunci -> GalatBerkas dan rekaman dipertahankan."""
    folder = folder_disposisi(rekaman["id"])
    if folder is not None and folder.is_dir():
        try:
            shutil.rmtree(folder)
        except OSError:
            raise GalatBerkas("Berkas lembar disposisi sedang dibuka (mis. di Word atau pembaca PDF). Tutup berkasnya lalu coba lagi.")
    db = ambil_db()
    db.execute("DELETE FROM surat_disposisi WHERE id = ?", (rekaman["id"],))
    db.commit()
