"""Uji halaman Akun saya (/akun): kartu profil (Circle Role), unggah foto profil (proporsional, anti distorsi),
tanggal lahir, dan checklist kata sandi yang hanya ANJURAN (tidak memblokir). Semua data fiktif.
Jalankan: python -m unittest -v tests.test_akun"""
import io
import sqlite3
from contextlib import closing

from PIL import Image

from app import foto_profil
from tests.test_aplikasi import SANDI, DasarUji


def _jpeg(lebar=1000, tinggi=400, warna=(40, 90, 160)):
    b = io.BytesIO()
    Image.new("RGB", (lebar, tinggi), warna).save(b, "JPEG")
    return b.getvalue()


class DasarAkun(DasarUji):
    def setUp(self):
        super().setUp()
        self.buat_akun()

    def db(self, sql, *arg):
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as d:
            r = d.execute(sql, arg).fetchall()
            d.commit()
            return r

    def simpan_profil(self, **data):
        isian = {"csrf_token": self.token(self.klien, "/akun"), **data}
        return self.klien.post("/akun/profil", data=isian, content_type="multipart/form-data")


class UjiKartuProfil(DasarAkun):
    def test_kartu_profil_tampil(self):
        html = self.klien.get("/akun").get_data(as_text=True)
        self.assertIn('class="kartu-profil"', html)
        self.assertIn("wadah-kartu-profil", html)          # acuan ukuran (container) agar ikut lebar kartu
        self.assertIn("Budi Santoso", html)               # Nama
        self.assertIn(">budi<", html)                      # Username
        self.assertIn('class="kp-role"', html)
        self.assertIn(">A<", html)                         # inisial peran Admin
        self.assertIn("Tanggal Lahir", html)


class UjiTanggalLahir(DasarAkun):
    def test_simpan_dan_tampil(self):
        r = self.simpan_profil(tanggal_lahir="1990-03-12")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db("SELECT tanggal_lahir FROM pengguna")[0][0], "1990-03-12")
        self.assertIn("12 Maret 1990", self.klien.get("/akun").get_data(as_text=True))

    def test_tanggal_tidak_valid_ditolak(self):
        self.simpan_profil(tanggal_lahir="2090-01-01")             # masa depan
        self.assertIsNone(self.db("SELECT tanggal_lahir FROM pengguna")[0][0])
        self.simpan_profil(tanggal_lahir="bukan-tanggal")
        self.assertIsNone(self.db("SELECT tanggal_lahir FROM pengguna")[0][0])

    def test_kosong_boleh(self):
        self.simpan_profil(tanggal_lahir="1990-03-12")
        self.simpan_profil(tanggal_lahir="")
        self.assertIsNone(self.db("SELECT tanggal_lahir FROM pengguna")[0][0])


class UjiFotoProfil(DasarAkun):
    def test_unggah_tampil_dan_proporsional(self):
        r = self.simpan_profil(foto=(io.BytesIO(_jpeg(1000, 400)), "foto.jpg"))
        self.assertEqual(r.status_code, 302)
        nama = self.db("SELECT foto FROM pengguna")[0][0]
        self.assertTrue(nama and nama.endswith(".jpg"))
        # Rute foto wajib login, kembalikan JPEG
        rf = self.klien.get("/akun/foto")
        self.assertEqual(rf.status_code, 200)
        self.assertEqual(rf.mimetype, "image/jpeg")
        # Tersimpan PROPORSIONAL (tidak gepeng): rasio 1000:400 = 2.5 dipertahankan, sisi <= 1024
        with self.app.app_context():
            with Image.open(foto_profil.jalur(nama)) as g:
                ukuran = g.size
        self.assertLessEqual(max(ukuran), foto_profil.SISI_MAKS)
        self.assertAlmostEqual(ukuran[0] / ukuran[1], 2.5, places=1)
        # Kartu memuat <img> ke rute foto
        self.assertIn("/akun/foto", self.klien.get("/akun").get_data(as_text=True))

    def test_tanpa_foto_404(self):
        self.assertEqual(self.klien.get("/akun/foto").status_code, 404)

    def test_berkas_bukan_gambar_ditolak(self):
        self.simpan_profil(foto=(io.BytesIO(b"ini bukan gambar"), "x.jpg"))
        self.assertIsNone(self.db("SELECT foto FROM pengguna")[0][0])

    def test_hapus_foto(self):
        self.simpan_profil(foto=(io.BytesIO(_jpeg()), "foto.jpg"))
        self.assertIsNotNone(self.db("SELECT foto FROM pengguna")[0][0])
        self.klien.post("/akun/profil", data={"csrf_token": self.token(self.klien, "/akun"), "aksi": "hapus-foto"})
        self.assertIsNone(self.db("SELECT foto FROM pengguna")[0][0])
        self.assertEqual(self.klien.get("/akun/foto").status_code, 404)

    def test_foto_wajib_login(self):
        tamu = self.app.test_client()
        self.assertIn("/masuk", tamu.get("/akun/foto").location)


