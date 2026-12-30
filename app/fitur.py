"""HAK FITUR per akun: Admin memilih alat (kartu modul registry) mana yang boleh dipakai tiap akun.

- Tabel akses_fitur (pengguna_id, modul). Tidak ada bawaan per peran (sementara, atas permintaan pengguna): akun selain
  Admin TIDAK punya fitur apa pun sampai diberi di Pengaturan › Sistem › Pengguna. Admin selalu punya semuanya.
- Penjaganya satu: jaga() (before_request) memeriksa SEMUA rute blueprint yang namanya = id kartu -> 403. Daftar fitur di
  layar (Alat, Beranda, sidebar, Arsip, Cari, Buat baru) disaring dengan boleh(), tetapi itu hanya tampilan.
- Berbeda dari akses.py: di sini "alat mana yang bisa dibuka", di sana "data siapa yang terlihat" di dalam alat itu.
- Tanpa g.pengguna (perintah terminal, thread latar) = konteks sistem: semua boleh.
"""
from flask import abort, g, request

from . import peran
from .db import ambil_db
from .modules_registry import anak_dari, cari_modul, kelompok_alat, semua_modul, tersedia

# Alat yang tidak bisa dipakai tanpa alat lain -> alat itu ikut diberikan saat disimpan
PERLU = {
    "daftar_hadir": "buat_spt",             # daftar hadir dibuat lewat formulir & rute Buat SPT
    "seragamkan_berkas": "arsip_liputan",   # hasilnya kegiatan di Arsip Lembur
}


def semua_id():
    """Id semua kartu alat (bukan judul kelompok), urut registry."""
    return [m["id"] for m in semua_modul() if not anak_dari(m["id"])]


def milik(pengguna_id):
    """Himpunan id fitur yang diberikan ke akun (tanpa melihat peran). Disimpan di g per permintaan."""
    simpanan = g.setdefault("_fitur", {})
    if pengguna_id not in simpanan:
        simpanan[pengguna_id] = {b["modul"] for b in ambil_db().execute(
            "SELECT modul FROM akses_fitur WHERE pengguna_id = ?", (pengguna_id,))}
    return simpanan[pengguna_id]


def milik_semua():
    """{pengguna_id: {modul, ...}} semua akun (satu kueri), untuk halaman Pengguna."""
    hasil = {}
    for b in ambil_db().execute("SELECT pengguna_id, modul FROM akses_fitur"):
        hasil.setdefault(b["pengguna_id"], set()).add(b["modul"])
    return hasil


def boleh(modul_id):
    """Akun yang sedang masuk boleh memakai alat ini? (Alat beta yang dimatikan: tidak, juga untuk Admin.)"""
    if not tersedia(modul_id):
        return False
    try:
        p = g.get("pengguna")
    except RuntimeError:            # di luar konteks aplikasi
        p = None
    return p is None or peran.adalah_admin(p) or modul_id in milik(p["id"])


def atur(pengguna_id, daftar):
    """Ganti SELURUH fitur akun. Id tak dikenal dibuang, alat yang diperlukan (PERLU) ikut ditambahkan. Tanpa commit.
    Mengembalikan daftar id yang tersimpan (urut registry)."""
    pilihan = set(daftar)
    pilihan |= {PERLU[m] for m in pilihan if m in PERLU}
    sah = [m for m in semua_id() if m in pilihan]
    db = ambil_db()
    db.execute("DELETE FROM akses_fitur WHERE pengguna_id = ?", (pengguna_id,))
    db.executemany("INSERT INTO akses_fitur (pengguna_id, modul) VALUES (?, ?)", [(pengguna_id, m) for m in sah])
    g.pop("_fitur", None)
    return sah


def kelompok_boleh():
    """kelompok_alat() berisi hanya kartu yang boleh dipakai; kelompok tanpa kartu tidak ikut."""
    hasil = [{**k, "modul": [m for m in k["modul"] if boleh(m["id"])]} for k in kelompok_alat()]
    return [k for k in hasil if k["modul"]]


def tertutup():
    """Modul (dict) bila permintaan ini menuju alat yang belum diberikan ke akun yang masuk; selain itu None."""
    modul = cari_modul(request.blueprint or "")
    if modul is None or anak_dari(modul["id"]) or boleh(modul["id"]):
        return None
    return modul


def jaga():
    """before_request (setelah penjaga login)."""
    if tertutup():
        abort(403)
