"""Modul induk "Data OPD" (id data_podcast; dulu bernama "Podcast").

Induk TIDAK punya halaman sendiri: di halaman Alat ia menjadi judul kelompok dengan kartu fitur anaknya
(dari registry: modul dengan induk "data_podcast"). Alamat /data-opd dialihkan ke bagian itu
(alamat lama /podcast/...: app/alamat_lama.py).
Fitur anak = sub-paket sendiri dengan blueprint sendiri, mis. materi/ (Materi Podcast, alamat /data-opd/materi).
Menambah fitur anak baru: buat sub-paket baru di sini, daftarkan blueprint-nya di create_app, lalu tambahkan
modul dengan "induk": "data_podcast" di app/modules_registry.py.

Perintah terminal (cli_group "podcast"):
    flask --app run podcast contoh     -> buat satu materi contoh fiktif untuk mencoba tampilan
"""
import click
from flask import Blueprint, redirect, url_for

from . import kontak, materi

bp = Blueprint("data_podcast", __name__, url_prefix="/data-opd", cli_group="podcast")
ID_MODUL = "data_podcast"

# Semua blueprint paket ini (induk + anak), didaftarkan di create_app
SEMUA_BLUEPRINT = [bp, materi.bp, kontak.bp]


@bp.route("")
def index():
    """/data-opd -> kelompok "Data OPD" di halaman Alat."""
    return redirect(url_for("utama.alat", _anchor="data-opd"))


@bp.cli.command("contoh")
def contoh():
    """Buat satu materi contoh FIKTIF (3 instansi: selesai, dalam proses, belum ada jawaban)."""
    materi_id = materi.layanan.buat_contoh()
    click.echo(f"Materi contoh dibuat (id {materi_id}). Buka /data-opd/materi/{materi_id} di aplikasi.")
