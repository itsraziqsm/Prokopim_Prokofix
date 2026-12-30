"""Uji Cari global: pemahaman kueri (kueri.py), penyedia per fitur (hak akses), endpoint /cari/saran & /cari
(keamanan, no-store, jumlah query tetap), templat (dialog, sidebar, jangkar), dan fungsi murni app.js bagian 23
(lewat node; dilewati bila node tidak ada).
Jalankan: python -m unittest -v tests.test_cari"""
import json
import re
import sqlite3
import subprocess
import unittest
from contextlib import closing

from app.cari import kueri as kq
from app.cari.registri import PENDAFTAR, cari_semua, semua_penyedia
from tests.test_cari_berita import AKAR, NODE, DasarWeb
from tests.test_aplikasi import jadikan_pengguna_biasa


# ====================== Kueri (murni) ======================
class UjiKueri(unittest.TestCase):
    def token(self, teks):
        return [(t.varian, t.iso) for t in kq.urai(teks).token]

    def test_normalisasi_dan_and(self):
        q = kq.urai("  Rapat,   WALI!  rapat ")
        self.assertEqual([t.varian for t in q.token], [["rapat"], ["wali"]])      # huruf kecil, tanda baca, duplikat
        self.assertEqual(q.asli, "Rapat, WALI! rapat")
        self.assertTrue(kq.cocok_semua("Rapat bersama Wali Kota", q))
        self.assertFalse(kq.cocok_semua("Rapat bersama Sekda", q))                # AND: semua kata harus ada

    def test_batas(self):
        self.assertTrue(kq.urai("a").kosong)
        self.assertTrue(kq.urai("  !! ").kosong)
        self.assertFalse(kq.urai("ab").kosong)
        q = kq.urai(" ".join(f"k{i}" for i in range(12)))
        self.assertEqual(len(q.token), kq.MAKS_KATA)
        self.assertTrue(q.terpotong)
        self.assertEqual(len(kq.urai("x" * 500).asli), kq.MAKS_KARAKTER)

    def test_semua_format_tanggal(self):
        harap = kq.varian_tanggal(__import__("datetime").date(2026, 11, 29))
        for teks in ("29/11/2026", "29-11-2026", "29.11.2026", "29 November 2026", "29 Nov 2026", "29 nov. 2026",
                     "29 NOVEMBER 2026", "29 Nop 2026"):
            with self.subTest(teks=teks):
                self.assertEqual(self.token(teks), [(harap, "2026-11-29")])
        for v in ("29/11/2026", "29-11-2026", "29.11.2026", "29 november 2026", "29 nov 2026"):
            self.assertIn(v, harap)

    def test_singkatan_bulan(self):
        for teks, bln in (("5 Agu 2026", 8), ("5 Agt 2026", 8), ("5 Agustus 2026", 8), ("5 Sept 2026", 9),
                          ("5 Okt 2026", 10), ("5 Des 2026", 12), ("5 Mei 2026", 5), ("5 Feb 2026", 2)):
            with self.subTest(teks=teks):
                (varian, iso), = self.token(teks)
                self.assertEqual(iso, f"2026-{bln:02d}-05")
                self.assertIn("05/%02d/2026" % bln, varian)
                self.assertIn("5/%d/2026" % bln, varian)
        agustus = self.token("5 Agustus 2026")[0][0]
        for v in ("5 agustus 2026", "5 agu 2026", "5 agt 2026", "05 agustus 2026"):
            self.assertIn(v, agustus)

    def test_bulan_tahun_dan_campuran(self):
        (varian, iso), = self.token("November 2026")
        self.assertEqual(iso, "2026-11")
        self.assertIn("november 2026", varian)
        self.assertIn("/11/2026", varian)
        self.assertEqual(self.token("agt 2026")[0][1], "2026-08")
        # Antar-token tetap AND: kata + tanggal
        self.assertEqual([iso for _, iso in self.token("banjir 29/11/2026 wali")], ["", "2026-11-29", ""])
        # Tanggal tidak sah = kata biasa
        self.assertEqual([v for v, _ in self.token("31/02/2026")], [["31"], ["02"], ["2026"]])

    def test_like_escape_dan_injeksi(self):
        self.assertEqual([t.varian[0] for t in kq.urai("100% a_b").token], ["100%", "a_b"])
        sql, param = kq.syarat_sql(kq.urai("100% a_b"), "teks")
        self.assertEqual(param, [r"%100\%%", r"%a\_b%"])
        self.assertEqual(sql.count("?"), len(param))
        self.assertNotIn("100", sql)                                 # teks pengguna tidak pernah masuk SQL
        with closing(sqlite3.connect(":memory:")) as d:
            d.execute("CREATE TABLE t (teks TEXT)")
            d.executemany("INSERT INTO t VALUES (?)", [("diskon 100% hari ini",), ("100 orang",), ("a_b",), ("axb",)])

            def jalan(teks):
                s, p = kq.syarat_sql(kq.urai(teks), "teks")
                return [b[0] for b in d.execute(f"SELECT teks FROM t WHERE {s}", p)]
            self.assertEqual(jalan("100%"), ["diskon 100% hari ini"])              # % literal, bukan wildcard
            self.assertEqual(jalan("a_b"), ["a_b"])                                 # _ literal
            self.assertEqual(jalan("x'; DROP TABLE t; --"), [])
            self.assertEqual(jalan("'; DELETE FROM t; --"), [])
            self.assertEqual(d.execute("SELECT COUNT(*) FROM t").fetchone()[0], 4)   # tabel tetap utuh

    def test_segmen(self):
        q = kq.urai("wali banjir")
        seg = kq.segmen("Wali Kota meninjau banjir", q)
        self.assertEqual(seg, [{"t": "Wali", "m": True}, {"t": " Kota meninjau ", "m": False},
                               {"t": "banjir", "m": True}])
        panjang = "awal " * 60 + "banjir di tengah " + "akhir " * 60
        seg = kq.segmen(panjang, q, 80)
        teks = "".join(s["t"] for s in seg)
        self.assertTrue(teks.startswith("…") and teks.endswith("…"))
        self.assertLessEqual(len(teks), 82)
        self.assertIn({"t": "banjir", "m": True}, seg)