class UjiPosisiFoto(DasarAkun):
    def kirim(self, **data):
        return self.klien.post("/akun/foto/posisi", data={"csrf_token": self.token(self.klien, "/akun"), **data})

    def letak(self):
        return self.db("SELECT foto_posisi FROM pengguna")[0][0]

    def test_simpan_jepit_dan_tampil(self):
        self.assertEqual(self.kirim(x="10", y="20", zoom="1").status_code, 400)      # belum ada foto
        self.simpan_profil(foto=(io.BytesIO(_jpeg()), "foto.jpg"))
        html = self.klien.get("/akun").get_data(as_text=True)
        self.assertIn("data-geser-foto", html)
        self.assertIn("kp-garis", html)
        self.assertNotIn("--fx:", html)                                             # letak bawaan
        self.assertTrue(self.kirim(x="12.34", y="-5", zoom="9").get_json()["ok"])
        self.assertEqual(self.letak(), "12.3 0.0 3.00")
        self.assertIn("--fx:12.3;--fy:0.0;--fz:3.00", self.klien.get("/akun").get_data(as_text=True))

    def test_nilai_cacat_ditolak(self):
        self.simpan_profil(foto=(io.BytesIO(_jpeg()), "foto.jpg"))
        for x in ("nan", "inf", "", "1;color:red"):
            self.assertEqual(self.kirim(x=x, y="1", zoom="1").status_code, 400)
        self.assertIsNone(self.letak())

    def test_foto_baru_kembali_ke_bawaan(self):
        self.simpan_profil(foto=(io.BytesIO(_jpeg()), "foto.jpg"))
        self.kirim(x="1", y="2", zoom="1.5")
        self.simpan_profil(tanggal_lahir="1990-03-12")
        self.assertEqual(self.letak(), "1.0 2.0 1.50")                              # tanpa foto baru = tetap
        self.simpan_profil(foto=(io.BytesIO(_jpeg()), "lain.jpg"))
        self.assertIsNone(self.letak())


class UjiChecklistSandi(DasarAkun):
    def test_checklist_anjuran_ada(self):
        html = self.klien.get("/akun").get_data(as_text=True)
        self.assertIn('data-syarat-sandi="#f-sandi_baru"', html)
        for syarat in ("min", "besar", "kecil", "angka", "simbol"):
            self.assertIn(f'data-syarat="{syarat}"', html)
        self.assertIn("anjuran", html)

    def test_sandi_valid_lemah_tetap_diterima(self):
        # Memenuhi aturan WAJIB lama (>=8, bukan umum) tapi TIDAK semua anjuran (tanpa huruf besar/simbol, <12)
        r = self.klien.post("/akun", data={"csrf_token": self.token(self.klien, "/akun"),
                                           "sandi_lama": SANDI, "sandi_baru": "barubaru9", "konfirmasi": "barubaru9"})
        self.assertEqual(r.status_code, 302)                       # anjuran tidak memblokir
        lain = self.app.test_client()
        self.assertEqual(self.masuk(lain, sandi="barubaru9").status_code, 302)   # sandi baru berlaku

    def test_sandi_terlalu_pendek_ditolak(self):
        r = self.klien.post("/akun", data={"csrf_token": self.token(self.klien, "/akun"),
                                           "sandi_lama": SANDI, "sandi_baru": "pendek1", "konfirmasi": "pendek1"})
        self.assertEqual(r.status_code, 400)                       # aturan wajib (min 8) tetap berlaku
