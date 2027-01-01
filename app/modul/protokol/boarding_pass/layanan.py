"""Akses data Penggantian Boarding Pass: tabel boarding_pass + berkas di instance/data/boarding_pass/<id>/.

Surat & berkas HANYA milik pengguna yang membuatnya. Folder dihitung dari id (tanpa kolom jalur di database), jadi
Cadangan cukup menyalin data/boarding_pass/** apa adanya. "Buat ulang" menulis ke folder yang sama; berkas dibuat
dulu di folder kerja sementara, lalu berkas lama diganti (berkas lama terkunci -> GalatBerkas, tidak ada yang berubah).
"""
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

from flask import current_app

from .... import akses, progres
from ....db import ambil_db
from ....waktu import BULAN
from ...pemecah_spt import pdf
from ...pemecah_spt.layanan import FORMAT_LABEL
from ...pemecah_spt.penamaan import bersihkan
from . import dokumen

NAMA_TEMPLAT = "boarding_pass.docx"     # di app/templat_docx (FOLDER_TEMPLAT; ikut Cadangan)
UKURAN_LABEL = {kode: label for kode, (label, _l, _t) in dokumen.UKURAN.items()}
MAKS_RIWAYAT = 200

__all__ = ["FORMAT_LABEL", "UKURAN_LABEL"]


class GalatBerkas(Exception):
    """Pesan aman untuk pengguna saat berkas tidak dapat dibuat/diganti/dihapus."""


def jalur_templat():
    return Path(current_app.config["FOLDER_TEMPLAT"]) / NAMA_TEMPLAT


def folder_data():
    return Path(current_app.instance_path) / "data" / "boarding_pass"


def folder_surat(surat_id):
    """instance/data/boarding_pass/<id> — HANYA bila jalurnya persis di bawah folder data (tanpa symlink)."""
    akar = folder_data().resolve()
    folder = (folder_data() / str(int(surat_id))).resolve()
    return folder if folder.parent == akar and folder.name == str(int(surat_id)) else None


def _jalur_berkas(surat_id, nama):
    if not nama:
        return None
    folder = folder_surat(surat_id)
    if folder is None:
        return None
    jalur = (folder / nama).resolve()
    return jalur if jalur.parent == folder and jalur.is_file() else None


# ---------- Teks ----------
def tanggal_teks(teks, dua_digit=False):
    """'2025-08-25' -> '25 Agustus 2025' (dua_digit: '08 Agustus 2025', gaya tabel penerbangan); '' bila tidak valid."""
    try:
        d = date.fromisoformat(str(teks or ""))
    except ValueError:
        return ""
    hari = f"{d.day:02d}" if dua_digit else str(d.day)
    return f"{hari} {BULAN[d.month - 1]} {d.year}"


def nama_berkas(nomor):
    """Nama dasar berkas: 'Boarding Pass 900-1172'."""
    return f"Boarding Pass {bersihkan(nomor, 'Surat')}"


def nilai_penanda(isian):
    return {"nomor": isian["nomor"], "tanggal_surat": tanggal_teks(isian["tanggal_surat"]), "kepada": isian["kepada"],
            "maskapai": isian["maskapai"]}


def baris_tabel(isian):
    return [{**b, "tanggal_teks": tanggal_teks(b["tanggal"], dua_digit=True)} for b in isian["penerbangan"]]


# ---------- Baca ----------
def _ke_dict(baris):
    data = dict(baris)
    data["penerbangan"] = json.loads(data["penerbangan"] or "[]")
    data["jalur_docx"] = _jalur_berkas(data["id"], data["nama_docx"])
    data["jalur_pdf"] = _jalur_berkas(data["id"], data["nama_pdf"])
    return data


def daftar(pengguna_id, q=""):
    """Riwayat milik pengguna, terbaru dulu. q menyaring nomor, tujuan, dan isi tabel (nama, tiket, rute)."""
    syarat, param = akses.syarat_milik("pengguna_id", pengguna_id)     # milik sendiri; Admin semua
    sql = f"SELECT * FROM boarding_pass WHERE {syarat}"
    if q:
        pola = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += " AND (nomor LIKE ? ESCAPE '\\' OR kepada LIKE ? ESCAPE '\\' OR penerbangan LIKE ? ESCAPE '\\')"
        param += [pola] * 3
    sql += " ORDER BY id DESC LIMIT ?"
    param.append(MAKS_RIWAYAT)
    return [_ke_dict(b) for b in ambil_db().execute(sql, param).fetchall()]


def ambil(surat_id, pengguna_id):
    syarat, param = akses.syarat_milik("pengguna_id", pengguna_id)
    baris = ambil_db().execute(f"SELECT * FROM boarding_pass WHERE id = ? AND {syarat}",
                               (surat_id, *param)).fetchone()
    return _ke_dict(baris) if baris else None


def terpakai(pengguna_id, kolom, batas=20):
    """Nilai kolom "kepada" (tujuan surat) atau "maskapai" yang pernah dipakai pengguna (saran isian), tersering dulu."""
    if kolom not in ("kepada", "maskapai"):        # nama kolom dari daftar tetap, bukan dari input
        raise ValueError(kolom)
    return [b[0] for b in ambil_db().execute(
        f"SELECT {kolom} FROM boarding_pass WHERE pengguna_id = ? GROUP BY {kolom} ORDER BY COUNT(*) DESC, MAX(id) DESC "
        "LIMIT ?", (pengguna_id, batas))]


