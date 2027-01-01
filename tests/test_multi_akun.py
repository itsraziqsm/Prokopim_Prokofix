"""Uji multi-akun tahap 1: peran, halaman Pengguna (Admin), sandi sementara, akun nonaktif, halaman khusus Admin."""
import re
import sqlite3
from contextlib import closing

from tests.test_aplikasi import SANDI, SEMUA_FITUR, DasarUji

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
        """fitur=[] untuk akun tanpa fitur; bawaan semua fitur agar uji lain tidak terhalang."""
        lain.setdefault("fitur", list(SEMUA_FITUR))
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
        # Database versi lama: kolom peran belum ada -> dilengkapi (app/skema.py) dengan bawaan admin
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as d:
            d.execute("DROP TABLE perangkat")
            d.execute("PRAGMA user_version = 0")      # dari sebelum skema bernomor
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


class DasarTim(DasarMultiAkun):
    """Akun citra & eka (dokpim) dan dedi (kompim) yang sudah masuk + pembuat kegiatan/materi."""

    def setUp(self):
        super().setUp()
        self.tambah("citra", "dokpim")
        self.tambah("eka", "dokpim")
        self.tambah("dedi", "kompim")
        self.citra, self.eka, self.dedi = (self.klien_baru(n) for n in ("citra", "eka", "dedi"))

    def kegiatan(self, k, judul="Rapat Koordinasi Banjir"):
        r = k.post("/liputan/baru", data={
            "csrf_token": self.token(k, "/liputan/baru"), "tanggal": "2026-10-13", "tokoh": "Wali", "kegiatan": "Rapat",
            "judul": judul, "isi": "Isi berita.", "foto_per_lembar": "3", "status": "draf", "pakai_spt": "tidak"})
        self.assertEqual(r.status_code, 302)
        return int(r.location.split("/liputan/")[1].split("#")[0])

    def materi(self, k, judul="Materi Mitigasi"):
        r = k.post("/data/materi/baru", data={"csrf_token": self.token(k, "/data/materi/baru"),
                                                   "judul": judul, "keterangan": ""})
        self.assertEqual(r.status_code, 302)
        return int(r.location.rstrip("/").split("/")[-1])


