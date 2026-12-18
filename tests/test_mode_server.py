"""Uji mode server (KHUSUS branch Deploy): variabel lingkungan SUPERAPP_SERVER / SUPERAPP_HTTPS /
SUPERAPP_PERCAYA_PROXY mengubah konfigurasi aplikasi, dan tanpa variabel itu perilakunya tetap seperti lokal."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

from app import create_app


class UjiModeServer(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def buat(self, **env):
        bersih = {k: v for k, v in os.environ.items() if not k.startswith("SUPERAPP_")}
        with mock.patch.dict(os.environ, {**bersih, **env}, clear=True):
            return create_app({"TESTING": True}, instance_path=self.folder)

    def test_tanpa_variabel_tetap_mode_lokal(self):
        c = self.buat().config
        self.assertTrue(c.get("IZINKAN_BUKA_FOLDER", True))
        self.assertFalse(c.get("SESSION_COOKIE_SECURE"))
        self.assertFalse(c["PERCAYA_PROXY"])
        self.assertEqual(c["SESSION_COOKIE_NAME"], "session")

    def test_mode_server_mematikan_buka_folder(self):
        c = self.buat(SUPERAPP_SERVER="1").config
        self.assertFalse(c["IZINKAN_BUKA_FOLDER"])
        self.assertTrue(c["MODE_SERVER"])

    def test_https_cookie_aman_dan_hsts(self):
        app = self.buat(SUPERAPP_HTTPS="1")
        self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
        self.assertEqual(app.config["SESSION_COOKIE_NAME"], "__Host-session")
        h = app.test_client().get("/siapkan", base_url="https://localhost").headers
        self.assertIn("Strict-Transport-Security", h)
        self.assertIn("__Host-session=", h.get("Set-Cookie", ""))

    def test_percaya_proxy(self):
        self.assertTrue(self.buat(SUPERAPP_PERCAYA_PROXY="ya").config["PERCAYA_PROXY"])
        self.assertFalse(self.buat(SUPERAPP_PERCAYA_PROXY="0").config["PERCAYA_PROXY"])


if __name__ == "__main__":
    unittest.main()
