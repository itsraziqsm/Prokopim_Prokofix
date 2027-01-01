"""Uji program inti Go (folder inti/) bersama aplikasi Python di belakangnya. Uji yang memakai program Go dilewati bila
Go tidak terpasang; kesamaan jawaban semua halaman diperiksa terpisah oleh alat_dev/pembanding."""
import base64
import http.client
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest import mock

from werkzeug.security import check_password_hash

from app import auth, create_app, di_belakang, fitur, keamanan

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
        r = self.klien.get("/__inti/siap", headers=h)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(self.app.secret_key, r.text)
        self.assertEqual(self.klien.get("/siapkan", headers=h).status_code, 200)

    def test_daftar_alat_untuk_go_lengkap(self):
        """Go menolak alat menurut awalan alamatnya: setiap kartu wajib punya awalan, dan tidak ada yang saling menutupi."""
        ket = di_belakang._keterangan(self.app)
        with self.app.app_context():
            self.assertEqual({a["id"] for a in ket["alat"]}, set(fitur.semua_id()))
        awalan = [a["awalan"] for a in ket["alat"]]
        for a in awalan:
            self.assertRegex(a or "", r"^/[a-z-]+")
            self.assertFalse([b for b in awalan if b != a and b.startswith(a + "/")])
        for r in self.app.url_map.iter_rules():                         # semua rute alat ada di bawah awalannya
            bp = r.endpoint.split(".")[0]
            for a in ket["alat"]:
                if a["id"] == bp:
                    self.assertTrue(r.rule == a["awalan"] or r.rule.startswith(a["awalan"] + "/"), r.rule)

    def minta(self, metode, url, pengguna=0, tolak=0, galat=None, **lain):
        h = {"X-Inti-Kunci": "kunci-uji", "X-Inti-Pengguna": str(pengguna), "X-Inti-Tolak": str(tolak)}
        if galat:
            h["X-Inti-Galat"] = base64.b64encode(json.dumps(galat).encode()).decode()
        return self.klien.open(url, method=metode, headers=h, **lain)

    def masukkan_akun(self, peran="admin"):
        with closing(sqlite3.connect(self.app.config["DATABASE"])) as db, db:
            uid = db.execute("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token, peran) VALUES ('A', ?, 'x', 't', ?)",
                             (peran, peran)).lastrowid
        with self.klien.session_transaction() as s:
            s.update(uid=uid, token="t", _csrf="c")
        return uid

    def test_keputusan_go_dipatuhi(self):
        uid = self.masukkan_akun()
        self.assertEqual(self.minta("GET", "/log", uid).status_code, 200)
        self.assertEqual(self.minta("GET", "/log", uid, tolak=403).status_code, 403)     # walau menurut Python boleh
        self.assertEqual(self.minta("GET", "/tidak-ada", uid, tolak=403).status_code, 404)
        r = self.minta("POST", "/liputan/baru", uid, tolak=400, data={"csrf_token": "c"})
        self.assertEqual((r.status_code, "Formulir kedaluwarsa" in r.text), (400, True))
        for lain in (0, uid + 1):                                       # akun menurut Go berbeda dari cookie: dianggap belum masuk
            self.assertIn("/masuk", self.minta("GET", "/log", lain).location)
        self.assertEqual(self.minta("GET", "/log", uid).status_code, 200)               # cookienya tidak ikut dihapus

    def test_python_tetap_memeriksa_sendiri(self):
        uid = self.masukkan_akun("dokpim")
        self.assertEqual(self.minta("GET", "/liputan", uid).status_code, 403)            # Go keliru mengizinkan
        self.assertEqual(self.minta("GET", "/cadangan", uid).status_code, 403)
        self.assertEqual(self.minta("POST", "/liputan/baru", uid, data={}).status_code, 400)
        with self.klien.session_transaction() as s:
            s["token"] = "salah"
        self.assertIn("/masuk", self.minta("GET", "/log", uid).location)

    def test_formulir_milik_go_tidak_dilayani(self):
        """Pembatas percobaan masuk ada di Go; pintu kedua di Python berarti dua kali kesempatan menebak."""
        uid = self.masukkan_akun()
        for url in ("/masuk", "/siapkan", "/keluar", "/akun"):
            self.assertEqual(self.minta("POST", url, uid, data={"csrf_token": "c"}).status_code, 404)

    def test_galat_ganti_sandi_ditampilkan(self):
        uid = self.masukkan_akun()
        r = self.minta("GET", "/akun", uid, galat={"sandi_lama": "Kata sandi <saat> ini é salah."})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Kata sandi &lt;saat&gt; ini é salah.", r.text)
        self.assertIn("Kata sandi belum diganti", r.text)

    def test_aturan_go_sama_dengan_python(self):
        sumber = (AKAR / "inti" / "sandi.go").read_text(encoding="utf-8")
        umum = re.search(r"var sandiUmum = .*?\n}", sumber, re.S)[0]
        self.assertEqual(set(re.findall(r'"([^"]+)": true', umum)), auth.SANDI_UMUM)
        self.assertEqual([int(re.search(rf"{n}\s*= (\d+)", sumber)[1]) for n in ("sandiMin", "sandiMaks")],
                         [auth.PANJANG_SANDI_MIN, auth.PANJANG_SANDI_MAKS])
        self.assertEqual([int(x) for x in re.search(r"batasAkun: (\d+), batasIP: (\d+), jendela: (\d+) \* time.Minute", sumber).groups()],
                         [keamanan.BATAS_GAGAL_AKUN, keamanan.BATAS_GAGAL_IP, keamanan.JENDELA_DETIK // 60])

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
class DasarGo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        cls.program = str(Path(cls.folder, "prokopim" + (".exe" if os.name == "nt" else "")))
        subprocess.run([GO, "-C", str(AKAR / "inti"), "build", "-o", cls.program, "."], check=True)

    def nyalakan(self, *argumen):
        self.instance = instance = tempfile.mkdtemp(dir=self.folder)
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


@unittest.skipUnless(GO, "Go tidak terpasang")
class UjiProgramInti(DasarGo):
    def test_kode_tabel_sesuai_skema(self):
        """inti/tabel dibuat dari skema; gagal = skema berubah, jalankan ulang inti/alat/tabel (perintahnya ada di berkas itu)."""
        instance, tujuan = tempfile.mkdtemp(dir=self.folder), Path(tempfile.mkdtemp(dir=self.folder), "tabel")
        create_app({"TESTING": True}, instance_path=instance)
        subprocess.run([GO, "-C", str(AKAR / "inti"), "run", "./alat/tabel", str(Path(instance, "superapp.db")), str(tujuan)],
                       check=True, capture_output=True)
        baru, lama = ({str(f.relative_to(x)): f.read_text(encoding="utf-8") for f in x.rglob("*.go")} for x in (tujuan, AKAR / "inti" / "tabel"))
        self.assertEqual(baru, lama)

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


class Peramban:
    """Klien kecil bercookie untuk program Go yang sungguhan."""

    def __init__(self, port, cookie=None):
        self.port, self.cookie = port, cookie

    def minta(self, metode, url, isian=None, **kepala):
        if self.cookie:
            kepala["Cookie"] = f"session={self.cookie}"
        badan = None
        if isian is not None:
            badan = urllib.parse.urlencode(isian)
            kepala["Content-Type"] = "application/x-www-form-urlencoded"
        s = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        s.request(metode, url, badan, kepala)
        r = s.getresponse()
        r.teks = r.read().decode("utf-8", "replace")
        s.close()
        for v in r.headers.get_all("Set-Cookie") or ():
            self.cookie = v.split("=", 1)[1].split(";")[0]
        return r

    def kirim(self, url, isian, halaman=None):
        token = re.search(r'name="csrf_token" value="([^"]+)"', self.minta("GET", halaman or url).teks)[1]
        return self.minta("POST", url, {"csrf_token": token, **isian})

    def masuk(self, nama="budi", sandi="rahasia-Kantor-7", **lain):
        return self.kirim("/masuk", {"nama_pengguna": nama, "sandi": sandi, **lain})


@unittest.skipUnless(GO, "Go tidak terpasang")
class UjiLoginGo(DasarGo):
    """Padanan tests/test_keamanan*.py untuk login yang dikerjakan Go, dengan program dan database sungguhan."""
    SANDI = "rahasia-Kantor-7"

    def setUp(self):
        self.p, self.port, self.keluaran = self.nyalakan()

    def db(self, sql, *isi):
        with closing(sqlite3.connect(Path(self.instance, "superapp.db"))) as db, db:
            return db.execute(sql, isi).fetchall()

    def siapkan(self, **ubah):
        k = Peramban(self.port)
        return k, k.kirim("/siapkan", {"nama_lengkap": "Budi <Uji>", "nama_pengguna": "budi", "sandi": self.SANDI, "konfirmasi": self.SANDI, **ubah})

    def test_akun_pertama(self):
        k = Peramban(self.port)
        self.assertEqual(k.minta("GET", "/masuk").headers["Location"], "/siapkan")
        r = k.minta("GET", "/siapkan")
        nonce = re.search(r"'nonce-([^']+)'", r.headers["Content-Security-Policy"])[1]
        self.assertIn(f'<script nonce="{nonce}">', r.teks)
        self.assertNotIn(nonce, k.minta("GET", "/siapkan").teks)
        for ubah, pesan in (({"sandi": "Password123", "konfirmasi": "Password123"}, "mudah ditebak"), ({"konfirmasi": "x"}, "tidak sama"),
                            ({"nama_pengguna": "a b"}, "tanpa spasi"), ({"nama_lengkap": " "}, "wajib diisi"), ({"nama_lengkap": "x" * 151}, "maksimal 150")):
            _, r = self.siapkan(**ubah)
            self.assertEqual(r.status, 400)
            self.assertIn(pesan, r.teks)
            self.assertIn("Periksa kembali isian yang ditandai.", r.teks)
        self.assertEqual(self.db("SELECT COUNT(*) FROM pengguna"), [(0,)])
        # Dua orang mengirim bersamaan: tetap hanya satu Admin
        k = [Peramban(self.port) for _ in range(6)]
        t = [re.search(r'name="csrf_token" value="([^"]+)"', x.minta("GET", "/siapkan").teks)[1] for x in k]
        with ThreadPoolExecutor(6) as kolam:
            tujuan = list(kolam.map(lambda i: k[i].minta("POST", "/siapkan", {
                "csrf_token": t[i], "nama_lengkap": "Budi", "nama_pengguna": f"budi{i}", "sandi": self.SANDI, "konfirmasi": self.SANDI,
            }).headers["Location"], range(6)))
        self.assertEqual(sorted(tujuan), ["/"] + ["/masuk"] * 5)
        (baris,) = self.db("SELECT peran, aktif, wajib_ganti_sandi, sandi_hash FROM pengguna")
        self.assertEqual(baris[:3], ("admin", 1, 0))
        self.assertTrue(check_password_hash(baris[3], self.SANDI))
        pertama = k[tujuan.index("/")]
        self.assertIn("Akun berhasil dibuat", pertama.minta("GET", "/").teks)          # notifikasi dari Go tampil di halaman Python
        self.assertEqual(pertama.minta("GET", "/siapkan").headers["Location"], "/masuk")

    def test_sesi_berlaku_di_kedua_sisi(self):
        """Yang sudah masuk lewat python run.py tidak perlu masuk ulang, dan sebaliknya."""
        self.siapkan()
        k = Peramban(self.port)
        self.assertEqual(k.masuk(nama="BUDI", ingat="1", next="/log").headers["Location"], "/log")
        app = create_app({"TESTING": True}, instance_path=self.instance)
        flask = app.test_client()
        flask.set_cookie("session", k.cookie)
        self.assertEqual(flask.get("/alat").status_code, 200)
        lain = app.test_client()
        token = re.search(r'name="csrf_token" value="([^"]+)"', lain.get("/masuk").text)[1]
        self.assertEqual(lain.post("/masuk", data={"csrf_token": token, "nama_pengguna": "budi", "sandi": self.SANDI}).status_code, 302)
        k2 = Peramban(self.port, lain.get_cookie("session").value)
        self.assertEqual(k2.minta("GET", "/alat").status, 200)
        # Keluar di satu sisi berlaku di sisi lain, di semua perangkat
        self.assertEqual(k2.kirim("/keluar", {}, "/akun").headers["Location"], "/masuk")
        self.assertIn("/masuk", flask.get("/alat").location)
        self.assertIn("Anda telah keluar.", k2.minta("GET", "/masuk").teks)

    def test_pembatas_percobaan(self):
        self.siapkan()
        k = Peramban(self.port)
        for _ in range(4):
            self.assertEqual(k.masuk(sandi="salahsalah").status, 401)
        self.assertEqual(k.masuk().status, 302)                         # berhasil = hitungan kembali nol
        # 30 tebakan SERENTAK: giliran hash membatasi yang lolos sebelum hitungannya tercatat
        k = [Peramban(self.port) for _ in range(30)]
        with ThreadPoolExecutor(30) as kolam:
            status = list(kolam.map(lambda x: x.masuk(sandi="salahsalah").status, k))
        self.assertEqual(set(status), {401, 429})
        self.assertLessEqual(status.count(401), 8)
        r = k[0].masuk()                                                # sandi BENAR pun ditahan
        self.assertEqual(r.status, 429)
        self.assertGreater(int(r.headers["Retry-After"]), 800)
        self.assertIn("Terlalu banyak percobaan masuk yang gagal. Coba lagi dalam 15 menit.", r.teks)
        self.assertEqual(self.db("SELECT COUNT(*) FROM log_proses WHERE status = 'gagal'"), [(4 + status.count(401),)])

    def test_kiriman_tidak_sah(self):
        self.siapkan()
        k = Peramban(self.port)
        k.minta("GET", "/masuk")
        for token in ("", "é", "angka²", "x" * 43):
            self.assertEqual(k.minta("POST", "/masuk", {"csrf_token": token, "nama_pengguna": "budi", "sandi": self.SANDI}).status, 400)
        self.assertEqual(k.minta("POST", "/masuk", {"csrf_token": "x" * 300_000}).status, 413)
        for h in ("X-Inti-Pengguna", "X_Inti_Pengguna", "x-inti-pengguna"):             # identitas palsu dari luar
            self.assertEqual(Peramban(self.port).minta("GET", "/log", **{h: "1"}).headers["Location"], "/masuk?next=/log")
        self.assertEqual(k.masuk(sandi="a" * 10_000).status, 401)
        for tujuan in ("//evil.com", "/.//evil.com", "https://evil.com", "/\\evil.com", "/\t/evil.com"):
            self.assertEqual(Peramban(self.port).masuk(next=tujuan).headers["Location"], "/")

    def test_formulir_lain_tetap_diperiksa_python(self):
        k, _ = self.siapkan()
        self.assertEqual(k.minta("POST", "/alat/sematkan", {"csrf_token": "salah", "modul": "buat_spt"}).status, 400)
        self.assertEqual(k.kirim("/alat/sematkan", {"modul": "buat_spt", "aksi": "sematkan"}, "/akun").status, 302)
        self.assertEqual(self.db("SELECT modul_id FROM alat_sematan"), [("buat_spt",)])


if __name__ == "__main__":
    unittest.main()
