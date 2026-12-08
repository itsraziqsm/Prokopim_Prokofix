"""Fitur Perkecil Berkas (anak kedua kelompok Utilitas; alamat /utilitas/perkecil).

Isi paket:
    pengecil.py   logika murni tanpa Flask: validasi, tabel tingkat, kompres gambar di PDF / Word / foto
    layanan.py    sesi SEMENTARA di instance/tmp/perkecil_berkas/<token>/ (tanpa tabel DB, tanpa instance/data)
    pekerja.py    pemrosesan di thread latar + progres di sesi.json
    routes.py     halaman web (blueprint "perkecil_berkas")
"""
from .routes import bp

__all__ = ["bp"]
