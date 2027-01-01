"""Koneksi database SQLite.

File database disimpan di folder instance/ (tidak ikut git), dibuat otomatis.
Satu koneksi dibuka per request lalu ditutup otomatis di akhir request. Tabelnya ada di inti/skema/ (app/skema.py).
"""
import sqlite3
import threading

from flask import current_app, g

from . import skema


# Satu koneksi per berkas database yang dibiarkan terbuka selama proses web berjalan. Tanpa ini, setiap kali
# koneksi request terakhir ditutup SQLite melakukan checkpoint (3x fdatasync) dan menghapus -wal; commit
# berikutnya ke WAL kosong menulis header baru (1x fdatasync). Di HDD server itu ~100 ms per tulisan; dengan
# penjaga ~0,5 ms. Dibuka saat request web pertama (bukan di perintah CLI seperti "cadangan pulihkan", yang
# mengganti berkas database) dan tidak di mode TESTING.
_penjaga = {}
_kunci_penjaga = threading.Lock()


def _jaga_wal_tetap_terbuka():
    if current_app.testing:
        return
    jalur = current_app.config["DATABASE"]
    if jalur in _penjaga:
        return
    with _kunci_penjaga:
        if jalur not in _penjaga:
            koneksi = sqlite3.connect(jalur, check_same_thread=False)
            koneksi.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()   # baru "terbuka" setelah membaca
            _penjaga[jalur] = koneksi


def tutup_penjaga(jalur=None):
    """Tutup koneksi penjaga (semua, atau untuk satu berkas). Dipakai uji."""
    with _kunci_penjaga:
        for kunci in [jalur] if jalur else list(_penjaga):
            koneksi = _penjaga.pop(kunci, None)
            if koneksi is not None:
                koneksi.close()


def ambil_db():
    """Mengembalikan koneksi database untuk request saat ini."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row  # hasil query bisa diakses seperti dict: baris["nama"]
        g.db.execute("PRAGMA foreign_keys = ON")
        # WAL (diaktifkan di siapkan_db) + NORMAL: commit tidak menunggu fsync; fsync hanya saat checkpoint.
        # Di HDD server satu commit kecil (mis. catat_kunjungan) turun dari ~84 ms ke beberapa ms. Risiko: bila
        # listrik padam mendadak, transaksi beberapa detik terakhir bisa hilang, tetapi database tidak rusak.
        g.db.execute("PRAGMA synchronous = NORMAL")
    return g.db


def ambil_pengaturan(nama, bawaan=""):
    """Nilai dari tabel pengaturan (nama -> nilai), atau `bawaan` bila belum ada."""
    baris = ambil_db().execute("SELECT nilai FROM pengaturan WHERE nama = ?", (nama,)).fetchone()
    return baris["nilai"] if baris else bawaan


def simpan_pengaturan(nama, nilai):
    db = ambil_db()
    db.execute("INSERT INTO pengaturan (nama, nilai) VALUES (?, ?) "
               "ON CONFLICT(nama) DO UPDATE SET nilai = excluded.nilai", (nama, nilai))
    db.commit()


def tutup_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def siapkan_db(app):
    """Menerapkan skema yang belum diterapkan (app/skema.py), merapikan data, dan mendaftarkan penutupan koneksi."""
    app.teardown_appcontext(tutup_db)   # daftar dulu, agar koneksi di bawah juga ikut ditutup
    app.before_request(_jaga_wal_tetap_terbuka)
    with app.app_context():
        db = ambil_db()
        # Mode jurnal WAL tersimpan di berkas database (cukup sekali; aman diulang). Berkas superapp.db-wal dan
        # -shm muncul di sampingnya selama aplikasi berjalan: JANGAN dihapus manual. Cadangan memakai backup API
        # (cadangan/basisdata.py, ~/backup/backup-server.sh) sehingga isi -wal ikut tersalin.
        db.execute("PRAGMA journal_mode = WAL")
        skema.terapkan(db)
        # Presensi: surat keterangan = lampiran surat pengantar, jadi nomornya satu (data lama punya dua isian)
        db.execute("UPDATE presensi_paket SET pengantar_nomor = substr(pengantar_nomor, 12), perlu_buat = 1 "
                   "WHERE pengantar_nomor LIKE '800.1.11.1/%'")
        db.execute("UPDATE presensi_paket SET pengantar_nomor = COALESCE(NULLIF(pengantar_nomor, ''), keterangan_nomor), "
                   "keterangan_nomor = COALESCE(NULLIF(pengantar_nomor, ''), keterangan_nomor), perlu_buat = 1 "
                   "WHERE pengantar_nomor <> keterangan_nomor")
        # Proses latar tidak bertahan bila aplikasi dimatikan; tandai batch yang tertinggal
        db.execute("UPDATE spt_batch SET status = 'gagal', tahap = NULL, "
                   "catatan = 'Proses terhenti karena aplikasi ditutup sebelum selesai.' WHERE status = 'proses'")
        db.execute("UPDATE masukan SET surel = 'gagal', surel_galat = 'Aplikasi ditutup sebelum email terkirim.' "
                   "WHERE surel = 'antre'")
        db.commit()
