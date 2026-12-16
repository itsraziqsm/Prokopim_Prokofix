"""Uji fitur Cari Berita (Arsip Lembur): sumber pencarian, akun Instagram, tautan sumber berita, kelengkapan,
cadangan/pemulihan, dan fungsi murni pembentuk URL di app.js (lewat node; dilewati bila node tidak ada).
Jalankan: python -m unittest -v tests.test_cari_berita"""
import html
import json
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from docx import Document

from app import create_app
from app.cadangan import basisdata, pulihkan
from app.modul.arsip_liputan import cari_berita as cb
from app.modul.arsip_liputan.kelengkapan import daftar_kelengkapan
from app.modul.arsip_liputan.teks import TAUTAN_MAKS, daftar_tautan, rapikan_tautan
from tests import fixture_liputan as fl
from tests.test_cadangan import SANDI, DasarCadangan

AKAR = Path(__file__).resolve().parent.parent


# ====================== Validasi murni ======================
class UjiValidasi(unittest.TestCase):
    def test_templat_sah(self):
        for t in [s[1] for s in cb.SUMBER_AWAL] + ["http://berita.go.id/cari?q={kata_kunci}&t={tanggal_iso}",
                                                  "https://a.id/{tokoh}/{kegiatan}/{judul}/{tanggal}",
                                                  "https://a.id/?q={kata_kunci}+{tanggal_dmy}+{penanda}"]:
            self.assertEqual(cb.periksa_templat(t), t)
        self.assertEqual(cb.periksa_templat("  https://a.id/?q={kata_kunci}  "), "https://a.id/?q={kata_kunci}")

    def test_templat_ditolak(self):
        kasus = {
            "": "Isi templat",
            "ftp://a.id/{kata_kunci}": "http",
            "javascript:alert(1)//{kata_kunci}": "http",
            "www.google.com/search?q={kata_kunci}": "http",
            "https://{akun_ig}.com/": "nama situs",              # nama situs wajib tertulis, bukan penanda
            "https:///jalur": "nama situs",
            "https://a.id/cari?q={kata_kunci} berita": "spasi",
            "https://a.id/?q={kata_kunci}&x={rahasia}": r"\{rahasia\} tidak dikenal",
            "https://a.id/?q={KATA_KUNCI}": "tidak dikenal",
            "https://a.id/?q={kata_kunci}&{tbs}": r"\{tbs\} tidak dikenal",          # penanda versi pertama
            "https://a.id/?q={kata_kunci": "Kurung kurawal",
            "https://a.id/?q=kata_kunci}": "Kurung kurawal",
            "https://a.id/" + "x" * cb.TEMPLAT_MAKS: "maksimal",
        }
        for templat, pola in kasus.items():
            with self.subTest(templat=templat[:60]), self.assertRaises(cb.GalatSumber) as k:
                cb.periksa_templat(templat)
            self.assertRegex(str(k.exception), pola)

    def test_nama(self):
        self.assertEqual(cb.periksa_nama("  Media   Lokal \n"), "Media Lokal")
        for salah in ("", "   ", "x" * (cb.NAMA_MAKS + 1)):
            with self.assertRaises(cb.GalatSumber):
                cb.periksa_nama(salah)

    def test_normalisasi_akun_ig(self):
        for masukan in ("@ProkopimMedan", "prokopimmedan", "  @prokopimmedan  ",
                        "https://www.instagram.com/prokopimmedan/", "https://www.instagram.com/prokopimmedan/?hl=id",
                        "instagram.com/prokopimmedan", "http://m.instagram.com/prokopimmedan#x",
                        "https://instagram.com//prokopimmedan/reels/"):
            with self.subTest(masukan=masukan):
                self.assertEqual(cb.normalkan_akun_ig(masukan), "prokopimmedan")
        self.assertEqual(cb.normalkan_akun_ig("pemko.medan_1"), "pemko.medan_1")
        self.assertEqual(cb.normalkan_akun_ig(""), "")
        self.assertEqual(cb.normalkan_akun_ig("   "), "")
        for salah in ("akun dengan spasi", "akun/lain", "https://facebook.com/akun", "a" * 31, "@", "akun<script>"):
            with self.subTest(salah=salah), self.assertRaises(cb.GalatSumber):
                cb.normalkan_akun_ig(salah)

    def test_penanda_sumber(self):
        self.assertEqual(cb.normalkan_penanda("  prokopim   medan "), "prokopim medan")
        self.assertEqual(cb.normalkan_penanda(""), "")
        for salah in ("x" * (cb.PENANDA_MAKS + 1), "a{b}"):
            with self.assertRaises(cb.GalatSumber):
                cb.normalkan_penanda(salah)

    def test_buang_tbs(self):
        self.assertEqual(cb.buang_tbs("https://a.id/?q={kata_kunci}&{tbs}"), "https://a.id/?q={kata_kunci}")
        self.assertEqual(cb.buang_tbs("https://a.id/?{tbs}&q={kata_kunci}"), "https://a.id/?q={kata_kunci}")
        self.assertEqual(cb.buang_tbs("https://a.id/?q={kata_kunci}&{tbs}&x=1"), "https://a.id/?q={kata_kunci}&x=1")

    def test_rapikan_tautan(self):
        teks = ("https://a.id/1\n\n  https://a.id/1  \nhttp://b.id/x?y=1​\nbukan tautan\nftp://c.id/f\n"
                "javascript:alert(1)\nhttps:///tanpa-situs\nhttps://a.id/ber spasi")
        self.assertEqual(rapikan_tautan(teks), (["https://a.id/1", "http://b.id/x?y=1"], 5, 0))
        banyak = "\n".join(f"https://a.id/{i}" for i in range(TAUTAN_MAKS + 3))
        daftar, bukan, lebih = rapikan_tautan(banyak)
        self.assertEqual((len(daftar), bukan, lebih), (TAUTAN_MAKS, 0, 3))
        self.assertEqual(rapikan_tautan(""), ([], 0, 0))
        self.assertEqual(daftar_tautan("https://a.id/1\nhttps://b.id/2"), ["https://a.id/1", "https://b.id/2"])
        self.assertEqual(daftar_tautan(None), [])

    def test_kelengkapan_tautan(self):
        def butir(isian):
            return next(b for b in daftar_kelengkapan(isian) if b["kunci"] == "tautan")
        kosong = butir({})
        self.assertFalse(kosong["wajib"])
        self.assertFalse(kosong["lengkap"])
        self.assertEqual(kosong["target"], "f-tautan_sumber")
        isi = butir({"tautan_sumber": "https://a.id/1\nhttps://a.id/1\nbukan\nhttps://b.id/2"})
        self.assertTrue(isi["lengkap"])
        self.assertEqual(isi["detail"], "2 tautan")
        kunci = [b["kunci"] for b in daftar_kelengkapan({}) if not b["wajib"]]
        self.assertEqual(kunci.index("tautan"), kunci.index("spt") + 1)      # urutan sesuai formulir


