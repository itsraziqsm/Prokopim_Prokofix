"""Fitur "Absensi OS" (kelompok Kepegawaian, BETA): paket bulanan absensi pegawai outsourcing = nota dinas (Word, A4) +
Excel daftar hadir & rekap (F4 mendatar) + PDF-nya. Data BERSAMA semua akun yang diberi fitur ini + Admin.

- teks.py          murni: hari kerja, tanggal, nama berkas, jabatan penandatangan
- pegawai.py       daftar pegawai OS (tabel pegawai_os), diatur Admin di Pengaturan > Daftar Nama
- templat.py       membuat app/templat_docx/absensi_os_nota.docx dari contoh kantor
- excel.py         menulis .xlsx dari XML (tanpa paket tambahan)
- layanan.py       DB (absensi_os, absensi_os_berkas) & berkas instance/data/absensi_os/<id>/
- routes.py        blueprint "absensi_os" di /kepegawaian/absensi-os
- penyedia_cari.py Cari global
"""
from .routes import bp

__all__ = ["bp"]
