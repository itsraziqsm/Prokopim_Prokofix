"""Sesi "Seragamkan Berkas": unggahan Word lama -> pratinjau -> dimasukkan ke Arsip Lembur (thread latar).

Semua data sesi SEMENTARA di instance/tmp/seragamkan_berkas/<token>/:
    sesi.json         pemilik, status (pratinjau | proses | selesai | gagal), progres, daftar berkas + hasil urai
    foto/<b>-<n>.<x>  gambar yang diambil dari Word lama (dihapus setelah dimasukkan; folder > 24 jam dihapus)
Berkas Word lamanya sendiri TIDAK disimpan (isinya sudah diambil). Tanpa tabel DB baru -> Cadangan tidak terdampak;
hasil akhirnya adalah kegiatan biasa di Arsip Lembur (ikut Cadangan seperti kegiatan lain).
"""
import io
import json
import os
import re
import secrets
import shutil
import time
from datetime import datetime
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from ... import progres
from . import pengurai

MAKS_BERKAS = 30
MAKS_BYTE_BERKAS = 50 * 1024 * 1024
MAKS_BYTE_SESI = 200 * 1024 * 1024
UMUR_SESI_DETIK = 24 * 3600
MACET_DETIK = 10 * 60
_POLA_TOKEN = re.compile(r"[A-Za-z0-9_-]{16,64}")
_POLA_FOTO = re.compile(r"[0-9]{1,3}-[0-9]{1,3}\.(jpg|png|gif|bmp|webp)")
_AKHIRAN = {"JPEG": "jpg", "MPO": "jpg", "PNG": "png", "GIF": "gif", "BMP": "bmp", "WEBP": "webp"}


# ---------- Folder & berkas sesi ----------
def folder_akar(instance_path):
    return Path(instance_path) / "tmp" / "seragamkan_berkas"


def folder_sesi(instance_path, token):
    """Folder sesi, atau None bila token tidak berbentuk token kita (cegah ../ dsb.)."""
    if not token or not _POLA_TOKEN.fullmatch(token):
        return None
    return folder_akar(instance_path) / token


def simpan_sesi(instance_path, token, sesi):
    """Tulis atomik agar halaman status tidak pernah membaca JSON setengah jadi."""
    jalur = folder_sesi(instance_path, token) / "sesi.json"
    sementara = jalur.with_suffix(".sementara")
    sementara.write_text(json.dumps(sesi, ensure_ascii=False), encoding="utf-8")
    os.replace(sementara, jalur)


def baca_sesi(instance_path, token, pengguna_id):
    """Sesi milik pengguna, atau None (token salah, kedaluwarsa, milik orang lain)."""
    folder = folder_sesi(instance_path, token)
    if folder is None:
        return None
    jalur = folder / "sesi.json"
    try:
        sesi = json.loads(jalur.read_text(encoding="utf-8"))
        umur = time.time() - jalur.stat().st_mtime
    except (OSError, ValueError):
        return None
    if sesi.get("pengguna_id") != pengguna_id:
        return None
    if sesi.get("status") == "proses" and umur > MACET_DETIK:
        sesi.update(status="gagal", tahap="Proses terhenti sebelum selesai (aplikasi ditutup?). Periksa Arsip Lembur.")
    return sesi


def hapus_sesi(instance_path, token):
    folder = folder_sesi(instance_path, token)
    if folder is not None and folder.is_dir() and not folder.is_symlink():
        shutil.rmtree(folder, ignore_errors=True)


def bersihkan_sesi_lama(instance_path):
    akar = folder_akar(instance_path)
    if not akar.is_dir():
        return
    batas = time.time() - UMUR_SESI_DETIK
    for folder in akar.iterdir():
        try:
            if folder.is_dir() and not folder.is_symlink() and folder.stat().st_mtime < batas:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


def tandai_proses_terputus(instance_path):
    """Saat aplikasi dinyalakan: sesi yang masih "proses" pasti terputus (thread ikut mati)."""
    akar = folder_akar(instance_path)
    if not akar.is_dir():
        return
    for jalur in akar.glob("*/sesi.json"):
        try:
            sesi = json.loads(jalur.read_text(encoding="utf-8"))
            if sesi.get("status") == "proses":
                sesi.update(status="gagal", tahap="Proses terhenti sebelum selesai. Periksa Arsip Lembur.")
                simpan_sesi(instance_path, jalur.parent.name, sesi)
        except (OSError, ValueError):
            pass


