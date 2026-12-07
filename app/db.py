"""Koneksi database SQLite.

File database disimpan di folder instance/ (tidak ikut git), dibuat otomatis.
Satu koneksi dibuka per request lalu ditutup otomatis di akhir request.
"""
import sqlite3

from flask import current_app, g

SKEMA = """
CREATE TABLE IF NOT EXISTS pengguna (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nama_lengkap    TEXT NOT NULL,
    nama_pengguna   TEXT NOT NULL UNIQUE COLLATE NOCASE,  -- tidak membedakan huruf besar/kecil
    sandi_hash      TEXT NOT NULL,                         -- hash, BUKAN kata sandi asli
    sesi_token      TEXT NOT NULL,                         -- diganti saat sandi berubah -> sesi lama otomatis keluar
    dibuat_pada     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    login_terakhir  TEXT
);

-- Riwayat proses: dicatat oleh modul lewat app/log_proses.py -> catat(...)
CREATE TABLE IF NOT EXISTS log_proses (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id  INTEGER REFERENCES pengguna(id) ON DELETE CASCADE,
    waktu        TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    modul        TEXT NOT NULL,              -- id modul di registry, atau "akun"/"sistem"
    aksi         TEXT NOT NULL,              -- kalimat singkat, mis. "Memecah 12 SPT"
    status       TEXT NOT NULL DEFAULT 'sukses',  -- sukses | gagal
    detail       TEXT,
    lokasi       TEXT                         -- lokasi file/folder hasil simpan (bila ada)
);
CREATE INDEX IF NOT EXISTS idx_log_pengguna_waktu ON log_proses (pengguna_id, id DESC);

-- Pemecah SPT: satu batch = satu berkas .docx yang dipecah
CREATE TABLE IF NOT EXISTS spt_batch (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id       INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    nama_berkas_asli  TEXT NOT NULL,            -- hanya untuk tampilan, tidak dipakai di disk
    format_keluaran   TEXT NOT NULL,            -- word | pdf | keduanya
    jumlah            INTEGER NOT NULL DEFAULT 0,
    folder            TEXT NOT NULL DEFAULT '', -- instance/data/spt/<id>
    status            TEXT NOT NULL DEFAULT 'sukses',  -- proses | sukses | sebagian | gagal
    catatan           TEXT,                     -- mis. alasan PDF tidak dibuat
    progres           INTEGER NOT NULL DEFAULT 0,      -- langkah yang sudah selesai
    total_langkah     INTEGER NOT NULL DEFAULT 0,      -- jumlah SPT (x2 bila PDF dibuat)
    tahap             TEXT,                            -- teks tahap saat status "proses"
    dibuat            TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_spt_batch_pengguna ON spt_batch (pengguna_id, id DESC);

-- Satu baris = satu SPT hasil pecahan (dipakai juga oleh modul Arsip Liputan nanti)
CREATE TABLE IF NOT EXISTS spt (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id   INTEGER NOT NULL REFERENCES spt_batch(id) ON DELETE CASCADE,
    urutan     INTEGER NOT NULL,
    nomor      TEXT NOT NULL,
    nama_docx  TEXT,                            -- nama berkas di folder batch (NULL bila tidak ada)
    nama_pdf   TEXT,
    cuplikan   TEXT,
    status     TEXT NOT NULL DEFAULT 'sukses',  -- sukses | sebagian | gagal
    galat      TEXT,
    dibuat     TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_spt_batch ON spt (batch_id, urutan);

-- Arsip Liputan: satu baris = satu kegiatan resmi beserta beritanya
CREATE TABLE IF NOT EXISTS liputan (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id      INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,   -- pembuat
    tanggal          TEXT NOT NULL,                     -- YYYY-MM-DD
    tokoh            TEXT NOT NULL DEFAULT '',          -- mis. "Wali"
    kegiatan         TEXT NOT NULL DEFAULT '',          -- mis. "Zoom Meeting"
    judul            TEXT NOT NULL,
    isi              TEXT NOT NULL DEFAULT '',          -- disimpan apa adanya
    spt_id           INTEGER REFERENCES spt(id) ON DELETE SET NULL,
    foto_per_lembar  INTEGER NOT NULL DEFAULT 2,        -- 1-3
    status           TEXT NOT NULL DEFAULT 'draf',      -- draf | final
    berkas_ekspor    TEXT,                              -- nama Word terakhir di folder ekspor/
    diekspor         TEXT,
    dibuat           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah           TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_liputan_tanggal ON liputan (tanggal DESC, id DESC);

CREATE TABLE IF NOT EXISTS liputan_foto (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    liputan_id   INTEGER NOT NULL REFERENCES liputan(id) ON DELETE CASCADE,
    urutan       INTEGER NOT NULL,
    nama_berkas  TEXT NOT NULL,                 -- nama acak di folder foto/
    nama_asli    TEXT NOT NULL DEFAULT '',      -- hanya untuk tampilan
    keterangan   TEXT NOT NULL DEFAULT '',
    sumber       TEXT NOT NULL DEFAULT '',
    lembar_baru  INTEGER NOT NULL DEFAULT 0,
    lebar        INTEGER NOT NULL,
    tinggi       INTEGER NOT NULL,
    ukuran       INTEGER NOT NULL,              -- byte (setelah diolah)
    diolah       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_liputan_foto ON liputan_foto (liputan_id, urutan);

-- Podcast > Materi Podcast: satu materi = satu rekap pertanyaan & jawaban per instansi (OPD)
CREATE TABLE IF NOT EXISTS materi_podcast (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id    INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,   -- pembuat
    judul          TEXT NOT NULL,                     -- mis. "Rekap Jawaban Podcast Mitigasi Bencana 2026"
    keterangan     TEXT NOT NULL DEFAULT '',          -- mis. "Per 11 November"
    berkas_ekspor  TEXT,                              -- nama Word terakhir di folder ekspor/
    diekspor       TEXT,
    dibuat         TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah         TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS materi_instansi (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    materi_id  INTEGER NOT NULL REFERENCES materi_podcast(id) ON DELETE CASCADE,
    urutan     INTEGER NOT NULL,
    nama       TEXT NOT NULL,
    selesai    INTEGER NOT NULL DEFAULT 0          -- ditandai pengguna; status lain dihitung otomatis
);
CREATE INDEX IF NOT EXISTS idx_materi_instansi ON materi_instansi (materi_id, urutan);

CREATE TABLE IF NOT EXISTS materi_pertanyaan (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    instansi_id  INTEGER NOT NULL REFERENCES materi_instansi(id) ON DELETE CASCADE,
    urutan       INTEGER NOT NULL,
    teks         TEXT NOT NULL,
    jawaban      TEXT NOT NULL DEFAULT ''         -- teks berformat ringan (lihat pengurai.py), BUKAN HTML
);
CREATE INDEX IF NOT EXISTS idx_materi_pertanyaan ON materi_pertanyaan (instansi_id, urutan);

-- Utilitas > Gabungkan PDF: satu baris = satu berkas PDF hasil penggabungan
CREATE TABLE IF NOT EXISTS gabung_hasil (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id     INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    nama_berkas     TEXT NOT NULL,                 -- nama PDF hasil (sudah disanitasi) di folder hasil
    jumlah_berkas   INTEGER NOT NULL DEFAULT 0,    -- berapa file sumber yang digabung
    jumlah_halaman  INTEGER NOT NULL DEFAULT 0,
    ukuran          INTEGER NOT NULL DEFAULT 0,    -- byte
    folder          TEXT NOT NULL DEFAULT '',      -- instance/data/gabung_dokumen/<id>
    dibuat          TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_gabung_hasil_pengguna ON gabung_hasil (pengguna_id, id DESC);

-- Arsip Lembur > Cari berita: sumber pencarian (templat URL dengan penanda {kata_kunci}, {tanggal_dmy}, {penanda}, ...).
-- Diatur di halaman Pengaturan; data awal diisi SEKALI (lihat arsip_liputan/cari_berita.py: isi_awal)
CREATE TABLE IF NOT EXISTS sumber_cari (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    nama     TEXT NOT NULL,
    templat  TEXT NOT NULL,                  -- diawali http(s):// dan hanya memuat penanda yang dikenal
    aktif    INTEGER NOT NULL DEFAULT 1,
    urutan   INTEGER NOT NULL
);

-- Arsip Lembur: daftar tokoh terdaftar = sumber saran isian Tokoh (liputan.tokoh tetap teks, BUKAN relasi).
-- Diisi awal dari liputan.tokoh SEKALI (arsip_liputan/tokoh.py: isi_awal); jumlah_pakai dihitung ulang saat simpan.
CREATE TABLE IF NOT EXISTS tokoh (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    nama              TEXT NOT NULL COLLATE NOCASE UNIQUE,
    jumlah_pakai      INTEGER NOT NULL DEFAULT 0,
    terakhir_dipakai  TEXT
);

-- Pengaturan aplikasi sederhana (nama -> nilai), mis. akun Instagram Prokopim.
-- (Jangan menamai kolom "kunci": uji Cadangan memastikan tak ada kunci/sandi cadangan di database.)
CREATE TABLE IF NOT EXISTS pengaturan (
    nama   TEXT PRIMARY KEY,
    nilai  TEXT NOT NULL DEFAULT ''
);
"""


