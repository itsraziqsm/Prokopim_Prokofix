"""Penyedia Cari global untuk Pemecah SPT: SPT HANYA milik pengguna yang masuk (sama seperti halaman /spt).
Dicari di nomor, cuplikan, nama berkas batch asal, dan tanggal batch."""
from flask import url_for

from ...cari import kueri as modul_kueri
from ...cari.registri import Penyedia, buat_hasil, jalankan, rangkum, url_hasil
from ...db import ambil_db
from ...waktu import waktu_singkat


def _cari(kueri, pengguna_id, batas, mulai=0):
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "q.teks_cari", ["q.dibuat"])
    skor, p_skor = modul_kueri.skor_sql(kueri, "q.nomor")
    sql = f"""
        SELECT q.*, {skor} AS skor, COUNT(*) OVER () AS total_cocok FROM (
            SELECT s.id, s.batch_id, s.nomor, s.cuplikan, b.nama_berkas_asli, b.dibuat,
                   s.nomor || char(10) || coalesce(s.cuplikan, '') || char(10) || b.nama_berkas_asli AS teks_cari
            FROM spt s JOIN spt_batch b ON b.id = s.batch_id
            WHERE b.pengguna_id = ?
        ) q WHERE {syarat} ORDER BY skor DESC, q.dibuat DESC, q.id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, pengguna_id, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        ditemukan, seg = rangkum(kueri, b["nomor"], [("Cuplikan", b["cuplikan"], True),
                                                     ("Berkas asal", b["nama_berkas_asli"], True),
                                                     ("Tanggal", b["dibuat"], False)])
        meta = " · ".join((waktu_singkat(b["dibuat"]), b["nama_berkas_asli"]))
        url = url_hasil(url_for("pemecah_spt.batch", batch_id=b["batch_id"]), kueri, f"spt-{b['id']}")
        hasil.append(buat_hasil(kueri, b["nomor"], meta, url, ditemukan, seg))
    return total, hasil


def penyedia_cari():
    return Penyedia("spt", "SPT", "dokumen-pecah", _cari)
