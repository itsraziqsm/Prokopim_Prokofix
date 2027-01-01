"""Uji Tokoh terdaftar (Arsip Lembur): bentuk normal & kemiripan, data awal dari liputan.tokoh (idempoten),
simpan kegiatan (penulisan terdaftar, "Tambah ke daftar", jumlah/terakhir dipakai), Pengaturan "Daftar tokoh"
(tambah, ubah nama, gabungkan, hapus), filter Tokoh di arsip, combobox di formulir, cadangan/pemulihan, dan fungsi
murni app.js bagian 22 (lewat node; dilewati bila node tidak ada).
Jalankan: python -m unittest -v tests.test_tokoh"""
import html
import json
import re
import sqlite3
import subprocess
import unittest
from contextlib import closing

from app import create_app
from app.cadangan import basisdata, pulihkan
from app.modul.arsip_liputan import tokoh as tk
from tests.test_cadangan import SANDI, DasarCadangan
from tests.test_cari_berita import AKAR, NODE, DasarWeb


# ====================== Logika murni ======================
class UjiMurni(unittest.TestCase):
    def test_normal(self):
        for teks in ("Pj. Wali", "pj wali", "PJ.WALI", "  Pj .  Wali ", "Pj Wali"):
            self.assertEqual(tk.normal(teks), "pjwali")
        self.assertEqual(tk.rapikan_nama("  Wakil   Wali \n"), "Wakil Wali")
        self.assertEqual(len(tk.rapikan_nama("x" * 500)), tk.NAMA_MAKS)

    def test_jarak_edit(self):
        self.assertEqual(tk.jarak_edit("wali", "wali"), 0)
        self.assertEqual(tk.jarak_edit("wali", "walii"), 1)
        self.assertEqual(tk.jarak_edit("sekda", "sekad"), 2)
        self.assertEqual(tk.jarak_edit("", "abc"), 3)

    def test_mirip(self):
        daftar = [{"nama": "Wakil Wali"}, {"nama": "Sekda"}, {"nama": "Wali"}]
        self.assertEqual(tk.mirip("Wakl Wali", daftar)["nama"], "Wakil Wali")          # 1 huruf hilang
        self.assertEqual(tk.mirip("wakil wlai", daftar)["nama"], "Wakil Wali")         # 2 huruf tertukar
        self.assertIsNone(tk.mirip("Wakil  Wali.", daftar))                             # sama persis (normal)
        self.assertEqual(tk.mirip("Sekdaa", daftar)["nama"], "Sekda")
        self.assertIsNone(tk.mirip("Sekdaxy", daftar))                                  # 2 huruf, nama pendek: maks. 1
        self.assertIsNone(tk.mirip("Kapolres", daftar))
        self.assertIsNone(tk.mirip("Wa", daftar))                                       # terlalu pendek


class UjiKapital(unittest.TestCase):
    def test_huruf_besar_semua_dirapikan(self):
        for masuk, keluar in (("WAKIL WALI", "Wakil Wali"), ("KETUA DPRD KOTA MEDAN", "Ketua DPRD Kota Medan"),
                              ("PJ. SEKDA", "Pj. Sekda"), ("ketua tp pkk", "Ketua TP PKK"), ("DPRD", "DPRD"),
                              ("Kapolres", "Kapolres"), ("Wali dan DPRD", "Wali dan DPRD")):
            self.assertEqual(tk.rapikan_nama(masuk), keluar, masuk)
        self.assertEqual(tk.rapikan_sebutan("WAKIL WALIKOTA MEDAN"), "Wakil Walikota Medan")


# ====================== Web ======================
class DasarTokoh(DasarWeb):
    def tokoh(self):
        return [tuple(b) for b in self.sql("SELECT nama, jumlah_pakai FROM tokoh ORDER BY nama COLLATE NOCASE")]

    def data_kegiatan(self, **ubah):
        d = {"tanggal": "2026-10-13", "tokoh": "Wali", "kegiatan": "Rapat", "judul": "Judul", "isi": "Isi",
             "foto_per_lembar": "2", "status": "draf", "pakai_spt": "tidak"}
        d.update(ubah)
        return d

    def kegiatan_baru(self, **ubah):
        r = self.klien.post("/liputan/baru", data={"csrf_token": self.token("/liputan/baru"), **self.data_kegiatan(**ubah)})
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:300])
        return int(re.search(r"/liputan/(\d+)", r.location).group(1))

    def daftar_formulir(self, url="/liputan/baru"):
        teks = self.klien.get(url).get_data(as_text=True)
        cocok = re.search(r'data-tokoh="([^"]*)"', teks)
        return teks, json.loads(html.unescape(cocok.group(1)))


