"""Sesi Perkecil Berkas — SEMENTARA saja (tanpa tabel database, tanpa instance/data).

Susunan:  instance/tmp/perkecil_berkas/<token>/
              sesi.json          pemilik, pengaturan, status & progres, daftar berkas (nama asli untuk tampilan)
              sumber/<id><ext>   unggahan (nama acak); dihapus setelah diproses
              hasil/<nama>       berkas hasil "<nama asli> (kecil).<ext>" (nama disanitasi lewat Gabungkan PDF)
Folder sesi dihapus setelah 24 jam (saat halaman awal dibuka dan saat aplikasi dinyalakan). Karena semuanya di tmp/,
Cadangan & Pemulihan tidak terdampak (tmp/ tidak pernah dicadangkan).
"""
import json
import os
import re
import secrets
import shutil
import time
from pathlib import Path

from .... import progres
from ..gabung_dokumen import penggabung
from . import pengecil

MAKS_BERKAS = 20
MAKS_BYTE_BERKAS = 50 * 1024 * 1024       # per berkas
MAKS_BYTE_SESI = 200 * 1024 * 1024        # semua berkas dalam satu proses
UMUR_SESI_DETIK = 24 * 60 * 60
_POLA_TOKEN = re.compile(r"[A-Za-z0-9_-]{20,64}")
_POLA_ID_BERKAS = re.compile(r"[0-9a-f]{16}")


# ---------- Folder ----------
def folder_akar(instance_path):
    folder = Path(instance_path) / "tmp" / "perkecil_berkas"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def folder_sesi(instance_path, token):
    """Folder sesi; None bila token tidak berpola sah (mencegah jalur keluar dari folder akar)."""
    if not token or not _POLA_TOKEN.fullmatch(token):
        return None
    return folder_akar(instance_path) / token


def _isi_akar(instance_path):
    """Isi folder akar tanpa membuatnya (pembersihan tidak boleh meninggalkan folder kosong di tmp/)."""
    akar = Path(instance_path) / "tmp" / "perkecil_berkas"
    return list(akar.iterdir()) if akar.is_dir() else []


def bersihkan_sesi_lama(instance_path):
    """Hapus folder sesi yang lebih dari 24 jam (aktivitas terakhir = waktu ubah sesi.json/folder)."""
    batas = time.time() - UMUR_SESI_DETIK
    for folder in _isi_akar(instance_path):
        try:
            if folder.is_dir() and not folder.is_symlink() and _POLA_TOKEN.fullmatch(folder.name) \
                    and folder.stat().st_mtime < batas:
                shutil.rmtree(folder)
        except OSError:
            pass


