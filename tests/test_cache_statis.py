"""Uji tanda versi & cache panjang berkas statis (agar pindah halaman tidak menanyakan ulang CSS/JS ke server)."""
import gzip
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_aplikasi import DasarUji


class UjiCacheStatis(DasarUji):
    def alamat(self, html, berkas):
        cocok = re.search(r'/static/' + re.escape(berkas) + r'\?v=([0-9a-f]{10})"', html)
        self.assertIsNotNone(cocok, berkas)
        return cocok.group(1)

    def test_halaman_memakai_alamat_bertanda_versi(self):
        self.buat_akun()
        html = self.klien.get("/").get_data(as_text=True)
        for berkas in ("css/app.css", "js/lenis.min.js", "js/app.js", "img/favicon.png"):
            self.alamat(html, berkas)

    def test_alamat_bertanda_versi_dicache_setahun(self):
        self.buat_akun()
        v = self.alamat(self.klien.get("/").get_data(as_text=True), "css/app.css")
        r = self.klien.get(f"/static/css/app.css?v={v}")
        self.assertEqual(r.status_code, 200)
        self.assertIn("max-age=31536000", r.headers["Cache-Control"])
        self.assertIn("public", r.headers["Cache-Control"])
        r.close()

    def test_css_js_dan_halaman_dipadatkan_selain_itu_tidak(self):
        """Halaman dari Go (/) dan dari Python (/akun); JSON dan gambar apa adanya; tanpa Accept-Encoding tidak berubah."""
        self.buat_akun()
        self.klien.get("/")                                     # notifikasi setelah masuk hanya tampil sekali
        minta = {"Accept-Encoding": "gzip, deflate, br"}
        for alamat in ("/", "/akun", "/tidak-ada", "/static/js/app.js", "/static/css/app.css"):
            polos, padat = self.klien.get(alamat), self.klien.get(alamat, headers=minta)
            self.assertNotIn("Content-Encoding", polos.headers, alamat)
            self.assertEqual(padat.headers.get("Content-Encoding"), "gzip", alamat)
            self.assertEqual(padat.status_code, polos.status_code)
            self.assertIn("Accept-Encoding", padat.headers.get("Vary", ""))
            self.assertLess(len(padat.data), len(polos.data) / 2)
            samakan = lambda b: re.sub(rb'nonce="[^"]*"', b"", b)
            self.assertEqual(samakan(gzip.decompress(padat.data)), samakan(polos.data), alamat)
        for alamat in ("/cari/saran?q=berita", "/static/img/logo.png"):
            self.assertNotIn("Content-Encoding", self.klien.get(alamat, headers=minta).headers, alamat)

    def test_tanpa_versi_atau_versi_lama_tetap_ditanya_ulang(self):
        for alamat in ("/static/css/app.css", "/static/css/app.css?v=0000000000"):
            r = self.klien.get(alamat)
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("max-age=31536000", r.headers.get("Cache-Control", ""))
            r.close()

    def test_versi_berubah_bila_isi_berkas_berubah(self):
        """Build CSS baru -> alamat baru, jadi browser tidak memakai salinan lama."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        statis = os.path.join(folder, "static")
        os.makedirs(os.path.join(statis, "css"))
        jalur = os.path.join(statis, "css", "uji.css")
        with open(jalur, "w") as f:
            f.write("a{}")
        self.app.static_folder = statis
        with self.app.test_request_context("/"):
            from flask import url_for
            pertama = url_for("static", filename="css/uji.css")
            with open(jalur, "w") as f:
                f.write("a{color:red}")
            os.utime(jalur, ns=(1, 1))      # waktu ubah pasti berbeda
            kedua = url_for("static", filename="css/uji.css")
        self.assertNotEqual(pertama, kedua)
        self.assertRegex(kedua, r"\?v=[0-9a-f]{10}$")


class UjiTransisiHalaman(unittest.TestCase):
    """Transisi antarhalaman = View Transitions CSS; sidebar diam, mati saat reduced-motion."""

    def test_css_transisi(self):
        css = (Path(__file__).resolve().parent.parent / "app" / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("@view-transition{navigation:auto}", css)
        self.assertRegex(css, r"prefers-reduced-motion:\s*reduce\)\{[^@]*@view-transition\{navigation:none\}")
        self.assertIn("view-transition-name:sidebar", css)
        self.assertIn("view-transition-name:nav-ponsel", css)
