-- Aplikasi ponsel: satu baris = satu perangkat yang sudah masuk. Token aslinya hanya ada di ponsel; di sini hanya SHA-256-nya.
CREATE TABLE perangkat (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    pengguna_id      INTEGER NOT NULL REFERENCES pengguna(id) ON DELETE CASCADE,
    nama             TEXT NOT NULL,              -- dikirim aplikasi ponsel, mis. "Samsung A54"
    akses_hash       TEXT NOT NULL UNIQUE,       -- token akses (berumur pendek)
    akses_sampai     INTEGER NOT NULL,           -- detik Unix
    penyegar_hash    TEXT NOT NULL UNIQUE,       -- token penyegar, ditukar setiap kali dipakai
    penyegar_sampai  INTEGER NOT NULL,
    penyegar_lama    TEXT NOT NULL DEFAULT '',   -- token penyegar sebelumnya: bila dipakai lagi, perangkat ini dikeluarkan
    disegarkan       INTEGER NOT NULL,
    sandi_sidik      TEXT NOT NULL,              -- sidik sandi_hash saat masuk: sandi diganti dengan cara apa pun = token mati
    dibuat           TEXT NOT NULL,
    terakhir_dipakai TEXT NOT NULL
);
CREATE INDEX idx_perangkat_pengguna ON perangkat(pengguna_id);