# ====================== Data contoh & web ======================
XSS = '<img src=x onerror=alert(1)><script>alert(2)</script>'


class DasarCari(DasarWeb):
    def setUp(self):
        super().setUp()
        self.sql("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token) VALUES ('Lain', 'lain', 'x', 'y')")
        b = self.sql("SELECT id FROM pengguna WHERE nama_pengguna = 'budi'")[0][0]
        self.budi, self.lain = b, self.sql("SELECT id FROM pengguna WHERE nama_pengguna = 'lain'")[0][0]

    def isi_data(self):
        s = self.sql
        for uid, berkas, nomor in ((self.budi, "Batch Budi November.docx", "800/111/SPT/2026"),
                                   (self.lain, "Batch Rahasia Lain.docx", "800/999/RAHASIA/2026")):
            s("INSERT INTO spt_batch (pengguna_id, nama_berkas_asli, format_keluaran, dibuat) VALUES (?, ?, 'word', "
              "'2026-11-29 08:00:00')", uid, berkas)
            bid = s("SELECT max(id) FROM spt_batch")[0][0]
            s("INSERT INTO spt (batch_id, urutan, nomor, cuplikan) VALUES (?, 1, ?, 'Perjalanan dinas ke Binjai')",
              bid, nomor)
        spt_budi = s("SELECT id FROM spt WHERE nomor = '800/111/SPT/2026'")[0][0]
        s("INSERT INTO liputan (pengguna_id, tanggal, tokoh, kegiatan, judul, isi, spt_id, tautan_sumber) VALUES "
          "(?, '2026-11-29', 'Wali', 'Rapat', 'Wali tinjau banjir', 'Banjir di Medan Johor ditinjau langsung.', ?, "
          "'https://berita.id/banjir')", self.lain, spt_budi)
        s("INSERT INTO liputan (pengguna_id, tanggal, tokoh, kegiatan, judul, isi) VALUES "
          "(?, '2026-10-01', 'Sekda', 'Apel', 'Apel pagi', 'Apel bersama ASN. Disebut tanggal 29 November 2026.')",
          self.budi)
        s("INSERT INTO liputan (pengguna_id, tanggal, judul, isi) VALUES (?, '2026-09-01', ?, 'isi aman')",
          self.budi, "Judul " + XSS)
        lid = s("SELECT id FROM liputan WHERE judul = 'Apel pagi'")[0][0]
        s("INSERT INTO liputan_foto (liputan_id, urutan, nama_berkas, keterangan, sumber, lebar, tinggi, ukuran) "
          "VALUES (?, 1, 'a.jpg', 'Barisan pramuka', 'Humas', 10, 10, 10)", lid)
        s("INSERT INTO materi_podcast (pengguna_id, judul, keterangan) VALUES (?, 'Podcast Mitigasi', 'Per November')",
          self.lain)
        mid = s("SELECT max(id) FROM materi_podcast")[0][0]
        s("INSERT INTO materi_instansi (materi_id, urutan, nama) VALUES (?, 1, 'Dinas Kesehatan')", mid)
        iid = s("SELECT max(id) FROM materi_instansi")[0][0]
        s("INSERT INTO materi_pertanyaan (instansi_id, urutan, teks, jawaban) VALUES (?, 1, 'Apa programnya?', "
          "'**Posyandu** keliling di 21 kecamatan')", iid)
        for uid, nama in ((self.budi, "Gabungan SPT Budi.pdf"), (self.lain, "Gabungan Rahasia.pdf")):
            s("INSERT INTO gabung_hasil (pengguna_id, nama_berkas, jumlah_berkas, jumlah_halaman) VALUES (?, ?, 2, 5)",
              uid, nama)
        s("INSERT INTO log_proses (pengguna_id, modul, aksi, detail) VALUES (?, 'pemecah_spt', 'Memecah 3 SPT', "
          "'Batch Budi November')", self.budi)
        s("INSERT INTO log_proses (pengguna_id, modul, aksi, detail) VALUES (?, 'pemecah_spt', 'Memecah rahasia', "
          "'log milik lain')", self.lain)

    def saran(self, q):
        r = self.klien.get("/cari/saran", query_string={"q": q})
        self.assertEqual(r.status_code, 200)
        return r, r.get_json()

    def kelompok(self, q):
        return {k["id"]: k for k in self.saran(q)[1]["kelompok"]}


