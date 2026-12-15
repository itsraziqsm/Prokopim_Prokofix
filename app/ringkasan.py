"""Peringatan cadangan di Beranda (cadangan terakhir lebih dari 7 hari)."""
from datetime import timedelta
from pathlib import Path

from flask import current_app

from .cadangan.arsip import cadangan_terakhir

BATAS_UMUR_CADANGAN = timedelta(days=7)


def perlu_cadangan(sekarang):
    """True bila belum ada cadangan atau cadangan terakhir lebih dari 7 hari (untuk peringatan di Dashboard)."""
    terakhir = cadangan_terakhir(Path(current_app.instance_path) / "cadangan" / "berkas")
    return terakhir is None or sekarang - terakhir > BATAS_UMUR_CADANGAN
