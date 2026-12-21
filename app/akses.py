"""Hak LIHAT data per tim dan per pemilik (multi akun tahap 2).

Dua jenis data:
- DATA TIM (Arsip Lembur + foto, Materi Podcast): kolom `tim` = peran pembuat saat data dibuat
  (lihat tim_pembuat). Terlihat oleh anggota tim itu dan Admin (Admin melihat semua tim).
  Tahap 4: AKSES TAMBAHAN per akun (tabel akses_tambahan, diatur Admin) menambah tim lain per modul;
  akun itu melihat & mengubah data tim tersebut seperti anggotanya.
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

# Modul DATA TIM yang bisa diberi akses tambahan (id modul -> label). Kunci juga dipakai syarat_tim(kolom, modul).
MODUL_TIM = {"arsip_liputan": "Arsip Lembur", "materi_podcast": "Materi Podcast"}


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
    return [p["peran"]] + [t for t in akses_tambahan(p["id"]).get(modul, []) if t != p["peran"]]


def akses_tambahan(pengguna_id):
    """{modul: [tim, ...]} akses tambahan akun. Disimpan di g per permintaan (dipanggil berkali-kali)."""
    try:
        simpanan = g.setdefault("_akses_tambahan", {})
    except RuntimeError:
        simpanan = {}
    if pengguna_id not in simpanan:
        hasil = {}
        for b in ambil_db().execute("SELECT modul, tim FROM akses_tambahan WHERE pengguna_id = ? ORDER BY modul, tim",
                                    (pengguna_id,)):
            if b["modul"] in MODUL_TIM and b["tim"] in peran.PERAN:
                hasil.setdefault(b["modul"], []).append(b["tim"])
        simpanan[pengguna_id] = hasil
    return simpanan[pengguna_id]


def atur_akses_tambahan(pengguna_id, pasangan):
    """Ganti SELURUH akses tambahan akun dengan `pasangan` [(modul, tim)] (yang tak sah dibuang). Tanpa commit."""
    db = ambil_db()
    db.execute("DELETE FROM akses_tambahan WHERE pengguna_id = ?", (pengguna_id,))
    sah = {(m, t) for m, t in pasangan if m in MODUL_TIM and t in peran.PERAN}
    db.executemany("INSERT INTO akses_tambahan (pengguna_id, modul, tim) VALUES (?, ?, ?)",
                   [(pengguna_id, m, t) for m, t in sorted(sah)])
    try:
        g.pop("_akses_tambahan", None)
    except RuntimeError:
        pass


def pilihan_tim_lihat(modul):
    """[(kunci, label)] tim yang boleh dilihat di `modul` untuk saringan "Tim" & keterangan "Tim X":
    Admin = semua tim; akun dengan akses tambahan = tim sendiri + tambahan; lainnya = satu tim (templat
    menyembunyikan saringan bila hanya satu)."""
    boleh = tim_terlihat(modul)
    if boleh is None:
        return list(peran.PERAN.items())
    return [(t, peran.label(t)) for t in boleh]


def syarat_tim(kolom, modul=None, tim=None):
    """(sql, param) penyaring data tim. `tim` = saringan "Tim" pilihan pengguna (diabaikan bila tak sah
    atau tidak boleh dilihat)."""
    boleh = tim_terlihat(modul)
    if boleh is None:
        if tim in peran.PERAN:
            return f"{kolom} = ?", [tim]
        return "1 = 1", []
    if tim in boleh:
        return f"{kolom} = ?", [tim]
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