def jalur_foto(instance_path, token, sesi, bid, n):
    """Jalur gambar ke-n dari berkas bid, HANYA bila tercatat di sesi dan berada tepat di folder foto/."""
    folder = folder_sesi(instance_path, token)
    if folder is None or not 0 <= bid < len(sesi["berkas"]):
        return None
    daftar = sesi["berkas"][bid].get("foto") or []
    if not 0 <= n < len(daftar):
        return None
    nama = daftar[n]["berkas"]
    if not _POLA_FOTO.fullmatch(nama):
        return None
    jalur = folder / "foto" / nama
    try:
        if jalur.resolve().parent != (folder / "foto").resolve() or not jalur.is_file():
            return None
    except OSError:
        return None
    return jalur


# ---------- Unggah & urai ----------
def _format_gambar(data):
    """Format gambar yang bisa dipakai (JPEG/PNG/...), atau None (mis. EMF/WMF/rusak). Hanya membaca kepala berkas."""
    try:
        with Image.open(io.BytesIO(data)) as g:
            return _AKHIRAN.get(g.format), g.width, g.height
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None, 0, 0


def buat_sesi(instance_path, pengguna_id, berkas, tahun_bawaan=None):
    """Baca semua unggahan. `berkas` = daftar FileStorage. Mengembalikan (token, sesi, daftar pesan tolak)."""
    bersihkan_sesi_lama(instance_path)
    token = secrets.token_urlsafe(18)
    folder = folder_sesi(instance_path, token)
    (folder / "foto").mkdir(parents=True)
    tahun_bawaan = tahun_bawaan or datetime.now().year
    sesi = {"pengguna_id": pengguna_id, "dibuat": datetime.now().isoformat(timespec="seconds"),
            "status": "pratinjau", "progres": 0, "total": 0, "tahap": "", "status_kegiatan": "final", "berkas": []}
    ditolak, total_byte = [], 0
    for b in progres.tiap(berkas, "Membaca Word…", 95):
        nama = os.path.basename((b.filename or "").replace("\\", "/"))[:200] or "tanpa nama"
        if len(sesi["berkas"]) >= MAKS_BERKAS:
            ditolak.append(f"{nama}: maks. {MAKS_BERKAS} berkas sekali unggah.")
            continue
        if not nama.lower().endswith(".docx"):
            ditolak.append(f"{nama}: bukan berkas Word (.docx)." if not nama.lower().endswith(".doc") else
                           f"{nama}: format .doc belum didukung. Buka di Word lalu Simpan Sebagai .docx.")
            continue
        data = b.read(MAKS_BYTE_BERKAS + 1)
        if len(data) > MAKS_BYTE_BERKAS:
            ditolak.append(f"{nama}: lebih dari {MAKS_BYTE_BERKAS // (1024 * 1024)} MB.")
            continue
        if total_byte + len(data) > MAKS_BYTE_SESI:
            ditolak.append(f"{nama}: total unggahan melebihi {MAKS_BYTE_SESI // (1024 * 1024)} MB.")
            continue
        total_byte += len(data)
        try:
            hasil = pengurai.urai(data, nama, tahun_bawaan)
        except pengurai.GalatBerkas as e:
            ditolak.append(f"{nama}: {e}")
            continue
        bid = len(sesi["berkas"])
        foto, tak_didukung = [], 0
        for f in hasil.foto:
            akhiran, lebar, tinggi = _format_gambar(f.data)
            if akhiran is None:
                tak_didukung += 1
                continue
            berkas_foto = f"{bid}-{len(foto)}.{akhiran}"
            (folder / "foto" / berkas_foto).write_bytes(f.data)
            foto.append({"berkas": berkas_foto, "nama": f.nama[:100], "keterangan": f.keterangan,
                         "lebar": lebar, "tinggi": tinggi})
        peringatan = list(hasil.peringatan)
        if tak_didukung:
            peringatan.append(f"{tak_didukung} gambar berformat tidak didukung (mis. EMF) dilewati.")
        sesi["berkas"].append({
            "id": bid, "nama_asli": nama, "judul": hasil.judul, "isi": hasil.isi,
            "jumlah_paragraf": len(hasil.paragraf), "tanggal": hasil.tanggal, "tokoh": hasil.tokoh,
            "kegiatan": hasil.kegiatan, "asal_tanggal": hasil.asal_tanggal, "peringatan": peringatan,
            "foto": foto, "pilih": True, "duplikat": None, "hasil": None})
    simpan_sesi(instance_path, token, sesi)
    return token, sesi, ditolak
