"""Masukan pengguna: Laporkan Bug & Sarankan Fitur Baru (status BETA: mati di Deploy, lihat BETA_AKTIF).

Isi paket:
    isian.py          daftar kolom formulir, validasi, dan susunan teks (tanpa Flask)
    surel.py          pengaturan email pengirim + pengiriman SMTP (tanpa Flask)
    catatan_galat.py  ingatan galat server terakhir, untuk dilampirkan ke laporan bug
    layanan.py        database, lampiran, log terkait, kirim email di latar, hitungan notifikasi Admin
    routes.py         halaman web (blueprint "masukan")
"""
from . import layanan
from .routes import bp

__all__ = ["bp", "layanan"]
