"""Hak LIHAT data per tim dan per pemilik (multi akun tahap 2).

Dua jenis data:
- DATA TIM (Arsip Lembur + foto, Materi Podcast): kolom `tim` = peran pembuat saat data dibuat
  (lihat tim_pembuat). Terlihat oleh anggota tim itu dan Admin (Admin melihat semua tim).
  Tahap 4 nanti menambah tim lain lewat akses tambahan per akun — cukup ubah tim_terlihat().
- DATA PRIBADI (Buat SPT, Daftar Hadir, Pemecah SPT, Boarding Pass, Gabungkan PDF): kolom
  `pengguna_id` = pembuat. Terlihat oleh pembuatnya dan Admin.

Aturan dibaca dari g.pengguna (baris DB yang dimuat ulang tiap permintaan), BUKAN dari session.
Tanpa g.pengguna (perintah terminal `flask --app run ...`) = KONTEKS SISTEM: data tim terlihat semua.
Rute web selalu punya g.pengguna (penjaga login di auth.py). Thread latar TIDAK memakai syarat_tim
(rute memeriksa hak sebelum thread dimulai); syarat_milik tanpa pengguna tetap per pengguna_id.

Pola pemakaian di SQL (selalu ber-binding, kolom = teks tepercaya dari kode):
    syarat, param = akses.syarat_tim("l.tim")
    db.execute(f"SELECT ... WHERE {syarat} AND ...", [*param, ...])
"""
from flask import g

from . import peran
from .db import ambil_db

TIM_BAWAAN = peran.PERAN_ADMIN     # data lama (sebelum multi akun) = tim Admin


def _pengguna():
    try:
        return g.get("pengguna")
    except RuntimeError:            # di luar konteks aplikasi
        return None


def admin_masuk():
    p = _pengguna()
    return bool(p) and peran.adalah_admin(p)


def tim_pembuat(pengguna_id):
    """Tim untuk data BARU = peran pembuat. Dibaca dari DB agar juga benar di thread latar
    (Seragamkan Berkas). Pengguna tidak dikenal -> tim Admin."""
    if pengguna_id is None:
        p = _pengguna()
        return p["peran"] if p else TIM_BAWAAN
    baris = ambil_db().execute("SELECT peran FROM pengguna WHERE id = ?", (pengguna_id,)).fetchone()
    return baris["peran"] if baris and baris["peran"] in peran.PERAN else TIM_BAWAAN


# ---------- Data tim ----------
def tim_terlihat(modul=None):
    """None = semua tim (Admin). Selain itu daftar tim yang boleh dilihat untuk data bersama `modul`."""
    p = _pengguna()
    if p is None or peran.adalah_admin(p):      # konteks sistem (CLI) atau Admin
        return None
    return [p["peran"]]


def syarat_tim(kolom, modul=None, tim=None):
    """(sql, param) penyaring data tim. `tim` = saringan "Tim" pilihan Admin (diabaikan bila tak sah
    atau bukan Admin)."""
    boleh = tim_terlihat(modul)
    if boleh is None:
        if tim in peran.PERAN:
            return f"{kolom} = ?", [tim]
        return "1 = 1", []
    return f"{kolom} IN ({', '.join('?' * len(boleh))})", list(boleh)


def boleh_tim(baris, modul=None):
    """Baris data tim (punya kolom "tim") boleh dilihat & diubah pengguna yang masuk?"""
    if baris is None:
        return False
    boleh = tim_terlihat(modul)
    return boleh is None or baris["tim"] in boleh


# ---------- Data pribadi ----------
def syarat_milik(kolom, pengguna_id):
    """(sql, param) penyaring data pribadi: milik `pengguna_id`; Admin yang sedang masuk (dan meminta
    datanya sendiri) melihat milik semua pengguna."""
    p = _pengguna()
    if p is not None and p["id"] == pengguna_id and peran.adalah_admin(p):
        return "1 = 1", []
    return f"{kolom} = ?", [pengguna_id]


# ---------- Jejak dibuat/diubah oleh (tahap 3) ----------
def pengubah():
    """Id pengguna yang sedang mengubah data (untuk kolom diubah_oleh); None di thread latar/CLI."""
    p = _pengguna()
    return p["id"] if p else None


def nama_pengguna(pengguna_id):
    """Nama lengkap untuk penanda "Dibuat/Diubah oleh". Semua akun dibaca SEKALI per permintaan (tabel kecil).
    None/tak dikenal -> None (templat menulis "tidak tercatat")."""
    if pengguna_id is None:
        return None
    try:
        peta = g.get("_nama_pengguna")
        if peta is None:
            peta = g._nama_pengguna = dict(ambil_db().execute("SELECT id, nama_lengkap FROM pengguna").fetchall())
    except RuntimeError:
        return None
    return peta.get(pengguna_id)


def pilihan_tim():
    """[(kunci, label)] untuk saringan & "Pindahkan ke tim" Admin."""
    return list(peran.PERAN.items())