class UjiDataAwal(DasarTokoh):
    def test_diisi_dari_liputan_sekali(self):
        self.sql("DELETE FROM pengaturan WHERE nama = ?", tk.PENGATURAN_SUDAH_DIISI)
        self.sql("DELETE FROM tokoh")
        for t, diubah in (("Wali", "2026-10-01 08:00:00"), ("wali", "2026-10-02 08:00:00"), ("Wali", "2026-09-01"),
                          ("  Pj. Sekda ", "2026-11-05 09:00:00"), ("Pj Sekda", "2026-08-01"), ("", "2026-10-01")):
            self.sql("INSERT INTO liputan (pengguna_id, tanggal, tokoh, judul, diubah) VALUES (1, '2026-10-13', ?, 'J', ?)",
                     t, diubah)
        create_app({"TESTING": True}, instance_path=str(self.instance))
        # Bentuk normal sama digabung; penulisan yang paling sering yang didaftarkan; jumlah = semua variannya
        self.assertEqual(self.tokoh(), [("Pj. Sekda", 2), ("Wali", 3)])
        self.assertEqual(self.sql("SELECT terakhir_dipakai FROM tokoh WHERE nama = 'Pj. Sekda'"),
                         [("2026-11-05 09:00:00",)])
        # Idempoten: entri yang dihapus pengguna tidak muncul lagi saat aplikasi dinyalakan ulang
        self.sql("DELETE FROM tokoh WHERE nama = 'Wali'")
        create_app({"TESTING": True}, instance_path=str(self.instance))
        self.assertEqual(self.tokoh(), [("Pj. Sekda", 2)])

    def test_skema_tanpa_kata_kunci(self):
        skema = self.sql("SELECT sql FROM sqlite_master WHERE name = 'tokoh'")[0][0]
        self.assertNotIn("kunci", skema.lower())
        self.assertIn("COLLATE NOCASE UNIQUE", skema)
        self.sql("INSERT INTO tokoh (nama) VALUES ('Wali')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql("INSERT INTO tokoh (nama) VALUES ('WALI')")


class UjiSimpanKegiatan(DasarTokoh):
    def test_nama_baru_tanpa_tambah_tidak_didaftarkan(self):
        self.kegiatan_baru(tokoh="Kapolres")
        self.assertEqual(self.tokoh(), [])
        self.assertEqual(self.sql("SELECT tokoh FROM liputan"), [("Kapolres",)])

    def test_tambah_ke_daftar_saat_simpan(self):
        self.kegiatan_baru(tokoh="  Wakil   Wali ", tokoh_tambah="wakil wali")
        self.assertEqual(self.tokoh(), [("Wakil Wali", 1)])
        self.assertIsNotNone(self.sql("SELECT terakhir_dipakai FROM tokoh")[0][0])
        # tokoh_tambah yang tidak cocok lagi dengan isian (nama diubah setelah memilih) diabaikan
        self.kegiatan_baru(tokoh="Sekda", tokoh_tambah="Sekdaa")
        self.assertEqual(self.tokoh(), [("Wakil Wali", 1)])

    def test_penulisan_terdaftar_dan_hitungan(self):
        self.sql("INSERT INTO tokoh (nama, terakhir_dipakai) VALUES ('Pj. Wali', '2020-01-01 00:00:00')")
        lid = self.kegiatan_baru(tokoh="pj wali")
        self.assertEqual(self.sql("SELECT tokoh FROM liputan WHERE id = ?", lid), [("Pj. Wali",)])
        self.assertEqual(self.tokoh(), [("Pj. Wali", 1)])
        self.assertGreater(self.sql("SELECT terakhir_dipakai FROM tokoh")[0][0], "2026")
        self.kegiatan_baru(tokoh="PJ.WALI")
        self.assertEqual(self.tokoh(), [("Pj. Wali", 2)])
        # Tokoh diganti pada kegiatan lama -> hitungan ikut turun; kegiatan dihapus -> turun lagi
        r = self.klien.post(f"/liputan/{lid}/simpan", data={"csrf_token": self.token(f"/liputan/{lid}"),
                                                             **self.data_kegiatan(tokoh="")})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.tokoh(), [("Pj. Wali", 1)])
        lid2 = self.sql("SELECT id FROM liputan WHERE tokoh = 'Pj. Wali'")[0][0]
        self.klien.post(f"/liputan/{lid2}/hapus", data={"csrf_token": self.token(f"/liputan/{lid2}")})
        self.assertEqual(self.tokoh(), [("Pj. Wali", 0)])

    def test_galat_validasi_mempertahankan_pilihan_tambah(self):
        r = self.klien.post("/liputan/baru", data={"csrf_token": self.token("/liputan/baru"),
                                                   **self.data_kegiatan(judul="", tokoh="Kapolres",
                                                                        tokoh_tambah="Kapolres")})
        self.assertEqual(r.status_code, 400)
        self.assertIn('name="tokoh_tambah" value="Kapolres"', r.get_data(as_text=True))
        self.assertEqual(self.tokoh(), [])

    def test_combobox_di_formulir(self):
        for nama, jumlah, terakhir in (("Wali", 5, "2026-01-01"), ("Sekda", 9, "2026-01-01"), ("Asisten", 5, "2026-06-01"),
                                       ('Kepala "Dinas" <b>', 0, None)):
            self.sql("INSERT INTO tokoh (nama, jumlah_pakai, terakhir_dipakai) VALUES (?, ?, ?)", nama, jumlah, terakhir)
        teks, daftar = self.daftar_formulir()
        # urut: paling sering, lalu terbaru; JSON aman di atribut (tanpa tag mentah)
        self.assertEqual([t["nama"] for t in daftar], ["Sekda", "Asisten", "Wali", 'Kepala "Dinas" <b>'])
        self.assertNotIn("<b>", re.search(r'data-tokoh="([^"]*)"', teks).group(1))
        self.assertIn('id="f-tokoh" name="tokoh"', teks)
        self.assertIn('name="tokoh_tambah"', teks)
        self.assertRegex(teks, r'role="listbox"[^>]*hidden')                  # saran tersembunyi tanpa JS
        self.assertIn("data-wadah-tokoh", teks)                               # chip Tokoh Cari berita tetap ada


