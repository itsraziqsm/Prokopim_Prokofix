"""Fitur Kontak OPD (anak dari kelompok Data OPD; alamat /data-opd/kontak). Status BETA: mati di Deploy.

Isi paket:
    teks.py      nomor WA, sebutan jabatan, susunan pesan, tautan WhatsApp/email (tanpa Flask)
    impor.py     baca Excel/CSV daftar kontak (tanpa Flask)
    layanan.py   database: OPD, kontak, pertanyaan, penerima
    routes.py    halaman web (blueprint "kontak_opd")
Aplikasi TIDAK mengirim apa pun sendiri: ia membuka WhatsApp/email dengan isi terisi, pengguna yang menekan kirim lalu
menandai "Terkirim" dan "Sudah dijawab" secara manual.
"""
from . import layanan
from .routes import bp

__all__ = ["bp", "layanan"]
