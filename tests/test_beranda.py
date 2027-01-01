"""Uji Beranda, sidebar baru (Direktori + Favorit), halaman Arsip & Panduan, dan data di baliknya
(inti/berkas.go, inti/halaman.go; kunjungan alat: app/alat_pengguna.py)."""
import re
import unittest
from html import escape

from werkzeug.security import generate_password_hash

from app.cadangan import basisdata
from app.db import ambil_db
from app.panduan_isi import TUTORIAL
from tests.test_aplikasi import SANDI, SEMUA_FITUR, DasarUji


class DasarBeranda(DasarUji):
    def setUp(self):
        super().setUp()
        self.buat_akun()
        with self.app.app_context():
            db = ambil_db()
            # pengguna kedua (dibuat langsung; aplikasi hanya punya /siapkan untuk akun pertama)
            db.execute("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token) "
                       "VALUES ('Lain', 'lain', 'x', 'y')")
            # Arsip Lembur (bersama): satu milik saya, satu milik pengguna lain, satu tanpa Word
            db.execute("INSERT INTO liputan (pengguna_id, tanggal, judul, berkas_ekspor, diekspor) VALUES "
                       "(1, '2026-11-29', 'A', '29 November Wali - Rapat Pleno.docx', '2026-11-29 10:00:00')")
            db.execute("INSERT INTO liputan (pengguna_id, tanggal, judul, berkas_ekspor, diekspor) VALUES "
                       "(2, '2026-10-13', 'B', '13 Oktober - Zoom Meeting.docx', '2026-10-13 09:00:00')")
            db.execute("INSERT INTO liputan (pengguna_id, tanggal, judul) VALUES (1, '2026-10-01', 'Tanpa Word')")
            # Gabungkan PDF (milik sendiri): satu milik pengguna lain
            db.execute("INSERT INTO gabung_hasil (pengguna_id, nama_berkas, dibuat) VALUES "
                       "(2, 'Rahasia Lain.pdf', '2026-12-01 08:00:00')")
            db.execute("INSERT INTO gabung_hasil (pengguna_id, nama_berkas, dibuat) VALUES "
                       "(1, 'Gabungan Saya.pdf', '2026-12-02 08:00:00')")
            db.commit()
        self.jadikan_pengguna_biasa()     # budi = pengguna biasa (Admin melihat milik semua)


class UjiDataBerkas(DasarBeranda):
    """Histori berkas di Beranda (buatan sendiri) dan halaman Arsip (semua yang boleh dilihat), dikerjakan inti/berkas.go."""
    NAMA = ("Gabungan Saya.pdf", "29 November Wali - Rapat Pleno.docx", "13 Oktober - Zoom Meeting.docx", "Rahasia Lain.pdf")

    def isi(self, url, klien=None, **kueri):
        html = (klien or self.klien).get(url, query_string=kueri).get_data(as_text=True)
        return html[html.index("<main"):html.index("</main>")]

    def nama(self, url, klien=None, **kueri):
        html = self.isi(url, klien, **kueri)
        return sorted((n for n in self.NAMA if n in html), key=html.index)

    def test_hak_lihat(self):
        # Histori: hanya yang dibuat pengguna ini, terbaru dulu
        self.assertEqual(self.nama("/"), ["Gabungan Saya.pdf", "29 November Wali - Rapat Pleno.docx"])
        # Arsip: Lembur bersama ikut, PDF gabungan orang lain TIDAK
        self.assertEqual(self.nama("/arsip"), ["Gabungan Saya.pdf", "29 November Wali - Rapat Pleno.docx", "13 Oktober - Zoom Meeting.docx"])
        with self.app.app_context():
            ambil_db().execute("UPDATE pengguna SET sandi_hash = ? WHERE nama_pengguna = 'lain'", (generate_password_hash(SANDI),))
            ambil_db().commit()
        self.jadikan_pengguna_biasa("lain")
        lain = self.app.test_client()
        self.assertEqual(self.masuk(lain, nama="lain").status_code, 302)
        self.assertEqual(self.nama("/arsip", lain, alat="gabung_dokumen"), ["Rahasia Lain.pdf"])

    def test_cari_kata_tanggal_dan_karakter_khusus(self):
        for url, isian in (("/", "berkas"), ("/arsip", "q")):
            self.assertEqual(self.nama(url, **{isian: "pleno"}), ["29 November Wali - Rapat Pleno.docx"])
            self.assertEqual(self.nama(url, **{isian: "2 Desember 2026"}), ["Gabungan Saya.pdf"])
            self.assertEqual(self.nama(url, **{isian: "'; DROP TABLE liputan; --"}), [])
        with self.app.app_context():
            self.assertEqual(ambil_db().execute("SELECT COUNT(*) FROM liputan").fetchone()[0], 3)

    def test_batas_dan_total(self):
        with self.app.app_context():
            ambil_db().executemany("INSERT INTO gabung_hasil (pengguna_id, nama_berkas, dibuat) VALUES (1, ?, '2026-12-03 08:00:00')",
                                   [(f"Berkas ke-{i:02d}.pdf",) for i in range(60)])
            ambil_db().commit()
        self.assertEqual(len(set(re.findall(r"Berkas ke-\d+", self.isi("/")))), 10)
        html = self.isi("/arsip")
        self.assertIn("63 berkas", html)
        semua = set(re.findall(r"Berkas ke-\d+", html))
        self.assertLess(len(semua), 60)
        self.assertEqual(len(semua | set(re.findall(r"Berkas ke-\d+", self.isi("/arsip", hal=2)))), 60)

    def test_tautan_berkas_lewat_rute_modul(self):
        html = self.isi("/arsip", alat="gabung_dokumen")
        self.assertRegex(html, r'href="/utilitas/gabung/hasil/\d+"')
        self.assertEqual(len(re.findall(r'href="/utilitas/gabung/hasil/\d+/unduh"', html)), 1)       # PDF saja, tanpa Word


