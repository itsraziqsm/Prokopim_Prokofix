"""Fitur "Kata Sambutan" (kelompok Protokol, BETA): naskah sambutan di kertas F5 yang SUDAH berkop Wali Kota.

Hasil Word/PDF hanya berisi teks (kop tidak pernah ikut dicetak); margin menjaga teks tetap di dalam batas yang disepakati.
Data BERSAMA semua akun yang diberi fitur ini (app/fitur.py) + Admin.

Struktur:
- naskah.py        logika murni: ukuran kertas & area teks, pemeriksaan isi (JSON dari editor), teks polos
- dokumen.py       logika murni: menulis Word (python-docx, tanpa templat)
- layanan.py       DB (tabel kata_sambutan) & berkas instance/data/kata_sambutan/<id>/
- routes.py        blueprint "kata_sambutan" di /protokol/kata-sambutan
- penyedia_cari.py Cari global
"""
from .routes import bp

__all__ = ["bp"]
