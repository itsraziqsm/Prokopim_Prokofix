"""Penyedia Cari global untuk Kata Sambutan: semua naskah (data bersama pemegang fitur), dicari di nama & isi naskah."""
from flask import url_for

from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, rangkum, url_hasil
from ....db import ambil_db
from ....waktu import waktu_singkat


def _cari(kueri, _pengguna_id, batas, mulai=0):
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "k.judul || ' ' || k.cuplikan")
    skor, p_skor = modul_kueri.skor_sql(kueri, "k.judul")
    sql = f"""SELECT k.id, k.judul, k.cuplikan, k.diubah, {skor} AS skor, COUNT(*) OVER () AS total_cocok
              FROM kata_sambutan k WHERE {syarat} ORDER BY skor DESC, k.diubah DESC, k.id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        label, segmen = rangkum(kueri, b["judul"], [("Isi naskah", b["cuplikan"], True)])
        hasil.append(buat_hasil(kueri, b["judul"], waktu_singkat(b["diubah"]),
                                url_hasil(url_for("kata_sambutan.detail", naskah_id=b["id"]), kueri), label, segmen))
    return total, hasil


def penyedia_cari():
    return Penyedia("kata_sambutan", "Kata sambutan", "naskah", _cari, modul="kata_sambutan")
