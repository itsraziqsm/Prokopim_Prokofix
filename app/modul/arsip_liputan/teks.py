"""Pengolahan teks Arsip Liputan (murni Python, tanpa Flask)."""
import re
from datetime import date
from urllib.parse import urlsplit

from ..pemecah_spt.penamaan import bersihkan
from ...waktu import BULAN

# Karakter lebar-nol yang sering terbawa saat menyalin dari web/medsos
_LEBAR_NOL = re.compile("[​‌‍⁠﻿]")
# Spasi horizontal: spasi biasa, tab, NBSP, dan spasi Unicode lain (bukan baris baru)
_SPASI = re.compile(r"[ \t   -   　]+")


def paragraf_berita(isi: str) -> list:
    """Isi berita -> daftar paragraf untuk Word. Data di database tidak diubah.
    Tiap baris tak kosong = satu paragraf; spasi ganda/NBSP jadi satu spasi; karakter lebar-nol dibuang;
    tanda kutip lengkung & Unicode lain dipertahankan."""
    hasil = []
    for baris in _LEBAR_NOL.sub("", isi or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        baris = _SPASI.sub(" ", baris).strip()
        if baris:
            hasil.append(baris)
    return hasil


def nama_ekspor(tanggal: str, tokoh: str, kegiatan: str, judul: str = "") -> str:
    """'2026-10-13', 'Wali', 'Zoom Meeting' -> '13 Oktober Wali - Zoom Meeting' (tanpa ekstensi).
    Tokoh kosong -> '13 Oktober - Zoom Meeting'. Kegiatan kosong -> judul dipakai."""
    try:
        d = date.fromisoformat(tanggal)
        bagian = f"{d.day} {BULAN[d.month - 1]}"
    except (TypeError, ValueError):
        bagian = "Tanpa tanggal"
    tokoh = (tokoh or "").strip()
    kegiatan = (kegiatan or "").strip() or (judul or "").strip()
    if tokoh:
        bagian += f" {tokoh}"
    if kegiatan:
        bagian += f" - {kegiatan}"
    return bersihkan(bagian, "Liputan")


TAUTAN_MAKS = 20          # tautan sumber berita per kegiatan
TAUTAN_PANJANG_MAKS = 2000


def rapikan_tautan(teks: str):
    """Isian "Tautan sumber berita" (satu per baris) -> (daftar, jumlah_bukan_tautan, jumlah_kelebihan).
    Tepi dirapikan, baris kosong & duplikat dibuang, hanya http/https dengan nama situs, maks. TAUTAN_MAKS."""
    daftar, bukan, sudah = [], 0, set()
    for baris in _LEBAR_NOL.sub("", teks or "").splitlines():
        baris = baris.strip()
        if not baris:
            continue
        try:
            bagian = urlsplit(baris)
        except ValueError:
            bagian = None
        if (bagian is None or bagian.scheme.lower() not in ("http", "https") or not bagian.netloc
                or re.search(r"\s", baris) or len(baris) > TAUTAN_PANJANG_MAKS):
            bukan += 1
            continue
        if baris in sudah:
            continue
        sudah.add(baris)
        daftar.append(baris)
    return daftar[:TAUTAN_MAKS], bukan, max(len(daftar) - TAUTAN_MAKS, 0)


def daftar_tautan(tersimpan: str) -> list:
    """Kolom tautan_sumber (tersimpan, satu per baris) -> daftar tautan (dirapikan lagi demi keamanan tampil)."""
    return rapikan_tautan(tersimpan)[0]
