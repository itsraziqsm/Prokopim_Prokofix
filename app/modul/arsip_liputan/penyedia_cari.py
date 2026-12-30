"""Penyedia Cari global untuk Arsip Lembur: satu hasil per kegiatan (kegiatan tim sendiri; Admin semua).
Dicari di judul, tokoh, kegiatan, isi berita, tautan sumber, keterangan & sumber foto, nomor SPT terkait, dan tanggal."""
from datetime import date

from flask import url_for

from ... import akses
from ...cari import kueri as modul_kueri
from ...cari.registri import Penyedia, buat_hasil, jalankan, rangkum, url_hasil
from ...db import ambil_db
from ...waktu import BULAN

# Label bidang -> jangkar di formulir kegiatan
JANGKAR = {"Isi berita": "f-isi", "Tautan sumber": "f-tautan_sumber", "Foto": "bagian-foto"}


def _tanggal(teks):
    try:
        d = date.fromisoformat(teks)
    except (TypeError, ValueError):
        return teks or ""
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def _cari(kueri, pengguna_id, batas, mulai=0):
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "q.teks_cari", ["q.tanggal"])
    s_tim, p_tim = akses.syarat_tim("l.tim", "arsip_liputan")      # hanya kegiatan tim sendiri (Admin: semua)
    skor, p_skor = modul_kueri.skor_sql(kueri, "q.judul")
    # Foto digabung lewat subquery berkorelasi di DALAM satu pernyataan SQL (bukan query per kegiatan)
    sql = f"""
        SELECT q.*, {skor} AS skor, COUNT(*) OVER () AS total_cocok FROM (
            SELECT l.id, l.tanggal, l.judul, l.tokoh, l.kegiatan, l.isi, l.tautan_sumber, l.status,
                   spt.nomor AS nomor_spt, f.foto_teks,
                   l.judul || char(10) || l.tokoh || char(10) || l.kegiatan || char(10) || l.isi || char(10) ||
                   l.tautan_sumber || char(10) || coalesce(f.foto_teks, '') || char(10) ||
                   coalesce(spt.nomor, '') AS teks_cari
            FROM liputan l
            LEFT JOIN spt ON spt.id = l.spt_id
            LEFT JOIN (SELECT liputan_id, group_concat(keterangan || ' ' || sumber, char(10)) AS foto_teks
                       FROM liputan_foto GROUP BY liputan_id) f ON f.liputan_id = l.id
            WHERE {s_tim}
        ) q WHERE {syarat} ORDER BY skor DESC, q.tanggal DESC, q.id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *p_tim, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        ditemukan, seg = rangkum(kueri, b["judul"], [
            ("Isi berita", b["isi"], True), ("Tokoh", b["tokoh"], True), ("Kegiatan", b["kegiatan"], True),
            ("Tautan sumber", b["tautan_sumber"], True), ("Foto", b["foto_teks"], True),
            ("Nomor SPT", b["nomor_spt"], True), ("Tanggal", b["tanggal"], False)])
        pelaku = " – ".join(x for x in (b["tokoh"], b["kegiatan"]) if x)
        meta = " · ".join(x for x in (_tanggal(b["tanggal"]), pelaku, b["nomor_spt"] or "") if x)
        url = url_hasil(url_for("arsip_liputan.detail", liputan_id=b["id"]), kueri, JANGKAR.get(ditemukan))
        hasil.append(buat_hasil(kueri, b["judul"], meta, url, ditemukan, seg))
    return total, hasil


def penyedia_cari():
    return Penyedia("arsip-lembur", "Arsip Lembur", "kamera", _cari, modul="arsip_liputan")
