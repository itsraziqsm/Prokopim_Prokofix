"""Peran (role) akun = TIM pemilik data bersama.

Setiap akun punya SATU peran. Untuk sekarang semua peran boleh memakai semua fitur; peran menentukan data bersama
yang terlihat (tahap berikutnya) dan siapa yang boleh mengelola akun & cadangan (Admin).
Nilai di database = kunci huruf kecil (kolom pengguna.peran); teks tampil = nilainya di PERAN.
"""
from functools import wraps

from flask import abort, g

PERAN_ADMIN = "admin"
# Urutan = urutan tampil di pilihan (select) halaman Pengguna
PERAN = {
    "dokpim": "Dokpim",
    "kompim": "Kompim",
    "protokol": "Protokol",
    "admin": "Admin",
    "penilai": "Penilai",
}


def label(kunci):
    """Teks tampil peran; peran tak dikenal (mis. data rusak) tampil apa adanya."""
    return PERAN.get(kunci, kunci or "—")


def adalah_admin(pengguna=None):
    """True bila akun (bawaan: yang sedang masuk) ber-peran Admin."""
    pengguna = pengguna if pengguna is not None else g.get("pengguna")
    return bool(pengguna) and pengguna["peran"] == PERAN_ADMIN


def tolak_bukan_admin():
    """Hentikan permintaan dengan 403 bila yang masuk bukan Admin (dipakai before_request & dekorator)."""
    if not adalah_admin():
        abort(403)


def wajib_admin(fungsi):
    """Dekorator rute: hanya Admin."""
    @wraps(fungsi)
    def pembungkus(*args, **kwargs):
        tolak_bukan_admin()
        return fungsi(*args, **kwargs)
    return pembungkus
