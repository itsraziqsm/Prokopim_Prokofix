"""Pencatatan riwayat proses & lokasi simpannya.

Cara pakai di modul mana pun (di dalam route, saat pengguna sudah masuk):

    from app.log_proses import catat
    catat("pemecah-spt", "Memecah 12 SPT", lokasi=r"D:\\Arsip\\SPT\\2026-11")
    catat("pemecah-spt", "Gagal membaca file", status="gagal", detail=str(galat))

Ditampilkan di halaman Log oleh program inti Go (inti/halaman.go), yang juga membuka lokasinya.
"""
from flask import g

from .db import ambil_db

STATUS_SAH = {"sukses", "gagal"}


def catat(modul, aksi, status="sukses", detail=None, lokasi=None, pengguna_id=None):
    """Simpan satu baris riwayat. pengguna_id default = pengguna yang sedang masuk."""
    if status not in STATUS_SAH:
        raise ValueError(f"status harus salah satu dari {STATUS_SAH}")
    if pengguna_id is None and getattr(g, "pengguna", None) is not None:
        pengguna_id = g.pengguna["id"]
    db = ambil_db()
    db.execute(
        "INSERT INTO log_proses (pengguna_id, modul, aksi, status, detail, lokasi) VALUES (?, ?, ?, ?, ?, ?)",
        (pengguna_id, modul, aksi, status, detail, lokasi),
    )
    db.commit()