def ambil_db():
    """Mengembalikan koneksi database untuk request saat ini."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row  # hasil query bisa diakses seperti dict: baris["nama"]
        g.db.execute("PRAGMA foreign_keys = ON")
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


# Kolom yang ditambahkan setelah tabelnya pertama kali dibuat. CREATE TABLE IF NOT EXISTS tidak
# menambah kolom ke tabel lama, jadi kolom ini ditambahkan lewat ALTER TABLE bila belum ada.
KOLOM_SUSULAN = {
    "spt_batch": {
        "progres": "INTEGER NOT NULL DEFAULT 0",
        "total_langkah": "INTEGER NOT NULL DEFAULT 0",
        "tahap": "TEXT",
    },
    "liputan": {
        "tautan_sumber": "TEXT NOT NULL DEFAULT ''",   # tautan berita asli, satu per baris (tidak masuk Word)
    },
    "sumber_cari": {
        "centang_bawaan": "INTEGER NOT NULL DEFAULT 0",   # 1 = chip sumber dicentang bawaan di formulir kegiatan
    },
}


def _tambah_kolom_susulan(db):
    for tabel, kolom in KOLOM_SUSULAN.items():
        ada = {baris[1] for baris in db.execute(f"PRAGMA table_info({tabel})")}
        for nama, tipe in kolom.items():
            if nama not in ada:
                db.execute(f"ALTER TABLE {tabel} ADD COLUMN {nama} {tipe}")


def siapkan_db(app):
    """Membuat tabel (bila belum ada), menambah kolom susulan, dan mendaftarkan penutupan koneksi."""
    app.teardown_appcontext(tutup_db)   # daftar dulu, agar koneksi di bawah juga ikut ditutup
    with app.app_context():
        db = ambil_db()
        db.executescript(SKEMA)
        _tambah_kolom_susulan(db)
        # Proses latar tidak bertahan bila aplikasi dimatikan; tandai batch yang tertinggal
        db.execute("UPDATE spt_batch SET status = 'gagal', tahap = NULL, "
                   "catatan = 'Proses terhenti karena aplikasi ditutup sebelum selesai.' WHERE status = 'proses'")
        db.commit()
