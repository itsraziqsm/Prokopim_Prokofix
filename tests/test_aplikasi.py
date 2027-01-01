"""Uji otomatis aplikasi (memakai unittest bawaan Python, tanpa paket tambahan).

Jalankan dari folder proyek:
    python -m unittest -v

Setiap uji memakai folder data sementara, jadi database asli di instance/ tidak tersentuh.
"""
import os
import re
import shutil
import sqlite3
import tempfile
import unittest
from unittest import mock
from contextlib import closing
from pathlib import Path

from app import create_app
from app import log_proses
from app.db import ambil_db
from app.fitur import semua_id
from tests import matikan

SANDI = "rahasia123"
SEMUA_FITUR = semua_id()


def beri_semua_fitur(db, nama):
    """Akun selain Admin tidak punya fitur sampai diberi (app/fitur.py); uji fitur lain memerlukan semuanya."""
    db.executemany("INSERT OR IGNORE INTO akses_fitur (pengguna_id, modul) SELECT id, ? FROM pengguna WHERE nama_pengguna = ?",
                   [(m, nama) for m in SEMUA_FITUR])


def jadikan_pengguna_biasa(app, nama="budi", tim="dokpim"):
    """Akun pertama = Admin (melihat semua). Uji "milik pengguna lain" memakai pengguna BIASA: ubah peran, dan
    pindahkan data tim (Lembur, Materi) yang sudah ada ke tim yang sama agar tetap terlihat seperti sebelumnya."""
    with closing(sqlite3.connect(f"{app.instance_path}/superapp.db")) as db:
        db.execute("UPDATE pengguna SET peran = ? WHERE nama_pengguna = ?", (tim, nama))
        db.execute("UPDATE liputan SET tim = ?", (tim,))
        db.execute("UPDATE materi_podcast SET tim = ?", (tim,))
        beri_semua_fitur(db, nama)
        db.commit()


