"""Uji alamat lama (app/alamat_lama.py): /podcast/... -> /data-opd/..., tab Pengaturan & kelompok Cari yang berganti nama,
formulir dari halaman lama tetap tersimpan, hak akses tetap diperiksa, beta tetap mati di server. Semua data fiktif.
Jalankan: python -m unittest -v tests.test_alamat_lama"""
import io
import os
import re
from unittest import mock

from app import create_app
from tests.test_multi_akun import DasarMultiAkun

LAMA, BARU = "/podcast/materi", "/data-opd/materi"


class UjiAlamatLama(DasarMultiAkun):
    def csrf(self, k=None):
        return self.token(k or self.klien, "/akun")

    def kirim(self, url, isi, k=None, **lain):
        """POST ke alamat lama seperti browser: 307 -> isi yang sama dikirim ulang ke alamat baru (klien uji Werkzeug
        tidak mengirim ulang isinya sendiri). isi = fungsi, agar berkas unggahan dibuat baru tiap kiriman."""
        k = k or self.klien
        r = k.post(url, data=isi(), **lain)
        self.assertEqual(r.status_code, 307, url)
        return k.post(r.location, data=isi(), **lain)

    def test_halaman_diteruskan(self):
        self.klien.post(f"{BARU}/baru", data={"csrf_token": self.csrf(), "judul": "Materi Contoh"})
        for lama, baru in ((LAMA, BARU), (f"{LAMA}?q=Contoh+A%26B", f"{BARU}?q=Contoh+A%26B"), (f"{LAMA}/1", f"{BARU}/1"),
                           (f"{LAMA}/1/baca", f"{BARU}/1/baca"), ("/podcast/opd", "/data-opd/kontak"),
                           ("/podcast/opd/baru", "/data-opd/kontak/baru")):
            r = self.klien.get(lama)
            self.assertEqual((r.status_code, r.location), (307, baru), lama)
            self.assertEqual(self.klien.get(lama, follow_redirects=True).status_code, 200, lama)
        self.assertEqual(self.klien.get("/podcast").location, "/data-opd")
        self.assertEqual(self.klien.get("/data-opd").location, "/alat#data-opd")
        for asing in ("/podcast/lain", "/podcast/materixyz", f"{LAMA}/999"):
            self.assertEqual(self.klien.get(asing, follow_redirects=True).status_code, 404, asing)

    def test_tidak_bisa_ke_situs_lain(self):
        for sisa in ("//jahat.example", "https://jahat.example", "%2F%2Fjahat.example", "..%2F..%2F%2Fjahat.example", "a%0d%0aX: 1"):
            r = self.klien.get(f"{LAMA}/{sisa}")
            if r.location:
                self.assertRegex(r.location, r"^(http://localhost)?/(podcast|data-opd)/", sisa)
            self.assertNotIn("X", r.headers)

    def test_formulir_lama_tetap_tersimpan(self):
        r = self.kirim(f"{LAMA}/baru", lambda: {"csrf_token": self.csrf(), "judul": "Dari Halaman Lama"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db("SELECT judul FROM materi_podcast"), [("Dari Halaman Lama",)])
        self.assertEqual(self.klien.post(f"{LAMA}/baru", data={"judul": "Tanpa token"}).status_code, 400)
        self.assertEqual(self.db("SELECT COUNT(*) FROM materi_podcast"), [(1,)])

    def test_unggahan_berprogres_lewat_alamat_lama(self):
        """Tombol berprogres mengirim lewat XHR: pengalihannya tidak boleh dianggap hasil, berkasnya harus sampai."""
        r = self.kirim("/podcast/opd/impor", headers={"X-Progres": "a" * 24}, isi=lambda: {
            "csrf_token": self.csrf(), "berkas": (io.BytesIO(b"OPD,Nama\nDinas Contoh,Budi\n"), "k.csv")})
        self.assertEqual(self.db("SELECT nama FROM opd"), [("Dinas Contoh",)])
        self.assertIn("lanjut", r.get_json())
        self.assertIn("Impor selesai", self.klien.get(r.get_json()["lanjut"], follow_redirects=True).get_data(as_text=True))

    def test_hak_akses_di_alamat_baru(self):
        self.tambah("eka", "kompim", fitur=["jadwal_kegiatan"])
        eka = self.klien_baru("eka")
        for url in (LAMA, BARU, "/podcast/opd", "/data-opd/kontak"):
            self.assertEqual(eka.get(url, follow_redirects=True).status_code, 403, url)
        self.assertEqual(self.kirim(f"{LAMA}/baru", lambda: {"csrf_token": self.csrf(eka), "judul": "X"}, eka).status_code, 403)
        tamu = self.app.test_client()
        self.assertIn("/masuk", tamu.get(LAMA).location)

    def test_beta_tetap_mati_di_server(self):
        with mock.patch.dict(os.environ, {"SUPERAPP_SERVER": "1"}):
            app = create_app({"TESTING": True}, instance_path=self.folder)
        k = app.test_client()
        self.masuk(k)
        self.assertEqual(k.get("/podcast/opd", follow_redirects=True).status_code, 404)
        self.assertEqual(k.get(LAMA, follow_redirects=True).status_code, 200)

    def test_tab_dan_kelompok_cari(self):
        self.assertEqual(self.klien.get("/pengaturan?tab=spt").location, "/pengaturan?tab=daftar-nama")
        with self.klien.session_transaction() as s:
            s["tab_pengaturan"] = "spt"                                          # diingat sebelum aplikasi diperbarui
        self.assertRegex(self.klien.get("/pengaturan").get_data(as_text=True),
                         r'tab=daftar-nama"[^>]*aria-current="page"[^>]*>Daftar Nama<')
        self.assertEqual(self.klien.get("/cari?q=rapat+a&modul=kegiatan&hal=2&_external=1&_scheme=x").location,
                         "/cari?q=rapat+a&modul=arsip-lembur&hal=2")

    def test_judul_baru_di_layar(self):
        alat = self.klien.get("/alat").get_data(as_text=True)
        alat = alat[alat.index("<main"):]
        self.assertIn(">Data OPD</h2>", alat)
        self.assertIn("Seragamkan Berita", alat)
        self.assertFalse(re.search(r">Podcast<|Seragamkan Berkas|/podcast", alat))
        with self.app.test_request_context():
            from flask import g
            from app.cari.registri import semua_penyedia
            g.pengguna = {"id": 1, "peran": "admin"}
            label = {p.label for p in semua_penyedia()}
        self.assertLessEqual({"Arsip Lembur", "Laporan Presensi Mandiri", "Penggantian Boarding Pass"}, label)
