"""Fitur "Surat Disposisi" (kelompok Protokol, BETA): mengisi Lembar Disposisi F5 yang garis & judul kolomnya SUDAH tercetak.

Hasil Word/PDF hanya berisi isi kolom, tepat di tempatnya. "Diajukan / Diteruskan" dan "Instruksi / Informasi" ditulis tangan.
Data BERSAMA semua akun yang diberi fitur ini (app/fitur.py) + Admin.

Struktur:
- lembar.py        logika murni: letak kolom, tabel lebar huruf, pembagian baris, pemeriksaan muat/tidak
- dokumen.py       logika murni: menulis Word (python-docx, tanpa templat)
- layanan.py       DB (tabel surat_disposisi) & berkas instance/data/surat_disposisi/<id>/
- routes.py        blueprint "surat_disposisi" di /protokol/surat-disposisi
- penyedia_cari.py Cari global
"""
from .routes import bp

__all__ = ["bp"]