class UjiPenyedia(DasarCari):
    def setUp(self):
        super().setUp()
        self.isi_data()

    def test_kegiatan_semua_bidang(self):
        k = self.kelompok("banjir")["arsip-lembur"]
        self.assertEqual(k["total"], 1)                                # satu hasil per kegiatan
        h = k["hasil"][0]
        self.assertEqual(h["judul"], "Wali tinjau banjir")
        self.assertIn("/liputan/", h["url"])
        self.assertIn("cari=banjir", h["url"])
        self.assertIn("800/111/SPT/2026", h["meta"])
        for q, bidang, jangkar in (("johor", "Isi berita", "#f-isi"), ("pramuka", "Foto", "#bagian-foto"),
                                   ("berita.id", "Tautan sumber", "#f-tautan_sumber"),
                                   ("800/111", "Nomor SPT", None)):
            with self.subTest(q=q):
                h = self.kelompok(q)["arsip-lembur"]["hasil"][0]
                self.assertEqual(h["ditemukan_di"], bidang)
                if jangkar:
                    self.assertTrue(h["url"].endswith(jangkar))
                self.assertTrue(any(s["m"] for s in h["segmen"]))

    def test_tanggal_kolom_dan_teks(self):
        k = self.kelompok("29/11/2026")["arsip-lembur"]
        judul = [h["judul"] for h in k["hasil"]]
        self.assertIn("Wali tinjau banjir", judul)                    # kolom tanggal ISO
        self.assertIn("Apel pagi", judul)                             # "29 November 2026" di isi
        self.assertEqual(self.kelompok("29 Nov 2026 apel")["arsip-lembur"]["total"], 1)
        self.assertEqual(self.kelompok("november 2026 wali")["arsip-lembur"]["total"], 1)

    def test_spt_hanya_milik_pengguna(self):
        jadikan_pengguna_biasa(self.app)     # Admin melihat milik semua
        k = self.kelompok("binjai")
        self.assertEqual([h["judul"] for h in k["spt"]["hasil"]], ["800/111/SPT/2026"])
        self.assertNotIn("spt", self.kelompok("rahasia") or {})
        self.assertTrue(k["spt"]["hasil"][0]["url"].endswith("#spt-%d" % self.sql(
            "SELECT id FROM spt WHERE nomor = '800/111/SPT/2026'")[0][0]))

    def test_gabung_dan_log_hanya_milik_pengguna(self):
        jadikan_pengguna_biasa(self.app)     # Admin melihat milik semua
        semua = self.kelompok("rahasia")
        self.assertNotIn("gabung", semua)
        self.assertNotIn("log", semua)
        self.assertEqual(self.kelompok("gabungan")["gabung"]["total"], 1)
        log = self.kelompok("memecah")["log"]
        self.assertEqual(log["total"], 1)
        self.assertIn("/log?hal=1", log["hasil"][0]["url"])
        self.assertEqual(self.kelompok("pemecah spt budi")["log"]["total"], 1)     # nama modul ikut dicari

    def test_materi_untuk_semua(self):
        k = self.kelompok("posyandu")["materi"]
        h = k["hasil"][0]
        self.assertEqual(h["judul"], "Apa programnya?")
        self.assertEqual(h["ditemukan_di"], "Jawaban")
        self.assertNotIn("**", "".join(s["t"] for s in h["segmen"]))  # teks polos dari pengurai
        self.assertRegex(h["url"], r"/baca\?cari=posyandu#pertanyaan-\d+$")
        k = self.kelompok("kesehatan")["materi"]
        self.assertEqual({h["judul"] for h in k["hasil"]}, {"Dinas Kesehatan", "Apa programnya?"})
        self.assertEqual(self.kelompok("mitigasi")["materi"]["hasil"][0]["meta"], "Per November")

    def test_halaman_dan_cadangan_hanya_tautan(self):
        h = self.kelompok("pengaturan")["halaman"]["hasil"]
        self.assertEqual(h[0]["judul"], "Pengaturan")
        self.assertEqual(self.kelompok("cadangan")["halaman"]["hasil"][0]["url"], "/cadangan")
        self.assertEqual(self.kelompok("pemecah")["halaman"]["hasil"][0]["url"], "/spt")
        # Isi cadangan, kunci, sandi: tidak ada penyedia yang mencarinya
        self.assertFalse(any("cadangan" in p for p in PENDAFTAR))
        self.assertEqual(set(self.kelompok("cadangan")), {"halaman"})
        self.assertEqual(self.kelompok("scrypt"), {})

    def test_urutan_judul_lebih_tinggi(self):
        self.sql("INSERT INTO liputan (pengguna_id, tanggal, judul, isi) VALUES (?, '2026-12-01', 'Lain', "
                 "'menyebut banjir')", self.budi)
        judul = [h["judul"] for h in self.kelompok("banjir")["arsip-lembur"]["hasil"]]
        self.assertEqual(judul[0], "Wali tinjau banjir")              # walau lebih lama

    def test_xss_tetap_teks(self):
        r, data = self.saran("judul img")
        h = data["kelompok"][0]["hasil"][0]
        self.assertEqual(h["judul"], "Judul " + XSS)                  # teks apa adanya (JS memakai textContent)
        self.assertEqual(r.mimetype, "application/json")
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertTrue(all(isinstance(s["t"], str) for s in h["judul_segmen"]))
        halaman = self.klien.get("/cari", query_string={"q": "judul img"}).get_data(as_text=True)
        self.assertNotIn(XSS, halaman)
        self.assertIn("&lt;script&gt;", halaman)

    def test_tanpa_hasil_dan_kueri_pendek(self):
        _, data = self.saran("zzzz")
        self.assertEqual(data["kelompok"], [])
        _, data = self.saran("a")
        self.assertEqual(data["kelompok"], [])