# ====================== Web: seed, Pengaturan, formulir ======================
class DasarWeb(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.instance = self.folder / "instance"
        self.app = create_app({"TESTING": True}, instance_path=str(self.instance))
        self.klien = self.app.test_client()
        self.klien.post("/siapkan", data={"csrf_token": self.token("/siapkan"), "nama_lengkap": "Budi Santoso",
                                          "nama_pengguna": "budi", "sandi": "rahasia123", "konfirmasi": "rahasia123"})

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def token(self, url="/pengaturan/cari-berita"):
        teks = self.klien.get(url).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', teks).group(1)

    def post(self, url, **data):
        return self.klien.post(url, data={"csrf_token": self.token(), **data})

    def sumber(self):
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d:
            d.row_factory = sqlite3.Row
            return [dict(b) for b in d.execute("SELECT * FROM sumber_cari ORDER BY urutan, id")]

    def sql(self, perintah, *param):
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d, d:
            return d.execute(perintah, param).fetchall()

    def panel(self, url="/liputan/baru"):
        teks = self.klien.get(url).get_data(as_text=True)
        cocok = re.search(r'data-sumber="([^"]*)"', teks)
        return teks, json.loads(html.unescape(cocok.group(1))) if cocok else None


class UjiSeed(DasarWeb):
    def test_seed_sekali(self):
        nama = [s["nama"] for s in self.sumber()]
        self.assertEqual(nama, [n for n, *_ in cb.SUMBER_AWAL])
        self.assertTrue(nama[0].startswith("Instagram"))
        self.assertEqual([s["urutan"] for s in self.sumber()], [1, 2, 3, 4, 5])
        self.assertEqual([s["templat"] for s in self.sumber()], [t for _, t, _ in cb.SUMBER_AWAL])
        # Hanya Google Web yang dicentang bawaan
        self.assertEqual([s["nama"] for s in self.sumber() if s["centang_bawaan"]], ["Google Web"])
        self.assertTrue(all(s["aktif"] for s in self.sumber()))
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_PENANDA), [("prokopim",)])
        # Aplikasi dinyalakan ulang -> tidak terisi dua kali
        create_app({"TESTING": True}, instance_path=str(self.instance))
        self.assertEqual(len(self.sumber()), 5)

    def test_tidak_diisi_ulang_setelah_semua_dihapus(self):
        for s in self.sumber():
            self.assertEqual(self.post(f"/pengaturan/sumber-cari/{s['id']}", aksi="hapus").status_code, 302)
        create_app({"TESTING": True}, instance_path=str(self.instance))
        self.assertEqual(self.sumber(), [])
        teks, data = self.panel()
        self.assertEqual(data, [])
        self.assertIn("Belum ada sumber pencarian aktif", teks)

    def test_database_lama_tanpa_tabel(self):
        """Database versi lama (mis. hasil pemulihan cadangan lama): tabel & kolom dibuat, data awal diisi."""
        self.sql("DROP TABLE sumber_cari")
        self.sql("DROP TABLE pengaturan")
        self.sql("ALTER TABLE liputan DROP COLUMN tautan_sumber")
        create_app({"TESTING": True}, instance_path=str(self.instance))
        self.assertEqual(len(self.sumber()), 5)
        self.assertIn("tautan_sumber", [b[1] for b in self.sql("PRAGMA table_info(liputan)")])


    def test_migrasi_versi_pertama(self):
        """Database dari versi pertama Cari berita ({tbs}): bawaan lama diganti, sumber buatan pengguna tetap
        (tanpa {tbs}) di bawah sumber baru; kata penanda yang sudah diatur tidak ditimpa."""
        self.sql("DELETE FROM sumber_cari")
        self.sql("DELETE FROM pengaturan")
        lama = [("Instagram Prokopim (profil)", cb.TEMPLAT_AWAL_LAMA[0]), ("Google Web", cb.TEMPLAT_AWAL_LAMA[2]),
                ("Media Lokal", "https://lokal.id/?q={kata_kunci}&{tbs}"), ("Google Berita", cb.TEMPLAT_AWAL_LAMA[3])]
        for i, (nama, templat) in enumerate(lama, 1):
            self.sql("INSERT INTO sumber_cari (nama, templat, aktif, urutan) VALUES (?, ?, 1, ?)", nama, templat, i)
        self.sql("INSERT INTO pengaturan (nama, nilai) VALUES (?, '1')", cb.PENGATURAN_LAMA)
        self.sql("INSERT INTO pengaturan (nama, nilai) VALUES (?, '')", cb.PENGATURAN_PENANDA)
        create_app({"TESTING": True}, instance_path=str(self.instance))
        self.assertEqual([(s["nama"], s["templat"], s["urutan"]) for s in self.sumber()],
                         [(n, t, i) for i, (n, t, _) in enumerate(cb.SUMBER_AWAL, 1)]
                         + [("Media Lokal", "https://lokal.id/?q={kata_kunci}", 6)])
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_PENANDA), [("",)])
        self.assertEqual(self.sql("SELECT 1 FROM pengaturan WHERE nama = ?", cb.PENGATURAN_LAMA), [])
        create_app({"TESTING": True}, instance_path=str(self.instance))
        self.assertEqual(len(self.sumber()), 6)                                  # sekali saja

    def test_migrasi_versi_kedua(self):
        """Versi ke-2 (4 sumber, semua dicentang): Google Web disisipkan di urutan ke-2, hanya ia yang dicentang
        bawaan; sumber lain (urutan, aktif, buatan pengguna) tidak berubah."""
        self.sql("DELETE FROM sumber_cari")
        self.sql("DELETE FROM pengaturan")
        lama = [s for s in cb.SUMBER_AWAL if s is not cb.GOOGLE_WEB] + [("Media Lokal", "https://lokal.id/?q={kata_kunci}", 0)]
        for i, (nama, templat, _) in enumerate(lama, 1):
            self.sql("INSERT INTO sumber_cari (nama, templat, aktif, urutan) VALUES (?, ?, ?, ?)",
                     nama, templat, 0 if nama == "Google Gambar" else 1, i)
        self.sql("INSERT INTO pengaturan (nama, nilai) VALUES (?, '1')", cb.PENGATURAN_VERSI_2)
        self.sql("INSERT INTO pengaturan (nama, nilai) VALUES (?, 'humas')", cb.PENGATURAN_PENANDA)
        create_app({"TESTING": True}, instance_path=str(self.instance))
        self.assertEqual([(s["nama"], s["urutan"], s["aktif"], s["centang_bawaan"]) for s in self.sumber()], [
            ("Instagram Prokopim (profil)", 1, 1, 0), ("Google Web", 2, 1, 1), ("Google AI (tanggal angka)", 3, 1, 0),
            ("Google AI (tanggal huruf)", 4, 1, 0), ("Google Gambar", 5, 0, 0), ("Media Lokal", 6, 1, 0)])
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_PENANDA), [("humas",)])
        self.assertEqual(self.sql("SELECT 1 FROM pengaturan WHERE nama = ?", cb.PENGATURAN_VERSI_2), [])
        create_app({"TESTING": True}, instance_path=str(self.instance))
        self.assertEqual(len(self.sumber()), 6)                                  # sekali saja


