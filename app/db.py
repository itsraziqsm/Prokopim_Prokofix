"""Koneksi database SQLite.

File database disimpan di folder instance/ (tidak ikut git), dibuat otomatis.
Satu koneksi dibuka per request lalu ditutup otomatis di akhir request.
"""
import sqlite3
import threading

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
    foto_per_lembar  INTEGER NOT NULL DEFAULT 2,        -- 1-3 (kegiatan baru: 3)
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

-- Buat SPT: daftar petugas (diatur HANYA di Pengaturan; formulir SPT tidak menambah/mengubah petugas).
-- Nama unik tanpa membedakan huruf besar/kecil; kode juga mencegah nama yang bentuk normalnya sama.
CREATE TABLE IF NOT EXISTS spt_petugas (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nama         TEXT NOT NULL COLLATE NOCASE UNIQUE,
    nip          TEXT NOT NULL DEFAULT '',        -- opsional; dicetak di bawah nama bila ada
    jabatan      TEXT NOT NULL DEFAULT '',
    uraian       TEXT NOT NULL DEFAULT '',        -- uraian tugas, SATU PER BARIS; baris pertama = bawaan di SPT
    selalu_ikut  INTEGER NOT NULL DEFAULT 0,      -- 1 = otomatis ada di SPT baru (boleh dihapus per SPT)
    aktif        INTEGER NOT NULL DEFAULT 1,      -- 0 = tidak disarankan lagi
    urutan       INTEGER NOT NULL DEFAULT 0
);

-- Buat SPT: penandatangan (boleh banyak, satu bawaan)
CREATE TABLE IF NOT EXISTS spt_penandatangan (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    jabatan  TEXT NOT NULL,                       -- boleh beberapa baris
    nama     TEXT NOT NULL,
    pangkat  TEXT NOT NULL DEFAULT '',            -- pangkat/golongan, mis. "Pembina (IV/a)"
    nip      TEXT NOT NULL DEFAULT '',
    bawaan   INTEGER NOT NULL DEFAULT 0,
    urutan   INTEGER NOT NULL DEFAULT 0
);

