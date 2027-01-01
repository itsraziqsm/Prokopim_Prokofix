"""Skema database. Pemiliknya program inti Go: berkasnya di inti/skema/, diterapkan Go SEBELUM Python dinyalakan.

python run.py, perintah terminal, dan uji berjalan tanpa Go, jadi modul ini membaca berkas yang SAMA dan menerapkannya dengan
aturan yang sama (inti/skema/skema.go). Di belakang Go versinya sudah terbaru, sehingga tidak ada yang dikerjakan.

Mengubah skema = menambah berkas inti/skema/<nomor>_<nama>.sql, lalu membuat ulang kode tabel Go (inti/alat/tabel).
Versi yang sudah diterapkan dicatat SQLite sendiri di dalam berkas database: PRAGMA user_version.
"""
import sqlite3
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "inti" / "skema"


class GalatSkema(RuntimeError):
    """Skema tidak bisa diterapkan; database tidak berubah."""


def daftar(folder=FOLDER):
    """[jalur berkas] urut nomor; wajib 1, 2, 3, ... tanpa yang terlewat."""
    berkas = sorted(Path(folder).glob("[0-9]*.sql"))
    if not berkas or [b.name[:5] for b in berkas] != [f"{n:04d}_" for n in range(1, len(berkas) + 1)]:
        raise GalatSkema(f"Berkas skema di {folder} tidak lengkap.")
    return berkas


def versi_terbaru():
    return len(daftar())


def versi(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def _pernyataan(berkas):
    """Satu per satu, karena executescript() menyimpan (commit) lebih dulu."""
    kumpul = ""
    for baris in berkas.read_text(encoding="utf-8").splitlines(keepends=True):
        kumpul += baris
        if sqlite3.complete_statement(kumpul):
            yield kumpul
            kumpul = ""


def _kolom(db, tabel):
    return {b[1]: b for b in db.execute(f"PRAGMA table_info({tabel})")}


def _lengkapi(db, dasar):
    """Database dari sebelum skema bernomor: kolom yang belum ada ditambahkan (CREATE TABLE IF NOT EXISTS tidak melakukannya)."""
    acuan = sqlite3.connect(":memory:")
    try:
        acuan.executescript(dasar.read_text(encoding="utf-8"))
        for (tabel,) in acuan.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'").fetchall():
            ada = _kolom(db, tabel)
            for nama, (_, _, tipe, wajib, bawaan, _) in _kolom(acuan, tabel).items():
                if nama not in ada:
                    db.execute(f"ALTER TABLE {tabel} ADD COLUMN {nama} {tipe}" + (" NOT NULL" if wajib else "")
                               + (f" DEFAULT {bawaan}" if bawaan is not None else ""))
    finally:
        acuan.close()


def terapkan(db, folder=FOLDER):
    """Terapkan berkas yang belum pernah diterapkan, masing-masing dalam satu transaksi. Aman diulang dan aman bila dua proses
    memulainya bersamaan."""
    berkas = daftar(folder)
    while (kini := versi(db)) != len(berkas):
        if kini > len(berkas):
            raise GalatSkema("Database ini dipakai versi aplikasi yang lebih baru. Perbarui aplikasinya lebih dulu.")
        db.execute("BEGIN IMMEDIATE")
        try:
            if versi(db) == kini:                       # proses lain bisa mendahului saat menunggu giliran
                for p in _pernyataan(berkas[kini]):
                    db.execute(p)
                if kini == 0:
                    _lengkapi(db, berkas[0])
                db.execute(f"PRAGMA user_version = {kini + 1}")
            db.commit()
        except BaseException:
            db.rollback()
            raise