class UjiDataTim(DasarTim):
    """Tahap 2: data tim (Arsip Lembur, Materi Podcast) & data pribadi; Admin melihat semua."""

    def test_kegiatan_lembur_hanya_untuk_tim_dan_admin(self):
        lid = self.kegiatan(self.citra)
        self.assertEqual(self.db("SELECT tim FROM liputan WHERE id = ?", lid), [("dokpim",)])
        # Tim lain: tidak ada di daftar, Cari, Direktori; semua rute kegiatan 404
        self.assertNotIn("Rapat Koordinasi Banjir", self.dedi.get("/liputan").get_data(as_text=True))
        for url in (f"/liputan/{lid}", f"/liputan/{lid}/unduh", f"/liputan/{lid}/paket", f"/liputan/{lid}/foto/1"):
            self.assertEqual(self.dedi.get(url).status_code, 404, url)
        r = self.dedi.post(f"/liputan/{lid}/hapus", data={"csrf_token": self.token(self.dedi, "/liputan/baru")})
        self.assertEqual(r.status_code, 404)
        saran = self.dedi.get("/cari/saran?q=koordinasi banjir").get_json()
        self.assertFalse(any(k["id"] == "arsip-lembur" and k["total"] for k in saran["kelompok"]))
        self.assertNotIn("2026", self.dedi.get("/arsip/pohon?simpul=arsip_liputan").get_data(as_text=True))
        # Anggota tim yang sama melihat & mengubah
        self.assertIn("Rapat Koordinasi Banjir", self.eka.get("/liputan").get_data(as_text=True))
        self.assertEqual(self.eka.get(f"/liputan/{lid}").status_code, 200)
        saran = self.eka.get("/cari/saran?q=koordinasi banjir").get_json()
        self.assertTrue(any(k["id"] == "arsip-lembur" and k["total"] for k in saran["kelompok"]))
        # Admin melihat semua, dengan keterangan tim
        teks = self.klien.get("/liputan").get_data(as_text=True)
        self.assertIn("Rapat Koordinasi Banjir", teks)
        self.assertIn("Tim Dokpim", teks)
        self.assertNotIn("Tim Dokpim", self.eka.get("/liputan").get_data(as_text=True))

    def test_saringan_tim_hanya_admin(self):
        self.kegiatan(self.citra, "Kegiatan Dokpim")
        self.kegiatan(self.dedi, "Kegiatan Kompim")
        teks = self.klien.get("/liputan?tim=kompim").get_data(as_text=True)
        self.assertIn("Kegiatan Kompim", teks)
        self.assertNotIn("Kegiatan Dokpim", teks)
        self.assertIn('id="f-tim"', teks)
        teks = self.citra.get("/liputan?tim=kompim").get_data(as_text=True)      # bukan Admin: diabaikan
        self.assertIn("Kegiatan Dokpim", teks)
        self.assertNotIn("Kegiatan Kompim", teks)
        self.assertNotIn('id="f-tim"', teks)

    def test_data_lama_milik_admin_lalu_dipindah_ke_tim(self):
        lid = self.kegiatan(self.klien, "Kegiatan Lama")
        mid = self.materi(self.klien, "Materi Lama")
        self.assertEqual(self.db("SELECT tim FROM liputan"), [("admin",)])
        self.assertEqual(self.citra.get(f"/liputan/{lid}").status_code, 404)
        self.assertEqual(self.citra.get(f"/data/materi/{mid}").status_code, 404)
        # Bukan Admin tidak boleh memindahkan
        r = self.citra.post("/liputan/pindah-tim", data={"csrf_token": self.token(self.citra, "/liputan/baru"),
                                                          "id": str(lid), "tim_tujuan": "dokpim"})
        self.assertEqual(r.status_code, 403)
        # Admin memindahkan (massal dari daftar & satu materi)
        r = self.klien.post("/liputan/pindah-tim", data={"csrf_token": self.token(self.klien, "/liputan/baru"),
                                                         "id": str(lid), "tim_tujuan": "dokpim"})
        self.assertEqual(r.status_code, 302)
        r = self.klien.post(f"/data/materi/{mid}/pindah-tim", data={
            "csrf_token": self.token(self.klien, "/data/materi/baru"), "tim_tujuan": "dokpim"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.citra.get(f"/liputan/{lid}").status_code, 200)
        self.assertEqual(self.citra.get(f"/data/materi/{mid}").status_code, 200)
        self.assertEqual(self.dedi.get(f"/liputan/{lid}").status_code, 404)
        # Tim tak dikenal ditolak
        r = self.klien.post(f"/data/materi/{mid}/pindah-tim", data={
            "csrf_token": self.token(self.klien, "/data/materi/baru"), "tim_tujuan": "rahasia"})
        self.assertEqual(r.status_code, 400)

    def test_materi_podcast_per_tim(self):
        mid = self.materi(self.citra)
        self.assertEqual(self.db("SELECT tim FROM materi_podcast"), [("dokpim",)])
        self.assertNotIn("Materi Mitigasi", self.dedi.get("/data/materi").get_data(as_text=True))
        for url in (f"/data/materi/{mid}", f"/data/materi/{mid}/baca", f"/data/materi/{mid}/unduh"):
            self.assertEqual(self.dedi.get(url).status_code, 404, url)
        r = self.dedi.post(f"/data/materi/{mid}/instansi", data={
            "csrf_token": self.token(self.dedi, "/data/materi/baru"), "nama": "Dinas X"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.eka.get(f"/data/materi/{mid}/baca").status_code, 200)
        self.assertIn("Materi Mitigasi", self.klien.get("/data/materi").get_data(as_text=True))

    def test_data_pribadi_hanya_pembuat_dan_admin(self):
        uid = self.uid("citra")
        self.db("INSERT INTO gabung_hasil (pengguna_id, nama_berkas, jumlah_berkas) VALUES (?, 'Gabungan Citra.pdf', 2)",
                uid)
        hid = self.db("SELECT id FROM gabung_hasil")[0][0]
        self.assertEqual(self.citra.get(f"/utilitas/gabung/hasil/{hid}").status_code, 200)
        self.assertEqual(self.eka.get(f"/utilitas/gabung/hasil/{hid}").status_code, 404)      # tim sama pun tidak
        self.assertEqual(self.klien.get(f"/utilitas/gabung/hasil/{hid}").status_code, 200)    # Admin
        self.assertIn("Gabungan Citra.pdf", self.klien.get("/utilitas/gabung").get_data(as_text=True))
        self.assertNotIn("Gabungan Citra.pdf", self.eka.get("/utilitas/gabung").get_data(as_text=True))
        self.assertIn("Gabungan Citra.pdf", self.klien.get("/arsip").get_data(as_text=True))
        self.assertNotIn("Gabungan Citra.pdf", self.eka.get("/arsip").get_data(as_text=True))
        # Histori berkas Beranda Admin tetap hanya buatan sendiri
        self.assertNotIn("Gabungan Citra.pdf", self.klien.get("/").get_data(as_text=True))

    def test_pilihan_spt_lembur_per_tim(self):
        self.db("INSERT INTO spt_batch (pengguna_id, nama_berkas_asli, format_keluaran) VALUES (?, 'a.docx', 'word')",
                self.uid("citra"))
        bid = self.db("SELECT id FROM spt_batch")[0][0]
        self.db("INSERT INTO spt (batch_id, urutan, nomor) VALUES (?, 1, '800/77/SPT-UJI')", bid)
        sid = self.db("SELECT id FROM spt")[0][0]
        self.assertIn("800/77/SPT-UJI", self.eka.get("/liputan/baru").get_data(as_text=True))       # tim sama
        self.assertNotIn("800/77/SPT-UJI", self.dedi.get("/liputan/baru").get_data(as_text=True))   # tim lain
        self.assertEqual(self.dedi.get(f"/liputan/spt/{sid}/docx").status_code, 404)
        # Kegiatan tim Kompim yang (oleh Admin) ditautkan ke SPT itu tetap menampilkan & menyimpan SPT-nya
        lid = self.kegiatan(self.dedi, "Kegiatan Kompim")
        self.db("UPDATE liputan SET spt_id = ? WHERE id = ?", sid, lid)
        self.assertIn("800/77/SPT-UJI", self.dedi.get(f"/liputan/{lid}").get_data(as_text=True))
        r = self.dedi.post(f"/liputan/{lid}/simpan", data={
            "csrf_token": self.token(self.dedi, "/liputan/baru"), "tanggal": "2026-10-13", "tokoh": "Wali",
            "kegiatan": "Rapat", "judul": "Kegiatan Kompim", "isi": "Isi.", "foto_per_lembar": "3", "status": "draf",
            "pakai_spt": "ya", "spt_id": str(sid)})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db("SELECT spt_id FROM liputan WHERE id = ?", lid), [(sid,)])


class UjiJejak(DasarTim):
    """Tahap 3: penanda "Dibuat oleh … · Diubah terakhir oleh …"."""

    def simpan_kegiatan(self, k, lid, judul):
        return k.post(f"/liputan/{lid}/simpan", data={
            "csrf_token": self.token(k, f"/liputan/{lid}"), "tanggal": "2026-10-13", "tokoh": "Wali",
            "kegiatan": "Rapat", "judul": judul, "isi": "Isi berita.", "foto_per_lembar": "3", "status": "draf",
            "pakai_spt": "tidak"})

    def test_kegiatan_dibuat_lalu_diubah_anggota_tim(self):
        lid = self.kegiatan(self.citra)
        html = self.eka.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertIn("Dibuat oleh Citra", html)
        self.assertNotIn("Diubah terakhir", html)
        self.assertEqual(self.simpan_kegiatan(self.eka, lid, "Judul Baru").status_code, 302)
        self.assertEqual(self.db("SELECT diubah_oleh FROM liputan WHERE id = ?", lid), [(self.uid("eka"),)])
        self.assertIn("Diubah terakhir oleh Eka", self.citra.get(f"/liputan/{lid}").get_data(as_text=True))
        # Simpan tanpa perubahan tidak menimpa pengubah terakhir
        self.simpan_kegiatan(self.citra, lid, "Judul Baru")
        self.assertEqual(self.db("SELECT diubah_oleh FROM liputan WHERE id = ?", lid), [(self.uid("eka"),)])

    def test_data_lama_hanya_dibuat_oleh(self):
        lid = self.kegiatan(self.citra)
        self.db("UPDATE liputan SET diubah_oleh = NULL, diubah = dibuat WHERE id = ?", lid)
        html = self.citra.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertIn("Dibuat oleh Citra", html)
        self.assertNotIn("Diubah terakhir", html)

    def test_materi_diubah_anggota_tim(self):
        mid = self.materi(self.citra)
        self.assertIn("Dibuat oleh Citra", self.eka.get(f"/data/materi/{mid}").get_data(as_text=True))
        r = self.eka.post(f"/data/materi/{mid}/instansi", data={
            "csrf_token": self.token(self.eka, f"/data/materi/{mid}"), "nama": "Dinas Kesehatan"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db("SELECT diubah_oleh FROM materi_podcast WHERE id = ?", mid), [(self.uid("eka"),)])
        self.assertIn("Diubah terakhir oleh Eka", self.citra.get(f"/data/materi/{mid}").get_data(as_text=True))

    def test_tanpa_pengguna_tidak_menghapus_pengubah(self):
        lid = self.kegiatan(self.citra)
        self.simpan_kegiatan(self.eka, lid, "Judul Lain")
        from app.modul.arsip_liputan import layanan
        with self.app.app_context():          # konteks thread latar: tanpa g.pengguna
            layanan.tandai_diubah(lid)
        self.assertEqual(self.db("SELECT diubah_oleh FROM liputan WHERE id = ?", lid), [(self.uid("eka"),)])


class UjiAksesTambahan(DasarTim):
    """Tahap 4: akses tambahan per akun (data tim lain per modul), diatur Admin."""

    def atur(self, nama, *nilai):
        return self.aksi(nama, aksi="akses", **{f"akses_{self.uid(nama)}": list(nilai)})

    def test_akses_tambahan_per_modul(self):
        lid = self.kegiatan(self.citra)                  # tim dokpim
        mid = self.materi(self.citra)
        self.assertEqual(self.dedi.get(f"/liputan/{lid}").status_code, 404)
        r = self.atur("dedi", "arsip_liputan:dokpim", "modul_asing:dokpim", "arsip_liputan:bukan_tim")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db("SELECT modul, tim FROM akses_tambahan WHERE pengguna_id = ?", self.uid("dedi")),
                         [("arsip_liputan", "dokpim")])
        # Arsip Lembur tim dokpim kini terlihat & bisa dibuka; Materi Podcast tetap tidak
        html = self.dedi.get("/liputan").get_data(as_text=True)
        self.assertIn("Rapat Koordinasi Banjir", html)
        self.assertIn('id="f-tim"', html)                 # saringan Tim muncul (lebih dari satu tim)
        self.assertEqual(self.dedi.get(f"/liputan/{lid}").status_code, 200)
        self.assertEqual(self.dedi.get(f"/data/materi/{mid}").status_code, 404)
        self.assertNotIn('id="f-tim"', self.dedi.get("/data/materi").get_data(as_text=True))
        saran = self.dedi.get("/cari/saran?q=koordinasi banjir").get_json()
        self.assertTrue(any(k["id"] == "arsip-lembur" and k["total"] for k in saran["kelompok"]))
        # Saringan tim: tim sendiri (kompim) tidak punya kegiatan
        self.assertNotIn("Rapat Koordinasi Banjir", self.dedi.get("/liputan?tim=kompim").get_data(as_text=True))
        # Halaman Pengguna menampilkan ringkasan
        self.assertIn("Arsip Lembur – Tim Dokpim", self.klien.get("/pengaturan/pengguna").get_data(as_text=True))
        # Dicabut -> kembali 404
        self.atur("dedi")
        self.assertEqual(self.dedi.get(f"/liputan/{lid}").status_code, 404)

    def test_admin_dan_bukan_admin(self):
        self.assertEqual(self.citra.post(f"/pengaturan/pengguna/{self.uid('dedi')}", data={
            "csrf_token": self.token(self.citra, "/liputan/baru"), "aksi": "akses",
            f"akses_{self.uid('dedi')}": "arsip_liputan:dokpim"}).status_code, 403)
        self.atur("budi", "arsip_liputan:dokpim")      # akun Admin: tidak disimpan
        self.assertEqual(self.db("SELECT COUNT(*) FROM akses_tambahan"), [(0,)])


class UjiPengaturanBersama(DasarTim):
    """Tahap 5: pengaturan bersama hanya diubah Admin; akun lain melihat baca-saja."""

    POST = ("/pengaturan/tokoh", "/pengaturan/tokoh/1", "/pengaturan/petugas", "/pengaturan/petugas/1",
            "/pengaturan/petugas/hapus", "/pengaturan/petugas/impor", "/pengaturan/penandatangan",
            "/pengaturan/penandatangan/1", "/pengaturan/sumber-cari", "/pengaturan/sumber-cari/1",
            "/pengaturan/cari-berita", "/pengaturan/arsip-lembur")

    def test_post_bukan_admin_ditolak(self):
        token = self.token(self.citra, "/liputan/baru")
        jumlah = self.db("SELECT COUNT(*) FROM tokoh")
        for url in self.POST:
            r = self.citra.post(url, data={"csrf_token": token, "tokoh_baru": "Tokoh Baru", "aksi": "hapus",
                                           "simpan_otomatis": "1"})
            self.assertEqual(r.status_code, 403, url)
        self.assertEqual(self.db("SELECT COUNT(*) FROM tokoh"), jumlah)
        # Admin tetap bisa
        r = self.klien.post("/pengaturan/tokoh", data={"csrf_token": self.token(self.klien, "/pengaturan/tokoh"),
                                                       "tokoh_baru": "Tokoh Baru"})
        self.assertEqual(r.status_code, 302)

    def test_halaman_baca_saja(self):
        self.klien.post("/pengaturan/tokoh", data={"csrf_token": self.token(self.klien, "/pengaturan/tokoh"),
                                                   "tokoh_baru": "Wali Kota"})
        for url in ("/pengaturan/tokoh", "/pengaturan/petugas", "/pengaturan/penandatangan",
                    "/pengaturan/cari-berita", "/pengaturan/arsip-lembur", "/pengaturan?tab=lembur"):
            html = self.citra.get(url).get_data(as_text=True)
            self.assertNotIn('method="post" action="/pengaturan/', html, url)
            if url != "/pengaturan?tab=lembur":
                self.assertIn("hanya dapat diubah Admin", html, url)
        self.assertIn("Wali Kota", self.citra.get("/pengaturan/tokoh").get_data(as_text=True))
        self.assertIn('action="/pengaturan/tokoh"', self.klien.get("/pengaturan/tokoh").get_data(as_text=True))
        self.assertNotIn("hanya dapat diubah Admin", self.citra.get("/pengaturan/tampilan").get_data(as_text=True))

    def test_tokoh_baru_dari_kegiatan_tetap_terdaftar(self):
        r = self.citra.post("/liputan/baru", data={
            "csrf_token": self.token(self.citra, "/liputan/baru"), "tanggal": "2026-10-13", "tokoh": "Kepala Dinas",
            "tokoh_tambah": "Kepala Dinas", "kegiatan": "Rapat", "judul": "Judul", "isi": "Isi.",
            "foto_per_lembar": "3", "status": "draf", "pakai_spt": "tidak"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db("SELECT COUNT(*) FROM tokoh WHERE nama = 'Kepala Dinas'"), [(1,)])


class UjiFitur(DasarMultiAkun):
    """Hak fitur per akun (app/fitur.py): kosong sampai diberi Admin."""

    ALAMAT = {"buat_spt": "/buat-spt", "daftar_hadir": "/daftar-hadir", "pemecah_spt": "/spt", "arsip_liputan": "/liputan",
              "seragamkan_berkas": "/seragamkan", "materi_podcast": "/data/materi", "kontak_opd": "/data/kontak", "gabung_dokumen": "/utilitas/gabung",
              "perkecil_berkas": "/utilitas/perkecil", "boarding_pass": "/protokol/boarding-pass", "jadwal_kegiatan": "/protokol/jadwal",
              "kata_sambutan": "/protokol/kata-sambutan", "surat_disposisi": "/protokol/surat-disposisi",
              "presensi_mandiri": "/kepegawaian/presensi", "absensi_os": "/kepegawaian/absensi-os"}

    def atur(self, *fitur, nama="citra"):
        return self.aksi(nama, aksi="fitur", **{f"fitur_{self.uid(nama)}": list(fitur)})

    def isi(self, k, url):
        return k.get(url).get_data(as_text=True)

    def test_alamat_mencakup_semua_fitur(self):
        self.assertEqual(set(self.ALAMAT), set(SEMUA_FITUR))       # alat baru: tambahkan di ALAMAT

    def test_akun_baru_tanpa_fitur(self):
        self.tambah(fitur=[])
        k = self.klien_baru()
        for url in self.ALAMAT.values():
            r = k.get(url)
            self.assertEqual(r.status_code, 403, url)
            self.assertIn("belum diberikan ke akun Anda", r.get_data(as_text=True))
        for url in ("/", "/alat"):
            self.assertIn("Belum ada fitur yang diberikan", self.isi(k, url))
        for url in ("/arsip", "/pengaturan", "/panduan", "/log", "/akun", "/cari?q=spt"):      # halaman umum tetap terbuka
            self.assertEqual(k.get(url).status_code, 200, url)
        html = self.isi(k, "/arsip")
        for url in self.ALAMAT.values():
            self.assertNotIn(f'href="{url}"', html)
        self.assertNotIn("data-simpul=", html)
        self.assertNotIn("/liputan/baru", html)
        self.assertEqual(k.get("/arsip/pohon?simpul=buat_spt").status_code, 404)
        self.assertEqual([h["url"] for g in k.get("/cari/saran?q=spt").get_json()["kelompok"] for h in g["hasil"]
                          if not h["url"].startswith(("/?", "/pengaturan", "/log")) and h["url"] != "/"], [])
        r = k.post("/alat/sematkan", data={"csrf_token": self.token(k, "/akun"), "modul": "buat_spt", "aksi": "sematkan"})
        self.assertEqual(r.status_code, 404)
        r = k.post("/buat-spt/proses", data={"csrf_token": self.token(k, "/akun")})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("Belum ada fitur", self.isi(self.klien, "/"))                         # Admin: semua

    def test_beri_lalu_cabut(self):
        self.tambah(fitur=[])
        k = self.klien_baru()
        self.assertEqual(self.atur("gabung_dokumen", "utilitas", "tak_ada").status_code, 302)
        self.assertEqual(self.db("SELECT modul FROM akses_fitur"), [("gabung_dokumen",)])      # judul kelompok/asing dibuang
        for m, url in self.ALAMAT.items():
            self.assertEqual(k.get(url).status_code, 200 if m == "gabung_dokumen" else 403, url)
        html = self.isi(k, "/alat")
        self.assertIn('href="/utilitas/gabung"', html)
        self.assertNotIn('href="/utilitas/perkecil"', html)
        self.assertNotIn(">Lembur</h2>", html)
        self.assertRegex(self.isi(self.klien, "/pengaturan/pengguna"), r"(?s)data-fitur-akun>Fitur:\s*Gabungkan PDF</p>")
        # Berkas & sematan alat yang dicabut hilang dari Arsip, Beranda, dan Cari
        self.db("INSERT INTO gabung_hasil (pengguna_id, nama_berkas, jumlah_berkas) VALUES (?, 'Gabungan Citra.pdf', 2)", self.uid("citra"))
        k.post("/alat/sematkan", data={"csrf_token": self.token(k, "/akun"), "modul": "gabung_dokumen", "aksi": "sematkan"})
        for url in ("/", "/arsip", "/cari?q=gabungan"):
            self.assertIn("Gabungan Citra.pdf", self.isi(k, url).replace("<mark>", "").replace("</mark>", ""), url)
        self.atur()
        self.assertEqual(k.get("/utilitas/gabung").status_code, 403)
        for url in ("/", "/arsip", "/cari?q=gabungan"):
            self.assertNotIn("Citra.pdf", self.isi(k, url), url)
            self.assertNotIn('href="/utilitas/gabung"', self.isi(k, url), url)
        self.assertEqual(self.db("SELECT COUNT(*) FROM gabung_hasil"), [(1,)])                 # datanya tetap ada

    def test_alat_yang_diperlukan_ikut_diberikan(self):
        self.tambah(fitur=["daftar_hadir"])
        self.assertEqual(self.db("SELECT modul FROM akses_fitur ORDER BY modul"), [("buat_spt",), ("daftar_hadir",)])
        self.atur("seragamkan_berkas")
        self.assertIn("Arsip Lembur ikut diberikan karena diperlukan", self.isi(self.klien, "/pengaturan/pengguna"))
        self.assertEqual(self.db("SELECT modul FROM akses_fitur ORDER BY modul"), [("arsip_liputan",), ("seragamkan_berkas",)])

    def test_cari_spt_menurut_alatnya(self):
        self.tambah(fitur=["pemecah_spt"])
        k = self.klien_baru()
        for jenis in ("pecah", "buat"):
            self.db("INSERT INTO spt_batch (pengguna_id, nama_berkas_asli, format_keluaran, jenis) VALUES (?, 'a.docx', 'word', ?)",
                    self.uid("citra"), jenis)
            self.db("INSERT INTO spt (batch_id, urutan, nomor) SELECT MAX(id), 1, ? FROM spt_batch", f"800/UJIFITUR/{jenis}")
        judul = lambda: [h["judul"] for g in k.get("/cari/saran?q=ujifitur").get_json()["kelompok"] for h in g["hasil"]]  # noqa: E731
        self.assertEqual(judul(), ["800/UJIFITUR/pecah"])
        self.atur("boarding_pass")
        self.assertEqual(judul(), [])

    def test_hanya_admin_yang_mengatur(self):
        self.tambah(fitur=[])
        k = self.klien_baru()
        uid = self.uid("citra")
        r = k.post(f"/pengaturan/pengguna/{uid}", data={"csrf_token": self.token(k, "/akun"), "aksi": "fitur", f"fitur_{uid}": "buat_spt"})
        self.assertEqual(r.status_code, 403)
        self.atur("buat_spt", nama="budi")                          # Admin tidak perlu diberi
        self.assertEqual(self.db("SELECT COUNT(*) FROM akses_fitur"), [(0,)])

    def test_isian_ditolak_centang_tidak_hilang(self):
        r = self.tambah(sandi="123", fitur=["boarding_pass"])
        self.assertEqual(r.status_code, 400)
        self.assertRegex(r.get_data(as_text=True), r'name="fitur" value="boarding_pass" checked')
