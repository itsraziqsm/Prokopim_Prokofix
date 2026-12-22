"""Penyedia Cari global untuk Materi Podcast (materi tim sendiri; Admin semua). Tiga jenis hasil dalam SATU query
(UNION ALL): materi (judul, keterangan), instansi (nama), dan pertanyaan (teks + jawaban, berikut nama instansinya).
Jawaban disimpan berformat ringan; cuplikan memakai teks polos dari pengurai."""
from flask import url_for

from .... import akses
from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, rangkum, url_hasil
from ....db import ambil_db
from .pengurai import teks_polos


def _cari(kueri, pengguna_id, batas, mulai=0):
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "q.teks_cari", ["q.waktu"])
    skor, p_skor = modul_kueri.skor_sql(kueri, "q.judul")
    s_tim, p_tim = akses.syarat_tim("m.tim", "materi_podcast")     # hanya materi tim sendiri (Admin: semua)
    sql = f"""
        SELECT q.*, {skor} AS skor, COUNT(*) OVER () AS total_cocok FROM (
            SELECT 'materi' AS jenis, m.id AS materi_id, NULL AS instansi_id, NULL AS pertanyaan_id,
                   m.judul AS judul, m.judul AS materi_judul, '' AS instansi, m.keterangan AS keterangan,
                   '' AS jawaban, m.diubah AS waktu, m.judul || char(10) || m.keterangan AS teks_cari
            FROM materi_podcast m WHERE {s_tim}
            UNION ALL
            SELECT 'instansi', m.id, i.id, NULL, i.nama, m.judul, i.nama, '', '', m.diubah, i.nama
            FROM materi_instansi i JOIN materi_podcast m ON m.id = i.materi_id WHERE {s_tim}
            UNION ALL
            SELECT 'pertanyaan', m.id, i.id, p.id, p.teks, m.judul, i.nama, '', p.jawaban, m.diubah,
                   i.nama || char(10) || p.teks || char(10) || p.jawaban
            FROM materi_pertanyaan p JOIN materi_instansi i ON i.id = p.instansi_id
            JOIN materi_podcast m ON m.id = i.materi_id WHERE {s_tim}
        ) q WHERE {syarat}
        ORDER BY skor DESC, q.waktu DESC, CASE q.jenis WHEN 'materi' THEN 0 WHEN 'instansi' THEN 1 ELSE 2 END,
                 q.instansi_id, q.pertanyaan_id"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *p_tim, *p_tim, *p_tim, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        if b["jenis"] == "materi":
            ditemukan, seg = rangkum(kueri, b["judul"], [("Keterangan", b["keterangan"], True)])
            url = url_hasil(url_for("materi_podcast.detail", materi_id=b["materi_id"]), kueri)
            hasil.append(buat_hasil(kueri, b["judul"], b["keterangan"] or "Materi", url, ditemukan, seg))
            continue
        baca = url_for("materi_podcast.baca", materi_id=b["materi_id"])
        if b["jenis"] == "instansi":
            url = url_hasil(baca, kueri, f"instansi-{b['instansi_id']}")
            hasil.append(buat_hasil(kueri, b["judul"], f"Instansi · {b['materi_judul']}", url))
            continue
        ditemukan, seg = rangkum(kueri, b["judul"], [("Jawaban", teks_polos(b["jawaban"]), True),
                                                     ("Instansi", b["instansi"], True)])
        url = url_hasil(baca, kueri, f"pertanyaan-{b['pertanyaan_id']}")
        hasil.append(buat_hasil(kueri, b["judul"], f"{b['instansi']} · {b['materi_judul']}", url, ditemukan, seg))
    return total, hasil


def penyedia_cari():
    return Penyedia("materi", "Materi Podcast", "tanya-jawab", _cari, modul="materi_podcast")
