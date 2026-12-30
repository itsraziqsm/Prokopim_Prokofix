"""Penyedia Cari global: paket presensi milik pengguna, dicari di periode, nomor surat, serta nama & NIP pegawai."""
from flask import url_for

from .... import akses
from ....cari import kueri as modul_kueri
from ....cari.registri import Penyedia, buat_hasil, jalankan, url_hasil
from ....db import ambil_db
from ....waktu import BULAN
from .teks import periode_teks

_BULAN_SQL = "CASE substr(k.bulan, 6) " + " ".join(f"WHEN '{i:02d}' THEN '{n}'" for i, n in enumerate(BULAN, 1)) + " END"


def _cari(kueri, pengguna_id, batas, mulai=0):
    s_milik, p_milik = akses.syarat_milik("k.pengguna_id", pengguna_id)
    judul = f"('presensi ' || {_BULAN_SQL} || ' ' || substr(k.bulan, 1, 4))"
    orang = ("COALESCE((SELECT group_concat(COALESCE(s.nama, p.nama) || ' ' || COALESCE(s.nip, p.nip), ', ') FROM presensi_pegawai p "
             "LEFT JOIN spt_petugas s ON s.id = p.petugas_id WHERE p.paket_id = k.id), '')")
    syarat, p_syarat = modul_kueri.syarat_sql(
        kueri, f"({judul} || ' ' || k.nota_nomor || ' ' || k.pengantar_nomor || ' ' || {orang})", [])
    skor, p_skor = modul_kueri.skor_sql(kueri, judul)
    total, baris = jalankan(
        ambil_db(), f"""SELECT k.id, k.bulan, {skor} AS skor, COUNT(*) OVER () AS total_cocok,
                        (SELECT COUNT(*) FROM presensi_pegawai p WHERE p.paket_id = k.id) AS jumlah
                        FROM presensi_paket k WHERE {s_milik} AND {syarat} ORDER BY skor DESC, k.bulan DESC, k.id DESC""",
        [*p_skor, *p_milik, *p_syarat], batas, mulai)
    return total, [buat_hasil(kueri, f"Presensi {periode_teks(b['bulan'])}", f"{b['jumlah']} pegawai",
                              url_hasil(url_for("presensi_mandiri.detail", paket_id=b["id"]), kueri)) for b in baris]


def penyedia_cari():
    return Penyedia("presensi_mandiri", "Laporan Presensi Mandiri", "daftar-centang", _cari, modul="presensi_mandiri")
