"""Uji progres tombol (app/progres.py): persen per tahap, kepemilikan token, titipan pengalihan/halaman, dan templat."""
import io
import re
import unittest
from pathlib import Path
from unittest import mock

from app import progres
from tests.test_aplikasi import DasarUji

TOKEN = "a" * 32


class UjiPersen(unittest.TestCase):
    def setUp(self):
        self.jam = 0.0
        p = mock.patch.object(progres.time, "monotonic", lambda: self.jam)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(progres._lama.clear)
        progres._lama.clear()
        self.c = progres._Catatan(1, "uji")
        p = mock.patch.object(progres, "_kini", lambda: self.c)
        p.start()
        self.addCleanup(p.stop)

    def test_langkah_sungguhan_dan_rayapan_tidak_melewati_batas(self):
        progres.tahap("A", 20)
        self.assertEqual(self.c.persen(), 0)
        self.jam = 1000
        self.assertGreater(self.c.persen(), 15)
        self.assertLess(self.c.persen(), 20)
        progres.tahap("B", 80, 3)
        self.assertEqual(self.c.persen(), 20)
        progres.maju(1)
        self.assertEqual(self.c.persen(), 40)
        progres.maju(1)                               # angka yang sama diabaikan
        self.assertEqual(self.c.persen(), 40)
        progres.maju(3)
        self.assertEqual(self.c.persen(), 80)
        self.c.selesai = True
        self.assertEqual(self.c.persen(), 100)

    def test_rayapan_memakai_lama_sebelumnya(self):
        progres.tahap("PDF", 100)
        self.jam = 10
        progres.tahap("Akhir", 100)                   # tahap PDF tadi 10 detik
        self.c = progres._Catatan(1, "uji")
        progres.tahap("PDF", 100)
        self.assertEqual(progres._lama[("uji", "PDF")], 10)
        self.jam = 15
        self.assertAlmostEqual(self.c.persen(), 55, delta=3)

    def test_tiap(self):
        nilai = [(x, self.c.persen()) for x in progres.tiap("ab", "Z", 50)]
        self.assertEqual(nilai, [("a", 0), ("b", 25)])
        self.assertEqual(self.c.persen(), 50)
        self.assertEqual(list(progres.tiap([], "Kosong", 90)), [])
        self.assertEqual(self.c.tahap, "Z")           # daftar kosong tidak menampilkan tahap


class UjiRute(DasarUji):
    def setUp(self):
        super().setUp()
        progres._catatan.clear()
        self.buat_akun()

    def post(self, url, data):
        return self.klien.post(url, data={"csrf_token": self.token(self.klien, "/akun"), **data})

    def test_di_luar_permintaan_tidak_berpengaruh(self):
        progres.tahap("x", 10)
        progres.maju(1)

    def test_formulir_biasa_tetap_dialihkan_dan_status_selesai(self):
        r = self.post("/utilitas/gabung/unggah", {"_progres": TOKEN})
        self.assertEqual(r.status_code, 302)
        s = self.klien.get(f"/progres/{TOKEN}")
        self.assertEqual(s.get_json()["selesai"], True)
        self.assertEqual(s.get_json()["persen"], 100)
        self.assertEqual(s.headers["Cache-Control"], "no-store")

    def test_token_tak_dikenal_dan_tak_sah(self):
        self.assertIsNone(self.klien.get("/progres/" + "b" * 32).get_json()["persen"])
        self.klien.get("/akun", headers={"X-Progres": "<x>"})
        self.assertEqual(progres._catatan, {})

    def test_pengalihan_dititipkan_dan_flash_tidak_hilang(self):
        r = self.klien.post("/utilitas/gabung/unggah", headers={"X-Progres": TOKEN}, content_type="multipart/form-data",
                            data={"csrf_token": self.token(self.klien, "/akun"), "berkas": (io.BytesIO(b"bukan pdf"), "a.pdf")})
        self.assertEqual((r.status_code, r.get_json()), (200, {"lanjut": f"/progres/{TOKEN}/lanjut"}))
        self.assertNotIn("Location", r.headers)
        r = self.klien.get(f"/progres/{TOKEN}/lanjut", follow_redirects=True)
        self.assertIn("Ditolak", r.get_data(as_text=True))
        self.assertEqual(self.klien.get(f"/progres/{TOKEN}/lanjut").status_code, 404)      # sekali pakai

    def test_halaman_galat_dititipkan_beserta_csp(self):
        r = self.klien.get("/tidak-ada", headers={"X-Progres": TOKEN})
        self.assertIn("lanjut", r.get_json())
        r = self.klien.get(f"/progres/{TOKEN}/lanjut")
        self.assertEqual(r.status_code, 404)
        isi = r.get_data(as_text=True)
        self.assertIn("Halaman tidak ditemukan", isi)
        self.assertIn(f"'nonce-{re.search(r'nonce=.([^\"]+).', isi).group(1)}'", r.headers["Content-Security-Policy"])
        self.assertEqual(len(r.headers.getlist("Content-Security-Policy")), 1)

    def test_hanya_pemilik(self):
        self.klien.get("/tidak-ada", headers={"X-Progres": TOKEN})
        progres._catatan[TOKEN].pengguna_id = 999
        self.assertIsNone(self.klien.get(f"/progres/{TOKEN}").get_json()["persen"])
        self.assertEqual(self.klien.get(f"/progres/{TOKEN}/lanjut").status_code, 404)
        # Token yang sudah dipakai tidak bisa ditimpa permintaan lain
        r = self.klien.get("/tidak-ada", headers={"X-Progres": TOKEN})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(progres._catatan[TOKEN].pengguna_id, 999)

    def test_unduhan_diteruskan_dan_wajib_masuk(self):
        r = self.klien.get("/pengaturan/petugas/templat.xlsx", headers={"X-Progres": TOKEN})
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertTrue(int(r.headers["Content-Length"]) > 0)
        self.assertEqual(self.app.test_client().get(f"/progres/{TOKEN}").status_code, 302)

    def test_catatan_lama_dibuang(self):
        self.klien.get("/akun", headers={"X-Progres": TOKEN})
        progres._catatan[TOKEN].dibuat -= progres.UMUR_DETIK + 1
        self.klien.get("/akun", headers={"X-Progres": "b" * 32})
        self.assertEqual(list(progres._catatan), ["b" * 32])


class UjiTemplat(unittest.TestCase):
    def test_semua_tautan_unduh_bertanda(self):
        """Setiap tautan ke rute unduh (sekarang & yang akan datang) wajib data-unduh agar tombolnya menjadi bilah progres."""
        n = 0
        for f in Path("app/templates").rglob("*.html"):
            for a in re.findall(r"<a [^>]*href=\"\{\{ (?:url_for\('\w+\.(?:unduh\w*|paket)'|b\.url_(?:word|pdf) )[^>]*>",
                                f.read_text(encoding="utf-8")):
                n += 1
                self.assertIn("data-unduh", a, f"{f}: {a[:120]}")
        self.assertGreaterEqual(n, 30)


if __name__ == "__main__":
    unittest.main()
