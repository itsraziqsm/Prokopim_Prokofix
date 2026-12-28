"""Penyedia Cari global untuk Jadwal Kegiatan: semua jadwal (data bersama pemegang fitur). Dicari di judul, tanggal,
dan semua isian kegiatan; cuplikan menunjukkan teks yang cocok."""
from flask import url_for

from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, url_hasil
from ....db import ambil_db
from .teks import rentang


def _cari(kueri, _pengguna_id, batas, mulai=0):
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "j.cuplikan")
    skor, p_skor = modul_kueri.skor_sql(kueri, "j.judul")
    sql = f"""SELECT j.id, j.judul, j.tanggal_awal, j.tanggal_akhir, {skor} AS skor, COUNT(*) OVER () AS total_cocok
              FROM jadwal_kegiatan j WHERE {syarat} ORDER BY skor DESC, j.tanggal_awal DESC, j.id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *p_syarat], batas, mulai)
    return total, [buat_hasil(kueri, b["judul"], rentang([b["tanggal_awal"], b["tanggal_akhir"]]),
                              url_hasil(url_for("jadwal_kegiatan.detail", jadwal_id=b["id"]), kueri)) for b in baris]


def penyedia_cari():
    return Penyedia("jadwal_kegiatan", "Jadwal kegiatan", "kalender", _cari, modul="jadwal_kegiatan")
