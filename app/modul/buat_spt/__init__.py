"""Fitur "Buat SPT" (kelompok Lembur): membuat Surat Perintah Tugas dari isian formulir.

Struktur:
- templat.py   membuat app/templat_docx/spt.docx (berpenanda) dari contoh SPT asli (sekali, lewat terminal)
- dokumen.py   logika murni: mengisi templat menjadi Word (tanpa Flask)
- teks.py      logika murni: kalimat tanggal/jam, pencocokan petugas
- pengaturan.py daftar petugas & penandatangan (tabel spt_petugas, spt_penandatangan)
- layanan.py   DB & berkas (memakai batch Pemecah SPT agar SPT tampil di "SPT terkait" Arsip Lembur)
- routes.py    blueprint "buat_spt" di /buat-spt
"""
from .routes import bp

__all__ = ["bp"]
