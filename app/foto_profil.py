"""Foto profil pengguna: validasi, simpan, dan ambil jalur yang aman.

Foto disimpan di instance/data/profil/<uid>-<token>.jpg (JPEG, proporsi DIPERTAHANKAN — pemotongan agar
pas dilakukan saat TAMPIL lewat object-fit: cover, jadi gambar tidak pernah gepeng). Nama berkas (dengan
token acak) disimpan di kolom pengguna.foto; token baru tiap unggah = cache peramban otomatis segar.
Ditampilkan HANYA lewat rute wajib-login (auth.foto_profil), bukan folder static.
"""
import io
import re
import secrets
from pathlib import Path

from flask import current_app
from PIL import Image, UnidentifiedImageError

MAKS_BYTE = 10 * 1024 * 1024        # batas unggahan foto profil
PIKSEL_MAKS = 60_000_000           # cegah "gambar bom"
SISI_MAKS = 1024                   # sisi terpanjang hasil (disimpan proporsional)
FORMAT_DITERIMA = {"JPEG", "PNG", "WEBP", "BMP", "MPO"}
_POLA_NAMA = re.compile(r"\A\d+-[0-9a-f]{16}\.jpg\Z")
Image.MAX_IMAGE_PIXELS = PIKSEL_MAKS


class GalatFoto(Exception):
    """Pesan aman untuk ditampilkan ke pengguna."""


def _folder():
    folder = Path(current_app.instance_path) / "data" / "profil"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def jalur(nama):
    """Jalur foto profil dari nama tersimpan (pengguna.foto); None bila nama tak sah / berkas tak ada."""
    if not nama or not _POLA_NAMA.match(nama):
        return None
    p = (_folder() / nama).resolve()
    if p.parent != _folder().resolve() or not p.is_file() or p.is_symlink():
        return None
    return p


def _olah(data):
    """Validasi + ubah ke JPEG proporsional (sisi maks SISI_MAKS). Melempar GalatFoto bila tidak valid."""
    try:
        with Image.open(io.BytesIO(data)) as uji:
            uji.verify()
        gambar = Image.open(io.BytesIO(data))
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise GalatFoto("Berkas bukan gambar yang valid atau rusak.")
    if gambar.format not in FORMAT_DITERIMA:
        raise GalatFoto("Format tidak didukung. Gunakan JPG, PNG, atau WebP.")
    if gambar.width * gambar.height > PIKSEL_MAKS:
        raise GalatFoto("Resolusi gambar terlalu besar.")
    from PIL import ImageOps
    gambar = ImageOps.exif_transpose(gambar)        # hormati orientasi kamera
    if gambar.mode != "RGB":
        gambar = gambar.convert("RGB")
    gambar.thumbnail((SISI_MAKS, SISI_MAKS))         # proporsi tetap (tidak gepeng)
    keluar = io.BytesIO()
    gambar.save(keluar, "JPEG", quality=85)
    return keluar.getvalue()


def simpan(uid, data):
    """Simpan foto profil baru; hapus foto lama akun ini. Mengembalikan nama berkas untuk kolom pengguna.foto."""
    if len(data) > MAKS_BYTE:
        raise GalatFoto(f"Ukuran berkas lebih dari {MAKS_BYTE // (1024 * 1024)} MB.")
    jpeg = _olah(data)
    nama = f"{int(uid)}-{secrets.token_hex(8)}.jpg"
    (_folder() / nama).write_bytes(jpeg)
    for lama in _folder().glob(f"{int(uid)}-*.jpg"):    # sisakan hanya yang baru
        if lama.name != nama:
            lama.unlink(missing_ok=True)
    return nama


def hapus(nama):
    p = jalur(nama)
    if p is not None:
        p.unlink(missing_ok=True)
