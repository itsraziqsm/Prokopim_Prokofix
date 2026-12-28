"""Fitur "Jadwal Kegiatan" (kelompok Protokol): tabel jadwal kegiatan pimpinan (F4 mendatar) dari templat kantor
app/templat_docx/jadwal_kegiatan.docx. Satu jadwal = beberapa tanggal, satu tanggal = beberapa kegiatan.

Data BERSAMA semua akun yang diberi fitur ini (app/fitur.py) + Admin: tanpa tim dan tanpa "milik pembuat".

Struktur:
- templat.py       membuat templat berpenanda dari contoh kantor (sekali, lewat terminal)
- teks.py          logika murni: tanggal, judul bawaan, nama berkas, perapian isian
- dokumen.py       logika murni: mengisi templat (satu baris tabel per kegiatan)
- layanan.py       DB (tabel jadwal_kegiatan) & berkas instance/data/jadwal_kegiatan/<id>/
- routes.py        blueprint "jadwal_kegiatan" di /protokol/jadwal
- penyedia_cari.py Cari global
"""
from .routes import bp

__all__ = ["bp"]
