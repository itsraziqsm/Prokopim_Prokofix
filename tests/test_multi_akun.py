"""Uji multi-akun tahap 1: peran, halaman Pengguna (Admin), sandi sementara, akun nonaktif, halaman khusus Admin."""
import re
import sqlite3
from contextlib import closing

from tests.test_aplikasi import SANDI, DasarUji

SANDI_SEMENTARA = "sementara-77x"
SANDI_BARU = "milik-sendiri-55q"


class DasarMultiAkun(DasarUji):
    def setUp(self):
        super().setUp()
        self.buat_akun()          # budi = akun pertama = Admin (klien self.klien sudah masuk)

    def db(self, sql, *arg):
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as d:
            hasil = d.execute(sql, arg).fetchall()
            d.commit()
            return hasil

    def tambah(self, nama="citra", peran="dokpim", sandi=SANDI_SEMENTARA, **lain):
        data = {"csrf_token": self.token(self.klien, "/pengaturan/pengguna"), "nama_lengkap": nama.title(),
                "nama_pengguna": nama, "peran": peran, "sandi": sandi, "konfirmasi": sandi, **lain}
        return self.klien.post("/pengaturan/pengguna", data=data)

    def uid(self, nama):
        return self.db("SELECT id FROM pengguna WHERE nama_pengguna = ?", nama)[0][0]

    def aksi(self, nama, **data):
        return self.klien.post(f"/pengaturan/pengguna/{self.uid(nama)}",
                               data={"csrf_token": self.token(self.klien, "/pengaturan/pengguna"), **data})

    def klien_baru(self, nama="citra", sandi=SANDI_SEMENTARA, ganti=True):
        """Klien lain yang masuk sebagai akun `nama` (dan mengganti sandi sementara bila ganti=True)."""
        k = self.app.test_client()
        self.masuk(k, sandi=sandi, nama=nama)
        if ganti:
            k.post("/akun", data={"csrf_token": self.token(k, "/akun"), "sandi_lama": sandi,
                                  "sandi_baru": SANDI_BARU, "konfirmasi": SANDI_BARU})
        return k


class UjiPeranDasar(DasarMultiAkun):
    def test_akun_pertama_admin_dan_tampil_di_sidebar(self):
        self.assertEqual(self.db("SELECT peran, aktif, wajib_ganti_sandi FROM pengguna"), [("admin", 1, 0)])
        teks = self.klien.get("/").get_data(as_text=True)
        self.assertIn("Budi Santoso, Admin", teks)
        self.assertNotIn(">User<", teks)

    def test_akun_lama_tanpa_kolom_peran_jadi_admin(self):
        # Database versi lama: kolom peran belum ada -> ditambah KOLOM_SUSULAN dengan bawaan admin
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as d:
            d.execute("ALTER TABLE pengguna DROP COLUMN peran")
            d.commit()
        from app import create_app
        create_app({"TESTING": True}, instance_path=self.folder)
        self.assertEqual(self.db("SELECT peran FROM pengguna"), [("admin",)])


