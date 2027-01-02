"""Uji halaman yang diambil browser sebelum diklik (Speculation Rules prefetch; inti/dulu.go, app.js bagian 48)."""
import json
import re
import sqlite3
import time
import unittest
from contextlib import closing
from pathlib import Path

from tests.test_aplikasi import DasarUji

DULU = {"Sec-Purpose": "prefetch"}
AKAR = Path(__file__).resolve().parents[1]


class DasarDulu(DasarUji):
    def setUp(self):
        super().setUp()
        self.buat_akun()
        html = self.klien.get("/").get_data(as_text=True)          # menghabiskan notifikasi "Akun berhasil dibuat"
        self.csrf = re.search(r'name="csrf_token" value="([^"]+)"', html)[1]

    def dulu(self, url, klien=None):
        return (klien or self.klien).get(url, headers=DULU)

    def buka(self, alamat, **isian):
        return self.klien.post("/kunjungan", data={"csrf_token": self.csrf, "alamat": alamat, **isian})

    def isi_db(self):
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as db:
            return list(db.iterdump())

    def kunjungan(self):
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as db:
            return dict(db.execute("SELECT modul_id, jumlah FROM alat_kunjungan"))

    def tab(self):
        html = self.klien.get("/pengaturan").get_data(as_text=True)
        return re.search(r'aria-label="Kelompok pengaturan".*?aria-current="page">([^<]+)<', html, re.S)[1]

    def aturan(self):
        alamat = self.klien.get("/").headers["Speculation-Rules"].strip('"')
        r = self.klien.get(alamat)
        self.assertEqual(r.mimetype, "application/speculationrules+json")
        return json.loads(r.data)


class UjiAturan(DasarDulu):
    def test_hanya_prefetch_moderate(self):
        a = self.aturan()
        self.assertEqual(list(a), ["prefetch"])                     # bukan prerender
        self.assertEqual([x["eagerness"] for x in a["prefetch"]], ["moderate"])
        self.assertIn("Speculation-Rules", self.klien.get("/buat-spt").headers)          # juga halaman Python
        self.assertNotIn("Speculation-Rules", self.app.test_client().get("/masuk").headers)

    def test_unduhan_di_templat_dikecualikan(self):
        """Setiap alamat ber-data-unduh atau yang isinya berkas harus cocok dengan pengecualian (bukanUntukDulu di inti/dulu.go)."""
        pola = [x for y in self.aturan()["prefetch"][0]["where"]["and"] for x in y.get("not", {}).get("href_matches", [])]
        pola = re.compile("|".join("(?:%s)" % re.escape(p).replace(r"\*", ".*") for p in pola))
        rute = {r.endpoint: re.sub(r"<[^>]+>", "1", r.rule) for r in self.app.url_map.iter_rules() if "GET" in r.methods}
        dipakai = {"utama.cetak_pdf", "utama.pohon_arsip", "cari.saran"}
        for f in (AKAR / "app/templates").rglob("*.html"):
            for a in re.findall(r"<a\b[^>]*\bdata-unduh\b[^>]*?url_for\('([^']+)'", f.read_text("utf-8")):
                dipakai.add(a)
        cek = [e for e in rute if e in dipakai or re.search(r"unduh|zip|paket$|templat_|lampiran|foto|status|lanjut|cek_nomor", e)]
        self.assertGreater(len(cek), 30)
        self.assertEqual([(e, rute[e]) for e in cek if not pola.fullmatch(rute[e]) and not rute[e].startswith("/static")], [])


class UjiTanpaEfek(DasarDulu):
    def test_semua_halaman_tidak_mengubah_apa_pun(self):
        """SEMUA rute GET (Go & Python) diambil lebih dulu: database, berkas, dan cookie tidak berubah."""
        alamat = sorted({re.sub(r"<[^>]+>", "1", r.rule) for r in self.app.url_map.iter_rules() if "GET" in r.methods})
        alamat += ["/pengaturan?tab=sistem", "/arsip?q=uji", "/cari?q=uji"]
        self.assertGreater(len(alamat), 90)

        def berkas():
            return sorted((str(p.relative_to(self.folder)), p.stat().st_size) for p in Path(self.folder).rglob("*")
                          if not p.name.startswith("superapp.db"))
        db, disk, diterima = self.isi_db(), berkas(), 0
        for a in alamat:
            r = self.dulu(a)
            self.assertIn(r.status_code, (200, 503), a)
            self.assertNotIn("Set-Cookie", r.headers, a)
            if r.status_code == 200 and not a.startswith("/static"):
                self.assertEqual(r.mimetype, "text/html", a)
                diterima += 1
        self.assertGreater(diterima, 30)
        self.assertEqual(self.isi_db(), db)
        self.assertEqual(berkas(), disk)

    def test_ingat_saya_tidak_menulis_cookie(self):
        k = self.app.test_client()
        self.assertEqual(self.masuk(k, ingat="1").status_code, 302)
        k.get("/")
        for a in ("/arsip", "/buat-spt"):
            r = self.dulu(a, k)
            self.assertEqual(r.status_code, 200, a)
            self.assertNotIn("Set-Cookie", r.headers)

    def test_notifikasi_tidak_habis(self):
        self.klien.post("/pengaturan/arsip-lembur", data={"csrf_token": self.csrf, "simpan_otomatis": "1"})
        for a in ("/arsip", "/buat-spt"):
            self.assertEqual(self.dulu(a).status_code, 503)        # ditolak: browser mengambilnya lagi saat diklik
        self.assertIn("Simpan otomatis", self.klien.get("/arsip").get_data(as_text=True))
        self.assertEqual(self.dulu("/arsip").status_code, 200)

    def test_belum_masuk_dan_tidak_ada(self):
        r = self.dulu("/arsip", self.app.test_client())
        self.assertEqual((r.status_code, r.location, r.data), (503, None, b""))
        self.assertEqual(self.dulu("/tidak-ada").status_code, 503)
        self.assertEqual(self.klien.post("/alat/sematkan", headers=DULU, data={"csrf_token": self.csrf, "modul": "buat_spt", "aksi": "sematkan"}).status_code, 503)


