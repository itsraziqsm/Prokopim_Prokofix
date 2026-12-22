"""Penyedia Cari global untuk Gabungkan PDF: hasil HANYA milik pengguna yang masuk. Dicari di nama berkas & tanggal."""
from flask import url_for

from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, url_hasil
from .... import akses
from ....db import ambil_db
from ....waktu import waktu_singkat


def _cari(kueri, pengguna_id, batas, mulai=0):
    s_milik, p_milik = akses.syarat_milik("h.pengguna_id", pengguna_id)     # milik sendiri; Admin semua
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "h.nama_berkas", ["h.dibuat"])
    skor, p_skor = modul_kueri.skor_sql(kueri, "h.nama_berkas")
    sql = f"""SELECT h.*, {skor} AS skor, COUNT(*) OVER () AS total_cocok FROM gabung_hasil h
              WHERE {s_milik} AND {syarat} ORDER BY skor DESC, h.dibuat DESC, h.id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *p_milik, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        meta = f"{waktu_singkat(b['dibuat'])} · {b['jumlah_halaman']} halaman dari {b['jumlah_berkas']} berkas"
        url = url_hasil(url_for("gabung_dokumen.hasil", hasil_id=b["id"]), kueri)
        hasil.append(buat_hasil(kueri, b["nama_berkas"], meta, url))
    return total, hasil


def penyedia_cari():
    return Penyedia("gabung", "Hasil Gabungkan PDF", "gabung", _cari, modul="gabung_dokumen")