def tandai_proses_terputus(instance_path):
    """Saat aplikasi dinyalakan: sesi yang masih "proses" pasti terputus (thread ikut mati) -> tandai gagal."""
    for folder in _isi_akar(instance_path):
        jalur = folder / "sesi.json"
        try:
            if not _POLA_TOKEN.fullmatch(folder.name) or not jalur.is_file():
                continue
            sesi = json.loads(jalur.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if sesi.get("status") == "proses":
            sesi["status"] = "gagal"
            sesi["tahap"] = "Proses terhenti karena aplikasi dimatikan."
            for b in sesi.get("berkas", []):
                if not b.get("status"):
                    b["status"], b["keterangan"] = "gagal", "Proses terhenti."
            _tulis(jalur, sesi)


# ---------- Sesi ----------
def _tulis(jalur, sesi):
    """Tulis atomik: thread latar menulis progres sementara halaman membaca status."""
    sementara = jalur.with_name(f"sesi.{secrets.token_hex(4)}.tmp")
    sementara.write_text(json.dumps(sesi, ensure_ascii=False), encoding="utf-8")
    os.replace(sementara, jalur)


def buat_sesi(instance_path, pengguna_id, pengaturan):
    """Sesi baru dengan token acak yang terikat ke pengguna. Mengembalikan (token, sesi)."""
    token = secrets.token_urlsafe(24)
    folder = folder_sesi(instance_path, token)
    (folder / "sumber").mkdir(parents=True)
    (folder / "hasil").mkdir()
    sesi = {"pengguna_id": pengguna_id, "dibuat": time.time(), "pengaturan": pengaturan.ke_dict(),
            "status": "unggah", "progres": 0, "total": 0, "tahap": "", "berkas": []}
    simpan_sesi(instance_path, token, sesi)
    return token, sesi


def simpan_sesi(instance_path, token, sesi):
    folder = folder_sesi(instance_path, token)
    _tulis(folder / "sesi.json", sesi)
    os.utime(folder)            # waktu ubah folder = aktivitas terakhir (untuk pembersihan 24 jam)


def baca_sesi(instance_path, token, pengguna_id):
    """Sesi milik pengguna, atau None (token salah, kedaluwarsa, atau milik pengguna lain)."""
    folder = folder_sesi(instance_path, token)
    if folder is None or not (folder / "sesi.json").is_file():
        return None
    try:
        sesi = json.loads((folder / "sesi.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if sesi.get("pengguna_id") != pengguna_id:
        return None
    if time.time() - folder.stat().st_mtime > UMUR_SESI_DETIK and sesi.get("status") != "proses":
        hapus_sesi(instance_path, token)
        return None
    return sesi


def hapus_sesi(instance_path, token):
    folder = folder_sesi(instance_path, token)
    if folder is not None and folder.is_dir() and folder.parent == folder_akar(instance_path):
        shutil.rmtree(folder, ignore_errors=True)


# ---------- Unggahan ----------
def _simpan_unggahan(unggahan, tujuan, jenis, sisa_byte):
    """Tulis unggahan ke disk sedikit demi sedikit. Mengembalikan ukuran, atau pesan galat (str)."""
    batas = min(MAKS_BYTE_BERKAS, sisa_byte)
    ukuran, awal = 0, b""
    with open(tujuan, "wb") as keluar:
        while True:
            potongan = unggahan.stream.read(1024 * 1024)
            if not potongan:
                break
            if len(awal) < 1024:
                awal += potongan[:1024 - len(awal)]
            ukuran += len(potongan)
            if ukuran > batas:
                break
            keluar.write(potongan)
    if not pengecil.tanda_cocok(jenis, awal):
        return "isi berkas tidak sesuai ekstensinya"
    if ukuran > MAKS_BYTE_BERKAS:
        return "lebih dari 50 MB"
    if ukuran > batas:
        return "total ukuran melebihi 200 MB per proses"
    if ukuran == 0:
        return "berkas kosong"
    return ukuran


def tambah_berkas(instance_path, token, sesi, daftar_unggahan):
    """Simpan unggahan ke sesi. Setiap berkas diperiksa sendiri-sendiri; berkas yang ditolak tidak membatalkan yang
    lain. Mengembalikan (jumlah_ditambah, [pesan penolakan])."""
    folder = folder_sesi(instance_path, token)
    ditolak, ditambah = [], 0
    for unggahan in progres.tiap(daftar_unggahan, "Memeriksa berkas…", 95):
        nama = Path((unggahan.filename or "").replace("\\", "/")).name[:200] or "berkas"   # hanya untuk tampilan
        try:
            jenis = pengecil.jenis_dari_nama(nama)
        except pengecil.GalatBerkas as e:
            ditolak.append(f"{nama}: {e}")
            continue
        if len(sesi["berkas"]) >= MAKS_BERKAS:
            ditolak.append(f"{nama}: melebihi batas {MAKS_BERKAS} berkas per proses")
            continue
        id_berkas = secrets.token_hex(8)
        tujuan = folder / "sumber" / f"{id_berkas}{Path(nama).suffix.lower()}"
        terpakai = sum(b["ukuran"] for b in sesi["berkas"])
        hasil = _simpan_unggahan(unggahan, tujuan, jenis, MAKS_BYTE_SESI - terpakai)
        if isinstance(hasil, str):
            tujuan.unlink(missing_ok=True)
            ditolak.append(f"{nama}: {hasil}")
            continue
        try:
            pengecil.periksa_berkas(tujuan, jenis)
        except pengecil.GalatBerkas as e:
            tujuan.unlink(missing_ok=True)
            ditolak.append(f"{nama}: {e}")
            continue
        sesi["berkas"].append({"id": id_berkas, "nama": nama, "jenis": jenis, "ekstensi": tujuan.suffix,
                               "ukuran": hasil, "status": "", "ukuran_hasil": 0, "nama_hasil": "",
                               "keterangan": ""})
        ditambah += 1
    simpan_sesi(instance_path, token, sesi)
    return ditambah, ditolak


def jalur_sumber(instance_path, token, berkas):
    if not _POLA_ID_BERKAS.fullmatch(berkas.get("id", "")) or berkas.get("ekstensi") not in pengecil.EKSTENSI_JENIS:
        return None
    return folder_sesi(instance_path, token) / "sumber" / f"{berkas['id']}{berkas['ekstensi']}"


def nama_hasil(nama_asli, ekstensi, sudah_ada):
    """'Laporan.pdf' -> 'Laporan (kecil).pdf' — sanitasi & keunikan memakai fungsi Gabungkan PDF."""
    dasar = Path(nama_asli).stem
    return penggabung.nama_berkas_hasil(f"{dasar} (kecil)", sudah_ada, bawaan="Berkas (kecil)", ekstensi=ekstensi)


def jalur_hasil_aman(instance_path, token, berkas):
    """Jalur berkas hasil HANYA bila tepat di <sesi>/hasil/ dan ada; selain itu None."""
    nama = berkas.get("nama_hasil") or ""
    if not nama or berkas.get("status") not in ("diperkecil", "optimal", "target"):
        return None
    folder = folder_sesi(instance_path, token)
    if folder is None:
        return None
    akar = (folder / "hasil").resolve()
    jalur = (akar / nama).resolve()
    if jalur.parent != akar or not jalur.is_file():
        return None
    return jalur


def ringkasan(sesi):
    """(jumlah berkas berhasil, total byte asli, total byte hasil) — hanya berkas yang punya hasil."""
    ada = [b for b in sesi["berkas"] if b.get("status") in ("diperkecil", "optimal", "target")]
    return len(ada), sum(b["ukuran"] for b in ada), sum(b["ukuran_hasil"] for b in ada)
