"""Alat yang disematkan ("Favorit") untuk sidebar halaman Python. Menyematkan dan mencatat alat TERAKHIR DIPAKAI (tabel alat_kunjungan)
dikerjakan program inti Go (inti/halaman.go, dulu.go).
"""
from flask import g

from .modules_registry import cari_modul


def disematkan():
    return [cari_modul(m) for m in g.akun["sematan"]] if g.get("akun") else []