class UjiDibuka(DasarDulu):
    def test_tab_pengaturan(self):
        self.klien.get("/pengaturan?tab=lembur")
        self.assertEqual(self.dulu("/pengaturan?tab=sistem").status_code, 200)
        self.assertEqual(self.tab(), "Lembur")
        self.assertEqual(self.buka("/pengaturan?tab=sistem").status_code, 204)
        self.assertEqual(self.tab(), "Sistem")
        self.assertNotIn("Set-Cookie", self.buka("/pengaturan?tab=sistem").headers)        # tidak berubah = cookie tidak ditulis
        self.assertEqual(self.buka("/pengaturan?tab=asal").status_code, 204)
        self.assertEqual(self.tab(), "Sistem")

    def test_terakhir_dipakai(self):
        self.dulu("/buat-spt")
        self.assertEqual(self.kunjungan(), {})
        self.assertEqual(self.buka("/buat-spt").status_code, 204)
        self.klien.get("/buat-spt")
        self.assertEqual(self.kunjungan(), {"buat_spt": 2})
        for a in ("/arsip", "https://contoh.test/x", "%zz", ""):
            self.assertEqual(self.buka(a).status_code, 204)
        self.assertEqual(self.kunjungan(), {"buat_spt": 2})

    def test_tanpa_hak_tidak_dicatat(self):
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as db:
            db.execute("UPDATE pengguna SET peran = 'dokpim'")
            db.commit()
        self.assertEqual(self.dulu("/buat-spt").status_code, 503)
        self.buka("/buat-spt")
        self.assertEqual(self.kunjungan(), {})

    def test_terlalu_lama_dan_tidak_sah(self):
        r = self.dulu("/arsip")
        waktu = int(re.search(r"dulu;dur=(\d+)", r.headers["Server-Timing"])[1])
        self.assertLess(abs(waktu - time.time() * 1000), 60_000)
        self.assertEqual(self.buka("/arsip", waktu=waktu).status_code, 204)
        self.assertEqual(self.buka("/buat-spt", waktu=waktu - 61_000).status_code, 205)   # browser memuat ulang halamannya
        self.assertEqual(self.kunjungan(), {})
        self.assertEqual(self.klien.post("/kunjungan", data={"alamat": "/buat-spt"}).status_code, 400)
        self.assertEqual(self.app.test_client().post("/kunjungan", data={}).status_code, 400)

    def test_kiriman_membuang_yang_sudah_diambil(self):
        buang = '"prefetchCache"'
        for a in ("/alat/sematkan", "/spt/hapus"):                     # formulir Go dan Python
            self.assertEqual(self.klien.post(a, data={"csrf_token": self.csrf}).headers.get("Clear-Site-Data"), buang, a)
        self.assertNotIn("Clear-Site-Data", self.klien.get("/arsip").headers)
        self.assertNotIn("Clear-Site-Data", self.buka("/arsip").headers)


class UjiTransisi(DasarDulu):
    def test_garis_tab_satu_dan_halaman_lama_tidak_memudar(self):
        for tab in ("umum", "lembur", "daftar-nama", "sistem"):        # view-transition-name kembar membatalkan transisi
            self.assertEqual(self.klien.get(f"/pengaturan?tab={tab}").get_data(as_text=True).count('class="garis-tab"'), 1)
        css = (AKAR / "app/static/css/app.css").read_text("utf-8")
        self.assertRegex(css, r"::view-transition-old\(root\)\{animation:none\}")
        self.assertRegex(css, r"prefers-reduced-motion:\s?reduce\)\{@view-transition\{navigation:none\}")


if __name__ == "__main__":
    unittest.main()