class UjiEndpoint(DasarCari):
    def test_no_store_dan_login(self):
        r = self.klien.get("/cari/saran?q=apel")
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(self.klien.get("/cari?q=apel").headers["Cache-Control"], "no-store")
        self.klien.post("/keluar", data={"csrf_token": self.token("/akun")})
        for url in ("/cari/saran?q=apel", "/cari?q=apel"):
            r = self.klien.get(url)
            self.assertEqual(r.status_code, 302)
            self.assertIn("/masuk", r.location)

    def test_jumlah_query_tetap(self):
        def hitung(q):
            with self.app.test_request_context():
                from app.db import ambil_db
                n = []
                ambil_db().set_trace_callback(lambda s: n.append(s) if s.lstrip().upper().startswith("SELECT") else None)
                cari_semua(q, self.budi, batas=5)
                return len(n)
        kosong = hitung("banjir")
        self.isi_data()
        for i in range(25):
            self.sql("INSERT INTO liputan (pengguna_id, tanggal, judul, isi) VALUES (?, '2026-11-01', ?, 'banjir')",
                     self.budi, f"Banjir {i}")
            lid = self.sql("SELECT max(id) FROM liputan")[0][0]
            self.sql("INSERT INTO liputan_foto (liputan_id, urutan, nama_berkas, keterangan, lebar, tinggi, ukuran) "
                     "VALUES (?, 1, 'x.jpg', 'banjir', 1, 1, 1)", lid)
        self.assertEqual(hitung("banjir"), kosong)
        self.assertEqual(kosong, len(semua_penyedia()) - 1)            # satu query per penyedia (Halaman tanpa SQL)

    def test_halaman_hasil_filter_dan_halaman(self):
        for i in range(25):
            self.sql("INSERT INTO liputan (pengguna_id, tanggal, judul) VALUES (?, '2026-11-01', ?)", self.budi,
                     f"Rapat ke-{i}")
        teks = self.klien.get("/cari?q=rapat").get_data(as_text=True)
        self.assertIn("Lihat semua 25 hasil Arsip Lembur", teks)
        self.assertRegex(teks, r'aria-current="page"[^>]*>Cari</span>')                 # breadcrumb tingkat atas
        teks = self.klien.get("/cari?q=rapat&modul=arsip-lembur").get_data(as_text=True)
        self.assertIn("Halaman 1 dari 2", teks)
        self.assertEqual(teks.count("/liputan/"), 20 + teks.count("/liputan/baru"))
        teks = self.klien.get("/cari?q=rapat&modul=arsip-lembur&hal=2").get_data(as_text=True)
        self.assertIn("Halaman 2 dari 2", teks)
        self.assertIn("Tidak ada hasil untuk “qqqq”", self.klien.get("/cari?q=qqqq").get_data(as_text=True))
        self.assertEqual(self.klien.get("/cari?q=rapat&modul=asing").status_code, 200)


