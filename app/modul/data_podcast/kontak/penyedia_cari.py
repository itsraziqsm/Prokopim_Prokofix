"""Penyedia Cari global untuk Kontak OPD: OPD (nama, PJ, kontak) dan pertanyaan + jawabannya (data bersama pemegang fitur).
Nomor & email tidak ikut dicari agar tidak tampil di cuplikan."""
from flask import url_for

from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, rangkum, url_hasil
from ....db import ambil_db


def _cari(kueri, _pengguna_id, batas, mulai=0):
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "q.judul || char(10) || q.isi || char(10) || q.jawaban")
    skor, p_skor = modul_kueri.skor_sql(kueri, "q.judul")
    sql = f"""SELECT q.*, {skor} AS skor, COUNT(*) OVER () AS total_cocok FROM (
                  SELECT 'opd' AS jenis, o.id, o.nama AS judul, '' AS jawaban, '' AS opd,
                         o.pj || char(10) || COALESCE((SELECT group_concat(k.nama || ' ' || k.jabatan, ', ')
                                                       FROM opd_kontak k WHERE k.opd_id = o.id), '') AS isi FROM opd o
                  UNION ALL
                  SELECT 'pertanyaan', p.id, p.perihal, p.jawaban, o.nama, p.pertanyaan
                  FROM opd_pertanyaan p JOIN opd o ON o.id = p.opd_id
              ) q WHERE {syarat} ORDER BY skor DESC, q.jenis, q.id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        if b["jenis"] == "opd":
            label, segmen = rangkum(kueri, b["judul"], [("Kontak", b["isi"].strip().replace("\n", " · "), True)])
            url, meta, ikon = url_for("kontak_opd.dasbor", opd_id=b["id"]), "OPD", "kontak"
        else:
            label, segmen = rangkum(kueri, b["judul"], [("Pertanyaan", b["isi"], True), ("Jawaban", b["jawaban"], True)])
            url, meta, ikon = url_for("kontak_opd.pertanyaan", pertanyaan_id=b["id"]), b["opd"], "tanya-jawab"
        hasil.append(buat_hasil(kueri, b["judul"], meta, url_hasil(url, kueri), label, segmen, ikon=ikon))
    return total, hasil


def penyedia_cari():
    return Penyedia("kontak_opd", "Kontak OPD", "kontak", _cari, modul="kontak_opd")
