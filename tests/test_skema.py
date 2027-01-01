"""Uji app/skema.py: skema database bernomor (inti/skema/*.sql) di sisi Python. Padanannya di Go: inti/skema/skema_test.go."""
import shutil
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from app import create_app, skema
from app.cadangan import basisdata

DASAR = ("CREATE TABLE IF NOT EXISTS a (id INTEGER PRIMARY KEY, nama TEXT NOT NULL DEFAULT 'x;y', n INTEGER);\n"
         "CREATE INDEX IF NOT EXISTS a_n ON a (n);\n")


class UjiSkema(unittest.TestCase):
    def setUp(self):
        self.akar = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.akar, True)

    def folder(self, *isi, nomor=(1, 2, 3)):
        f = Path(tempfile.mkdtemp(dir=self.akar))
        for n, x in zip(nomor, isi):
            (f / f"{n:04d}_x.sql").write_text(x, encoding="utf-8")
        return f

    def buka(self, nama="a.db"):
        db = sqlite3.connect(self.akar / nama, timeout=10)
        self.addCleanup(db.close)
        return db

    def test_terapkan(self):
        db = self.buka()
        db.executescript("CREATE TABLE a (id INTEGER PRIMARY KEY, n INTEGER); INSERT INTO a (n) VALUES (7);")     # dari sebelum skema bernomor
        for _ in range(2):
            skema.terapkan(db, self.folder(DASAR))
        self.assertEqual((skema.versi(db), db.execute("SELECT nama, n FROM a").fetchall()), (1, [("x;y", 7)]))
        with self.assertRaises(sqlite3.Error):
            skema.terapkan(db, self.folder(DASAR, "ALTER TABLE a ADD COLUMN warna TEXT;\nUPDATE a SET n = 8;\nSALAH;"))
        self.assertEqual((skema.versi(db), db.execute("SELECT * FROM a").fetchall()), (1, [(1, 7, "x;y")]))         # tidak ada yang tertinggal
        skema.terapkan(db, self.folder(DASAR, "ALTER TABLE a ADD COLUMN warna TEXT;\nUPDATE a SET n = n + 1;"))
        self.assertEqual((skema.versi(db), db.execute("SELECT n, warna FROM a").fetchall()), (2, [(8, None)]))
        with self.assertRaisesRegex(skema.GalatSkema, "lebih baru"):
            skema.terapkan(db, self.folder(DASAR))
        with self.assertRaisesRegex(skema.GalatSkema, "tidak lengkap"):
            skema.terapkan(db, self.folder(DASAR, DASAR, nomor=(1, 3)))

    def test_bersamaan(self):
        f = self.folder(DASAR, "ALTER TABLE a ADD COLUMN warna TEXT;\nINSERT INTO a (n) VALUES (1);")

        def satu(_):
            with closing(sqlite3.connect(self.akar / "b.db", timeout=10)) as db:
                skema.terapkan(db, f)
        with ThreadPoolExecutor(6) as kolam:
            list(kolam.map(satu, range(6)))
        self.assertEqual(self.buka("b.db").execute("SELECT COUNT(*) FROM a").fetchall(), [(1,)])

    def test_cadangan_lama_baru_dan_tidak_lengkap(self):
        create_app({"TESTING": True}, instance_path=str(self.akar))
        db = self.buka("superapp.db")
        self.assertEqual(skema.versi(db), skema.versi_terbaru())
        basisdata.validasi_db(self.akar / "superapp.db")                            # skema saat ini
        db.executescript("DROP TABLE pegawai_os; ALTER TABLE liputan DROP COLUMN diubah_oleh;")
        with self.assertRaises(basisdata.GalatBasisData):                          # mengaku terbaru tetapi kurang: tidak akan ada yang melengkapi
            basisdata.validasi_db(self.akar / "superapp.db")
        db.execute("DROP TABLE perangkat")
        db.execute("PRAGMA user_version = 0")
        basisdata.validasi_db(self.akar / "superapp.db")                            # cadangan dari versi aplikasi sebelum skema bernomor
        skema.terapkan(db)
        basisdata.validasi_db(self.akar / "superapp.db")
        db.execute("PRAGMA user_version = 99")
        with self.assertRaisesRegex(basisdata.GalatBasisData, "lebih baru"):
            basisdata.validasi_db(self.akar / "superapp.db")


if __name__ == "__main__":
    unittest.main()