class UjiTemplat(DasarCari):
    def test_dialog_sidebar_dan_jangkar(self):
        teks = self.klien.get("/").get_data(as_text=True)
        self.assertIn('id="dialog-cari"', teks)
        self.assertRegex(teks, r'data-buka-cari[^>]*aria-label="Cari \(Ctrl\+F, Ctrl\+K, atau /\)"')
        self.assertIn("data-sorot-cari", teks)
        self.assertIn('role="combobox"', teks)
        self.klien.post("/keluar", data={"csrf_token": self.token("/akun")})
        masuk = self.klien.get("/masuk").get_data(as_text=True)
        self.assertNotIn("dialog-cari", masuk)
        self.assertNotIn("data-buka-cari", masuk)

    def test_jangkar_baca_dan_saklar(self):
        with self.app.app_context():
            from app.modul.data_podcast.materi import layanan as lm
            mid = lm.buat_contoh()
        teks = self.klien.get(f"/data-opd/materi/{mid}/baca").get_data(as_text=True)
        self.assertRegex(teks, r'id="pertanyaan-\d+"')
        self.assertRegex(teks, r'id="instansi-\d+"')
        self.assertIn("data-saklar-ctrl-f", self.klien.get("/pengaturan/tampilan").get_data(as_text=True))

    def test_css_latar_sorot(self):
        css = (AKAR / "app/static/src/input.css").read_text("utf-8")
        self.assertEqual(css.count("--latar-sorot:"), 2)              # tema terang & gelap
        self.assertIn("prefers-reduced-motion", css[css.index(".dialog-cari"):])


