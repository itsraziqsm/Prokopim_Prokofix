"""Uji program inti Go (folder inti/) bersama aplikasi Python di belakangnya. Uji yang memakai program Go dilewati bila
Go tidak terpasang; kesamaan jawaban semua halaman diperiksa terpisah oleh alat_dev/pembanding."""
import http.client
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from app import create_app, keamanan

AKAR = Path(__file__).resolve().parents[1]
GO = shutil.which("go") or shutil.which("go", path="/usr/local/go/bin")


class UjiPintu(unittest.TestCase):
    """Sisi Python: app/di_belakang.py."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        with mock.patch.dict(os.environ, {"SUPERAPP_KUNCI_INTI": "kunci-uji"}):
            self.app = create_app({"TESTING": True}, instance_path=folder)
            self.assertNotIn("SUPERAPP_KUNCI_INTI", os.environ)         # tidak diwariskan ke Word/LibreOffice
        self.klien = self.app.test_client()

    def test_tanpa_kunci_ditolak(self):
        for h in ({}, {"X-Inti-Kunci": "salah"}, {"X-Inti-Kunci": "kunci-ujì"}):
            for url in ("/masuk", "/static/css/app.css", "/__inti/siap"):
                self.assertEqual(self.klien.get(url, headers=h).status_code, 403)

    def test_dengan_kunci_dilayani(self):
        h = {"X-Inti-Kunci": "kunci-uji"}
        self.assertEqual(self.klien.get("/__inti/siap", headers=h).status_code, 204)
        self.assertEqual(self.klien.get("/siapkan", headers=h).status_code, 200)

    def test_alamat_pengirim_asli(self):
        """Pembatas percobaan masuk memakai alamat yang dilihat Go, dan header proxy tetap hanya dipercaya dari komputer ini."""
        terlihat = []
        self.app.before_request_funcs.setdefault(None, []).insert(0, lambda: terlihat.append(keamanan.ip_klien()))
        self.app.config["PERCAYA_PROXY"] = True
        for alamat in ("127.0.0.1", "198.51.100.7"):
            self.klien.get("/siapkan", headers={"X-Inti-Kunci": "kunci-uji", "X-Inti-Alamat": alamat, "CF-Connecting-IP": "203.0.113.9"})
        self.assertEqual(terlihat, ["203.0.113.9", "198.51.100.7"])

    def test_tanpa_go_tidak_berubah(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        app = create_app({"TESTING": True}, instance_path=folder)
        self.assertEqual(app.test_client().get("/siapkan").status_code, 200)
        self.assertEqual(app.test_client().get("/__inti/siap").status_code, 302)        # alamat biasa: dialihkan seperti lainnya


@unittest.skipUnless(GO, "Go tidak terpasang")
class UjiProgramInti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        cls.program = str(Path(cls.folder, "prokopim" + (".exe" if os.name == "nt" else "")))
        subprocess.run([GO, "-C", str(AKAR / "inti"), "build", "-o", cls.program, "."], check=True)

    def nyalakan(self, *argumen):
        instance = tempfile.mkdtemp(dir=self.folder)
        catatan = open(Path(instance, "keluaran.txt"), "w+", encoding="utf-8")
        self.addCleanup(catatan.close)
        p = subprocess.Popen([self.program, "-akar", str(AKAR), "-python", sys.executable, "-instance", instance, *argumen],
                             stdout=catatan, stderr=subprocess.STDOUT)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)

        def keluaran():
            return Path(catatan.name).read_text(encoding="utf-8")
        self.tunggu(lambda: "berjalan di" in keluaran() or p.poll() is not None)
        m = re.search(r"http://127\.0\.0\.1:(\d+)", keluaran())
        self.assertTrue(m, keluaran())
        return p, int(m[1]), keluaran

    def tunggu(self, syarat, detik=20):
        batas = time.monotonic() + detik
        while not (hasil := syarat()):
            self.assertLess(time.monotonic(), batas, "terlalu lama")
            time.sleep(0.05)
        return hasil

    @staticmethod
    def buka(port, url="/masuk"):
        s = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        s.request("GET", url)
        r = s.getresponse()
        isi = r.status, r.read()
        s.close()
        return isi

    @staticmethod
    def proses_python(induk):
        """Id proses Python milik program itu (hanya Linux: dibaca dari /proc)."""
        hasil = []
        for f in Path("/proc").glob("[0-9]*/stat"):
            try:
                if int(f.read_text().rsplit(")", 1)[1].split()[1]) == induk:
                    hasil.append(int(f.parent.name))
            except (OSError, IndexError):
                pass
        return hasil

    def test_uji_go(self):
        r = subprocess.run([GO, "-C", str(AKAR / "inti"), "test", "./..."], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_bisa_dibangun_untuk_windows(self):
        subprocess.run([GO, "-C", str(AKAR / "inti"), "vet", "."], check=True, env={**os.environ, "GOOS": "windows"})

    def test_port_dan_folder_salah(self):
        for argumen, pesan in ((["abc"], "tidak sah"), (["-akar", self.folder], "folder proyek tidak ditemukan"),
                               (["-akar", str(AKAR), "-python", "python-tidak-ada"], "python-tidak-ada")):
            r = subprocess.run([self.program, *argumen], capture_output=True, text=True, timeout=20)
            self.assertEqual(r.returncode, 1)
            self.assertIn(pesan, r.stderr)

    @unittest.skipUnless(sys.platform == "linux", "memeriksa proses lewat /proc")
    def test_python_mati_dinyalakan_lagi(self):
        p, port, keluaran = self.nyalakan()
        self.assertEqual(self.buka(port)[0], 302)                       # belum ada akun -> /siapkan
        lama = self.proses_python(p.pid)
        os.kill(lama[0], signal.SIGKILL)
        self.tunggu(lambda: not Path(f"/proc/{lama[0]}").exists())
        self.assertEqual(self.buka(port)[0], 302)                       # permintaan ditahan sampai menyala lagi, bukan galat
        self.assertNotEqual(self.proses_python(p.pid), lama)
        self.tunggu(lambda: "menyala lagi" in keluaran())

    @unittest.skipUnless(sys.platform == "linux", "memeriksa proses lewat /proc")
    def test_tidak_ada_python_tertinggal(self):
        for sinyal in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):  # Ctrl+C, systemd stop, mati mendadak
            for argumen in ((), ("-kembang",)):
                with self.subTest(sinyal=sinyal, argumen=argumen):
                    p, port, _ = self.nyalakan(*argumen)
                    python = self.proses_python(p.pid)
                    python += [x for y in python for x in self.proses_python(y)]
                    self.assertEqual(len(python), 2 if argumen else 1)
                    p.send_signal(sinyal)
                    self.assertEqual(p.wait(15), -9 if sinyal == signal.SIGKILL else 0)
                    self.tunggu(lambda: not any(Path(f"/proc/{x}").exists() and " Z " not in Path(f"/proc/{x}/stat").read_text()
                                                for x in python), 5)


if __name__ == "__main__":
    unittest.main()
