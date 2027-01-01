"""Uji program inti Go (folder inti/) bersama aplikasi Python di belakangnya. Uji yang memakai program Go dilewati bila
Go tidak terpasang; kesamaan jawaban semua halaman diperiksa terpisah oleh alat_dev/pembanding."""
import base64
import http.client
import json
import os
import random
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
from datetime import datetime
from pathlib import Path
from unittest import mock

from werkzeug.routing import Map, Rule
from werkzeug.security import check_password_hash
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from alat_dev.pembanding import data_uji
from app import auth, create_app, di_belakang, fitur, keamanan, nama, skema, waktu
from app.cari import kueri, registri
from app.modul.arsip_liputan import cari_berita, tokoh
from app.modul.buat_spt import pengaturan as pengaturan_spt, teks as teks_spt
from app.modul.kepegawaian.absensi_os import pegawai
from app.modul.data_podcast.materi import pengurai
from app.modul.protokol.jadwal_kegiatan.teks import rentang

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

    def test_batas_pengaturan_sama_dengan_python(self):
        sumber = (AKAR / "inti" / "atur.go").read_text(encoding="utf-8")
        batas = {n: int(x) for n, x in re.findall(r"^\t(\w+Maks)\s*= (\d+)", sumber, re.M)}
        self.assertEqual(batas, {"namaMaks": tokoh.NAMA_MAKS, "sebutanMaks": tokoh.SEBUTAN_MAKS, "nipMaks": pengaturan_spt.NIP_MAKS, "pangkatMaks": pengaturan_spt.PANGKAT_MAKS,
                                 "jabatanMaks": pengaturan_spt.JABATAN_MAKS, "uraianMaks": pengaturan_spt.URAIAN_MAKS, "tugasMaks": pengaturan_spt.TUGAS_MAKS,
                                 "namaSumberMaks": cari_berita.NAMA_MAKS, "templatMaks": cari_berita.TEMPLAT_MAKS, "sumberMaks": cari_berita.SUMBER_MAKS,
                                 "penandaMaks": cari_berita.PENANDA_MAKS})
        self.assertEqual({pengaturan_spt.NAMA_MAKS, tokoh.NAMA_MAKS}, {batas["namaMaks"]})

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

    def nyalakan(self, *argumen, isi=None):
        self.instance = instance = tempfile.mkdtemp(dir=self.folder)
        if isi:                                                         # data awal, dimasukkan sebelum program dinyalakan
            isi(create_app({"TESTING": True}, instance_path=instance))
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
        tujuan = Path(tempfile.mkdtemp(dir=self.folder), "tabel")
        subprocess.run([GO, "-C", str(AKAR / "inti"), "run", "./alat/tabel", str(tujuan)], check=True, capture_output=True)
        baru, lama = ({str(f.relative_to(x)): f.read_text(encoding="utf-8") for f in x.rglob("*.go")} for x in (tujuan, AKAR / "inti" / "tabel"))
        self.assertEqual(baru, lama)

    def test_database_lama_dan_folder_lain(self):
        """Database dari sebelum skema bernomor: hasil Go (program sungguhan) sama dengan hasil Python, isinya tetap."""
        def lama(app):
            with closing(sqlite3.connect(app.config["DATABASE"])) as db:
                db.executescript("INSERT INTO tokoh (nama) VALUES ('Wali Lama'); DROP TABLE pegawai_os; ALTER TABLE liputan DROP COLUMN diubah_oleh;"
                                 "ALTER TABLE spt_petugas DROP COLUMN pangkat; DROP TABLE perangkat; PRAGMA user_version = 0;")
            salin = sqlite3.connect(Path(self.folder, "lama.db"))
            with closing(sqlite3.connect(app.config["DATABASE"])) as db, closing(salin):
                db.backup(salin)

        def bentuk(jalur):
            with closing(sqlite3.connect(jalur)) as db:
                tabel = [b[0] for b in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
                return ({t: db.execute(f"PRAGMA table_info({t})").fetchall() for t in tabel}, skema.versi(db),
                        db.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall(), db.execute("SELECT nama FROM tokoh").fetchall())
        self.nyalakan(isi=lama)
        with closing(sqlite3.connect(Path(self.folder, "lama.db"))) as db:
            skema.terapkan(db)
        self.assertEqual(bentuk(Path(self.instance, "superapp.db")), bentuk(Path(self.folder, "lama.db")))
        # Database dari aplikasi yang lebih baru tidak disentuh
        baru = tempfile.mkdtemp(dir=self.folder)
        with closing(sqlite3.connect(Path(baru, "superapp.db"))) as db:
            db.execute("PRAGMA user_version = 99")
        r = subprocess.run([self.program, "-akar", str(AKAR), "-python", sys.executable, "-instance", baru], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 1)
        self.assertIn("lebih baru", r.stderr)

    def test_uji_go(self):
        r = subprocess.run([GO, "-C", str(AKAR / "inti"), "test", "./..."], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    peta = Map([Rule("/x", endpoint="x")]).bind("x")

    def test_fungsi_sama_dengan_python(self):
        """Cari, cuplikan, dan tanggal ada di Go dan Python: masukan acak yang sama harus menghasilkan jawaban yang sama."""
        acak = random.Random(20270101)
        bahan = ["rapat", "Koordinasi", "29/11/2026", "29-11-2026", "29/11-2026", "3.8.2026", "31/2/2026", "3 agu 2026", "03 Agustus 2026", "nov. 2026", "Mei 2026",
                 "29", "2026", "11", "nov", "x29", "_", "%", "a_b", "50%", "<b>", "&", "'", '"', "\\", "/", ".", "-", "|", "*", "**", "***", "\n", "\n- ", "\n1. ", "\n  2) ", "\n| a ", " | ",
                 "|---|", "\\|", "•", "**Judul**", "*miring*", "2*3*4", " ", "  ", "\t", "\u00a0", "\u2003", "\x1c", "\x0b", "\x85", "É", "é", "İ", "ß", "Σ", "𝒜", "ｆｕ", "ﬁ", "٣", "²", "½", "ǅ",
                 "S.Sos.", "budi", "santoso", "…", "\u200b", "e\u0301", "\x000\x00", "\x00"]

        def teks(maks=8):
            return "".join(acak.choice(bahan) + acak.choice(["", " ", " "]) for _ in range(acak.randint(0, maks)))

        def jam():
            return acak.choice([f"20{acak.randint(24, 27)}-{acak.randint(1, 13):02d}-{acak.randint(1, 30):02d} {acak.randint(0, 24):02d}:05:09", "2026-12-01 00:00:00",
                                "2026-11-30 23:59:59", "2026-12-01", "", "abc"])

        def tanggal():
            return f"20{acak.randint(26, 27)}-{acak.randint(11, 12)}-{acak.randint(1, 30):02d}"

        def tanggal_iso(t):
            try:
                return waktu.tanggal_tanpa_hari(datetime.strptime(t, "%Y-%m-%d"))
            except ValueError:
                return "-"

        class Jam(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 1, 10)
        tiruan = mock.patch.object(waktu, "datetime", Jam)
        tiruan.start()
        self.addCleanup(tiruan.stop)
        kasus = []
        ejaan = ["budi", "Santoso", "S.Kom", "s.sos", "dr", "DR.", "H.", "ir.", "bin", "BR.", "dprd", "o'neil", "abdul-rahman", "MM", "m.m.", "SE", "ph.d", "(pj)", "é", "ß", "ǅ", "ª", "1", "_", "İ", "ŉ"]
        orang = ["Wali", "Sekda", "Bapak Budi", "Andi S.", "Wakil Wali Kota", "ÉCOLE", "Ali"]
        (Path(self.folder) / "katalog.json").write_text(json.dumps({"gelar": nama.GELAR, "kata_kecil": sorted(nama.KATA_KECIL), "singkatan": sorted(nama.SINGKATAN),
                                                                    "penanda": list(cari_berita.PENANDA)}), encoding="utf-8")

        def coba(f, x):
            try:
                return f(x)
            except Exception as e:
                return "! " + str(e)

        def catat(fungsi, masuk, hasil):
            kasus.append({"Fungsi": fungsi, "Masuk": masuk, "Hasil": hasil})
        for _ in range(4000):
            q, a = teks(), [teks(3), teks(20), teks(30)]
            k = kueri.urai(q)
            catat("urai", [q], [k.asli, [{"varian": x.varian, "iso": x.iso} for x in k.token], k.terpotong])
            di, s = registri.rangkum(k, a[0], [("A", a[1], False), ("B", a[2], True), ("C", a[0], True)])
            catat("rangkum", [q, *a], [di, s, kueri.segmen(a[2], k)])
            catat("polos", [a[2]], pengurai.teks_polos(a[2]))
            mentah = "&".join(acak.choice(["q=", "hal=", "x", "", "=", "q=%zz", "q=%E0%A4", "q=%C3%A9+b", "q="]) + urllib.parse.quote_plus(teks(3))
                              for _ in range(acak.randint(0, 4)))
            catat("kueri", [mentah], dict(Request(EnvironBuilder(query_string=mentah).get_environ()).args.items()))
            catat("sandi", [q], [urllib.parse.quote(q), self.peta.build("x", {"q": q}).partition("q=")[2]])
            w, x, y = jam(), tanggal(), tanggal()
            catat("waktu", [w, x, y], [waktu.waktu_singkat(w), tanggal_iso(w), rentang([x, y])])
            n = acak.choice([teks(4), ", ".join("".join(acak.choice(ejaan) + acak.choice([" ", " ", ""]) for _ in range(acak.randint(0, 4))) for _ in range(acak.randint(1, 4)))])
            n = acak.choice([n, n.upper(), n.lower()])
            catat("nama", [n], [nama.nama_rapi(n), tokoh.normal(n)])
            baris = "".join(acak.choice(["a", "A", "ß", "SS", "x", n]) + acak.choice(["\n", "\r\n", "\r", " \n "]) for _ in range(acak.randint(0, 14)))
            catat("tugas", [baris], [pengaturan_spt.rapikan_tugas(baris), teks_spt.rapikan_baris(baris)])
            catat("mirip", [n, *orang], (tokoh.mirip(n, [{"nama": o} for o in orang]) or {"nama": None})["nama"])
            url = acak.choice(["https://", "http://", "HTTPS://", "ftp://", " https://", ""]) + "".join(acak.choice(["x.test", "/", "?q=", "{", "}", "{tokoh}", "{Tokoh}", "{}", "{kata_kunci}", "#", *bahan]) for _ in range(acak.randint(0, 4)))
            ig = acak.choice(["", "@", "https://instagram.com/", "HTTP://WWW.Instagram.com//", "m.instagram.com/", "@@"]) + acak.choice(["a.b_C", "é", "x" * 31, *bahan]) + acak.choice(["", "/", "/p", "?x", " "])
            catat("sumber", [url, ig, q], [x[1] if isinstance(x, tuple) else x for x in (coba(cari_berita.periksa_templat, url), coba(cari_berita.normalkan_akun_ig, ig), coba(cari_berita.normalkan_penanda, q))])
            if q.split():
                catat("inisial", [q], "".join(b[0] for b in q.split()[:2]).upper())
        berkas = Path(self.folder, "kasus.json")
        berkas.write_text(json.dumps(kasus), encoding="utf-8")
        r = subprocess.run([GO, "-C", str(AKAR / "inti"), "test", "-count=1", "-v", "-run", "TestSamaDenganPython", "."], capture_output=True, text=True,
                           env={**os.environ, "KASUS_PYTHON": str(berkas), "KATALOG_PYTHON": str(berkas.with_name("katalog.json"))})
        self.assertEqual(r.returncode, 0, r.stdout[-6000:] + r.stderr)
        self.assertIn(f"{len(kasus)} kasus, 0 berbeda", r.stdout)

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
        s = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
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
        isi = {"akun_instagram": "", "penanda_sumber": "kantorcontoh"}
        self.assertEqual(k.minta("POST", "/pengaturan/cari-berita", {"csrf_token": "salah", **isi}).status, 400)
        self.assertEqual(k.kirim("/pengaturan/cari-berita", isi, "/akun").status, 302)
        self.assertEqual(self.db("SELECT COUNT(*) FROM pengaturan WHERE nilai = 'kantorcontoh'"), [(1,)])


@unittest.skipUnless(GO and sys.platform == "linux", "memerlukan Go; Python dihentikan sementara lewat sinyal Linux")
class UjiHalamanInti(DasarGo):
    """Beranda, Alat, Arsip, Cari, Log, Panduan dikerjakan Go. Python DIBEKUKAN selama uji: halaman yang masih bergantung padanya
    tidak akan terjawab. Kesamaan HTML-nya dengan versi Python diperiksa alat_dev/pembanding."""
    HALAMAN = ["/", "/?berkas=sambutan", "/alat", "/arsip", "/arsip?alat=buat_spt&bulan=2026-11", "/arsip/pohon?simpul=arsip_liputan", "/cari?q=rapat", "/cari/saran?q=rapat",
               "/log", "/panduan", "/panduan/tutorial/buka-halaman", "/modul/arsip_liputan"]

    def setUp(self):
        self.p, self.port, self.keluaran = self.nyalakan(isi=data_uji.isi)
        (self.python,) = self.proses_python(self.p.pid)
        self.addCleanup(self.lanjut)

    def lanjut(self):
        try:
            os.kill(self.python, signal.SIGCONT)
        except ProcessLookupError:
            pass

    def db(self, sql, *isi):
        with closing(sqlite3.connect(Path(self.instance, "superapp.db"))) as db, db:
            return db.execute(sql, isi).fetchall()

    def masuk(self, nama):
        k = Peramban(self.port)
        self.assertEqual(k.masuk(nama, data_uji.SANDI).status, 302)
        return k

    def masuk_beku(self, *nama):
        """Masuk dulu (halaman setelahnya mengambil token), baru Python dihentikan sementara."""
        akun = [self.masuk(n) for n in nama]
        os.kill(self.python, signal.SIGSTOP)
        return akun

    def cari(self, k, q):
        r = k.minta("GET", "/cari/saran?q=" + urllib.parse.quote(q))
        self.assertEqual((r.status, r.headers["Cache-Control"], r.headers["X-Content-Type-Options"]), (200, "no-store", "nosniff"))
        return {x["id"]: x for x in json.loads(r.teks)["kelompok"]}

    def test_tanpa_python(self):
        akun = self.masuk_beku("adminuji", "dokpimuji", "kosonguji")
        kosong = akun[2]
        for k in akun:
            for url in self.HALAMAN if k is not kosong else ("/", "/alat", "/arsip", "/cari/saran?q=rapat", "/log", "/panduan"):   # galat 403/404 dari Python
                r = k.minta("GET", url)
                self.assertIn(r.status, (200, 302), url)
                if r.status == 200 and "html" in r.headers["Content-Type"]:
                    self.assertEqual(r.headers["Cache-Control"], "no-store", url)
                    self.assertIn("script-src 'self' 'nonce-", r.headers["Content-Security-Policy"])
        for url in self.HALAMAN:
            self.assertIn("/masuk", Peramban(self.port).minta("GET", url).headers["Location"])
        self.assertNotIn("dikerjakan Python", self.keluaran())

    def test_pengaturan_tanpa_python(self):
        """Halaman dan formulir Pengaturan & Pengguna selesai seluruhnya di Go. Kesamaannya dengan Python: pembanding bagian "atur"."""
        k = self.masuk("adminuji")
        token = re.search(r'name="csrf_token" value="([^"]+)"', k.minta("GET", "/pengaturan/tokoh").teks)[1]
        os.kill(self.python, signal.SIGSTOP)
        for url in ("/pengaturan?tab=umum", "/pengaturan?tab=sistem", "/pengaturan", *(f"/pengaturan/{x}" for x in
                    ("tampilan", "arsip-lembur", "cari-berita", "tokoh", "petugas?tambah=1", "petugas?ubah=1", "penandatangan", "pegawai-os?tambah=1", "pengguna"))):
            self.assertEqual(k.minta("GET", url).status, 200, url)
        for url, isian, status in (("arsip-lembur", {"simpan_otomatis": "1"}, 302), ("tokoh", {"tokoh_baru": "<b>BARU</b>"}, 302), ("tokoh", {}, 400),
                                   ("petugas", {"nama_pt_baru": "ANI, SE", "jabatan_pt_baru": "Staf"}, 302), ("petugas", {"nama_pt_baru": "<i>"}, 400),
                                   ("penandatangan", {"nama_ttd_baru": "Ani", "jabatan_ttd_baru": "Kabag"}, 302), ("pegawai-os", {"nama_os_baru": "Ani", "jabatan_os_baru": "Staf"}, 302),
                                   ("sumber-cari", {"nama_baru": "X", "templat_baru": "https://x.test/{tokoh}"}, 302), ("pengguna", {"nama_lengkap": "X"}, 400)):
            r = k.minta("POST", f"/pengaturan/{url}", {"csrf_token": token, **isian})
            self.assertEqual(r.status, status, url)
            self.assertNotIn("<i>", r.teks)
        self.assertIn("&lt;b&gt;", k.minta("GET", "/pengaturan/tokoh").teks)
        self.assertEqual(self.db("SELECT nama FROM spt_petugas WHERE nama LIKE 'Ani%'"), [("Ani, S.E.",)])
        self.assertNotIn("dikerjakan Python", self.keluaran())

    def test_formulir_pengaturan_serentak(self):
        """Dua Admin saling menurunkan pada saat yang sama: selalu tersisa satu. Kiriman kembar: satu tersimpan, lainnya ditolak baik-baik."""
        with closing(sqlite3.connect(Path(self.instance, "superapp.db"))) as db, db:
            db.execute("UPDATE pengguna SET peran = 'admin' WHERE nama_pengguna = 'dokpimuji'")
        akun = [self.masuk(n) for n in ("adminuji", "dokpimuji")]
        uid = [self.db("SELECT id FROM pengguna WHERE nama_pengguna = ?", n)[0][0] for n in ("adminuji", "dokpimuji")]
        token = [re.search(r'name="csrf_token" value="([^"]+)"', k.minta("GET", "/akun").teks)[1] for k in akun]
        kembar = [(0, "/pengaturan/tokoh", {"tokoh_baru": "Tokoh Kembar"}), (0, "/pengaturan/petugas", {"nama_pt_baru": "Kembar", "jabatan_pt_baru": "Staf"}),
                  (0, "/pengaturan/pengguna", {"nama_lengkap": "K", "nama_pengguna": "kembar", "peran": "dokpim", "sandi": "sementara-Uji-1", "konfirmasi": "sementara-Uji-1"})]
        with ThreadPoolExecutor(6) as kolam:
            def kirim(x):
                i, url, isian = x
                return Peramban(self.port, akun[i].cookie).minta("POST", url, {"csrf_token": token[i], **isian}).status
            for x in kembar:
                self.assertEqual(sorted(kolam.map(kirim, [x] * 6)), [302] + [400] * 5, x[1])
            for _ in range(5):
                self.db("UPDATE pengguna SET peran = 'admin' WHERE id IN (?, ?)", *uid)
                hasil = sorted(kolam.map(kirim, [(i, f"/pengaturan/pengguna/{uid[1 - i]}", {"aksi": "simpan", f"nama_{uid[1 - i]}": "X", f"peran_{uid[1 - i]}": "dokpim"})
                                                 for i in (0, 1)]))
                self.assertIn(hasil, ([302, 400], [302, 403]))
                self.assertEqual(self.db("SELECT COUNT(*) FROM pengguna WHERE peran = 'admin' AND aktif"), [(1,)])

    def test_hak_lihat(self):
        admin, dokpim, protokol, kosong = self.masuk_beku("adminuji", "dokpimuji", "protokoluji", "kosonguji")
        # Milik sendiri: nota dinas presensi hanya pembuat + Admin; fitur yang tidak diberikan tidak muncul sama sekali
        self.assertEqual(self.cari(admin, "presensi 800")["presensi_mandiri"]["total"], 3)
        self.assertEqual(self.cari(dokpim, "presensi 800")["presensi_mandiri"]["total"], 1)
        self.assertNotIn("presensi_mandiri", self.cari(protokol, "presensi 800"))
        # Data tim + akses tambahan dari Admin
        self.assertIn("arsip-lembur", self.cari(dokpim, "apel tim protokol"))
        self.assertNotIn("arsip-lembur", self.cari(protokol, "apel tim protokol"))
        self.lanjut()
        self.db("DELETE FROM akses_tambahan")
        self.assertNotIn("arsip-lembur", self.cari(dokpim, "apel tim protokol"))
        # Akun tanpa fitur
        teks = kosong.minta("GET", "/arsip").teks + kosong.minta("GET", "/").teks + kosong.minta("GET", "/alat").teks
        for isi in ("/unduh/", "Sambutan 1", "/liputan", "/buat-spt"):
            self.assertNotIn(isi, teks)
        self.assertEqual(kosong.minta("GET", "/arsip/pohon?simpul=arsip_liputan").status, 404)
        # Hak dicabut berlaku seketika
        self.db("DELETE FROM akses_fitur WHERE modul = 'boarding_pass'")
        self.assertNotIn("/protokol/boarding-pass", protokol.minta("GET", "/alat").teks)

    def test_log_milik_sendiri(self):
        dokpim, admin = self.masuk_beku("dokpimuji", "adminuji")
        self.assertIn("Memecah 3 SPT", dokpim.minta("GET", "/log").teks)
        self.assertNotIn("Memecah 3 SPT", admin.minta("GET", "/log").teks)
        self.assertNotIn("log", self.cari(admin, "memecah 3 spt"))

    def test_cari_aman(self):
        (k,) = self.masuk_beku("adminuji")
        for q in ("%%", "__", "' OR '1'='1 zzz", '"; DROP TABLE spt; --', "x' UNION SELECT sandi_hash FROM pengguna --"):        # dicari apa adanya
            self.assertEqual(self.cari(k, q), {}, q)
        self.assertEqual(self.cari(k, "rahasia@contoh.test"), {})        # email & nomor kontak tidak ikut dicari
        self.assertEqual(set(self.cari(k, "50%")), {"kata_sambutan"})
        r = k.minta("GET", "/cari?q=" + urllib.parse.quote("<script>alert(1)</script>"))
        self.assertNotIn("<script>alert", r.teks)
        self.assertNotIn("<b>penting", k.minta("GET", "/cari?q=mitigasi+penting").teks)

    def test_sematkan(self):
        (k,) = self.masuk_beku("dokpimuji")
        def milik():
            return [x for x, in self.db("SELECT s.modul_id FROM alat_sematan s JOIN pengguna p ON p.id = s.pengguna_id WHERE p.nama_pengguna = 'dokpimuji'")]
        awal = milik()
        isi = {"modul": "gabung_dokumen", "aksi": "sematkan", "kembali": "/?fokus=pin-gabung_dokumen"}
        self.assertEqual(k.kirim("/alat/sematkan", isi, "/alat").headers["Location"], isi["kembali"])
        self.assertEqual(k.kirim("/alat/sematkan", isi, "/alat").status, 302)            # dua kali = tetap satu
        self.assertEqual(sorted(milik()), sorted({*awal, "gabung_dokumen"}))
        for kembali in ("//contoh.test", "/\\contoh.test", "https://contoh.test", "/.//contoh.test"):
            self.assertEqual(k.kirim("/alat/sematkan", {**isi, "aksi": "lepas", "kembali": kembali}, "/alat").headers["Location"], "/alat")
        self.assertNotIn("gabung_dokumen", milik())
        self.lanjut()                                                    # halaman galat dirangkai Python
        self.assertEqual(k.kirim("/alat/sematkan", {**isi, "modul": "tidak-ada"}, "/alat").status, 404)
        self.assertEqual(k.minta("POST", "/alat/sematkan", {**isi, "csrf_token": "salah"}).status, 400)
        self.assertEqual(self.masuk("kosonguji").kirim("/alat/sematkan", isi, "/akun").status, 404)
        self.assertNotIn("gabung_dokumen", milik())

    def test_buka_lokasi(self):
        k, lain = self.masuk("dokpimuji"), self.masuk("adminuji")
        ((log,),) = self.db("SELECT id FROM log_proses WHERE aksi = 'Memecah 3 SPT'")
        self.assertEqual(lain.kirim(f"/log/{log}/buka", {}, "/akun").status, 404)         # log orang lain
        self.assertEqual(k.minta("POST", f"/log/{log}/buka", {"csrf_token": "salah"}).status, 400)
        self.assertEqual(k.minta("GET", f"/log/{log}/buka").status, 405)
        self.assertEqual(k.kirim(f"/log/{log}/buka", {}, "/akun").headers["Location"], "/log?hal=1")
        self.assertIn("tidak ditemukan", k.minta("GET", "/log").teks)


if __name__ == "__main__":
    unittest.main()