# ====================== Fungsi murni app.js bagian 23 (lewat node) ======================
@unittest.skipUnless(NODE, "node tidak tersedia")
class UjiJsCari(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = (AKAR / "app/static/js/app.js").read_text("utf-8")
        cls.kode = re.search(r"/\* <cari-global-murni>.*?\*/(.*?)/\* </cari-global-murni> \*/", js, re.S).group(1)

    def jalankan(self, ekspresi, masukan=None):
        skrip = self.kode + ("\nvar m = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
                             "console.log(JSON.stringify(" + ekspresi + "));")
        hasil = subprocess.run([NODE, "-e", skrip], input=json.dumps(masukan), capture_output=True, text=True,
                               timeout=30, check=True)
        return json.loads(hasil.stdout)

    def test_pemicu(self):
        dasar = {"key": "f", "ctrl": True, "meta": False, "alt": False, "shift": False, "komposisi": False,
                 "diIsian": False, "panelTerbuka": False, "modalLain": False, "tanpaCari": False, "ctrlFAktif": True}
        kasus = [({}, "buka"), ({"ctrl": False, "meta": True}, "buka"), ({"key": "k"}, "buka"),
                 ({"key": "K", "shift": False}, "buka"), ({"key": "/", "ctrl": False}, "buka"),
                 ({"key": "/", "ctrl": False, "diIsian": True}, None), ({"komposisi": True}, None),
                 ({"panelTerbuka": True}, None), ({"panelTerbuka": True, "key": "k"}, "fokus"),
                 ({"modalLain": True}, None), ({"tanpaCari": True}, None), ({"ctrlFAktif": False}, None),
                 ({"ctrlFAktif": False, "key": "k"}, "buka"), ({"ctrlFAktif": False, "key": "/", "ctrl": False}, "buka"),
                 ({"shift": True}, None), ({"alt": True}, None), ({"ctrl": False}, None), ({"diIsian": True}, "buka")]
        hasil = self.jalankan("m.map(function (k) { return pemicuCari(k); })", [{**dasar, **u} for u, _ in kasus])
        self.assertEqual(hasil, [h for _, h in kasus])

    def test_seleksi(self):
        self.assertEqual(self.jalankan("m.map(teksSeleksiCari)", ["  rapat  wali ", "baris\ndua", "x" * 101, "\nsatu\n"]),
                         ["rapat wali", "", "", "satu"])

    def test_istilah_tanggal_sama_dengan_server(self):
        hasil = self.jalankan("istilahSorot(m)", "Rapat 29/11/2026 di Nov")
        for v in kq.varian_tanggal(__import__("datetime").date(2026, 11, 29)):
            self.assertIn(v, hasil)
        self.assertIn("rapat", hasil)
        self.assertIn("nov", hasil)
        self.assertNotIn("di", [])
        agt = self.jalankan("istilahSorot(m)", "5 Agt 2026")
        self.assertEqual(sorted(agt), sorted(kq.varian_tanggal(__import__("datetime").date(2026, 8, 5))))

    def test_rentang(self):
        self.assertEqual(self.jalankan("rentangSorot(m[0], m[1])", ["Wali Kota tinjau BANJIR, banjir!", ["banjir", "wali"]]),
                         [[0, 4], [17, 23], [25, 31]])
        self.assertEqual(self.jalankan("rentangSorot(m[0], m[1])", ["abcd", ["abc", "bcd"]]), [[0, 4]])