class UjiPohon(DasarBeranda):
    def test_kunci_tidak_sah_404(self):
        for kunci in ("", "rahasia", "arsip_liputan:abc", "arsip_liputan:2026-11", "../etc", "gabung_dokumen:1",
                      "arsip_liputan:20261"):
            self.assertEqual(self.klien.get("/arsip/pohon", query_string={"simpul": kunci}).status_code, 404, kunci)

    def test_lembur_sampai_folder_bulan(self):
        r = self.klien.get("/arsip/pohon?simpul=arsip_liputan")
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        html = r.get_data(as_text=True)
        self.assertIn("simpul=arsip_liputan:2026", html)
        html = self.klien.get("/arsip/pohon?simpul=arsip_liputan:2026").get_data(as_text=True)
        self.assertIn("11 - November", html)
        self.assertIn('href="/liputan?tahun=2026&amp;bulan=11"', html)
        self.assertIn('href="/liputan?tahun=2026&amp;bulan=10"', html)   # 2 kegiatan (termasuk yang belum ber-Word)
        self.assertNotIn("data-simpul", html)                              # bulan = folder terakhir
        self.assertNotIn(".docx", html)                                   # tanpa berkas
        self.assertIn("Oktober", self.klien.get("/liputan?tahun=2026&bulan=10").get_data(as_text=True))

    def test_alat_lain_ke_arsip_per_bulan_dan_tidak_bocor(self):
        html = self.klien.get("/arsip/pohon?simpul=gabung_dokumen:2026").get_data(as_text=True)
        self.assertEqual(re.findall(r'href="([^"]+)"', html), ["/arsip?alat=gabung_dokumen&amp;bulan=2026-12"])
        self.assertRegex(html, r">1</span>")                                # PDF milik orang lain tidak dihitung
        arsip = self.klien.get("/arsip?alat=gabung_dokumen&bulan=2026-12").get_data(as_text=True)
        self.assertIn("Desember 2026", arsip)
        self.assertIn("Gabungan Saya.pdf", arsip)
        self.assertNotIn("Rahasia Lain", arsip)
        self.assertIn("0 berkas", self.klien.get("/arsip?bulan=2026-01").get_data(as_text=True))
        self.assertIn("3 berkas", self.klien.get("/arsip?bulan=2026-13").get_data(as_text=True))   # tak sah diabaikan

    def test_sidebar_sematan_di_atas_direktori(self):
        html = self.klien.get("/").get_data(as_text=True)
        self.assertIn('data-url="/arsip/pohon?simpul=arsip_liputan"', html)
        self.assertLess(html.index('id="judul-sematan"'), html.index('id="judul-direktori"'))