class UjiKapitalWeb(DasarTokoh):
    def test_simpan_kegiatan_dan_pengaturan(self):
        lid = self.kegiatan_baru(tokoh="WAKIL WALI", tokoh_tambah="WAKIL WALI")
        self.assertEqual(self.sql("SELECT tokoh FROM liputan WHERE id = ?", lid), [("Wakil Wali",)])
        self.assertIn(("Wakil Wali", 1), self.tokoh())
        self.post("/pengaturan/tokoh", tokoh_baru="KETUA DPRD")
        self.assertIn(("Ketua DPRD", 0), self.tokoh())

    def test_data_lama_dirapikan_saat_dinyalakan(self):
        self.sql("INSERT INTO tokoh (nama, sebutan) VALUES ('SEKDA', 'SEKRETARIS DAERAH KOTA MEDAN'), ('Wali', '')")
        for t in ("SEKDA", "Wali", "Bu WALI"):
            self.sql("INSERT INTO liputan (pengguna_id, tanggal, tokoh, judul, diubah) "
                     "VALUES (1, '2026-10-13', ?, 'J', '2026-01-01 00:00:00')", t)
        with self.app.app_context():
            self.assertEqual(tk.rapikan_tersimpan(), 1)
            self.assertEqual(tk.rapikan_tersimpan(), 0)                                  # idempoten
        self.assertEqual(self.sql("SELECT nama, sebutan FROM tokoh ORDER BY id"),
                         [("Sekda", "Sekretaris Daerah Kota Medan"), ("Wali", "")])
        self.assertEqual(self.sql("SELECT tokoh, diubah > '2026-01-02' FROM liputan ORDER BY id"),
                         [("Sekda", 1), ("Wali", 0), ("Bu WALI", 0)])                   # campuran tidak diubah