class UjiPengaturan(DasarWeb):
    def test_depan_hanya_kartu_navigasi(self):
        teks = self.klien.get("/pengaturan").get_data(as_text=True)
        for url in ("/pengaturan/tampilan", "/pengaturan/cari-berita", "/pengaturan/tokoh", "/pengaturan/petugas",
                    "/pengaturan/penandatangan"):
            self.assertIn(f'href="{url}"', teks)
            sub = self.klien.get(url)
            self.assertEqual(sub.status_code, 200, url)
            sub = sub.get_data(as_text=True)
            self.assertIn('aria-label="Breadcrumb"', sub)
            self.assertIn('href="/pengaturan"', sub)
            self.assertIn('href="/pengaturan" title="Pengaturan" aria-current="page"', sub)   # sidebar tetap aktif
        self.assertNotIn('method="post"', teks)                                   # depan: navigasi saja
        self.assertNotIn("data-pilihan-tema", teks)                               # isi pindah ke sub-halaman
        self.assertIn("5 sumber aktif", teks)

    def test_daftar_di_panel_sendiri_di_bawah_formulir(self):
        self.post("/pengaturan/tokoh", tokoh_baru="Wali")
        self.post("/pengaturan/petugas", nama_pt_baru="Budi", jabatan_pt_baru="Staf")
        self.post("/pengaturan/penandatangan", jabatan_ttd_baru="Kabag", nama_ttd_baru="Ani")
        for url, aksi_tambah, wadah in (("/pengaturan/cari-berita", "/pengaturan/sumber-cari", "wadah-sumber"),
                                        ("/pengaturan/tokoh", '/pengaturan/tokoh"', "wadah-tokoh"),
                                        ("/pengaturan/penandatangan", '/pengaturan/penandatangan"', "wadah-penandatangan")):
            teks = self.klien.get(url).get_data(as_text=True)
            i_form, i_saring = teks.index(f'action="{aksi_tambah}'.rstrip('"')), teks.index(f'data-saring="#{wadah}"')
            self.assertLess(i_form, i_saring, url)                               # formulir dulu, daftar di bawahnya
            self.assertIn(f'id="{wadah}"', teks)
            self.assertGreater(teks.count('class="panel'), 1, url)               # panel terpisah
            self.assertIn("data-saring-teks=", teks)
        # Daftar petugas: formulir Tambah ada di modal (di bawah tabel), dibuka tombol di bilah alat
        teks = self.klien.get("/pengaturan/petugas").get_data(as_text=True)
        self.assertLess(teks.index('data-saring="#wadah-petugas"'), teks.index('<dialog id="dialog-tambah-petugas"'))
        self.assertIn('action="/pengaturan/petugas"', teks)

    def test_galat_tampil_di_sub_halaman(self):
        r = self.post("/pengaturan/sumber-cari", nama_baru="", templat_baru="https://a.id/?q={kata_kunci}")
        self.assertEqual(r.status_code, 400)
        teks = r.get_data(as_text=True)
        self.assertIn('id="cari-berita"', teks)
        self.assertNotIn('id="daftar-tokoh"', teks)

    def test_halaman(self):
        teks = self.klien.get("/pengaturan/cari-berita").get_data(as_text=True)
        self.assertIn('id="cari-berita"', teks)
        for nama, *_ in cb.SUMBER_AWAL:
            self.assertIn(html.escape(nama), teks)

    def test_akun_ig_dan_penanda(self):
        r = self.post("/pengaturan/cari-berita", akun_ig="https://www.instagram.com/ProkopimMedan/?hl=id",
                      penanda_sumber="  prokopim  medan ")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_AKUN_IG),
                         [("prokopimmedan",)])
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_PENANDA),
                         [("prokopim medan",)])
        teks = self.klien.get("/pengaturan/cari-berita").get_data(as_text=True)
        self.assertIn('value="prokopimmedan"', teks)
        self.assertIn('value="prokopim medan"', teks)
        r = self.post("/pengaturan/cari-berita", akun_ig="bukan akun!", penanda_sumber="baru")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Akun Instagram hanya berisi", r.get_data(as_text=True))
        self.assertIn('value="baru"', r.get_data(as_text=True))                  # ketikan tidak hilang
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_AKUN_IG),
                         [("prokopimmedan",)])                                   # nilai lama tetap
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_PENANDA),
                         [("prokopim medan",)])                                  # tidak disimpan sebagian
        self.post("/pengaturan/cari-berita", akun_ig="", penanda_sumber="")    # keduanya boleh kosong
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_AKUN_IG), [("",)])
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_PENANDA), [("",)])
        self.assertIn('data-penanda=""', self.klien.get("/liputan/baru").get_data(as_text=True))

    def test_tambah_ubah_aktif_geser_hapus(self):
        r = self.post("/pengaturan/sumber-cari", nama_baru="  Media   Lokal ",
                      templat_baru="https://berita.contoh.id/cari?q={kata_kunci}")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.location.endswith("/pengaturan/cari-berita"))
        baru = self.sumber()[-1]
        self.assertEqual((baru["nama"], baru["urutan"], baru["aktif"], baru["centang_bawaan"]), ("Media Lokal", 6, 1, 0))
        sid = baru["id"]

        r = self.post(f"/pengaturan/sumber-cari/{sid}", aksi="simpan", **{
            f"nama_{sid}": "Media Daerah", f"templat_{sid}": "https://daerah.id/?s={kata_kunci}&d={tanggal_iso}",
            f"centang_{sid}": "1"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sumber()[-1]["centang_bawaan"], 1)
        self.assertIn("Dicentang bawaan", self.klien.get("/pengaturan/cari-berita").get_data(as_text=True))
        self.assertEqual(self.sumber()[-1]["templat"], "https://daerah.id/?s={kata_kunci}&d={tanggal_iso}")

        self.post(f"/pengaturan/sumber-cari/{sid}", aksi="nonaktif")
        self.assertEqual(self.sumber()[-1]["aktif"], 0)
        _, data = self.panel()
        self.assertNotIn(sid, [s["id"] for s in data])                      # nonaktif tidak tampil di formulir
        self.post(f"/pengaturan/sumber-cari/{sid}", aksi="aktif")
        self.assertEqual(self.sumber()[-1]["aktif"], 1)

        r = self.post(f"/pengaturan/sumber-cari/{sid}", aksi="naik")
        self.assertIn(f"fokus=naik-sumber-{sid}", r.location)
        self.assertEqual([s["id"] for s in self.sumber()].index(sid), 4)
        self.assertEqual([s["urutan"] for s in self.sumber()], [1, 2, 3, 4, 5, 6])
        pertama = self.sumber()[0]["id"]
        self.post(f"/pengaturan/sumber-cari/{pertama}", aksi="naik")             # sudah paling atas: tetap
        self.assertEqual(self.sumber()[0]["id"], pertama)
        r = self.post(f"/pengaturan/sumber-cari/{sid}", aksi="turun")
        self.assertIn(f"fokus=turun-sumber-{sid}", r.location)
        self.assertEqual(self.sumber()[-1]["id"], sid)
        _, data = self.panel()
        self.assertEqual(data[-1]["id"], sid)                                    # urutan formulir = urutan Pengaturan

        self.post(f"/pengaturan/sumber-cari/{sid}", aksi="hapus")
        self.assertNotIn(sid, [s["id"] for s in self.sumber()])
        self.assertEqual(self.post(f"/pengaturan/sumber-cari/{sid}", aksi="hapus").status_code, 404)
        self.assertEqual(self.post(f"/pengaturan/sumber-cari/{pertama}", aksi="lain").status_code, 400)
        aksi_log = [b[0] for b in self.sql("SELECT aksi FROM log_proses WHERE modul = 'arsip_liputan'")]
        for a in ("Tambah sumber pencarian", "Ubah sumber pencarian", "Hapus sumber pencarian"):
            self.assertIn(a, aksi_log)

    def test_isian_salah_ditampilkan_inline(self):
        jumlah = len(self.sumber())
        r = self.post("/pengaturan/sumber-cari", nama_baru="", templat_baru="https://a.id/?q={rahasia}")
        self.assertEqual(r.status_code, 400)
        teks = r.get_data(as_text=True)
        self.assertIn("Isi nama sumber.", teks)
        self.assertIn("Penanda {rahasia} tidak dikenal.", teks)
        self.assertIn("https://a.id/?q={rahasia}", teks)                         # ketikan tidak hilang
        self.assertEqual(len(self.sumber()), jumlah)

        sid = self.sumber()[0]["id"]
        sebelum = self.sumber()[0]
        r = self.post(f"/pengaturan/sumber-cari/{sid}", aksi="simpan",
                      **{f"nama_{sid}": "Baru", f"templat_{sid}": "bukan-url"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("harus diawali http", r.get_data(as_text=True))
        self.assertEqual(self.sumber()[0], sebelum)

    def test_batas_jumlah(self):
        for i in range(cb.SUMBER_MAKS - len(self.sumber())):
            self.sql("INSERT INTO sumber_cari (nama, templat, urutan) VALUES (?, 'https://a.id/', ?)", f"s{i}", 10 + i)
        r = self.post("/pengaturan/sumber-cari", nama_baru="Lebih", templat_baru="https://a.id/?q={kata_kunci}")
        self.assertEqual(r.status_code, 400)
        self.assertIn(f"Maksimal {cb.SUMBER_MAKS} sumber", r.get_data(as_text=True))

    def test_tanpa_csrf_ditolak(self):
        r = self.klien.post("/pengaturan/sumber-cari", data={"nama_baru": "X", "templat_baru": "https://a.id/"})
        self.assertEqual(r.status_code, 400)
        r = self.klien.post("/pengaturan/cari-berita", data={"akun_ig": "x", "penanda_sumber": "y"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(self.sumber()), 5)
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_PENANDA), [("prokopim",)])


class UjiFormulir(DasarWeb):
    def buat(self, **ubah):
        data = {"csrf_token": self.token("/liputan/baru"), "tanggal": "2026-10-13", "tokoh": "Wali",
                "kegiatan": "Zoom Meeting", "judul": "Wali Kota Ikuti Zoom Meeting", "isi": fl.ISI_CONTOH,
                "foto_per_lembar": "3", "status": "draf", "pakai_spt": "tidak", "spt_id": ""}
        data.update(ubah)
        r = self.klien.post("/liputan/baru", data=data)
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:500])
        return int(r.location.split("/liputan/")[1].split("#")[0]), r

    def test_panel_dan_json_aman(self):
        self.post("/pengaturan/sumber-cari", nama_baru='Media "<Lokal>" & \'Kita\'',
                  templat_baru="https://a.id/?q={kata_kunci}")
        teks, data = self.panel()
        self.assertIn("data-cari-berita", teks)
        self.assertNotIn('Media "<Lokal>"', teks)                                # tidak lolos tanpa escape
        self.assertEqual(data[-1]["nama"], 'Media "<Lokal>" & \'Kita\'')
        self.assertEqual(len(data), 6)
        self.assertIn('data-penanda="prokopim"', teks)
        # Akun IG kosong: sumber ber-{akun_ig} nonaktif + petunjuk ke Pengaturan
        self.assertEqual([s["bisa"] for s in data], [False, True, True, True, True, True])
        self.assertEqual([s["butuh_akun"] for s in data], [True, False, False, False, False, False])
        self.assertEqual(len(re.findall(r"data-sumber-cari\s+disabled", teks)), 1)
        # Bawaan hanya Google Web yang dicentang
        self.assertEqual([s["nama"] for s in data if s["centang"]], ["Google Web"])
        self.assertEqual(len(re.findall(r"data-sumber-cari\s+checked", teks)), 1)
        # Cari berita = kartu sendiri, setelah Data kegiatan dan sebelum Isi berita
        self.assertLess(teks.index('id="judul-data"'), teks.index('id="judul-cari"'))
        self.assertLess(teks.index('id="judul-cari"'), teks.index('id="judul-isi"'))
        self.assertRegex(teks, r'<section class="panel[^"]*" aria-labelledby="judul-cari" data-cari-berita hidden')
        self.assertIn("akunnya belum diisi", teks)
        self.post("/pengaturan/cari-berita", akun_ig="@prokopim", penanda_sumber="prokopim")
        teks, data = self.panel()
        self.assertTrue(all(s["bisa"] for s in data))
        self.assertNotIn("akunnya belum diisi", teks)
        self.assertIn('data-akun-ig="prokopim"', teks)
        # Tanpa tokoh, chip Tokoh disembunyikan
        self.assertRegex(teks, r"data-wadah-tokoh\s+hidden")
        # Panduan izin pop-up (tersembunyi sampai ada tab yang diblokir), untuk Chrome/Edge dan Firefox
        panduan = re.search(r"<div[^>]*data-panduan-popup hidden>(.*?)</section>", teks, re.S)
        self.assertIsNotNone(panduan)
        for isi in ('data-panduan-browser="chromium"', 'data-panduan-browser="firefox"', "data-daftar-manual",
                    "Selalu izinkan", "data-salin-situs", "data-salin-pengaturan"):
            self.assertIn(isi, panduan.group(1))
        # Isian panel tidak punya name -> tidak ikut tersimpan
        self.assertNotRegex(teks, r'<input[^>]*data-kata-kunci[^>]*name=')

    def test_kata_kunci_awal_dan_referrer(self):
        lid, _ = self.buat()
        r = self.klien.get(f"/liputan/{lid}")
        self.assertEqual(r.headers.get("Referrer-Policy"), "same-origin")
        teks = r.get_data(as_text=True)
        self.assertIn('value="Wali Zoom Meeting"', teks)                         # tokoh + kegiatan, tanpa judul
        self.assertIn('Tokoh: <span data-label-tokoh>Wali</span>', teks)
        self.assertNotRegex(teks, r"data-wadah-tokoh\s+hidden")
        self.assertNotRegex(teks, r'<input[^>]*data-pakai-tokoh[^>]*name=')

    def test_simpan_tautan(self):
        isian = "https://a.id/1\nhttps://a.id/1\n\nbukan tautan\njavascript:alert(1)\nhttp://b.id/2?x=<y>"
        lid, r = self.buat(tautan_sumber=isian)
        self.assertEqual(self.sql("SELECT tautan_sumber FROM liputan WHERE id = ?", lid),
                         [("https://a.id/1\nhttp://b.id/2?x=<y>",)])
        teks = self.klien.get(r.location).get_data(as_text=True)
        self.assertIn("2 baris di Tautan sumber berita bukan tautan", teks)
        self.assertIn('href="https://a.id/1" target="_blank" rel="noopener noreferrer"', teks)
        self.assertNotIn('href="javascript', teks)
        self.assertNotIn("<y>", teks)
        # Simpan ulang lewat /simpan: lebih dari batas -> dipotong, pesan info
        data = {"csrf_token": self.token(f"/liputan/{lid}"), "tanggal": "2026-10-13", "tokoh": "Wali",
                "kegiatan": "Zoom Meeting", "judul": "J", "isi": "Isi", "foto_per_lembar": "3", "status": "draf",
                "pakai_spt": "tidak", "spt_id": "",
                "tautan_sumber": "\n".join(f"https://a.id/{i}" for i in range(TAUTAN_MAKS + 2))}
        r = self.klien.post(f"/liputan/{lid}/simpan", data=data, follow_redirects=True)
        self.assertIn(f"maksimal {TAUTAN_MAKS}; 2 tautan terakhir tidak disimpan", r.get_data(as_text=True))
        tersimpan = self.sql("SELECT tautan_sumber FROM liputan WHERE id = ?", lid)[0][0].split("\n")
        self.assertEqual(len(tersimpan), TAUTAN_MAKS)

    def test_ekspor_word_tidak_memuat_tautan(self):
        lid, _ = self.buat(tautan_sumber="https://rahasia.contoh.id/berita-1")
        jalur = self.folder / "uji.docx"
        with self.app.app_context():
            from app.db import ambil_db
            from app.modul.arsip_liputan import ekspor
            ekspor.buat_dokumen(dict(ambil_db().execute("SELECT * FROM liputan WHERE id = ?", (lid,)).fetchone()),
                                [], jalur)
        teks = "\n".join(p.text for p in Document(jalur).paragraphs)
        self.assertIn("Wali Kota Ikuti Zoom Meeting", teks)
        self.assertNotIn("rahasia.contoh.id", teks)


