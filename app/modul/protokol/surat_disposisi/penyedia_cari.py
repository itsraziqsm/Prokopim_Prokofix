"""Penyedia Cari global untuk Surat Disposisi: semua lembar (data bersama pemegang fitur), dicari di semua kolom."""
from flask import url_for

from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, rangkum, url_hasil
from ....db import ambil_db
from ....waktu import waktu_singkat
from . import layanan, lembar


def _cari(kueri, _pengguna_id, batas, mulai=0):
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, layanan.SYARAT_CARI)
    skor, p_skor = modul_kueri.skor_sql(kueri, "perihal")
    sql = f"""SELECT *, {skor} AS skor, COUNT(*) OVER () AS total_cocok
              FROM surat_disposisi WHERE {syarat} ORDER BY skor DESC, diubah DESC, id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        label, segmen = rangkum(kueri, b["perihal"], [(v[0], b[k], True) for k, v in lembar.KOLOM.items() if k != "perihal"])
        hasil.append(buat_hasil(kueri, b["perihal"], " · ".join(x for x in (b["nomor_urut"], b["asal"], waktu_singkat(b["diubah"])) if x),
                                url_hasil(url_for("surat_disposisi.detail", disposisi_id=b["id"]), kueri), label, segmen))
    return total, hasil


def penyedia_cari():
    return Penyedia("surat_disposisi", "Surat disposisi", "disposisi", _cari, modul="surat_disposisi")
