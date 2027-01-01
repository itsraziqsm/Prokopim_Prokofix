"""HAK FITUR per akun: alat (kartu modul registry) mana yang boleh dipakai akun yang masuk.

- Yang menentukan = program inti Go (inti/hak.go; diatur Admin di Pengaturan › Sistem › Pengguna). Daftarnya dikirim bersama setiap
  permintaan (g.akun["fitur"]); di sini daftar itu hanya dipakai, tidak dihitung ulang.
- jaga() (before_request) menutup SEMUA rute blueprint yang namanya = id kartu bila alatnya tidak ada di daftar -> 403. Daftar fitur di
  layar disaring dengan boleh(), tetapi itu hanya tampilan.
- Berbeda dari akses.py: di sini "alat mana yang bisa dibuka", di sana "data siapa yang terlihat" di dalam alat itu.
- Tanpa akun (perintah terminal, thread latar) = konteks sistem: semua boleh.
"""
from flask import abort, g, has_app_context, request

from .modules_registry import anak_dari, cari_modul, kelompok_alat, semua_modul, tersedia

# Alat yang tidak bisa dipakai tanpa alat lain -> alat itu ikut diberikan saat Admin menyimpan (dikerjakan Go)
PERLU = {
    "daftar_hadir": "buat_spt",             # daftar hadir dibuat lewat formulir & rute Buat SPT
    "seragamkan_berkas": "arsip_liputan",   # hasilnya kegiatan di Arsip Lembur
}


def semua_id():
    """Id semua kartu alat (bukan judul kelompok), urut registry."""
    return [m["id"] for m in semua_modul() if not anak_dari(m["id"])]


def boleh(modul_id):
    """Akun yang sedang masuk boleh memakai alat ini? (Alat beta yang dimatikan: tidak, juga untuk Admin.)"""
    if not tersedia(modul_id):
        return False
    akun = g.get("akun") if has_app_context() else None
    return akun is None or akun["admin"] or modul_id in akun["fitur"]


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
