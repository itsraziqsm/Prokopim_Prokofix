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
                                                  "https://a.id/{tokoh}/{kegiatan}/{judul}/{tanggal}"]:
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

    def token(self, url="/pengaturan"):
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
        self.assertEqual(nama, [n for n, _ in cb.SUMBER_AWAL])
        self.assertTrue(nama[0].startswith("Instagram"))
        self.assertEqual([s["urutan"] for s in self.sumber()], [1, 2, 3, 4, 5])
        self.assertTrue(all(s["aktif"] for s in self.sumber()))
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


class UjiPengaturan(DasarWeb):
    def test_halaman(self):
        teks = self.klien.get("/pengaturan").get_data(as_text=True)
        self.assertIn('id="cari-berita"', teks)
        for nama, _ in cb.SUMBER_AWAL:
            self.assertIn(html.escape(nama), teks)

    def test_akun_ig(self):
        r = self.post("/pengaturan/akun-ig", akun_ig="https://www.instagram.com/ProkopimMedan/?hl=id")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_AKUN_IG),
                         [("prokopimmedan",)])
        self.assertIn('value="prokopimmedan"', self.klien.get("/pengaturan").get_data(as_text=True))
        r = self.post("/pengaturan/akun-ig", akun_ig="bukan akun!")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Akun Instagram hanya berisi", r.get_data(as_text=True))
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_AKUN_IG),
                         [("prokopimmedan",)])                                   # nilai lama tetap
        self.post("/pengaturan/akun-ig", akun_ig="")
        self.assertEqual(self.sql("SELECT nilai FROM pengaturan WHERE nama = ?", cb.PENGATURAN_AKUN_IG), [("",)])

    def test_tambah_ubah_aktif_geser_hapus(self):
        r = self.post("/pengaturan/sumber-cari", nama_baru="  Media   Lokal ",
                      templat_baru="https://berita.contoh.id/cari?q={kata_kunci}")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.location.endswith("#cari-berita"))
        baru = self.sumber()[-1]
        self.assertEqual((baru["nama"], baru["urutan"], baru["aktif"]), ("Media Lokal", 6, 1))
        sid = baru["id"]

        r = self.post(f"/pengaturan/sumber-cari/{sid}", aksi="simpan", **{
            f"nama_{sid}": "Media Daerah", f"templat_{sid}": "https://daerah.id/?s={kata_kunci}&d={tanggal_iso}"})
        self.assertEqual(r.status_code, 302)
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
        r = self.klien.post("/pengaturan/akun-ig", data={"akun_ig": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(self.sumber()), 5)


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
        # Akun IG kosong: sumber Instagram nonaktif + petunjuk ke Pengaturan
        self.assertEqual([s["bisa"] for s in data], [False, False, True, True, True, True])
        self.assertEqual(len(re.findall(r"data-sumber-cari\s+disabled", teks)), 2)
        self.assertIn("akun Instagram Prokopim belum diisi", teks)
        self.post("/pengaturan/akun-ig", akun_ig="@prokopim")
        teks, data = self.panel()
        self.assertTrue(all(s["bisa"] for s in data))
        self.assertNotIn("akun Instagram Prokopim belum diisi", teks)
        self.assertIn('data-akun-ig="prokopim"', teks)
        # Panduan izin pop-up (tersembunyi sampai ada tab yang diblokir), untuk Chrome/Edge dan Firefox
        panduan = re.search(r"<div[^>]*data-panduan-popup hidden>(.*?)</div>\s*</div>\s*</fieldset>", teks, re.S)
        self.assertIsNotNone(panduan)
        for isi in ('data-panduan-browser="chromium"', 'data-panduan-browser="firefox"', "data-tombol-lanjut",
                    "Selalu izinkan", "data-salin-situs", "data-salin-pengaturan"):
            self.assertIn(isi, panduan.group(1))
        # Isian panel tidak punya name -> tidak ikut tersimpan
        self.assertNotRegex(teks, r'<input[^>]*data-kata-kunci[^>]*name=')

    def test_kata_kunci_awal_dan_referrer(self):
        lid, _ = self.buat()
        r = self.klien.get(f"/liputan/{lid}")
        self.assertEqual(r.headers.get("Referrer-Policy"), "same-origin")
        self.assertIn('value="Wali Zoom Meeting Wali Kota Ikuti Zoom Meeting"', r.get_data(as_text=True))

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
        self.assertIn(("https://a.id/1\nhttps://b.id/2",), self.baca(tujuan, "SELECT tautan_sumber FROM liputan"))
        # Dinyalakan ulang: tidak diisi data awal lagi (penanda ikut dipulihkan)
        create_app({"TESTING": True, "FOLDER_TEMPLAT": str(templat_b)}, instance_path=str(tujuan))
        self.assertEqual(len(self.baca(tujuan, "SELECT * FROM sumber_cari")), 6)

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
                         [n for n, _ in cb.SUMBER_AWAL])
        self.assertEqual(self.baca(tujuan, "SELECT judul, tautan_sumber FROM liputan"), [("Lama", "")])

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

    def jalankan(self, kasus):
        """kasus: [{data, templat}] -> [{nilai, url}] dihitung oleh fungsi asli di app.js."""
        skrip = self.kode + ("\nvar kasus = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
                             "console.log(JSON.stringify(kasus.map(function (k) {\n"
                             "  var n = nilaiCari(k.data); return {nilai: n, url: bentukUrlCari(k.templat, n)}; })));")
        hasil = subprocess.run([NODE, "-e", skrip], input=json.dumps(kasus), capture_output=True, text=True,
                               timeout=30, check=True)
        return json.loads(hasil.stdout)

    def data(self, **ubah):
        d = {"kataKunci": "Wali  Kota Rapat & Zoom", "tokoh": "Wali", "kegiatan": "Rapat", "judul": "J/1",
             "tanggalIso": "2026-10-13", "batasi": True, "hari": 1, "hariMaks": 7, "bulan": self.BULAN,
             "akunIg": "prokopim"}
        d.update(ubah)
        return d

    def test_url_dan_tbs(self):
        google = cb.SUMBER_AWAL[2][1]
        ig = cb.SUMBER_AWAL[1][1]
        h = self.jalankan([
            {"data": self.data(), "templat": google},
            {"data": self.data(batasi=False), "templat": google},
            {"data": self.data(tanggalIso=""), "templat": google},
            {"data": self.data(tanggalIso="2026-02-30"), "templat": google},
            {"data": self.data(tanggalIso="2026-12-30", hari=99), "templat": google},
            {"data": self.data(hari=-3), "templat": ig},
            {"data": self.data(), "templat": cb.SUMBER_AWAL[0][1]},
            {"data": self.data(), "templat": "https://a.id/{tanggal}/{tanggal_iso}/{judul}?t={tokoh}&k={kegiatan}"},
        ])
        self.assertEqual(h[0]["url"], "https://www.google.com/search?q=Wali%20Kota%20Rapat%20%26%20Zoom"
                                      "&tbs=cdr:1,cd_min:10/13/2026,cd_max:10/14/2026")
        self.assertEqual(h[1]["url"], "https://www.google.com/search?q=Wali%20Kota%20Rapat%20%26%20Zoom")
        self.assertEqual(h[2]["url"], h[1]["url"])
        self.assertEqual(h[3]["nilai"]["tbs"], "")                                 # tanggal tidak ada
        self.assertEqual(h[3]["nilai"]["tanggal"], "")
        self.assertEqual(h[4]["nilai"]["tbs"], "tbs=cdr:1,cd_min:12/30/2026,cd_max:1/6/2027")   # dibatasi 7 hari
        self.assertEqual(h[5]["url"], "https://www.google.com/search?q=site%3Ainstagram.com%2Fprokopim+"
                                      "Wali%20Kota%20Rapat%20%26%20Zoom&tbs=cdr:1,cd_min:10/13/2026,cd_max:10/13/2026")
        self.assertEqual(h[6]["url"], "https://www.instagram.com/prokopim/")
        self.assertEqual(h[7]["url"], "https://a.id/13%20Oktober%202026/2026-10-13/J%2F1?t=Wali&k=Rapat")
        self.assertEqual(h[0]["nilai"]["tanggal"], "13 Oktober 2026")

    def test_tanda_kosong_dirapikan(self):
        h = self.jalankan([
            {"data": self.data(batasi=False), "templat": "https://a.id/?{tbs}&q={kata_kunci}"},
            {"data": self.data(batasi=False), "templat": "https://a.id/?{tbs}"},
            {"data": self.data(batasi=False), "templat": "https://a.id/?q={kata_kunci}&{tbs}&x=1"},
        ])
        self.assertEqual([k["url"] for k in h], ["https://a.id/?q=Wali%20Kota%20Rapat%20%26%20Zoom", "https://a.id/",
                                                 "https://a.id/?q=Wali%20Kota%20Rapat%20%26%20Zoom&x=1"])


if __name__ == "__main__":
    unittest.main()
