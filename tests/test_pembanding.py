"""Uji alat pembanding (alat_dev/pembanding): data fiktifnya cocok dengan skema terbaru, dan perbedaan benar-benar terlihat."""
import tempfile
import unittest

from alat_dev.pembanding import banding, data_uji
from app import create_app
from app.db import ambil_db


def jawaban(status=200, isi=b"<p>halo</p>", port=1, **header):
    kepala = {"content-type": "text/html; charset=utf-8", **{k.replace("_", "-"): v for k, v in header.items()}}
    return banding.Jawaban(status, kepala, [], isi, port)


class UjiPembanding(unittest.TestCase):
    def test_nilai_acak_dianggap_sama(self):
        a = jawaban(isi=b'<input name="csrf_token" value="aaa"><script nonce="x">', port=1, location="http://127.0.0.1:1/masuk",
                    content_security_policy="script-src 'nonce-abc'", allow="GET, HEAD", retry_after="899")
        b = jawaban(isi=b'<input name="csrf_token" value="bbb"><script nonce="y">', port=2, location="http://127.0.0.1:2/masuk",
                    content_security_policy="script-src 'nonce-def'", allow="HEAD, GET", retry_after="900")
        self.assertEqual(banding.beda(a, b), [])

    def test_perbedaan_terlihat(self):
        self.assertIn("status", banding.beda(jawaban(403), jawaban(200))[0])
        self.assertIn("x-frame-options", banding.beda(jawaban(x_frame_options="SAMEORIGIN"), jawaban())[0])
        self.assertIn("isi", banding.beda(jawaban(), jawaban(isi=b"<p>hola</p>"))[0])

    def test_data_fiktif_cocok_dengan_skema(self):
        with tempfile.TemporaryDirectory() as folder:
            app = create_app({"TESTING": True}, instance_path=folder)
            data_uji.isi(app)
            with app.app_context():
                self.assertEqual(ambil_db().execute("SELECT COUNT(*) FROM liputan").fetchone()[0], 42)
                self.assertEqual(ambil_db().execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