-- Buat SPT: isian SPT yang dibuat dari formulir (bisa diedit & dibuat ulang). Berkasnya tercatat sebagai
-- SATU batch (spt_batch.jenis = 'buat') + SATU baris spt agar tampil di "SPT terkait" Arsip Lembur.
-- penandatangan & petugas = SALINAN (JSON) saat dibuat: mengubah Pengaturan tidak mengubah SPT lama.
CREATE TABLE IF NOT EXISTS spt_buat (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id        INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    batch_id           INTEGER REFERENCES spt_batch(id) ON DELETE SET NULL,
    nomor              TEXT NOT NULL,
    tokoh              TEXT NOT NULL DEFAULT '',
    sebutan            TEXT NOT NULL DEFAULT '',     -- teks tokoh yang dicetak ("Wakil Walikota Medan")
    tanggal            TEXT NOT NULL,                -- tanggal kegiatan YYYY-MM-DD
    jam_mulai          TEXT NOT NULL,                -- HH:MM
    jam_selesai        TEXT NOT NULL DEFAULT '',     -- kosong = "s.d. selesai"
    kegiatan           TEXT NOT NULL,
    tempat             TEXT NOT NULL DEFAULT '',
    tanggal_penetapan  TEXT NOT NULL,
    penandatangan_id   INTEGER REFERENCES spt_penandatangan(id) ON DELETE SET NULL,
    penandatangan      TEXT NOT NULL DEFAULT '{}',   -- JSON {jabatan, nama, pangkat, nip}
    petugas            TEXT NOT NULL DEFAULT '[]',   -- JSON [{petugas_id, nama, nip, jabatan, uraian}]
    format_keluaran    TEXT NOT NULL DEFAULT 'word', -- word | pdf | keduanya
    dibuat             TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah             TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_spt_buat_pengguna ON spt_buat (pengguna_id, id DESC);

-- Protokol > Penggantian Boarding Pass: surat permohonan ke maskapai. Berkas di instance/data/boarding_pass/<id>/
-- (folder dihitung dari id, tanpa kolom jalur). Hanya milik pengguna yang membuat.
CREATE TABLE IF NOT EXISTS boarding_pass (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id      INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    nomor            TEXT NOT NULL,
    tanggal_surat    TEXT NOT NULL,                -- YYYY-MM-DD
    kepada           TEXT NOT NULL,                -- tujuan surat, mis. "General Manager PT. Garuda Indonesia"
    maskapai         TEXT NOT NULL DEFAULT 'Garuda Indonesia',  -- "... menggunakan Maskapai <maskapai>, ..."
    penerbangan      TEXT NOT NULL DEFAULT '[]',   -- JSON [{nama, tanggal, rute, kelas, tiket}]
    ukuran           TEXT NOT NULL DEFAULT 'f4',   -- f4 | a4
    format_keluaran  TEXT NOT NULL DEFAULT 'word', -- word | pdf | keduanya
    nama_docx        TEXT,
    nama_pdf         TEXT,
    status           TEXT NOT NULL DEFAULT 'sukses', -- sukses | sebagian (PDF gagal, Word saja)
    catatan          TEXT,
    dibuat           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah           TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_boarding_pass_pengguna ON boarding_pass (pengguna_id, id DESC);

-- Protokol > Jadwal Kegiatan. Data BERSAMA semua akun yang diberi fitur ini + Admin (tanpa kolom tim).
-- Berkas di instance/data/jadwal_kegiatan/<id>/ (folder dihitung dari id, tanpa kolom jalur).
CREATE TABLE IF NOT EXISTS jadwal_kegiatan (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id      INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,   -- pembuat
    judul            TEXT NOT NULL,                -- mis. "KEGIATAN WALIKOTA 2026"
    hari             TEXT NOT NULL DEFAULT '[]',   -- JSON [{tanggal, kegiatan: [{waktu, hadir, asal, acara, ...}]}]
    tanggal_awal     TEXT NOT NULL,                -- YYYY-MM-DD, tanggal terkecil & terbesar di hari
    tanggal_akhir    TEXT NOT NULL,
    cuplikan         TEXT NOT NULL DEFAULT '',     -- teks polos semua isian (untuk pencarian)
    format_keluaran  TEXT NOT NULL DEFAULT 'keduanya', -- word | pdf | keduanya
    nama_docx        TEXT,
    nama_pdf         TEXT,
    status           TEXT NOT NULL DEFAULT 'sukses', -- sukses | sebagian (PDF gagal, Word saja)
    catatan          TEXT,
    dibuat           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah_oleh      INTEGER                       -- pengguna terakhir yang mengubah
);
CREATE INDEX IF NOT EXISTS idx_jadwal_kegiatan_tanggal ON jadwal_kegiatan (tanggal_awal DESC, id DESC);

-- Protokol > Kata Sambutan. Data BERSAMA semua akun yang diberi fitur ini + Admin (tanpa kolom tim).
-- Berkas di instance/data/kata_sambutan/<id>/ (folder dihitung dari id, tanpa kolom jalur).
CREATE TABLE IF NOT EXISTS kata_sambutan (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id      INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,   -- pembuat
    judul            TEXT NOT NULL,                -- nama naskah (tidak ikut dicetak)
    isi              TEXT NOT NULL DEFAULT '[]',   -- JSON [{rata, potongan: [{t, b, i, u}]}] (lihat naskah.py)
    cuplikan         TEXT NOT NULL DEFAULT '',     -- teks polos naskah (untuk pencarian)
    huruf            TEXT NOT NULL DEFAULT 'Times New Roman',
    ukuran           INTEGER NOT NULL DEFAULT 12,  -- poin
    spasi            TEXT NOT NULL DEFAULT '1.5',
    lanjutan         TEXT NOT NULL DEFAULT 'polos', -- kertas halaman 2 dst.: polos | berkop
    format_keluaran  TEXT NOT NULL DEFAULT 'keduanya', -- word | pdf | keduanya
    nama_docx        TEXT,
    nama_pdf         TEXT,
    halaman          INTEGER,                      -- jumlah halaman PDF (NULL bila PDF tidak dibuat)
    status           TEXT NOT NULL DEFAULT 'sukses', -- sukses | sebagian (PDF gagal, Word saja)
    catatan          TEXT,
    dibuat           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah_oleh      INTEGER                       -- pengguna terakhir yang mengubah
);

-- Protokol > Surat Disposisi. Data BERSAMA semua akun yang diberi fitur ini + Admin (tanpa kolom tim).
-- Berkas di instance/data/surat_disposisi/<id>/ (folder dihitung dari id, tanpa kolom jalur).
CREATE TABLE IF NOT EXISTS surat_disposisi (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id      INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,   -- pembuat
    indeks           TEXT NOT NULL DEFAULT '',     -- kolom lembar, teks apa adanya (lihat lembar.py KOLOM)
    kode             TEXT NOT NULL DEFAULT '',
    nomor_urut       TEXT NOT NULL DEFAULT '',
    tgl_penyelesaian TEXT NOT NULL DEFAULT '',
    perihal          TEXT NOT NULL,
    asal             TEXT NOT NULL DEFAULT '',
    tanggal          TEXT NOT NULL DEFAULT '',
    nomor            TEXT NOT NULL DEFAULT '',
    lampiran         TEXT NOT NULL DEFAULT '',
    huruf            TEXT NOT NULL DEFAULT 'Arial',
    ukuran           INTEGER NOT NULL DEFAULT 11,  -- poin
    format_keluaran  TEXT NOT NULL DEFAULT 'keduanya', -- word | pdf | keduanya
    nama_docx        TEXT,
    nama_pdf         TEXT,
    status           TEXT NOT NULL DEFAULT 'sukses', -- sukses | sebagian (PDF gagal, Word saja)
    catatan          TEXT,
    dibuat           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah_oleh      INTEGER                       -- pengguna terakhir yang mengubah
);

-- Data > Kontak OPD. Data BERSAMA semua akun yang diberi fitur ini + Admin (tanpa kolom tim).
CREATE TABLE IF NOT EXISTS opd (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nama         TEXT NOT NULL,                -- mis. "Dinas Contoh Kota Medan (DISCON)"
    nama_normal  TEXT NOT NULL UNIQUE,         -- pembanding: huruf kecil tanpa spasi/tanda baca
    pj           TEXT NOT NULL DEFAULT '',     -- penanggung jawab: HANYA informasi, tanpa pengaruh hak akses
    pengguna_id  INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,
    dibuat       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah_oleh  INTEGER
);
CREATE TABLE IF NOT EXISTS opd_kontak (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    opd_id    INTEGER NOT NULL REFERENCES opd(id) ON DELETE CASCADE,
    nama      TEXT NOT NULL,
    jabatan   TEXT NOT NULL DEFAULT '',        -- mis. "Kepala Dinas", "Sekretaris"
    wa        TEXT NOT NULL DEFAULT '',        -- format internasional tanpa tanda: "62812..."
    email     TEXT NOT NULL DEFAULT '',
    catatan   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_opd_kontak_opd ON opd_kontak (opd_id, id);
CREATE TABLE IF NOT EXISTS opd_pertanyaan (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    opd_id       INTEGER NOT NULL REFERENCES opd(id) ON DELETE CASCADE,
    perihal      TEXT NOT NULL,                -- judul di riwayat & subjek email
    pembuka      TEXT NOT NULL DEFAULT '',     -- boleh berisi {nama} dan {jabatan}
    pertanyaan   TEXT NOT NULL,
    penutup      TEXT NOT NULL DEFAULT '',
    dijawab      INTEGER NOT NULL DEFAULT 0,   -- ditandai manual
    jawaban      TEXT NOT NULL DEFAULT '',
    pengguna_id  INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,
    dibuat       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah_oleh  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_opd_pertanyaan_opd ON opd_pertanyaan (opd_id, id DESC);
-- Satu baris = satu kontak lewat satu saluran. Nama & tujuan disalin agar riwayat tetap benar bila kontak diubah.
CREATE TABLE IF NOT EXISTS opd_penerima (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    pertanyaan_id  INTEGER NOT NULL REFERENCES opd_pertanyaan(id) ON DELETE CASCADE,
    kontak_id      INTEGER REFERENCES opd_kontak(id) ON DELETE SET NULL,
    saluran        TEXT NOT NULL,              -- wa | email
    nama           TEXT NOT NULL,
    jabatan        TEXT NOT NULL DEFAULT '',
    tujuan         TEXT NOT NULL,              -- nomor WA atau alamat email
    dikirim        TEXT,                       -- waktu ditandai terkirim (manual); NULL = belum
    dikirim_oleh   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_opd_penerima_pertanyaan ON opd_penerima (pertanyaan_id, id);

-- Kepegawaian > Laporan Presensi Mandiri: satu paket = satu bulan. Hanya milik pembuatnya (Admin melihat semua).
-- Berkas di instance/data/presensi/<id>/{foto,hasil} (folder dihitung dari id, tanpa kolom jalur).
CREATE TABLE IF NOT EXISTS presensi_paket (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id         INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    bulan               TEXT NOT NULL,                -- periode YYYY-MM (tetap sejak paket dibuat)
    nota_nomor          TEXT NOT NULL DEFAULT '',     -- sambungan "800.1.13.2/"; kosong = diisi tangan
    nota_tanggal        TEXT NOT NULL DEFAULT '',     -- YYYY-MM-DD atau kosong
    pengantar_nomor     TEXT NOT NULL DEFAULT '',     -- sambungan "800.1.11.1/"
    pengantar_tanggal   TEXT NOT NULL DEFAULT '',
    keterangan_nomor    TEXT NOT NULL DEFAULT '',     -- selalu = pengantar_nomor (lampirannya)
    keterangan_tanggal  TEXT NOT NULL DEFAULT '',
    penandatangan_id    INTEGER REFERENCES spt_penandatangan(id) ON DELETE SET NULL,
    penandatangan       TEXT NOT NULL DEFAULT '{}',   -- JSON salinan {jabatan, nama, pangkat, nip}
    format_keluaran     TEXT NOT NULL DEFAULT 'word', -- word | pdf | keduanya (foto selalu PDF)
    foto_per_halaman    INTEGER NOT NULL DEFAULT 9,   -- 4 (2x2) | 6 (2x3) | 9 (3x3)
    status              TEXT NOT NULL DEFAULT 'draf', -- draf | sukses | sebagian (PDF gagal, Word saja)
    catatan             TEXT,
    perlu_buat          INTEGER NOT NULL DEFAULT 1,   -- 1 = isian berubah setelah berkas terakhir dibuat
    dibuat              TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah              TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah_oleh         INTEGER
);
CREATE INDEX IF NOT EXISTS idx_presensi_paket_pengguna ON presensi_paket (pengguna_id, bulan DESC, id DESC);
-- Pegawai di paket. petugas_id terisi = data dibaca LANGSUNG dari daftar petugas; nama/nip/pangkat/jabatan di sini =
-- salinan (dipakai bila petugasnya dihapus) atau isian manual (mis. pegawai yang sudah berhenti).
CREATE TABLE IF NOT EXISTS presensi_pegawai (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    paket_id    INTEGER NOT NULL REFERENCES presensi_paket(id) ON DELETE CASCADE,
    petugas_id  INTEGER REFERENCES spt_petugas(id) ON DELETE SET NULL,
    nama        TEXT NOT NULL,
    nip         TEXT NOT NULL DEFAULT '',
    pangkat     TEXT NOT NULL DEFAULT '',
    jabatan     TEXT NOT NULL DEFAULT '',
    resign      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_presensi_pegawai_paket ON presensi_pegawai (paket_id);
CREATE TABLE IF NOT EXISTS presensi_tanggal (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pegawai_id  INTEGER NOT NULL REFERENCES presensi_pegawai(id) ON DELETE CASCADE,
    tanggal     TEXT NOT NULL,                        -- YYYY-MM-DD
    sesi        TEXT NOT NULL,                        -- masuk | pulang
    UNIQUE (pegawai_id, tanggal, sesi)
);
CREATE TABLE IF NOT EXISTS presensi_foto (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pegawai_id  INTEGER NOT NULL REFERENCES presensi_pegawai(id) ON DELETE CASCADE,
    tanggal_id  INTEGER REFERENCES presensi_tanggal(id) ON DELETE SET NULL,   -- NULL = belum dipasangkan
    berkas      TEXT NOT NULL,                        -- nama acak di foto/
    nama_asli   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_presensi_foto_pegawai ON presensi_foto (pegawai_id);
CREATE TABLE IF NOT EXISTS presensi_berkas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    paket_id    INTEGER NOT NULL REFERENCES presensi_paket(id) ON DELETE CASCADE,
    jenis       TEXT NOT NULL,                        -- nota | pengantar | keterangan | foto | gabungan
    nama_docx   TEXT,
    nama_pdf    TEXT,
    dibuat      TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (paket_id, jenis)
);

-- Kepegawaian > Absensi OS (pegawai outsourcing). Data BERSAMA semua akun yang diberi fitur ini + Admin (tanpa kolom tim).
-- Berkas di instance/data/absensi_os/<id>/ (folder dihitung dari id, tanpa kolom jalur).
CREATE TABLE IF NOT EXISTS pegawai_os (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    nama    TEXT NOT NULL COLLATE NOCASE UNIQUE,
    bagian  TEXT NOT NULL DEFAULT '',
    uraian  TEXT NOT NULL DEFAULT '',               -- uraian tugas
    jabatan TEXT NOT NULL DEFAULT 'Staf',
    dibuat  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS absensi_os (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id       INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,   -- pembuat
    bulan             TEXT NOT NULL UNIQUE,         -- YYYY-MM: satu rekaman per bulan
    libur             TEXT NOT NULL DEFAULT '[]',   -- JSON tanggal libur/cuti bersama selain Sabtu & Minggu
    nomor             TEXT NOT NULL DEFAULT '',     -- sambungan "800/"
    tanggal           TEXT NOT NULL DEFAULT '',     -- tanggal nota dinas (ISO; kosong = diisi tangan)
    penandatangan_id  INTEGER REFERENCES spt_penandatangan(id) ON DELETE SET NULL,
    penandatangan     TEXT NOT NULL DEFAULT '{}',   -- JSON salinan {jabatan, nama, pangkat, nip}
    pegawai           TEXT NOT NULL DEFAULT '[]',   -- JSON salinan [{id, nama, ikut, sakit, izin, tanpa, keterangan}]
    cuplikan          TEXT NOT NULL DEFAULT '',     -- bulan & nama pegawai (untuk pencarian)
    status            TEXT NOT NULL DEFAULT 'sukses', -- sukses | sebagian (PDF gagal)
    catatan           TEXT,
    perlu_buat        INTEGER NOT NULL DEFAULT 1,   -- 1 = ada perubahan setelah berkas terakhir dibuat
    dibuat            TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah            TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah_oleh       INTEGER
);
CREATE TABLE IF NOT EXISTS absensi_os_berkas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    absensi_id  INTEGER NOT NULL REFERENCES absensi_os(id) ON DELETE CASCADE,
    jenis       TEXT NOT NULL,                      -- nota | daftar | gabungan
    nama_asli   TEXT,                               -- .docx | .xlsx
    nama_pdf    TEXT,
    dibuat      TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (absensi_id, jenis)
);

-- Beranda & sidebar: alat yang disematkan pengguna, dan kapan terakhir halaman alat dibuka (modul_id = id registry)
CREATE TABLE IF NOT EXISTS alat_sematan (
    pengguna_id  INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    modul_id     TEXT NOT NULL,
    dibuat       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (pengguna_id, modul_id)
);
CREATE TABLE IF NOT EXISTS alat_kunjungan (
    pengguna_id  INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    modul_id     TEXT NOT NULL,
    terakhir     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    jumlah       INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (pengguna_id, modul_id)
);

-- Multi akun tahap 4: AKSES TAMBAHAN per akun = akun boleh melihat & mengubah data tim lain pada satu modul
-- data tim (modul = id di akses.MODUL_TIM, tim = kunci peran). Diatur Admin di Pengaturan › Sistem › Pengguna.
CREATE TABLE IF NOT EXISTS akses_tambahan (
    pengguna_id  INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    modul        TEXT NOT NULL,
    tim          TEXT NOT NULL,
    PRIMARY KEY (pengguna_id, modul, tim)
);

-- HAK FITUR per akun (app/fitur.py): alat yang boleh dipakai akun selain Admin (modul = id kartu di registry).
CREATE TABLE IF NOT EXISTS akses_fitur (
    pengguna_id  INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    modul        TEXT NOT NULL,
    PRIMARY KEY (pengguna_id, modul)
);

-- Masukan pengguna (app/masukan/): laporan bug & saran fitur. isian = JSON kolom formulir; catatan = log teknis
-- (laporan bug saja); surel = status email: mati (belum diatur) | antre | terkirim | gagal.
CREATE TABLE IF NOT EXISTS masukan (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    jenis        TEXT NOT NULL,                       -- bug | fitur
    pengguna_id  INTEGER REFERENCES pengguna(id) ON DELETE SET NULL,
    judul        TEXT NOT NULL,
    isian        TEXT NOT NULL DEFAULT '{}',
    catatan      TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'baru',        -- baru | diproses | selesai | ditolak
    balasan      TEXT NOT NULL DEFAULT '',
    surel        TEXT NOT NULL DEFAULT 'mati',
    surel_galat  TEXT,
    dibuat       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diubah_oleh  INTEGER
);
CREATE TABLE IF NOT EXISTS masukan_lampiran (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    masukan_id   INTEGER NOT NULL REFERENCES masukan(id) ON DELETE CASCADE,
    nama_asli    TEXT NOT NULL,
    berkas       TEXT NOT NULL,                       -- nama acak di instance/data/masukan/<masukan_id>/
    ukuran       INTEGER NOT NULL DEFAULT 0
);
-- Notifikasi Admin: baris ada = masukan sudah dibuka akun itu
CREATE TABLE IF NOT EXISTS masukan_dibaca (
    masukan_id   INTEGER NOT NULL REFERENCES masukan(id) ON DELETE CASCADE,
    pengguna_id  INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    PRIMARY KEY (masukan_id, pengguna_id)
);

-- Pengaturan aplikasi sederhana (nama -> nilai), mis. akun Instagram Prokopim.
-- (Jangan menamai kolom "kunci": uji Cadangan memastikan tak ada kunci/sandi cadangan di database.)
CREATE TABLE IF NOT EXISTS pengaturan (
    nama   TEXT PRIMARY KEY,
    nilai  TEXT NOT NULL DEFAULT ''
);
"""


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


# Kolom yang ditambahkan setelah tabelnya pertama kali dibuat. CREATE TABLE IF NOT EXISTS tidak
# menambah kolom ke tabel lama, jadi kolom ini ditambahkan lewat ALTER TABLE bila belum ada.
KOLOM_SUSULAN = {
    "pegawai_os": {"bagian": "TEXT NOT NULL DEFAULT ''", "uraian": "TEXT NOT NULL DEFAULT ''",
                   "jabatan": "TEXT NOT NULL DEFAULT 'Staf'"},
    "presensi_paket": {"foto_per_halaman": "INTEGER NOT NULL DEFAULT 9"},
    "spt_batch": {
        "progres": "INTEGER NOT NULL DEFAULT 0",
        "total_langkah": "INTEGER NOT NULL DEFAULT 0",
        "tahap": "TEXT",
        "jenis": "TEXT NOT NULL DEFAULT 'pecah'",   # pecah = Pemecah SPT | buat = Buat SPT
    },
    "liputan": {
        "tautan_sumber": "TEXT NOT NULL DEFAULT ''",   # tautan berita asli, satu per baris (tidak masuk Word)
        "tim": "TEXT NOT NULL DEFAULT 'admin'",          # tim pemilik data (app/akses.py); data lama = Admin
        "diubah_oleh": "INTEGER",                        # pengguna terakhir yang mengubah (NULL = belum/tidak tercatat)
    },
    "materi_podcast": {
        "tim": "TEXT NOT NULL DEFAULT 'admin'",          # tim pemilik data (app/akses.py); data lama = Admin
        "diubah_oleh": "INTEGER",                        # pengguna terakhir yang mengubah (NULL = belum/tidak tercatat)
    },
    "sumber_cari": {
        "centang_bawaan": "INTEGER NOT NULL DEFAULT 0",   # 1 = chip sumber dicentang bawaan di formulir kegiatan
    },
    "boarding_pass": {
        "maskapai": "TEXT NOT NULL DEFAULT 'Garuda Indonesia'",   # nama maskapai di kalimat pembuka surat
        "diubah_oleh": "INTEGER",                        # pengguna terakhir yang mengubah (NULL = belum/tidak tercatat)
    },
    "spt_petugas": {
        "pangkat": "TEXT NOT NULL DEFAULT ''",   # pangkat/golongan, mis. "Penata (III/c)" (belum dicetak di SPT)
    },
    "spt_buat": {
        # Daftar Hadir Lembur (dokumen kedua dari SPT yang sama, di folder batch SPT)
        "daftar_hadir": "INTEGER NOT NULL DEFAULT 0",   # 1 = daftar hadir ikut dibuat bersama SPT
        "pptk_id": "INTEGER",                            # penandatangan kanan (Pejabat Pelaksana Teknis Kegiatan)
        "pptk": "TEXT NOT NULL DEFAULT '{}'",            # JSON salinan {jabatan, nama, pangkat, nip}
        "hadir_docx": "TEXT",
        "hadir_pdf": "TEXT",
        "diubah_oleh": "INTEGER",                        # pengguna terakhir yang mengubah (NULL = belum/tidak tercatat)
    },
    "pengguna": {
        # Peran = tim (app/peran.py). Akun yang sudah ada sebelum multi-akun (akun pertama) menjadi Admin.
        "peran": "TEXT NOT NULL DEFAULT 'admin'",
        "aktif": "INTEGER NOT NULL DEFAULT 1",               # 0 = dinonaktifkan Admin (tidak bisa masuk)
        "wajib_ganti_sandi": "INTEGER NOT NULL DEFAULT 0",   # 1 = sandi sementara dari Admin; wajib diganti
        "tanggal_lahir": "TEXT",                             # ISO YYYY-MM-DD; diisi pengguna di /akun (boleh kosong)
        "foto_posisi": "TEXT",                               # "x y zoom" letak foto di kartu profil (NULL = bawaan)
        "foto": "TEXT",                                      # nama berkas foto profil di instance/data/profil/ (NULL = belum ada)
    },
    "tokoh": {
        "sebutan": "TEXT NOT NULL DEFAULT ''",   # "Sebutan di SPT", mis. "Wakil Walikota Medan" (kosong = nama)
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
    app.before_request(_jaga_wal_tetap_terbuka)
    with app.app_context():
        db = ambil_db()
        # Mode jurnal WAL tersimpan di berkas database (cukup sekali; aman diulang). Berkas superapp.db-wal dan
        # -shm muncul di sampingnya selama aplikasi berjalan: JANGAN dihapus manual. Cadangan memakai backup API
        # (cadangan/basisdata.py, ~/backup/backup-server.sh) sehingga isi -wal ikut tersalin.
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SKEMA)
        _tambah_kolom_susulan(db)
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
