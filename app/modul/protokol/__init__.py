"""Modul induk "Protokol" (id protokol).

Induk TIDAK punya halaman sendiri: di halaman Alat ia menjadi judul kelompok dengan kartu fitur anaknya
(dari registry: modul dengan induk "protokol"). Alamat /protokol dialihkan ke bagian itu.
Fitur anak = sub-paket sendiri dengan blueprint sendiri: boarding_pass/ (Penggantian Boarding Pass,
/protokol/boarding-pass), jadwal_kegiatan/ (Jadwal Kegiatan, /protokol/jadwal),
kata_sambutan/ (Kata Sambutan, /protokol/kata-sambutan),
surat_disposisi/ (Surat Disposisi, /protokol/surat-disposisi). Fitur anak baru: buat sub-paket di sini, tambahkan blueprint-nya ke SEMUA_BLUEPRINT, lalu
tambahkan modul dengan "induk": "protokol" di app/modules_registry.py.
"""
from flask import Blueprint, redirect, url_for

from . import boarding_pass, jadwal_kegiatan, kata_sambutan, surat_disposisi

bp = Blueprint("protokol", __name__, url_prefix="/protokol")
ID_MODUL = "protokol"

# Semua blueprint paket ini (induk + anak), didaftarkan di create_app
SEMUA_BLUEPRINT = [bp, boarding_pass.bp, jadwal_kegiatan.bp, kata_sambutan.bp, surat_disposisi.bp]


@bp.route("")
def index():
    """/protokol -> kelompok "Protokol" di halaman Alat."""
    return redirect(url_for("utama.alat", _anchor="protokol"))