class UjiBuatBaru(DasarBeranda):
    def konteks(self, url):
        html = self.klien.get(url).get_data(as_text=True)
        return re.search(r'id="dialog-buat-baru"[^>]*data-url-konteks="([^"]*)"', html).group(1), html

    def test_halaman_alat_langsung_ke_baru(self):
        for url, tujuan in (("/liputan", "/liputan/baru"), ("/buat-spt", "/buat-spt/baru"),
                            ("/data/materi", "/data/materi/baru"), ("/seragamkan", "/seragamkan"),
                            ("/protokol/boarding-pass", "/protokol/boarding-pass/baru")):
            self.assertEqual(self.konteks(url)[0], tujuan, url)

    def test_halaman_lain_membuka_dialog(self):
        for url in ("/", "/arsip", "/pengaturan", "/alat"):
            konteks, html = self.konteks(url)
            self.assertEqual(konteks, "", url)
        dialog = html[html.index('id="dialog-buat-baru"'):html.index("</dialog>", html.index('id="dialog-buat-baru"'))]
        self.assertEqual(re.findall(r'<a href="([^"]+)"', dialog), ["/liputan/baru", "/data/materi/baru", "/seragamkan"])


class UjiSematan(DasarBeranda):
    def sematkan(self, modul, aksi="sematkan", kembali="/alat"):
        return self.klien.post("/alat/sematkan", data={"csrf_token": self.token(self.klien, "/alat"),
                                                        "modul": modul, "aksi": aksi, "kembali": kembali})

    def test_sematkan_dan_lepas(self):
        r = self.sematkan("buat_spt")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.location.endswith("/alat"))
        beranda = self.klien.get("/").get_data(as_text=True)
        utama = beranda[beranda.index("<main"):]
        self.assertIn('aria-label="Hapus Buat SPT dari Favorit"', utama)
        sidebar = beranda[:beranda.index("<main")]
        self.assertIn('href="/buat-spt"', sidebar)                         # Favorit di sidebar
        self.assertIn('aria-pressed="true"', self.klien.get("/alat").get_data(as_text=True))
        self.sematkan("buat_spt", "lepas")
        with self.app.app_context():
            self.assertEqual(ambil_db().execute("SELECT COUNT(*) FROM alat_sematan").fetchone()[0], 0)

    def test_judul_kelompok_dan_id_asing_ditolak(self):
        for modul in ("berita", "utilitas", "tidak_ada", ""):
            self.assertEqual(self.sematkan(modul).status_code, 404, modul)

    def test_kembali_hanya_jalur_lokal(self):
        for kembali in ("https://jahat.example", "//jahat.example", "/\\jahat"):
            self.assertTrue(self.sematkan("buat_spt", kembali=kembali).location.endswith("/alat"), kembali)
        self.assertTrue(self.sematkan("buat_spt", kembali="/?fokus=x").location.endswith("/?fokus=x"))

    def test_beranda_maks_lima(self):
        for i in SEMUA_FITUR:
            self.assertEqual(self.sematkan(i).status_code, 302, i)
        html = self.klien.get("/").get_data(as_text=True)
        bagian = html[html.index('id="judul-beranda-sematan"'):html.index('id="judul-beranda-terakhir"')]
        self.assertEqual(len(re.findall(r'id="pin-sematan-', bagian)), 5)


