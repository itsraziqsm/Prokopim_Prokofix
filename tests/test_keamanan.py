"""Uji fitur keamanan (OWASP Top 10): header HTTP, pembatas percobaan masuk, kebijakan kata sandi,
kunci rahasia, dan tombol "Buka folder" di mode server."""
import os
import stat
import unittest

from app.keamanan import PembatasMasuk
from tests.test_aplikasi import SANDI, DasarUji


class UjiHeaderKeamanan(DasarUji):
    def test_header_dasar_di_halaman_masuk(self):
        self.buat_akun()
        self.keluar(self.klien)
        r = self.klien.get("/masuk")
        h = r.headers
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(h["Referrer-Policy"], "same-origin")
        self.assertIn("camera=()", h["Permissions-Policy"])
        csp = h["Content-Security-Policy"]
        for arahan in ("default-src 'self'", "object-src 'none'", "frame-ancestors 'self'", "form-action 'self'"):
            self.assertIn(arahan, csp)
        self.assertNotIn("Strict-Transport-Security", h)   # mode lokal http://

    def test_nonce_csp_cocok_dengan_skrip_inline(self):
        r = self.klien.get("/siapkan")
        nonce = r.headers["Content-Security-Policy"].split("'nonce-")[1].split("'")[0]
        self.assertIn(f'<script nonce="{nonce}">', r.get_data(as_text=True))
        self.assertNotEqual(nonce, self.klien.get("/siapkan").headers["Content-Security-Policy"]
                            .split("'nonce-")[1].split("'")[0])   # berganti tiap permintaan

    def test_halaman_setelah_masuk_tidak_dicache(self):
        self.buat_akun()
        self.assertEqual(self.klien.get("/").headers["Cache-Control"], "no-store")

    def test_berkas_statis_tanpa_csp(self):
        r = self.klien.get("/static/css/app.css")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("Content-Security-Policy", r.headers)
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        r.close()


class UjiHeaderHttps(DasarUji):
    def setUp(self):
        import shutil
        import tempfile
        from app import create_app
        self.folder = tempfile.mkdtemp()
        self.app = create_app({"TESTING": True, "SESSION_COOKIE_SECURE": True}, instance_path=self.folder)
        self.klien = self.app.test_client()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def tearDown(self):
        pass

    def test_hsts_bila_https(self):
        h = self.klien.get("/siapkan").headers
        self.assertIn("max-age=", h["Strict-Transport-Security"])
        self.assertIn("upgrade-insecure-requests", h["Content-Security-Policy"])


class UjiPembatasMasuk(DasarUji):
    def setUp(self):
        super().setUp()
        self.buat_akun()
        self.keluar(self.klien)

    def test_akun_ditahan_setelah_lima_gagal(self):
        for _ in range(5):
            self.assertEqual(self.masuk(self.klien, sandi="salahsalah").status_code, 401)
        r = self.masuk(self.klien)   # sandi BENAR pun ditolak selama ditahan
        self.assertEqual(r.status_code, 429)
        self.assertIn("Retry-After", r.headers)
        self.assertIn("Terlalu banyak percobaan", r.get_data(as_text=True))

    def test_berhasil_masuk_mereset_hitungan(self):
        for _ in range(4):
            self.masuk(self.klien, sandi="salahsalah")
        self.assertEqual(self.masuk(self.klien).status_code, 302)
        self.keluar(self.klien)
        for _ in range(4):
            self.assertEqual(self.masuk(self.klien, sandi="salahsalah").status_code, 401)

    def test_nama_pengguna_tidak_terdaftar_juga_dihitung(self):
        for _ in range(5):
            self.assertEqual(self.masuk(self.klien, nama="tidakada").status_code, 401)
        self.assertEqual(self.masuk(self.klien, nama="TIDAKADA").status_code, 429)
        self.assertEqual(self.masuk(self.klien).status_code, 302)   # akun lain tidak ikut tertahan

    def test_sandi_sangat_panjang_ditolak_tanpa_galat(self):
        self.assertEqual(self.masuk(self.klien, sandi="a" * 10000).status_code, 401)

    def test_ip_dari_header_proxy_hanya_bila_dipercaya(self):
        from app.keamanan import ip_klien
        with self.app.test_request_context("/", headers={"CF-Connecting-IP": "203.0.113.9"},
                                           environ_base={"REMOTE_ADDR": "127.0.0.1"}):
            self.assertEqual(ip_klien(), "127.0.0.1")
        self.app.config["PERCAYA_PROXY"] = True
        with self.app.test_request_context("/", headers={"CF-Connecting-IP": "203.0.113.9"},
                                           environ_base={"REMOTE_ADDR": "127.0.0.1"}):
            self.assertEqual(ip_klien(), "203.0.113.9")
        with self.app.test_request_context("/", headers={"CF-Connecting-IP": "203.0.113.9"},
                                           environ_base={"REMOTE_ADDR": "198.51.100.1"}):
            self.assertEqual(ip_klien(), "198.51.100.1")   # bukan dari proxy lokal -> header diabaikan


