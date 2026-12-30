"""Penyedia Cari global untuk Penggantian Boarding Pass: hasil HANYA milik pengguna yang masuk. Dicari di nomor,
tujuan surat, dan isi tabel penerbangan (nama pejabat, rute, nomor tiket), serta tanggal surat."""
import json

from flask import url_for

from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, url_hasil
from .... import akses
from ....db import ambil_db
from .layanan import tanggal_teks


def _cari(kueri, pengguna_id, batas, mulai=0):
    s_milik, p_milik = akses.syarat_milik("b.pengguna_id", pengguna_id)     # milik sendiri; Admin semua
    teks = "(b.nomor || ' ' || b.kepada || ' ' || b.maskapai || ' ' || b.penerbangan)"
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, teks, ["b.tanggal_surat"])
    skor, p_skor = modul_kueri.skor_sql(kueri, "b.nomor")
    sql = f"""SELECT b.*, {skor} AS skor, COUNT(*) OVER () AS total_cocok FROM boarding_pass b
              WHERE {s_milik} AND {syarat} ORDER BY skor DESC, b.id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *p_milik, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        nama = ", ".join(p.get("nama", "") for p in json.loads(b["penerbangan"] or "[]"))
        meta = " · ".join(x for x in (tanggal_teks(b["tanggal_surat"]), b["kepada"], nama) if x)
        url = url_hasil(url_for("boarding_pass.detail", surat_id=b["id"]), kueri)
        hasil.append(buat_hasil(kueri, f"Surat boarding pass {b['nomor']}", meta, url))
    return total, hasil


def penyedia_cari():
    return Penyedia("boarding_pass", "Penggantian Boarding Pass", "pesawat", _cari, modul="boarding_pass")