class UjiHalamanAlat(DasarBeranda):
    """Kartu kategori (jangkar = kelompok registry) + akses cepat: terakhir dipakai, favorit, cari."""

    def bagian(self):
        html = self.klien.get("/alat").get_data(as_text=True)
        return html[html.index("<main"):html.index("</main>")]

    def test_kartu_kategori(self):
        from app.modules_registry import kelompok_alat
        html = self.bagian()
        for k in kelompok_alat():
            jangkar = k["induk"].get("jangkar") or k["induk"]["id"]
            kartu = re.search(rf'<a href="#{jangkar}"[^>]*class="kat-kartu kat-(\w+)".*?</a>', html, re.S)
            self.assertIn(f"{len(k['modul'])} alat", kartu[0])
            self.assertEqual(kartu[1], k["induk"]["warna"])
            self.assertNotIn('<circle cx="12" cy="12" r="8"/>', kartu[0])              # ikon "padat-<id>" ada
            self.assertIn(f'<section id="{jangkar}"', html)

    def test_akses_cepat(self):
        def item(html, atribut):
            return [re.search(r'id="pin-cepat-(\w+)"', b)[1] for b in html.split('<li class="relative grid"')[1:]
                    if re.search(rf"\b{atribut}\b", b.split(">")[0])]
        html = self.bagian()
        self.assertEqual(item(html, "data-terakhir"), [])
        self.assertIn("Alat yang dibuka akan muncul di sini.</p>", html)
        for url in ("/utilitas/gabung", "/buat-spt"):
            self.klien.get(url)
        self.klien.post("/alat/sematkan", data={"csrf_token": self.token(self.klien, "/alat"), "modul": "pemecah_spt", "aksi": "sematkan", "kembali": "/alat"})
        html = self.bagian()
        self.assertEqual(item(html, "data-terakhir"), ["buat_spt", "gabung_dokumen"])
        self.assertEqual(item(html, "data-favorit"), ["pemecah_spt"])
        self.assertIn("pemecah_spt", item(html, "hidden"))                            # favorit tampil lewat tab
        self.assertNotIn("buat_spt", item(html, "hidden"))

    def test_pin_kembali_ke_kategori_terbuka(self):
        html = self.bagian()
        self.assertIn('value="/alat?fokus=pin-boarding_pass#protokol"', html)
        r = self.klien.post("/alat/sematkan", data={"csrf_token": self.token(self.klien, "/alat"), "modul": "boarding_pass",
                                                    "aksi": "sematkan", "kembali": "/alat?fokus=pin-boarding_pass#protokol"})
        self.assertTrue(r.location.endswith("/alat?fokus=pin-boarding_pass#protokol"))


class UjiKunjungan(DasarBeranda):
    def terakhir(self):
        with self.app.app_context():
            return [b[0] for b in ambil_db().execute("SELECT modul_id FROM alat_kunjungan WHERE pengguna_id = 1 ORDER BY terakhir DESC, rowid DESC")]

    def test_hanya_halaman_alat_html(self):
        self.klien.get("/alat")
        self.klien.get("/arsip")
        self.assertEqual(self.terakhir(), [])
        self.klien.get("/utilitas/gabung")
        self.klien.get("/buat-spt")
        self.assertEqual(self.terakhir(), ["buat_spt", "gabung_dokumen"])
        self.klien.get("/utilitas/gabung/hasil/9999")                 # 404 tidak dicatat
        self.assertEqual(self.terakhir()[0], "buat_spt")
        html = self.klien.get("/").get_data(as_text=True)
        self.assertIn('id="pin-terakhir-buat_spt"', html)