class UjiPembatasWaktu(unittest.TestCase):
    def test_terbuka_lagi_setelah_jendela_lewat(self):
        waktu = [1000.0]
        p = PembatasMasuk(batas_akun=3, batas_ip=100, jendela=60, jam=lambda: waktu[0])
        for _ in range(3):
            p.catat_gagal("budi", "1.1.1.1")
        self.assertEqual(p.sisa_tunggu("BUDI", "2.2.2.2"), 60)
        waktu[0] += 59.5
        self.assertEqual(p.sisa_tunggu("budi", "2.2.2.2"), 1)
        waktu[0] += 1
        self.assertEqual(p.sisa_tunggu("budi", "2.2.2.2"), 0)

    def test_batas_per_ip(self):
        p = PembatasMasuk(batas_akun=100, batas_ip=3, jendela=60, jam=lambda: 0.0)
        for i in range(3):
            p.catat_gagal(f"orang{i}", "9.9.9.9")
        self.assertGreater(p.sisa_tunggu("baru", "9.9.9.9"), 0)
        self.assertEqual(p.sisa_tunggu("baru", "8.8.8.8"), 0)


class UjiKebijakanSandi(DasarUji):
    def siapkan(self, sandi, nama="budi"):
        return self.klien.post("/siapkan", data={"csrf_token": self.token(self.klien, "/siapkan"),
                                                 "nama_lengkap": "Budi", "nama_pengguna": nama,
                                                 "sandi": sandi, "konfirmasi": sandi})

    def test_sandi_umum_ditolak(self):
        r = self.siapkan("Password123")
        self.assertEqual(r.status_code, 400)
        self.assertIn("mudah ditebak", r.get_data(as_text=True))

    def test_sandi_sama_dengan_nama_pengguna_ditolak(self):
        r = self.siapkan("budisantoso", nama="BudiSantoso")
        self.assertEqual(r.status_code, 400)
        self.assertIn("sama dengan nama pengguna", r.get_data(as_text=True))

    def test_sandi_berulang_ditolak(self):
        self.assertEqual(self.siapkan("aaaaaaaaaaab").status_code, 400)

    def test_sandi_terlalu_panjang_ditolak(self):
        self.assertIn("maksimal", self.siapkan("Ab1-" * 70).get_data(as_text=True))

    def test_sandi_wajar_diterima(self):
        self.assertEqual(self.siapkan(SANDI).status_code, 302)


class UjiKunciRahasia(DasarUji):
    @unittest.skipIf(os.name == "nt", "izin berkas POSIX")
    def test_kunci_hanya_bisa_dibaca_pemilik(self):
        mode = stat.S_IMODE(os.stat(os.path.join(self.folder, "secret_key")).st_mode)
        self.assertEqual(mode, 0o600)

    @unittest.skipIf(os.name == "nt", "izin berkas POSIX")
    def test_izin_kunci_lama_diperbaiki(self):
        from app import create_app
        jalur = os.path.join(self.folder, "secret_key")
        os.chmod(jalur, 0o664)
        create_app({"TESTING": True}, instance_path=self.folder)
        self.assertEqual(stat.S_IMODE(os.stat(jalur).st_mode), 0o600)


class UjiBukaFolderModeServer(DasarUji):
    def test_rute_buka_lokasi_mati_bila_tidak_diizinkan(self):
        self.buat_akun()
        self.app.config["IZINKAN_BUKA_FOLDER"] = False
        r = self.klien.post("/log/1/buka", data={"csrf_token": self.token(self.klien, "/akun")})
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
