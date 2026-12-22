"""Modul induk "Kepegawaian" (id kepegawaian): judul kelompok di halaman Alat (/alat#kepegawaian), tanpa halaman sendiri.

Fitur anak = sub-paket sendiri dengan blueprint sendiri: presensi/ (Laporan Presensi Mandiri, /kepegawaian/presensi).
Fitur anak baru: buat sub-paket di sini, tambahkan blueprint-nya ke SEMUA_BLUEPRINT, lalu tambahkan modul dengan
"induk": "kepegawaian" di app/modules_registry.py.
"""
from . import presensi

SEMUA_BLUEPRINT = [presensi.bp]
