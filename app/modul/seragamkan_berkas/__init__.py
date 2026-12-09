"""Fitur Seragamkan Berkas (kelompok Lembur; alamat /seragamkan).

Berita Lembur LAMA yang dulu dibuat manual di Word dimasukkan ke Arsip Lembur, lalu Word-nya dibuat ulang dengan format
kantor yang seragam (judul 20 pt, "Medan (   )", isi 14 pt, lembar foto 14,25 x 9,5 cm bergaris potong).

Isi paket:
    pengurai.py   logika murni: baca .docx lama (judul, isi, foto berurutan) + tebak tanggal/tokoh/kegiatan
    layanan.py    sesi SEMENTARA di instance/tmp/seragamkan_berkas/<token>/ (tanpa tabel DB)
    impor.py      memasukkan ke Arsip Lembur di thread latar + progres
    routes.py     halaman web (blueprint "seragamkan_berkas")
"""
from .routes import bp

__all__ = ["bp"]