# ====================== Cadangan & pemulihan ======================
class UjiCadangan(DasarCadangan):
    def ubah_data_a(self):
        with self.app.app_context():
            from app.db import ambil_db
            cb.simpan_akun_ig("@prokopim")
            cb.simpan_penanda_sumber("humas medan")
            cb.tambah_sumber("Media Lokal", "https://lokal.id/?q={kata_kunci}")
            cb.atur_aktif(cb.daftar_sumber()[0]["id"], False)
            db = ambil_db()
            db.execute("INSERT INTO liputan (pengguna_id, tanggal, tokoh, kegiatan, judul, isi, tautan_sumber) "
                       "VALUES (1, '2026-10-13', 'Wali', 'Rapat', 'J', 'Isi', 'https://a.id/1\nhttps://b.id/2')")
            db.commit()

    def baca(self, folder, sql):
        with closing(sqlite3.connect(folder / "superapp.db")) as d:
            return d.execute(sql).fetchall()

    def test_tabel_baru_ikut_dan_dipulihkan(self):
        self.ubah_data_a()
        self.siapkan_sandi()
        hasil = self.buat_cadangan()
        tujuan, templat_b, _, _ = self.instance_lain()
        self.assertEqual(len(self.baca(tujuan, "SELECT * FROM sumber_cari")), 5)        # data awal instance B
        pulihkan.pulihkan(jalur_zip=hasil["jalur"], instance=tujuan, folder_templat=templat_b, sandi=SANDI,
                          konfirmasi=lambda: "PULIHKAN", tampil=lambda b: None)
        self.assertEqual(self.baca(tujuan, "SELECT nama, aktif FROM sumber_cari ORDER BY urutan")[-1],
                         ("Media Lokal", 1))
        self.assertEqual(self.baca(tujuan, "SELECT aktif FROM sumber_cari ORDER BY urutan")[0], (0,))
        self.assertEqual(self.baca(tujuan, f"SELECT nilai FROM pengaturan WHERE nama = '{cb.PENGATURAN_AKUN_IG}'"),
                         [("prokopim",)])
        self.assertEqual(self.baca(tujuan, f"SELECT nilai FROM pengaturan WHERE nama = '{cb.PENGATURAN_PENANDA}'"),
                         [("humas medan",)])
        self.assertIn(("https://a.id/1\nhttps://b.id/2",), self.baca(tujuan, "SELECT tautan_sumber FROM liputan"))
        # Dinyalakan ulang: tidak diisi data awal lagi (penanda ikut dipulihkan)
        create_app({"TESTING": True, "FOLDER_TEMPLAT": str(templat_b)}, instance_path=str(tujuan))
        self.assertEqual(len(self.baca(tujuan, "SELECT * FROM sumber_cari")), 6)

    def test_simpan_otomatis_lembur_ikut_dipulihkan(self):
        """Pengaturan > Arsip Lembur "Simpan otomatis" (tabel pengaturan) ikut cadangan & pemulihan."""
        from app.modul.arsip_liputan import layanan as lembur
        with self.app.app_context():
            lembur.atur_simpan_otomatis(True)
        self.siapkan_sandi()
        hasil = self.buat_cadangan()
        tujuan, templat_b, _, _ = self.instance_lain()
        sql = f"SELECT nilai FROM pengaturan WHERE nama = '{lembur.PENGATURAN_SIMPAN_OTOMATIS}'"
        self.assertEqual(self.baca(tujuan, sql), [])                                    # instance B: bawaan mati
        pulihkan.pulihkan(jalur_zip=hasil["jalur"], instance=tujuan, folder_templat=templat_b, sandi=SANDI,
                          konfirmasi=lambda: "PULIHKAN", tampil=lambda b: None)
        self.assertEqual(self.baca(tujuan, sql), [("1",)])
        app_b = create_app({"TESTING": True, "FOLDER_TEMPLAT": str(templat_b)}, instance_path=str(tujuan))
        with app_b.app_context():
            self.assertTrue(lembur.simpan_otomatis_aktif())

    def test_cadangan_lama_tanpa_tabel_baru(self):
        """Cadangan dari versi sebelum Cari Berita: lolos validasi, dipulihkan, lalu tabel/kolom/data awal dibuat."""
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d, d:
            d.execute("INSERT INTO liputan (pengguna_id, tanggal, tokoh, kegiatan, judul, isi) "
                      "VALUES (1, '2026-10-13', 'Wali', 'Rapat', 'Lama', 'Isi')")
            d.execute("DROP TABLE sumber_cari")
            d.execute("DROP TABLE pengaturan")
            d.execute("ALTER TABLE liputan DROP COLUMN tautan_sumber")
        salinan = self.akar / "lama.db"
        with closing(sqlite3.connect(self.instance / "superapp.db")) as asal, \
                closing(sqlite3.connect(salinan)) as tujuan_db:
            asal.backup(tujuan_db)
        basisdata.validasi_db(salinan)                                                  # tidak melempar

        self.siapkan_sandi()
        hasil = self.buat_cadangan(jenis="database")
        tujuan, templat_b, _, _ = self.instance_lain()
        pulihkan.pulihkan(jalur_zip=hasil["jalur"], instance=tujuan, folder_templat=templat_b, sandi=SANDI,
                          konfirmasi=lambda: "PULIHKAN", tampil=lambda b: None)
        self.assertNotIn("tautan_sumber", [b[1] for b in self.baca(tujuan, "PRAGMA table_info(liputan)")])
        create_app({"TESTING": True, "FOLDER_TEMPLAT": str(templat_b)}, instance_path=str(tujuan))
        self.assertEqual([b[0] for b in self.baca(tujuan, "SELECT nama FROM sumber_cari ORDER BY urutan")],
                         [n for n, *_ in cb.SUMBER_AWAL])
        self.assertEqual(self.baca(tujuan, "SELECT judul, tautan_sumber FROM liputan"), [("Lama", "")])
        self.assertEqual(self.baca(tujuan, f"SELECT nilai FROM pengaturan WHERE nama = '{cb.PENGATURAN_PENANDA}'"),
                         [("prokopim",)])

    def test_tabel_asing_tetap_ditolak(self):
        salinan = self.akar / "asing.db"
        with closing(sqlite3.connect(self.instance / "superapp.db")) as asal, closing(sqlite3.connect(salinan)) as d:
            asal.backup(d)
            d.execute("ALTER TABLE sumber_cari ADD COLUMN kolom_masa_depan TEXT")
        with self.assertRaises(basisdata.GalatBasisData):
            basisdata.validasi_db(salinan)
        self.assertIn("sumber_cari", basisdata.TABEL_UTAMA)