class UjiPengaturanTokoh(DasarTokoh):
    def siapkan(self):
        self.sql("INSERT INTO tokoh (nama) VALUES ('Wali'), ('Walii'), ('Sekda')")
        for t in ("Wali", "Wali", "walii", "Walii"):
            self.sql("INSERT INTO liputan (pengguna_id, tanggal, tokoh, judul, diubah) "
                     "VALUES (1, '2026-10-13', ?, 'J', '2026-01-01 00:00:00')", t)
        with self.app.app_context():
            tk.segarkan_hitungan()
        return {n: i for i, n in self.sql("SELECT id, nama FROM tokoh")}

    def test_halaman(self):
        self.siapkan()
        teks = self.klien.get("/pengaturan/tokoh").get_data(as_text=True)
        self.assertIn('id="daftar-tokoh"', teks)
        self.assertIn("Mirip “Wali”", teks)                                   # Walii kemungkinan kembar
        self.assertIn("/liputan?tokoh=Walii", teks)

    def test_tambah(self):
        r = self.post("/pengaturan/tokoh", tokoh_baru="  Kapolres  ")
        self.assertEqual(r.status_code, 302)
        self.assertIn(("Kapolres", 0), self.tokoh())
        r = self.post("/pengaturan/tokoh", tokoh_baru="kapolres.")
        self.assertEqual(r.status_code, 400)
        self.assertIn("sudah ada di daftar", r.get_data(as_text=True))
        self.assertEqual(self.post("/pengaturan/tokoh", tokoh_baru="  ").status_code, 400)

    def test_ubah_nama_dengan_dan_tanpa_kegiatan(self):
        ids = self.siapkan()
        self.post(f"/pengaturan/tokoh/{ids['Wali']}", aksi="ubah", **{f"nama_{ids['Wali']}": "Wali Kota",
                                                                     f"perbarui_{ids['Wali']}": "1"})
        self.assertEqual(self.sql("SELECT COUNT(*) FROM liputan WHERE tokoh = 'Wali Kota'"), [(2,)])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM liputan WHERE diubah > '2026-01-01 00:00:00'"), [(2,)])
        self.post(f"/pengaturan/tokoh/{ids['Wali']}", aksi="ubah", **{f"nama_{ids['Wali']}": "Wali Kota Medan"})
        self.assertEqual(self.sql("SELECT COUNT(*) FROM liputan WHERE tokoh = 'Wali Kota'"), [(2,)])   # tidak diubah
        self.assertIn(("Wali Kota Medan", 0), self.tokoh())
        # Nama yang sudah dipakai entri lain ditolak -> sarankan Gabungkan
        r = self.post(f"/pengaturan/tokoh/{ids['Sekda']}", aksi="ubah", **{f"nama_{ids['Sekda']}": "wali kota medan"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Gabungkan", r.get_data(as_text=True))

    def test_gabungkan(self):
        ids = self.siapkan()
        r = self.post(f"/pengaturan/tokoh/{ids['Walii']}", aksi="gabung", **{f"tujuan_{ids['Walii']}": ids["Wali"]})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.tokoh(), [("Sekda", 0), ("Wali", 4)])
        self.assertEqual(self.sql("SELECT DISTINCT tokoh FROM liputan"), [("Wali",)])
        # ke diri sendiri / tujuan tidak ada: ditolak tanpa mengubah apa pun
        self.post(f"/pengaturan/tokoh/{ids['Sekda']}", aksi="gabung", **{f"tujuan_{ids['Sekda']}": ids["Sekda"]})
        self.post(f"/pengaturan/tokoh/{ids['Sekda']}", aksi="gabung", **{f"tujuan_{ids['Sekda']}": "999"})
        self.assertEqual(self.tokoh(), [("Sekda", 0), ("Wali", 4)])

    def test_hapus_tidak_mengubah_kegiatan(self):
        ids = self.siapkan()
        self.post(f"/pengaturan/tokoh/{ids['Wali']}", aksi="hapus")
        self.assertNotIn("Wali", [n for n, _ in self.tokoh()])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM liputan WHERE tokoh = 'Wali'"), [(2,)])
        self.assertEqual(self.post("/pengaturan/tokoh/999", aksi="hapus").status_code, 404)
        self.assertEqual(self.post(f"/pengaturan/tokoh/{ids['Sekda']}", aksi="lain").status_code, 400)

    def test_tanpa_csrf_ditolak(self):
        r = self.klien.post("/pengaturan/tokoh", data={"tokoh_baru": "X"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.tokoh(), [])


class UjiFilterArsip(DasarTokoh):
    def test_filter_tokoh(self):
        self.sql("INSERT INTO tokoh (nama) VALUES ('Pj. Wali')")
        for t, judul in (("Pj. Wali", "Satu"), ("pj wali", "Dua"), ("Wali", "Tiga"), ("Pj. Wali Kota", "Empat")):
            self.sql("INSERT INTO liputan (pengguna_id, tanggal, tokoh, judul) VALUES (1, '2026-10-13', ?, ?)", t, judul)
        teks = self.klien.get("/liputan?tokoh=Pj.+Wali").get_data(as_text=True)
        self.assertIn("Satu", teks)
        self.assertIn("Dua", teks)
        self.assertNotIn("Tiga", teks)
        self.assertNotIn("Empat", teks)
        self.assertIn("2 kegiatan cocok", teks)
        self.assertRegex(teks, r'<option value="Pj. Wali" selected>')
        # Nilai filter yang tidak terdaftar tetap bisa dipakai (mis. dari tautan lama)
        teks = self.klien.get("/liputan?tokoh=Wali").get_data(as_text=True)
        self.assertIn("Tiga", teks)
        self.assertRegex(teks, r'<option value="Wali" selected>')


class UjiCadanganTokoh(DasarCadangan):
    def baca(self, folder, sql):
        with closing(sqlite3.connect(folder / "superapp.db")) as d:
            return d.execute(sql).fetchall()

    def test_tabel_tokoh_ikut_dan_tidak_diisi_ulang(self):
        self.assertIn("tokoh", basisdata.TABEL_UTAMA)
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d, d:
            d.execute("INSERT INTO tokoh (nama, jumlah_pakai) VALUES ('Sekda', 0)")
            d.execute("INSERT INTO liputan (pengguna_id, tanggal, tokoh, judul) VALUES (1, '2026-10-13', 'Wali', 'J')")
        self.siapkan_sandi()
        hasil = self.buat_cadangan(jenis="database")
        tujuan, templat_b, _, _ = self.instance_lain()
        pulihkan.pulihkan(jalur_zip=hasil["jalur"], instance=tujuan, folder_templat=templat_b, sandi=SANDI,
                          konfirmasi=lambda: "PULIHKAN", tampil=lambda b: None)
        create_app({"TESTING": True, "FOLDER_TEMPLAT": str(templat_b)}, instance_path=str(tujuan))
        # "Wali" sengaja tidak terdaftar di instance A -> tetap tidak terdaftar setelah dipulihkan
        self.assertEqual(self.baca(tujuan, "SELECT nama FROM tokoh"), [("Sekda",)])

    def test_cadangan_lama_tanpa_tabel_tokoh(self):
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d, d:
            d.execute("INSERT INTO liputan (pengguna_id, tanggal, tokoh, judul) VALUES (1, '2026-10-13', 'Wali', 'J')")
            d.execute("DROP TABLE perangkat")
            d.execute("PRAGMA user_version = 0")      # dari sebelum skema bernomor
            d.execute("DROP TABLE tokoh")
            d.execute("DELETE FROM pengaturan WHERE nama = ?", (tk.PENGATURAN_SUDAH_DIISI,))
        self.siapkan_sandi()
        hasil = self.buat_cadangan(jenis="database")
        tujuan, templat_b, _, _ = self.instance_lain()
        pulihkan.pulihkan(jalur_zip=hasil["jalur"], instance=tujuan, folder_templat=templat_b, sandi=SANDI,
                          konfirmasi=lambda: "PULIHKAN", tampil=lambda b: None)
        create_app({"TESTING": True, "FOLDER_TEMPLAT": str(templat_b)}, instance_path=str(tujuan))
        self.assertEqual(self.baca(tujuan, "SELECT nama, jumlah_pakai FROM tokoh"), [("Wali", 1)])


# ====================== Fungsi murni app.js bagian 22 (lewat node) ======================
@unittest.skipUnless(NODE, "node tidak tersedia")
class UjiFungsiTokohJs(unittest.TestCase):
    DAFTAR = [{"nama": "Wakil Wali", "jumlah": 9}, {"nama": "Pj. Sekda", "jumlah": 7}, {"nama": "Wali", "jumlah": 5},
              {"nama": "Sekda", "jumlah": 4}, {"nama": "Wali Kota", "jumlah": 3}, {"nama": "Asisten I", "jumlah": 2},
              {"nama": "Kadis Kominfo", "jumlah": 1}]

    @classmethod
    def setUpClass(cls):
        js = (AKAR / "app/static/js/app.js").read_text("utf-8")
        cls.kode = re.search(r"/\* <tokoh-murni>.*?\*/(.*?)/\* </tokoh-murni> \*/", js, re.S).group(1)

    def jalankan(self, ekspresi, masukan=None):
        skrip = self.kode + ("\nvar m = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
                             "console.log(JSON.stringify(" + ekspresi + "));")
        hasil = subprocess.run([NODE, "-e", skrip], input=json.dumps(masukan), capture_output=True, text=True,
                               timeout=30, check=True)
        return json.loads(hasil.stdout)

    def saran(self, teks):
        return [t["nama"] for t in self.jalankan("saranTokoh(m.d, m.t, 5)", {"d": self.DAFTAR, "t": teks})]

    def test_saran(self):
        self.assertEqual(self.saran(""), ["Wakil Wali", "Pj. Sekda", "Wali", "Sekda", "Wali Kota"])   # 5 tersering
        self.assertEqual(self.saran("wa"), ["Wakil Wali", "Wali", "Wali Kota"])                    # awalan
        self.assertEqual(self.saran("WALI"), ["Wali", "Wali Kota", "Wakil Wali"])                  # lalu awal kata
        self.assertEqual(self.saran("sek"), ["Sekda", "Pj. Sekda"])
        self.assertEqual(self.saran("pj.sek"), ["Pj. Sekda"])                                      # titik/spasi diabaikan
        self.assertEqual(self.saran("kominfo"), ["Kadis Kominfo"])
        self.assertEqual(self.saran("xyz"), [])

    def test_sisa_inline(self):
        kasus = [["Wakil Wali", "wak"], ["Pj. Sekda", "pj s"], ["Pj. Sekda", "pj "], ["Pj. Sekda", "Pj."],
                 ["Wali", "Wali"], ["Wakil Wali", "wali"], ["Wali", ""]]
        self.assertEqual(self.jalankan("m.map(function (k) { return sisaInline(k[0], k[1]); })", kasus),
                         ["il Wali", "ekda", "Sekda", " Sekda", "", "", ""])

    def test_terdaftar_dan_mirip(self):
        hasil = self.jalankan("[tokohTerdaftar(m, 'pj sekda'), tokohTerdaftar(m, 'Sekdaa'), tokohMirip(m, 'Wakl Wali'),"
                              " tokohMirip(m, 'sekdaa'), tokohMirip(m, 'Sekdaxy'), tokohMirip(m, 'Wakil Wali'),"
                              " jarakEdit('sekda', 'sekad')]", self.DAFTAR)
        self.assertEqual(hasil[0]["nama"], "Pj. Sekda")
        self.assertIsNone(hasil[1])
        self.assertEqual(hasil[2]["nama"], "Wakil Wali")
        self.assertEqual(hasil[3]["nama"], "Sekda")
        self.assertIsNone(hasil[4])
        self.assertIsNone(hasil[5])
        self.assertEqual(hasil[6], 2)

    def test_mirip_sama_dengan_server(self):
        daftar = [{"nama": n} for n in ("Wakil Wali", "Sekda", "Wali", "Asisten I", "Kadis Kominfo")]
        uji = ["Wakl Wali", "wakil wlai", "Sekdaa", "Sekdaxy", "Wlai", "Asisten II", "Kadis Komnfo", "Kapolres", "Wa"]
        js = self.jalankan("m.u.map(function (t) { var h = tokohMirip(m.d, t); return h && h.nama; })",
                           {"d": daftar, "u": uji})
        py = [(tk.mirip(t, daftar) or {}).get("nama") for t in uji]
        self.assertEqual(js, py)