class UjiHalaman(DasarBeranda):
    def test_histori_berkas_milik_sendiri_dan_cari(self):
        html = self.klien.get("/").get_data(as_text=True)
        self.assertIn("Gabungan Saya.pdf", html)
        self.assertNotIn("Zoom Meeting", html)                    # Lembur milik orang lain tidak di Histori
        html = self.klien.get("/?berkas=pleno").get_data(as_text=True)
        self.assertIn("Rapat Pleno", html)
        self.assertNotIn("Gabungan Saya.pdf", html)
        self.assertIn("Tidak ada berkas yang cocok", self.klien.get("/?berkas=zzzz").get_data(as_text=True))

    def test_arsip_filter_dan_halaman(self):
        html = self.klien.get("/arsip").get_data(as_text=True)
        self.assertIn("3 berkas", html)
        self.assertIn("Zoom Meeting", html)
        self.assertNotIn("Rahasia Lain", html)
        html = self.klien.get("/arsip?alat=gabung_dokumen").get_data(as_text=True)
        self.assertIn("1 berkas", html)
        self.assertIn("3 berkas", self.klien.get("/arsip?alat=jahat&hal=-4").get_data(as_text=True))

    def test_panduan_pusat_bantuan(self):
        html = self.klien.get("/panduan").get_data(as_text=True)
        self.assertRegex(html, r'href="/panduan" title="Panduan" aria-current="page"')
        for teks in ("Bagaimana kami bisa membantu", "Sarankan Fitur Baru", "Laporkan Bug", "Hubungi", "Tutorial"):
            self.assertIn(teks, html)
        self.assertNotIn("Dalam pengembangan", html)
        self.assertIn('href="https://wa.me/628176056476', html)        # 0817... -> 62817...
        self.assertIn("08176056476", html)
        # Satu kartu Tutorial per video: judul saja, menuju halamannya sendiri
        for t in TUTORIAL:
            self.assertIn(f'href="/panduan/tutorial/{t["slug"]}"', html)
            self.assertNotIn(t["ringkas"], html)
        for nama in ("Buat SPT", "Arsip Lembur", "Gabungkan PDF"):      # FAQ fungsi alat
            self.assertIn(nama, html)

    def test_panduan_tutorial_satu_per_halaman(self):
        for t in TUTORIAL:
            html = self.klien.get(f"/panduan/tutorial/{t['slug']}").get_data(as_text=True)
            self.assertRegex(html, r'href="/panduan" title="Panduan" aria-current="page"')   # menu Panduan tetap aktif
            self.assertIn(f"<h1>{escape(t['judul'])}</h1>", html)
            self.assertEqual(html.count("<video"), 1)
            self.assertIn(f"panduan/umum/{t['slug']}.mp4", html)
            self.assertNotRegex(html, r"<video[^>]*\bcontrols\b")                            # hanya videonya
            for x in TUTORIAL:                                                               # yang lain di samping
                self.assertEqual(f'href="/panduan/tutorial/{x["slug"]}"' in html, x is not t)
        self.assertEqual(self.klien.get("/panduan/tutorial/asing").status_code, 404)
        self.assertEqual(self.klien.get("/panduan/tutorial").location, "/panduan#judul-tutorial")   # alamat lama

    def test_panduan_di_menu_ponsel(self):
        html = self.klien.get("/panduan").get_data(as_text=True)
        nav = html[html.index("nav-ponsel fixed"):]
        self.assertRegex(nav[:nav.index("</nav>")], r'href="/panduan" aria-current="page" aria-label="Panduan"')

    def test_wa_link(self):
        from app.panduan_isi import wa_link
        self.assertTrue(wa_link("08176056476").startswith("https://wa.me/628176056476?text="))
        self.assertIn("wa.me/628176056476", wa_link("0817-605-6476"))   # tanda baca dibuang

    def test_panduan_faq_disaring_fitur(self):
        # Akun biasa tanpa fitur: FAQ kosong, tetapi halaman tetap tampil (bukan galat)
        self.jadikan_pengguna_biasa()
        with self.app.app_context():
            db = ambil_db()
            db.execute("DELETE FROM akses_fitur")
            db.commit()
        r = self.klien.get("/panduan")
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Belum ada alat yang diberikan", html)
        self.assertNotIn("Buat SPT", html)

    def test_navigasi_ponsel(self):
        def nav(url):
            html = self.klien.get(url).get_data(as_text=True)
            m = re.search(r'<nav aria-label="Navigasi utama" class="nav-ponsel[^"]*">(.*?)</nav>', html, re.S)
            self.assertIsNotNone(m, url)
            return m.group(1)
        isi = nav("/")
        self.assertEqual(re.findall(r'href="([^"]+)"', isi), ["/", "/alat", "/panduan", "/pengaturan"])
        self.assertRegex(isi, r'href="/" aria-current="page"')
        for url, aktif in (("/buat-spt", "/alat"), ("/log", "/pengaturan"), ("/pengaturan/tampilan", "/pengaturan")):
            isi = nav(url)
            self.assertEqual(re.findall(r'href="([^"]+)" aria-current="page"', isi), [aktif], url)
        self.assertEqual(re.findall(r'aria-current="page"', nav("/arsip")), [])
        self.assertIn('class="sidebar sticky top-0 z-30 hidden', self.klien.get("/").get_data(as_text=True))
        peng = self.klien.get("/pengaturan").get_data(as_text=True)
        self.assertIn('href="/akun"', peng[peng.index("<main"):])     # Akun terjangkau dari ponsel

    def test_cadangan_memuat_tabel_baru(self):
        for tabel in ("alat_sematan", "alat_kunjungan"):
            self.assertIn(tabel, basisdata.TABEL_UTAMA)
            self.assertIn(tabel, basisdata.LABEL_TABEL)


if __name__ == "__main__":
    unittest.main()
