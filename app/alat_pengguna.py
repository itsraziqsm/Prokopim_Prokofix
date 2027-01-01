"""Alat TERAKHIR DIPAKAI: dicatat setiap kali halaman sebuah alat dibuka (GET, halaman HTML berhasil) di tabel alat_kunjungan, satu baris
per (pengguna, alat), jadi tabelnya tidak membesar. Ditampilkan di Beranda & halaman Alat oleh program inti Go, yang juga mengurus alat
yang disematkan ("Favorit"); daftar sematannya dikirim bersama setiap permintaan untuk sidebar.
"""
from flask import g, request

from . import fitur
from .db import ambil_db
from .modules_registry import cari_modul

_ID_KARTU = set(fitur.semua_id())       # blueprint yang namanya sama dengan id kartu = halaman alat itu


def disematkan():
    return [cari_modul(m) for m in g.akun["sematan"]] if g.get("akun") else []


def catat_kunjungan(respons):
    """after_request: catat alat yang halamannya dibuka. Hanya GET halaman HTML yang berhasil (bukan unduhan,
    bukan JSON progres), dan hanya untuk pengguna yang masuk."""
    try:
        bp_nama = request.blueprint
        if (request.method != "GET" or respons.status_code != 200 or respons.mimetype != "text/html"
                or bp_nama not in _ID_KARTU or not getattr(g, "pengguna", None)):
            return respons
        db = ambil_db()
        db.execute("""INSERT INTO alat_kunjungan (pengguna_id, modul_id) VALUES (?, ?)
                      ON CONFLICT (pengguna_id, modul_id)
                      DO UPDATE SET terakhir = datetime('now', 'localtime'), jumlah = jumlah + 1""",
                   (g.pengguna["id"], bp_nama))
        db.commit()
    except Exception:   # noqa: BLE001 — pencatatan ringan tidak boleh menggagalkan halaman
        pass
    return respons