class UjiKelolaAkun(DasarMultiAkun):
    def test_tambah_akun_lalu_wajib_ganti_sandi(self):
        r = self.tambah()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db("SELECT peran, aktif, wajib_ganti_sandi FROM pengguna WHERE nama_pengguna='citra'"),
                         [("dokpim", 1, 1)])
        k = self.app.test_client()
        self.masuk(k, sandi=SANDI_SEMENTARA, nama="citra")
        for url in ("/", "/alat", "/liputan", "/pengaturan"):          # semua halaman -> /akun
            self.assertTrue(k.get(url).location.endswith("/akun"), url)
        teks = k.get("/akun").get_data(as_text=True)
        self.assertIn("kata sandi sementara dari Admin", teks)
        # sandi baru sama dengan sementara ditolak
        r = k.post("/akun", data={"csrf_token": self.token(k, "/akun"), "sandi_lama": SANDI_SEMENTARA,
                                  "sandi_baru": SANDI_SEMENTARA, "konfirmasi": SANDI_SEMENTARA})
        self.assertEqual(r.status_code, 400)
        r = k.post("/akun", data={"csrf_token": self.token(k, "/akun"), "sandi_lama": SANDI_SEMENTARA,
                                  "sandi_baru": SANDI_BARU, "konfirmasi": SANDI_BARU})
        self.assertTrue(r.location.endswith("/"))
        self.assertEqual(k.get("/alat").status_code, 200)
        self.assertEqual(self.db("SELECT wajib_ganti_sandi FROM pengguna WHERE nama_pengguna='citra'"), [(0,)])
        self.assertIn("Citra, Dokpim", k.get("/").get_data(as_text=True))

    def test_validasi_tambah(self):
        self.tambah()
        r = self.tambah()                                                 # nama pengguna kembar
        self.assertEqual(r.status_code, 400)
        self.assertIn("sudah dipakai", r.get_data(as_text=True))
        r = self.tambah(nama="dodi", peran="raja")                        # peran tak dikenal
        self.assertIn("Pilih peran akun", r.get_data(as_text=True))
        r = self.tambah(nama="dodi", sandi="123")                         # sandi lemah
        self.assertEqual(r.status_code, 400)
        r = self.tambah(nama="ada spasi")
        self.assertIn("tanpa spasi", r.get_data(as_text=True))
        self.assertEqual(self.db("SELECT COUNT(*) FROM pengguna")[0][0], 2)

    def test_ubah_peran_dan_nama(self):
        self.tambah()
        uid = self.uid("citra")
        r = self.aksi("citra", aksi="simpan", **{f"nama_{uid}": "Citra Lestari", f"peran_{uid}": "kompim"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db("SELECT nama_lengkap, peran FROM pengguna WHERE id=?", uid),
                         [("Citra Lestari", "kompim")])

    def test_admin_tidak_bisa_menurunkan_atau_menonaktifkan_diri(self):
        uid = self.uid("budi")
        r = self.aksi("budi", aksi="simpan", **{f"nama_{uid}": "Budi", f"peran_{uid}": "dokpim"})
        self.assertEqual(r.status_code, 400)
        self.aksi("budi", aksi="nonaktif")
        self.assertEqual(self.db("SELECT peran, aktif FROM pengguna WHERE id=?", uid), [("admin", 1)])

    def test_minimal_satu_admin_aktif(self):
        self.tambah(nama="admin2", peran="admin")
        uid = self.uid("admin2")
        # admin2 boleh diturunkan karena budi tetap Admin aktif
        self.aksi("admin2", aksi="simpan", **{f"nama_{uid}": "A2", f"peran_{uid}": "dokpim"})
        self.assertEqual(self.db("SELECT peran FROM pengguna WHERE id=?", uid), [("dokpim",)])

    def test_nonaktif_langsung_keluar_dan_tidak_bisa_masuk(self):
        self.tambah()
        k = self.klien_baru()
        self.assertEqual(k.get("/alat").status_code, 200)
        self.aksi("citra", aksi="nonaktif")
        r = k.get("/alat")
        self.assertIn("/masuk", r.location)                                # sesi berakhir
        k2 = self.app.test_client()
        r = self.masuk(k2, sandi=SANDI_BARU, nama="citra")
        self.assertEqual(r.status_code, 403)
        self.assertIn("dinonaktifkan", r.get_data(as_text=True))
        r = self.masuk(k2, sandi="salah-sekali-9", nama="citra")         # sandi salah: pesan umum
        self.assertNotIn("dinonaktifkan", r.get_data(as_text=True))
        self.aksi("citra", aksi="aktif")
        self.assertEqual(self.masuk(k2, sandi=SANDI_BARU, nama="citra").status_code, 302)

    def test_atur_ulang_sandi_jadi_sementara(self):
        self.tambah()
        k = self.klien_baru()
        uid = self.uid("citra")
        r = self.aksi("citra", aksi="sandi", **{f"sandi_{uid}": "reset-baru-31k", f"konfirmasi_{uid}": "reset-baru-31k"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/masuk", k.get("/alat").location)                  # sesi lama berakhir
        k2 = self.klien_baru(sandi="reset-baru-31k", ganti=False)
        self.assertTrue(k2.get("/alat").location.endswith("/akun"))
        r = self.aksi("citra", aksi="sandi", **{f"sandi_{uid}": "1", f"konfirmasi_{uid}": "1"})
        self.assertEqual(r.status_code, 400)

    def test_akun_tidak_bisa_dihapus(self):
        self.tambah()
        r = self.aksi("citra", aksi="hapus")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.db("SELECT COUNT(*) FROM pengguna")[0][0], 2)


class UjiKhususAdmin(DasarMultiAkun):
    def test_bukan_admin_ditolak(self):
        self.tambah()
        k = self.klien_baru()
        for url in ("/pengaturan/pengguna", "/cadangan", "/cadangan/sandi-baru", "/cadangan/kunci"):
            self.assertEqual(k.get(url).status_code, 403, url)
        r = k.post("/pengaturan/pengguna", data={"csrf_token": self.token(k, "/akun"), "nama_lengkap": "X",
                                                  "nama_pengguna": "x", "peran": "admin", "sandi": SANDI,
                                                  "konfirmasi": SANDI})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.db("SELECT COUNT(*) FROM pengguna")[0][0], 2)
        teks = k.get("/pengaturan?tab=sistem").get_data(as_text=True)
        self.assertNotIn('href="/pengaturan/pengguna"', teks)
        self.assertNotIn('href="/cadangan"', teks)
        self.assertNotIn("Belum ada cadangan", k.get("/").get_data(as_text=True))
        data = k.get("/cari/saran?q=cadangan").get_json()
        self.assertFalse([h for kel in data["kelompok"] for h in kel["hasil"] if "/cadangan" in h["url"]])

    def test_admin_melihat_kartu_dan_halaman(self):
        teks = self.klien.get("/pengaturan?tab=sistem").get_data(as_text=True)
        self.assertIn('href="/pengaturan/pengguna"', teks)
        self.assertIn('href="/cadangan"', teks)
        teks = self.klien.get("/pengaturan/pengguna").get_data(as_text=True)
        self.assertRegex(teks, r"(?s)Pengaturan.*Sistem.*Pengguna")
        self.assertIn("(Anda)", teks)
        self.assertEqual(len(re.findall(r'<option value="(dokpim|kompim|protokol|admin|penilai)"', teks)), 10)   # formulir tambah + satu akun
        # Menu aktif = Pengaturan saja (bukan Alat), di sidebar & navigasi ponsel
        self.assertNotRegex(teks, r'href="/alat"[^>]*aria-current="page"')
        self.assertRegex(teks, r'href="/pengaturan"[^>]*aria-current="page"')

    def test_halaman_masuk_lupa_sandi(self):
        self.keluar(self.klien)
        self.assertIn("Hubungi Admin", self.klien.get("/masuk").get_data(as_text=True))
