"""Halaman alat "Daftar Hadir Lembur" (kelompok Lembur) — blueprint "daftar_hadir" di /daftar-hadir.

Daftar hadir TIDAK punya isian sendiri: tanggal, jam, kegiatan, tempat, petugas, dan penandatangan sama dengan SPT,
jadi dokumennya dibuat bersama SPT (centang "Daftar Hadir Lembur" di formulir Buat SPT; lihat layanan.py).
Halaman ini = daftar SPT milik pengguna beserta berkas daftar hadirnya; "Buat" membuka formulir SPT itu dengan
centang daftar hadir sudah terpasang. Unduh & buka berkas lewat rute buat_spt (hak akses sama dengan SPT).
"""
from flask import Blueprint, g, render_template, request

from . import layanan

bp = Blueprint("daftar_hadir", __name__, url_prefix="/daftar-hadir")


@bp.route("")
def index():
    q = request.args.get("q", "").strip()[:100]
    return render_template("buat_spt/daftar_hadir.html", riwayat=layanan.daftar(g.pengguna["id"], q), q=q)
