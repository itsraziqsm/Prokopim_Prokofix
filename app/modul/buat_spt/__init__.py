"""Fitur "Buat SPT" (kelompok Lembur): membuat Surat Perintah Tugas dari isian formulir.

Struktur:
- templat.py   membuat app/templat_docx/spt.docx (berpenanda) dari contoh SPT asli (sekali, lewat terminal)
- dokumen.py   logika murni: mengisi templat menjadi Word (tanpa Flask)
- teks.py      logika murni: kalimat tanggal/jam, pencocokan petugas
- pengaturan.py daftar petugas & penandatangan (tabel spt_petugas, spt_penandatangan)
- layanan.py   DB & berkas (memakai batch Pemecah SPT agar SPT tampil di "SPT terkait" Arsip Lembur)
- routes.py    blueprint "buat_spt" di /buat-spt
- templat_hadir.py / daftar_hadir.py  templat & halaman alat "Daftar Hadir Lembur" (/daftar-hadir; dokumennya dibuat
               bersama SPT dari isian yang sama)
"""
from .daftar_hadir import bp as bp_hadir
from .routes import bp

__all__ = ["bp", "bp_hadir"]
