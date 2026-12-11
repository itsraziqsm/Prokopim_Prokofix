"""Fitur "Penggantian Boarding Pass" (kelompok Protokol): surat permohonan surat pernyataan/pengganti boarding pass
yang hilang ke maskapai, dari templat kantor app/templat_docx/boarding_pass.docx.

Struktur:
- templat.py       membuat templat berpenanda dari contoh surat kantor (sekali, lewat terminal)
- dokumen.py       logika murni: mengisi templat (nomor, tanggal, tujuan, tabel) + ukuran kertas A4/F4
- layanan.py       DB (tabel boarding_pass) & berkas instance/data/boarding_pass/<id>/
- routes.py        blueprint "boarding_pass" di /protokol/boarding-pass
- penyedia_cari.py Cari global (hanya milik pengguna)
"""
from .routes import bp

__all__ = ["bp"]
