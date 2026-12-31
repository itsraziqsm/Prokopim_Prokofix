"""Registri penyedia pencarian global.

Cara fitur MENDAFTAR: buat modul berisi fungsi `penyedia_cari()` yang mengembalikan `Penyedia(...)`, lalu tambahkan
jalur modulnya ke PENDAFTAR di bawah. Fungsi `cari(kueri, pengguna_id, batas, mulai)` penyedia:
  - menerima Kueri (app/cari/kueri.py) yang SUDAH diurai dan tidak kosong;
  - menjalankan SATU query SQL (tanpa N+1; syarat dari kueri.syarat_sql, urutan dari kueri.skor_sql);
  - mengikuti aturan hak akses fitur itu (mis. SPT & hasil PDF hanya milik pengguna; kegiatan & materi untuk semua);
  - mengembalikan (total, [hasil]) dengan hasil = buat_hasil(...).
"""
import importlib
from dataclasses import dataclass
from typing import Callable
from urllib.parse import quote

from .. import fitur
from . import kueri as modul_kueri

# Urutan = urutan kelompok di hasil. Modul fitur baru cukup ditambahkan di sini.
PENDAFTAR = [
    "app.cari.penyedia_inti:halaman",
    "app.modul.arsip_liputan.penyedia_cari",
    "app.modul.pemecah_spt.penyedia_cari",
    "app.modul.data_podcast.materi.penyedia_cari",
    "app.modul.data_podcast.kontak.penyedia_cari",
    "app.modul.protokol.boarding_pass.penyedia_cari",
    "app.modul.protokol.jadwal_kegiatan.penyedia_cari",
    "app.modul.protokol.kata_sambutan.penyedia_cari",
    "app.modul.protokol.surat_disposisi.penyedia_cari",
    "app.modul.kepegawaian.presensi.penyedia_cari",
    "app.modul.kepegawaian.absensi_os.penyedia_cari",
    "app.modul.utilitas.gabung_dokumen.penyedia_cari",
    "app.cari.penyedia_inti:log",
]


@dataclass
class Penyedia:
    id: str          # dipakai di ?modul=
    label: str       # judul kelompok, mis. "Arsip Lembur"
    ikon: str        # nama ikon di komponen/ikon.html (bawaan tiap hasil)
    cari: Callable   # cari(kueri, pengguna_id, batas, mulai=0) -> (total, [hasil])
    modul: str | None = None   # id alat pemilik hasil: akun yang tidak diberi alat itu tidak menerima kelompok ini


def semua_penyedia():
    """Daftar Penyedia sesuai PENDAFTAR yang alatnya boleh dipakai akun yang masuk. "modul:nama" = fungsi penyedia_<nama>() di modul itu."""
    hasil = []
    for jalur in PENDAFTAR:
        modul, _, nama = jalur.partition(":")
        fungsi = getattr(importlib.import_module(modul), f"penyedia_{nama}" if nama else "penyedia_cari")
        hasil.append(fungsi())
    return [p for p in hasil if p.modul is None or fitur.boleh(p.modul)]


def ambil_penyedia(penyedia_id):
    return next((p for p in semua_penyedia() if p.id == penyedia_id), None)


IKON_HASIL = ("kotak-empat", "kamera", "dokumen-pecah", "tanya-jawab", "mikrofon", "gabung", "riwayat", "pengaturan",
              "pengguna", "cadangan", "plus", "cari", "kontak", "kalender")   # ikon yang mungkin dipakai hasil (cetakan <template> di base.html)


# ---------- Bantuan untuk penyedia ----------
def url_hasil(dasar, kueri, jangkar=None, **param):
    """Alamat tujuan + ?cari=<kueri> (sorotan di halaman tujuan) + parameter lain + #jangkar."""
    bagian = [f"{k}={quote(str(v))}" for k, v in param.items()] + [f"cari={quote(kueri.asli)}"]
    return f"{dasar}?{'&'.join(bagian)}" + (f"#{jangkar}" if jangkar else "")


def rangkum(kueri, judul, bidang, panjang=150):
    """Tentukan "ditemukan di" dan cuplikan.
    bidang = [(label, teks, tampil)] urut prioritas, TANPA judul; tampil=False untuk bidang yang tidak layak dijadikan
    cuplikan (mis. tanggal ISO). Bila semua token ada di judul: ditemukan_di "" dan cuplikan dari bidang tampil
    pertama yang berisi. Selain itu: bidang dengan token cocok terbanyak (seri -> yang lebih dulu)."""
    n_judul = modul_kueri.jumlah_cocok(judul, kueri)
    terbaik, n_terbaik = None, 0
    if n_judul < len(kueri.token):
        for b in bidang:
            n = modul_kueri.jumlah_cocok(b[1], kueri)
            if n > n_terbaik:
                terbaik, n_terbaik = b, n
    if terbaik is not None:
        label, teks, tampil = terbaik
        if tampil:
            return label, modul_kueri.segmen(teks, kueri, panjang)
        cadangan = next((b for b in bidang if b[2] and (b[1] or "").strip()), None)
        return label, modul_kueri.segmen(cadangan[1], kueri, panjang) if cadangan else []
    cadangan = next((b for b in bidang if b[2] and (b[1] or "").strip()), None)
    return "", modul_kueri.segmen(cadangan[1], kueri, panjang) if cadangan else []


def buat_hasil(kueri, judul, meta, url, ditemukan_di="", segmen=None, ikon=None, label_bidang=None):
    """Satu hasil (dict siap JSON). segmen = cuplikan bersegmen; judul_segmen = judul dengan bagian cocok ditandai.
    Semua isi berupa TEKS (bukan HTML); browser membangun DOM dengan textContent/<mark>."""
    judul = " ".join(str(judul or "").split()) or "(tanpa judul)"
    return {
        "judul": judul,
        "judul_segmen": modul_kueri.segmen(judul[:200], kueri),
        "meta": meta,
        "ditemukan_di": ditemukan_di,
        "segmen": segmen or [],
        "url": url,
        **({"ikon": ikon} if ikon else {}),
    }


def jalankan(db, sql, param, batas, mulai):
    """Jalankan query penyedia (sudah berisi COUNT(*) OVER () AS total_cocok) dengan LIMIT/OFFSET."""
    baris = db.execute(sql + " LIMIT ? OFFSET ?", [*param, max(int(batas), 1), max(int(mulai), 0)]).fetchall()
    return (baris[0]["total_cocok"] if baris else 0), baris


# ---------- Pencarian ke semua penyedia ----------
def cari_semua(teks, pengguna_id, batas=5, modul=None, mulai=0):
    """(Kueri, [kelompok]). kelompok = {id, label, ikon, total, hasil}. Hanya kelompok yang punya hasil.
    modul=<id>: hanya kelompok itu yang diberi `batas` hasil mulai `mulai`; kelompok lain hanya dihitung totalnya
    (untuk chip filter). Setiap penyedia = satu query, jadi jumlah query per permintaan tetap."""
    kueri = modul_kueri.urai(teks)
    if kueri.kosong:
        return kueri, []
    kelompok = []
    for p in semua_penyedia():
        dipilih = modul is None or modul == p.id
        total, hasil = p.cari(kueri, pengguna_id, batas if dipilih else 1, mulai if dipilih else 0)
        if total:
            kelompok.append({"id": p.id, "label": p.label, "ikon": p.ikon, "total": total,
                             "hasil": hasil if dipilih else []})
    return kueri, kelompok
