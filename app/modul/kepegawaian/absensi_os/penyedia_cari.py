"""Penyedia Cari global untuk Absensi OS (data bersama pemegang fitur): bulan & nama pegawai."""
from flask import url_for

from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, rangkum, url_hasil
from ....db import ambil_db
from ....waktu import waktu_singkat
from .teks import periode_teks


def _cari(kueri, _pengguna_id, batas, mulai=0):
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "a.cuplikan || ' ' || a.nomor")
    total, baris = jalankan(ambil_db(), f"""SELECT a.id, a.bulan, a.nomor, a.cuplikan, a.diubah, COUNT(*) OVER () AS total_cocok
              FROM absensi_os a WHERE {syarat} ORDER BY a.bulan DESC""", p_syarat, batas, mulai)
    hasil = []
    for b in baris:
        judul = f"Absensi OS {periode_teks(b['bulan'])}"
        label, segmen = rangkum(kueri, judul, [("Pegawai", b["cuplikan"], True), ("Nomor nota", b["nomor"], True)])
        hasil.append(buat_hasil(kueri, judul, waktu_singkat(b["diubah"]),
                                url_hasil(url_for("absensi_os.detail", absensi_id=b["id"]), kueri), label, segmen))
    return total, hasil


def penyedia_cari():
    return Penyedia("absensi_os", "Absensi OS", "kalender", _cari, modul="absensi_os")