class DasarUji(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.app = create_app({"TESTING": True}, instance_path=self.folder)
        self.klien = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    # ---- bantuan ----
    def token(self, klien, url):
        html = klien.get(url).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def buat_akun(self):
        return self.klien.post("/siapkan", data={
            "csrf_token": self.token(self.klien, "/siapkan"), "nama_lengkap": "Budi Santoso",
            "nama_pengguna": "budi", "sandi": SANDI, "konfirmasi": SANDI})

    def masuk(self, klien, sandi=SANDI, nama="budi", **lain):
        return klien.post("/masuk", data={"csrf_token": self.token(klien, "/masuk"),
                                          "nama_pengguna": nama, "sandi": sandi, **lain})

    def keluar(self, klien):
        return klien.post("/keluar", data={"csrf_token": self.token(klien, "/akun")})

    def jadikan_pengguna_biasa(self, nama="budi", tim="dokpim"):
        jadikan_pengguna_biasa(self.app, nama, tim)

    def log_db(self):
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as db:
            return db.execute("SELECT aksi, status FROM log_proses ORDER BY id").fetchall()


class UjiPenyiapan(DasarUji):
    def test_tanpa_akun_diarahkan_ke_siapkan(self):
        for url in ("/", "/alat", "/log", "/spt"):
            self.assertIn("/siapkan", self.klien.get(url).location)

    def test_csrf_salah_ditolak(self):
        r = self.klien.post("/siapkan", data={"csrf_token": "salah", "nama_lengkap": "A",
                                              "nama_pengguna": "a", "sandi": SANDI, "konfirmasi": SANDI})
        self.assertEqual(r.status_code, 400)

    def test_sandi_pendek_ditolak(self):
        r = self.klien.post("/siapkan", data={"csrf_token": self.token(self.klien, "/siapkan"),
                                              "nama_lengkap": "A", "nama_pengguna": "a",
                                              "sandi": "pendek", "konfirmasi": "pendek"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("minimal 8", r.get_data(as_text=True))

    def test_buat_akun_langsung_masuk_dan_siapkan_tertutup(self):
        self.assertTrue(self.buat_akun().location.endswith("/"))
        self.assertIn("Budi", self.klien.get("/").get_data(as_text=True))
        self.assertIn("/masuk", self.klien.get("/siapkan").location)

    def test_sandi_tersimpan_sebagai_hash(self):
        self.buat_akun()
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as db:
            h = db.execute("SELECT sandi_hash FROM pengguna").fetchone()[0]
        self.assertTrue(h.startswith("scrypt:"))
        self.assertNotIn(SANDI, h)


class UjiModeDatabase(DasarUji):
    def test_wal_dan_synchronous_normal(self):
        with self.app.app_context():
            from app.db import ambil_db
            db = ambil_db()
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(db.execute("PRAGMA synchronous").fetchone()[0], 1)   # 1 = NORMAL

    def test_penjaga_wal_hanya_di_mode_server(self):
        from app import db as modul_db
        jalur = self.app.config["DATABASE"]
        self.buat_akun()
        self.klien.get("/akun")                                     # halaman yang dikerjakan Python
        self.assertNotIn(jalur, modul_db._penjaga)                 # TESTING: tanpa penjaga
        self.app.testing = False
        try:
            self.klien.get("/akun")
            self.klien.get("/akun")
            self.assertIn(jalur, modul_db._penjaga)                # dibuka sekali saat request pertama
            self.assertTrue(os.path.exists(jalur + "-wal"))         # -wal tidak dihapus di antara request
        finally:
            self.app.testing = True
            modul_db.tutup_penjaga(jalur)
        self.assertNotIn(jalur, modul_db._penjaga)


class UjiMasuk(DasarUji):
    def setUp(self):
        super().setUp()
        self.buat_akun()
        self.keluar(self.klien)

    def test_halaman_dilindungi_dengan_next(self):
        self.assertIn("/masuk?next=/log", self.klien.get("/log").location)

    def test_sandi_salah(self):
        r = self.masuk(self.klien, sandi="salahsalah")
        self.assertEqual(r.status_code, 401)
        self.assertIn("Nama pengguna atau kata sandi salah", r.get_data(as_text=True))
        self.assertIn(("Percobaan masuk gagal (kata sandi salah)", "gagal"), self.log_db())

    def test_masuk_tidak_peka_huruf_besar_dan_kembali_ke_next(self):
        r = self.masuk(self.klien, nama="BUDI", next="/log")
        self.assertTrue(r.location.endswith("/log"))

    def test_open_redirect_diblokir(self):
        r = self.masuk(self.klien, next="//contoh-jahat.com")
        self.assertNotIn("contoh-jahat", r.location)

    def test_ganti_sandi_mengeluarkan_sesi_lain(self):
        self.masuk(self.klien)
        lain = self.app.test_client()
        self.masuk(lain)
        r = self.klien.post("/akun", data={"csrf_token": self.token(self.klien, "/akun"),
                                           "sandi_lama": SANDI, "sandi_baru": "barubaru1", "konfirmasi": "barubaru1"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.klien.get("/").status_code, 200)   # sesi ini tetap masuk
        self.assertEqual(lain.get("/").status_code, 302)         # sesi lain keluar
        self.assertIn(("Kata sandi diganti", "sukses"), self.log_db())

    def test_ganti_sandi_dengan_sandi_lama_salah(self):
        self.masuk(self.klien)
        r = self.klien.post("/akun", data={"csrf_token": self.token(self.klien, "/akun"),
                                           "sandi_lama": "keliru", "sandi_baru": "barubaru1", "konfirmasi": "barubaru1"})
        self.assertEqual(r.status_code, 400)


class UjiTampilSandi(DasarUji):
    """Setiap isian kata sandi punya tombol tampilkan/sembunyikan (makro field + app.js bagian 19)."""

    def test_halaman_masuk_dan_siapkan_punya_tombol_mata(self):
        html = self.klien.get("/siapkan").get_data(as_text=True)
        for nama in ("sandi", "konfirmasi"):
            self.assertRegex(html, rf'<button type="button" hidden data-tampil-sandi="f-{nama}" aria-controls="f-{nama}"')

    def test_tidak_ada_isian_sandi_di_luar_makro(self):
        # isian sandi wajib lewat makro field agar tombol mata selalu ada
        akar = Path(__file__).resolve().parent.parent / "app" / "templates"
        for berkas in akar.rglob("*.html"):
            if berkas.name == "ui.html":
                continue
            self.assertNotIn('type="password"', berkas.read_text(encoding="utf-8"), berkas.name)


class UjiHalaman(DasarUji):
    def setUp(self):
        super().setUp()
        self.buat_akun()

    def test_halaman_utama_terbuka(self):
        for url in ("/", "/alat", "/log", "/pengaturan", "/akun", "/spt", "/liputan", "/liputan/baru"):
            self.assertEqual(self.klien.get(url).status_code, 200, url)

    def test_modul_siap_dialihkan_ke_halamannya(self):
        r = self.klien.get("/modul/pemecah_spt")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.location.endswith("/spt"))

    def test_kepegawaian_presensi_mandiri(self):
        alat = self.klien.get("/alat").get_data(as_text=True)
        self.assertIn('id="kepegawaian"', alat)                                  # judul kelompok
        self.assertIn('href="/kepegawaian/presensi"', alat)

    def test_modul_dalam_pengembangan(self):
        """Modul berstatus "pengembangan" tetap punya halaman; rencana kosong -> tanpa judul kosong."""
        from app.modules_registry import MODUL
        modul = next(m for m in MODUL if m["id"] == "presensi_mandiri")
        with mock.patch.dict(modul, status="pengembangan", url=None, rencana=[]):
            matikan(self.app)                                       # daftar modul dibaca Go saat dinyalakan
            r = self.klien.get("/modul/presensi_mandiri")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Dalam pengembangan", r.get_data(as_text=True))
        self.assertNotIn("Rencana fitur", r.get_data(as_text=True))

    def test_modul_tidak_ada_404(self):
        r = self.klien.get("/modul/tidak-ada")
        self.assertEqual(r.status_code, 404)
        self.assertIn("Halaman tidak ditemukan", r.get_data(as_text=True))

    def test_log_tabel_dan_lokasi_terakhir(self):
        with self.app.test_request_context():
            log_proses.catat("pemecah_spt", "Memecah 3 SPT", lokasi=self.folder, pengguna_id=1)
        html = self.klien.get("/log").get_data(as_text=True)
        self.assertIn("<table", html)
        self.assertIn("Memecah 3 SPT", html)
        self.assertIn("Terakhir", html)

    def test_buka_lokasi_log_tidak_ada_404(self):
        r = self.klien.post("/log/99999/buka", data={"csrf_token": self.token(self.klien, "/akun")})
        self.assertEqual(r.status_code, 404)

    def test_paginasi_log(self):
        with self.app.test_request_context():
            for i in range(30):
                log_proses.catat("sistem", f"Proses uji {i}", pengguna_id=1)
        self.assertIn("Halaman 2 dari", self.klien.get("/log?hal=2").get_data(as_text=True))

    def test_status_tidak_sah_ditolak(self):
        with self.app.test_request_context(), self.assertRaises(ValueError):
            log_proses.catat("sistem", "x", status="proses", pengguna_id=1)

    def test_menu_bawaan_tertutup_dan_tombol_di_atas_pemisah(self):
        html = self.klien.get("/").get_data(as_text=True)
        self.assertIn('sb === "lebar" ? "lebar" : "ringkas"', html)
        tombol = html.index('id="tombol-sidebar"')
        self.assertLess(html.index('aria-label="Navigasi utama"'), tombol)       # di dalam nav samping
        self.assertLess(tombol, html.index('href="/pengaturan"'))               # tepat sebelum bagian bawah

    def test_lencana_hanya_pada_modul_yang_belum_siap(self):
        from app.modules_registry import anak_dari, semua_modul
        kartu = [m for m in semua_modul() if not anak_dari(m["id"])]
        html = self.klien.get("/alat").get_data(as_text=True)
        self.assertIn("Pemecah SPT", html)
        self.assertNotIn("lencana-siap", html)                                   # modul siap tanpa lencana
        self.assertEqual(html.count("lencana-pengembangan"),
                         sum(m["status"] == "pengembangan" for m in kartu))

    def test_sidebar_profil_menu_dan_pengaturan(self):
        html = self.klien.get("/").get_data(as_text=True)
        self.assertIn('aria-label="Profil ', html)                                    # profil -> /akun
        self.assertIn('href="/akun"', html)
        for url, label in (("/", "Beranda"), ("/alat", "Alat"), ("/arsip", "Arsip"), ("/panduan", "Panduan")):
            self.assertIn(f'href="{url}" title="{label}"', html)
        self.assertRegex(html, r'href="/" title="Beranda" aria-current="page"')
        self.assertNotRegex(html, r'href="/alat" title="Alat" aria-current="page"')
        # Log & Cadangan tidak lagi di sidebar; ada sebagai kartu di Pengaturan
        self.assertNotIn('title="Log"', html)
        self.assertNotIn('title="Cadangan"', html)
        peng = self.klien.get("/pengaturan?tab=sistem").get_data(as_text=True)
        self.assertIn('href="/log"', peng)
        self.assertIn('href="/cadangan"', peng)
        log = self.klien.get("/log").get_data(as_text=True)
        self.assertRegex(log, r'href="/pengaturan" title="Pengaturan" aria-current="page"')
        html = self.klien.get("/liputan").get_data(as_text=True)
        self.assertRegex(html, r'href="/alat" title="Alat" aria-current="page"')

    def test_beranda_tanpa_ringkasan_lama(self):
        html = self.klien.get("/").get_data(as_text=True)
        for teks in ("Favorit", "Terakhir dipakai", "Histori berkas"):
            self.assertIn(teks, html)
        self.assertNotIn("Lembur terakhir diubah", html)


class UjiTombolProgres(unittest.TestCase):
    """Setiap tombol ekspor/proses (sekarang & yang akan datang) wajib data-tombol-progres:
    tombol berubah menjadi bilah progres dan kiriman ganda ditolak (app.js bagian 5)."""
    # Dicocokkan pada NAMA FUNGSI rute (setelah titik), mis. 'materi_podcast.ekspor', 'gabung_dokumen.gabungkan'
    POLA_RUTE = r"url_for\('(?:\w+\.)?\w*(ekspor|proses|analisis|gabungkan)\w*'"

    def test_semua_tombol_ekspor_memakai_tombol_progres(self):
        from pathlib import Path
        diperiksa = 0
        for berkas in Path("app/templates").rglob("*.html"):
            html = berkas.read_text(encoding="utf-8")
            # a) formulir yang mengirim ke rute ekspor/proses: tombol kirimnya wajib bertombol progres
            for m in re.finditer(r'<form[^>]*action="\{\{ ' + self.POLA_RUTE + r'.*?</form>', html, re.S):
                diperiksa += 1
                self.assertIn("data-tombol-progres", m.group(0), f"{berkas}: {m.group(0)[:120]}")
            # b) tombol dengan formaction ke rute ekspor/proses
            for m in re.finditer(r'<button[^>]*formaction="\{\{ ' + self.POLA_RUTE + r'[^>]*>', html, re.S):
                diperiksa += 1
                self.assertIn("data-tombol-progres", m.group(0), f"{berkas}: {m.group(0)[:120]}")
        self.assertGreaterEqual(diperiksa, 5)   # SPT analisis & proses, Word liputan, Word materi, Gabungkan PDF


class UjiFilter(DasarUji):
    def test_jalur_aman_dan_bisa_dipatah(self):
        f = self.app.jinja_env.filters["jalur"]
        self.assertEqual(str(f(r"D:\Arsip\a.docx")), r"D:\<wbr>Arsip\<wbr>a.docx")
        self.assertIn("&lt;script&gt;", str(f("<script>")))


if __name__ == "__main__":
    unittest.main()