# ====================== Fungsi murni app.js (lewat node) ======================
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node tidak tersedia")
class UjiPembentukUrl(unittest.TestCase):
    BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
             "November", "Desember"]

    @classmethod
    def setUpClass(cls):
        js = (AKAR / "app/static/js/app.js").read_text("utf-8")
        cocok = re.search(r"/\* <cari-berita-murni>.*?\*/(.*?)/\* </cari-berita-murni> \*/", js, re.S)
        cls.kode = cocok.group(1)

    def jalankan(self, ekspresi, masukan):
        """Hitung `ekspresi` (JS, memakai variabel m = masukan) dengan fungsi asli di app.js."""
        skrip = self.kode + ("\nvar m = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
                             "console.log(JSON.stringify(" + ekspresi + "));")
        hasil = subprocess.run([NODE, "-e", skrip], input=json.dumps(masukan), capture_output=True, text=True,
                               timeout=30, check=True)
        return json.loads(hasil.stdout)

    def data(self, **ubah):
        d = {"kataKunci": "Wakil  Wali Raker PAN", "tokoh": "Wakil Wali", "kegiatan": "Raker", "judul": "J/1",
             "tanggalIso": "2026-11-29", "bulan": self.BULAN, "penanda": "prokopim", "akunIg": "prokopimmedan"}
        d.update(ubah)
        return d

    def url(self, kasus):
        """kasus: [(data, templat)] -> [url]"""
        return self.jalankan("m.map(function (k) { return bentukUrlCari(k[1], nilaiCari(k[0])); })", kasus)

    def test_nilai(self):
        n = self.jalankan("[nilaiCari(m[0]), nilaiCari(m[1]), nilaiCari(m[2])]",
                          [self.data(), self.data(tanggalIso="2026-03-05"), self.data(tanggalIso="2026-02-30")])
        self.assertEqual(n[0], {"kata_kunci": "Wakil Wali Raker PAN", "tokoh": "Wakil Wali", "kegiatan": "Raker",
                                "judul": "J/1", "tanggal_dmy": "29/11/2026", "tanggal": "29 November 2026",
                                "tanggal_iso": "2026-11-29", "penanda": "prokopim", "akun_ig": "prokopimmedan"})
        self.assertEqual((n[1]["tanggal_dmy"], n[1]["tanggal"]), ("05/03/2026", "5 Maret 2026"))
        self.assertEqual((n[2]["tanggal_dmy"], n[2]["tanggal"], n[2]["tanggal_iso"]), ("", "", ""))

    def test_url_sumber_awal(self):
        t = [templat for _, templat, _ in cb.SUMBER_AWAL]
        d = self.data()
        self.assertEqual(self.url([(d, x) for x in t]), [
            "https://www.instagram.com/prokopimmedan/",
            "https://www.google.com/search?q=Wakil+Wali+Raker+PAN+29%2F11%2F2026+prokopim",
            "https://www.google.com/search?udm=50&q=Wakil+Wali+Raker+PAN+29%2F11%2F2026+prokopim",
            "https://www.google.com/search?udm=50&q=Wakil+Wali+Raker+PAN+29+November+2026+prokopim",
            "https://www.google.com/search?q=Wakil+Wali+Raker+PAN+prokopim&tbm=isch",
        ])

    def test_nilai_kosong_dirapikan(self):
        kosong = self.data(tanggalIso="", penanda="")
        self.assertEqual(self.url([
            (kosong, cb.SUMBER_AWAL[2][1]),
            (self.data(penanda=""), cb.SUMBER_AWAL[4][1]),
            (self.data(kataKunci=""), "https://a.id/?q={kata_kunci}+{tanggal_dmy}"),
            (kosong, "https://a.id/?x=1&q={kata_kunci}+{tanggal}+{penanda}&y=2"),
            (self.data(kataKunci="C++ & a+b"), "https://a.id/?q={kata_kunci}"),
            (self.data(), "https://a.id/?q={kata_kunci}&{tak_dikenal}"),
        ]), [
            "https://www.google.com/search?udm=50&q=Wakil+Wali+Raker+PAN",
            "https://www.google.com/search?q=Wakil+Wali+Raker+PAN&tbm=isch",
            "https://a.id/?q=29%2F11%2F2026",
            "https://a.id/?x=1&q=Wakil+Wali+Raker+PAN&y=2",
            "https://a.id/?q=C%2B%2B+%26+a%2Bb",                                    # "+" isian tetap ter-encode
            "https://a.id/?q=Wakil+Wali+Raker+PAN&{tak_dikenal}",
        ])

    def test_url_kembar_dan_pratinjau(self):
        sumber = [{"nama": n, "templat": t} for n, t, _ in cb.SUMBER_AWAL]
        hasil = self.jalankan("[daftarTabCari(m.s, nilaiCari(m.a)), daftarTabCari(m.s, nilaiCari(m.b))]",
                              {"s": sumber, "a": self.data(), "b": self.data(tanggalIso="")})
        self.assertEqual(len(hasil[0]), 5)
        # Tanpa tanggal, kedua sumber Google AI menghasilkan URL sama -> dibuka sekali
        self.assertEqual([t["nama"] for t in hasil[1]],
                         ["Instagram Prokopim (profil)", "Google Web", "Google AI (tanggal angka)", "Google Gambar"])
        # Pratinjau = kata kunci akhir dari tab pertama yang punya parameter q (profil Instagram dilewati)
        self.assertEqual(self.jalankan("kataPratinjau(m)", hasil[0]), "Wakil Wali Raker PAN 29/11/2026 prokopim")
        self.assertEqual(self.jalankan("kataPratinjau(m)", hasil[0][:1]), "")

    def test_chip_tokoh(self):
        self.assertEqual(self.jalankan(
            "[keluarkanTokoh(m.k, 'Wakil Wali'), keluarkanTokoh('raker wakil  wali pan', 'Wakil Wali'),"
            " keluarkanTokoh('Wakil Walikota', 'Wakil Wali'), keluarkanTokoh(m.k, ''),"
            " masukkanTokoh('Raker PAN', 'Wakil Wali'), masukkanTokoh(m.k, 'wakil wali'),"
            " masukkanTokoh('Raker', ''), keluarkanTokoh('Rapat (Wali) x', '(Wali)')]",
            {"k": "Wakil Wali Raker PAN"}),
            ["Raker PAN", "raker pan", "Wakil Walikota", "Wakil Wali Raker PAN",
             "Wakil Wali Raker PAN", "Wakil Wali Raker PAN", "Raker", "Rapat x"])


if __name__ == "__main__":
    unittest.main()