# ---------- Buat berkas ----------
def _folder_kerja():
    akar = Path(current_app.instance_path) / "tmp" / "boarding_pass"
    akar.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="kerja-", dir=akar))


def buat_berkas(isian, kerja):
    """Word (+ PDF) di folder kerja. Mengembalikan (nama_docx|None, nama_pdf|None, status, catatan)."""
    nama = nama_berkas(isian["nomor"])
    jalur_docx = kerja / f"{nama}.docx"
    dengan_pdf = isian["format_keluaran"] in ("pdf", "keduanya")
    progres.tahap("Menyusun Word…", 20 if dengan_pdf else 90)
    dokumen.buat_word(jalur_templat(), jalur_docx, nilai_penanda(isian), baris_tabel(isian), isian["ukuran"])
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


def _ganti_isi_folder(folder, kerja):
    """Berkas lama di folder dipindah ke samping dulu; bila ada yang terkunci, semuanya dikembalikan."""
    folder.mkdir(parents=True, exist_ok=True)
    lama = [f for f in folder.iterdir() if f.is_file()]
    samping = folder / ".ganti"
    try:
        samping.mkdir(exist_ok=True)
        dipindah = []
        try:
            for f in lama:
                f.replace(samping / f.name)
                dipindah.append(f)
        except OSError:
            for f in dipindah:
                (samping / f.name).replace(f)
            raise GalatBerkas("Berkas surat lama sedang dibuka (mis. di Word atau pembaca PDF). "
                              "Tutup berkasnya lalu coba lagi.")
        for f in kerja.iterdir():
            if f.is_file():
                shutil.move(str(f), str(folder / f.name))
    finally:
        shutil.rmtree(samping, ignore_errors=True)


def susun_pratinjau(isian, kerja):
    """[(label, jalur)] PDF untuk Buka Pratinjau (Word bila PDF gagal: dicoba lagi & dijelaskan app/cetak.py). Tidak menyimpan."""
    nama_docx, nama_pdf, *_ = buat_berkas({**isian, "format_keluaran": "keduanya"}, kerja)
    return [("Surat", kerja / (nama_pdf or nama_docx))]


def simpan_dan_buat(surat_id, isian, pengguna_id):
    """Simpan isian lalu buat berkasnya. surat_id None = surat baru. Mengembalikan rekaman tersimpan.
    Templat rusak -> dokumen.GalatTemplat; berkas lama terkunci -> GalatBerkas (isian tidak disimpan)."""
    db = ambil_db()
    kerja = _folder_kerja()
    folder_baru = None
    try:
        nama_docx, nama_pdf, status, catatan = buat_berkas(isian, kerja)
        progres.tahap("Menyimpan…", 98)
        nilai = (isian["nomor"], isian["tanggal_surat"], isian["kepada"], isian["maskapai"],
                 json.dumps(isian["penerbangan"], ensure_ascii=False), isian["ukuran"], isian["format_keluaran"],
                 nama_docx, nama_pdf, status, catatan)
        if surat_id is None:
            surat_id = db.execute(
                "INSERT INTO boarding_pass (nomor, tanggal_surat, kepada, maskapai, penerbangan, ukuran, format_keluaran, "
                "nama_docx, nama_pdf, status, catatan, pengguna_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (*nilai, pengguna_id)).lastrowid
            folder_baru = folder = folder_surat(surat_id)
        else:
            folder = folder_surat(surat_id)
            db.execute("UPDATE boarding_pass SET nomor = ?, tanggal_surat = ?, kepada = ?, maskapai = ?, penerbangan = ?, ukuran = ?, "
                       "format_keluaran = ?, nama_docx = ?, nama_pdf = ?, status = ?, catatan = ?, "
                       "diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ? AND "
                       + akses.syarat_milik("pengguna_id", pengguna_id)[0],
                       (*nilai, akses.pengubah() or pengguna_id, surat_id, *akses.syarat_milik("pengguna_id", pengguna_id)[1]))
        if folder is None:
            raise GalatBerkas("Folder berkas surat ini tidak valid.")
        _ganti_isi_folder(folder, kerja)
        db.commit()
    except Exception:
        db.rollback()
        if folder_baru is not None:
            shutil.rmtree(folder_baru, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(kerja, ignore_errors=True)
    return ambil(surat_id, pengguna_id)


# ---------- Hapus ----------
def hapus(rekaman):
    """Hapus folder berkas (hanya instance/data/boarding_pass/<id>) lalu rekamannya. Berkas terkunci -> GalatBerkas
    dan rekaman dipertahankan."""
    folder = folder_surat(rekaman["id"])
    if folder is not None and folder.is_dir():
        try:
            shutil.rmtree(folder)
        except OSError:
            raise GalatBerkas("Berkas surat sedang dibuka (mis. di Word atau pembaca PDF). Tutup berkasnya lalu coba lagi.")
    db = ambil_db()
    db.execute("DELETE FROM boarding_pass WHERE id = ?", (rekaman["id"],))
    db.commit()
