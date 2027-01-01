"""Modul induk "Kepegawaian" (id kepegawaian): judul kelompok di halaman Alat (/alat#kepegawaian), tanpa halaman sendiri.

Fitur anak = sub-paket sendiri dengan blueprint sendiri: presensi/ (Laporan Presensi Mandiri, /kepegawaian/presensi),
absensi_os/ (Absensi OS, /kepegawaian/absensi-os).
Fitur anak baru: buat sub-paket di sini, tambahkan blueprint-nya ke SEMUA_BLUEPRINT, lalu tambahkan modul dengan
"induk": "kepegawaian" di app/modules_registry.py.
"""
from . import absensi_os, presensi

SEMUA_BLUEPRINT = [presensi.bp, absensi_os.bp]
