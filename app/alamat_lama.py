"""Alamat lama -> alamat baru. Dipasang tanpa batas waktu agar bookmark, tautan, dan halaman yang masih terbuka saat
aplikasi diperbarui tetap jalan. SATU tempat untuk semua alamat yang pernah diganti.

- /podcast/... -> /data-opd/... (kelompok "Podcast" menjadi "Data OPD")
- /pengaturan?tab=spt -> ?tab=daftar-nama, /cari?modul=kegiatan -> ?modul=arsip-lembur (dipakai rute aslinya)

Rute di sini HANYA meneruskan; hak akses tetap diperiksa di alamat baru. Kode 307 (bukan 302): browser mengirim ulang
formulir (POST) beserta isinya, dan pengalihannya tidak disimpan browser untuk selamanya seperti 301/308.
"""
from urllib.parse import quote

from flask import Blueprint, redirect, request, url_for

bp = Blueprint("alamat_lama", __name__)
SEMUA_METODE = ["GET", "POST"]

TAB_PENGATURAN_LAMA = {"spt": "daftar-nama"}
KELOMPOK_CARI_LAMA = {"kegiatan": "arsip-lembur"}


def _teruskan(alamat):
    """alamat selalu diawali jalur tetap dari kode ini, jadi tidak bisa mengarah ke situs lain."""
    kueri = request.query_string.decode("ascii", "ignore")
    return redirect(quote(alamat) + ("?" + kueri if kueri else ""), code=307)


@bp.route("/podcast")
def podcast():
    return redirect(url_for("data_podcast.index"))


@bp.route("/podcast/materi", methods=SEMUA_METODE)
@bp.route("/podcast/materi/<path:sisa>", methods=SEMUA_METODE)
def materi(sisa=""):
    return _teruskan("/data-opd/materi" + ("/" + sisa if sisa else ""))


@bp.route("/podcast/opd", methods=SEMUA_METODE)
@bp.route("/podcast/opd/<path:sisa>", methods=SEMUA_METODE)
def kontak(sisa=""):
    return _teruskan("/data-opd/kontak" + ("/" + sisa if sisa else ""))
