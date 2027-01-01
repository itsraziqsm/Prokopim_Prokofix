"""Uji API aplikasi ponsel (inti/api.go, inti/perangkat.go) dengan program, database, dan berkas sungguhan; data fiktif."""
import hashlib
import http.client
import json
import os
import re
import sqlite3
import tempfile
import time
import unittest
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest import mock

from werkzeug.security import generate_password_hash

from alat_dev.pembanding import data_uji
from app.cadangan import basisdata
from tests.test_inti import AKAR, GO, DasarGo, Peramban

KONTRAK = json.loads((AKAR / "docs" / "openapi.json").read_text(encoding="utf-8"))
V1 = "/api/v1/"


def periksa(skema, nilai, letak="$"):
    """Pemeriksa JSON Schema kecil, cukup untuk docs/openapi.json. Kolom yang tidak tertulis di kontrak dianggap salah."""
    if "$ref" in skema:
        return periksa(KONTRAK["components"]["schemas"][skema["$ref"].rsplit("/", 1)[1]], nilai, letak)
    if nilai is None:
        assert skema.get("nullable"), f"{letak} kosong"
        return
    jenis = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool}[skema["type"]]
    assert type(nilai) is jenis, f"{letak}: {nilai!r} bukan {skema['type']}"
    if jenis is dict:
        assert set(skema["required"]) <= set(nilai) <= set(skema["properties"]), f"{letak}: {sorted(nilai)}"
        for k, v in nilai.items():
            periksa(skema["properties"][k], v, f"{letak}.{k}")
    if jenis is list:
        for i, v in enumerate(nilai):
            periksa(skema["items"], v, f"{letak}[{i}]")


class Ponsel:
    def __init__(self, uji, port):
        self.uji, self.port, self.akses, self.penyegar = uji, port, None, None

    def minta(self, metode, jalur, isi=None, kode=200, token=None, mentah=None, **kepala):
        kepala = {k.replace("_", "-"): v for k, v in kepala.items()}
        if token or self.akses:
            kepala.setdefault("Authorization", f"Bearer {token or self.akses}")
        if isi is not None or mentah is not None:
            kepala.setdefault("Content-Type", "application/json")
        s = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        s.request(metode, V1 + jalur, mentah if mentah is not None else json.dumps(isi) if isi is not None else None, kepala)
        r = s.getresponse()
        r.badan = r.read()
        s.close()
        u = self.uji
        u.assertEqual(r.status, kode, r.badan[:300])
        u.assertEqual((r.headers["Cache-Control"], r.headers["X-Content-Type-Options"], r.headers["Set-Cookie"]), ("no-store", "nosniff", None))
        r.json = None
        if r.badan and r.headers["Content-Type"].startswith("application/json"):
            r.json = json.loads(r.badan)
            self.sesuai_kontrak(metode, jalur, r)
        elif kode not in (200, 204, 206, 304, 416):
            u.fail(f"galat bukan JSON: {r.headers['Content-Type']}")
        return r

    def sesuai_kontrak(self, metode, jalur, r):
        if r.status in (404, 405):
            return periksa({"$ref": "x/Galat"}, r.json)
        jalur = (V1 + jalur).split("?")[0]
        pola = next(p for p in KONTRAK["paths"] if re.fullmatch(re.sub(r"\{\w+\}", "[^/]+", p), jalur))
        jawaban = KONTRAK["paths"][pola][metode.lower()]["responses"]
        self.uji.assertIn(str(r.status), jawaban, f"{metode} {pola}: status belum ada di docs/openapi.json")
        j = jawaban[str(r.status)]
        if "$ref" in j:
            j = KONTRAK["components"]["responses"][j["$ref"].rsplit("/", 1)[1]]
        periksa(j["content"]["application/json"]["schema"], r.json)

    def masuk(self, nama="dokpimuji", sandi=data_uji.SANDI, kode=200, **lain):
        r = self.minta("POST", "masuk", {"nama_pengguna": nama, "sandi": sandi, "perangkat": "Ponsel Uji", **lain}, kode)
        if kode == 200:
            self.simpan(r)
        return r

    def simpan(self, r):
        self.akses, self.penyegar = r.json["token_akses"], r.json["token_penyegar"]

    def segarkan(self, penyegar=None, kode=200):
        return self.minta("POST", "segarkan", {"token_penyegar": penyegar or self.penyegar}, kode)


def isi(app):
    data_uji.isi(app)
    with closing(sqlite3.connect(app.config["DATABASE"])) as db, db:     # satu SPT dan satu hasil gabung berberkas sungguhan
        b, docx, pdf = db.execute("SELECT b.id, s.nama_docx, s.nama_pdf FROM spt_batch b JOIN spt s ON s.batch_id = b.id JOIN pengguna p ON "
                                  "p.id = b.pengguna_id WHERE b.jenis = 'buat' AND p.nama_pengguna = 'dokpimuji' ORDER BY b.id LIMIT 1").fetchone()
        folder = Path(app.instance_path, "data", "spt", str(b))
        folder.mkdir(parents=True)
        (folder / docx).write_bytes(b"PK isi word")
        (folder / pdf).write_bytes(b"%PDF-1.4 isi pdf")
        db.execute("UPDATE spt_batch SET folder = ? WHERE id = ?", (str(folder), b))


@unittest.skipUnless(GO, "Go tidak terpasang")
class UjiApi(DasarGo):
    def setUp(self):
        self.p, self.port, self.keluaran = self.nyalakan(isi=isi)
        self.hp = Ponsel(self, self.port)

    def db(self, sql, *isi):
        with closing(sqlite3.connect(Path(self.instance, "superapp.db"))) as db, db:
            return db.execute(sql, isi).fetchall()

    def semua(self, hp, jalur):
        """Isi semua halaman arsip."""
        n, hasil = 1, []
        while True:
            r = hp.minta("GET", f"{jalur}{'&' if '?' in jalur else '?'}hal={n}").json
            hasil += r["berkas"]
            if n >= r["jumlah_halaman"]:
                self.assertEqual(len(hasil), r["total"])
                return hasil
            n += 1

    def test_alur_ponsel(self):
        """Ukuran selesai Tahap 5: masuk, lihat arsip, cari, unduh, lalu dicabut dari Pengaturan."""
        hp = self.hp
        self.assertEqual(hp.masuk().json["akun"]["label_peran"], "Dokpim")
        saya = hp.minta("GET", "saya").json
        self.assertEqual((saya["akun"]["nama_pengguna"], saya["perangkat"]), ("dokpimuji", "Ponsel Uji"))
        self.assertTrue({"buat_spt", "arsip_liputan"} <= {a["id"] for a in saya["alat"] if a["punya_berkas"]})
        # Arsip = yang tampil di halaman Arsip website
        web = Peramban(self.port)
        web.masuk("dokpimuji", data_uji.SANDI)
        arsip = self.semua(hp, "arsip")
        halaman = web.minta("GET", "/arsip").teks
        for b in hp.minta("GET", "arsip").json["berkas"]:
            self.assertIn(f'href="{b["url_web"]}"', halaman)
        self.assertRegex(arsip[0]["waktu"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(Z|[+-]\d\d:\d\d)$")
        self.assertEqual({b["alat"] for b in self.semua(hp, "arsip?alat=buat_spt&bulan=2026-11")}, {"buat_spt"})
        self.assertTrue(self.semua(hp, "arsip?q=sambutan"))
        # Cari = hasil panel Cari
        cari = hp.minta("GET", "cari?q=rapat").json["kelompok"]
        panel = json.loads(web.minta("GET", "/cari/saran?q=rapat").teks)["kelompok"]
        self.assertEqual([(k["id"], k["total"], [h["url_web"] for h in k["hasil"]]) for k in cari],
                         [(k["id"], k["total"], [h["url"] for h in k["hasil"]]) for k in panel])
        lembur = hp.minta("GET", "cari?q=rapat&kelompok=arsip-lembur&hal=2").json["kelompok"]
        self.assertTrue(next(k for k in lembur if k["id"] == "arsip-lembur")["hasil"])
        self.assertEqual(hp.minta("GET", "cari?q=x").json["kelompok"], [])
        # Unduh: isi, nama, sebagian (melanjutkan unduhan), tanpa cookie
        b = next(b for b in reversed(arsip) if b["alat"] == "buat_spt")
        self.assertEqual([u["label"] for u in b["unduh"]], ["Word", "PDF"])
        word, pdf = (u["alamat"].removeprefix(V1) for u in b["unduh"])
        r = hp.minta("GET", word)
        self.assertEqual(r.badan, b"PK isi word")
        self.assertIn(b["nama"], r.headers["Content-Disposition"])
        self.assertEqual(hp.minta("GET", pdf).badan, b"%PDF-1.4 isi pdf")
        self.assertEqual(hp.minta("GET", pdf, kode=206, Range="bytes=0-3").badan, b"%PDF")
        self.assertEqual(hp.minta("HEAD", pdf).badan, b"")
        # Dicabut dari Pengaturan
        self.assertIn("/pengaturan/perangkat", web.minta("GET", "/pengaturan?tab=umum").teks)
        h = web.minta("GET", "/pengaturan/perangkat").teks
        self.assertIn("Ponsel Uji", h)
        r = web.kirim(re.search(r'action="(/pengaturan/perangkat/\d+)"', h)[1], {}, "/pengaturan/perangkat")
        self.assertEqual((r.status, r.headers["Location"]), (302, "/pengaturan/perangkat"))
        hp.minta("GET", "saya", kode=401)
        hp.segarkan(kode=401)
        self.assertEqual([a for (a,) in self.db("SELECT aksi FROM log_proses WHERE modul = 'akun' ORDER BY id DESC LIMIT 2")],
                         ["Perangkat ponsel dikeluarkan", "Masuk ke aplikasi"])
        self.assertNotIn("dikerjakan Python", self.keluaran())

    def test_hak_sama_dengan_website(self):
        """Setiap berkas: yang tidak boleh dilihat akun itu tidak ada di arsip DAN tidak bisa diunduh walau alamatnya diketahui."""
        admin, proto, kosong = (Ponsel(self, self.port) for _ in range(3))
        admin.masuk("adminuji"), proto.masuk("protokoluji"), kosong.masuk("kosonguji")
        semua, milik = self.semua(admin, "arsip"), self.semua(proto, "arsip")
        self.assertEqual({b["alat"] for b in milik}, {"boarding_pass"})
        boleh = {u["alamat"] for b in milik for u in b["unduh"]}
        contoh = {b["alat"]: b for b in semua if not boleh & {u["alamat"] for u in b["unduh"]}}
        self.assertIn("boarding_pass", contoh)                              # milik orang lain
        for b in contoh.values():
            for u in b["unduh"]:
                for hp in (proto, kosong):
                    hp.minta("GET", u["alamat"].removeprefix(V1), kode=404)
        self.assertEqual((self.semua(kosong, "arsip"), kosong.minta("GET", "saya").json["alat"]), ([], []))
        proto.minta("GET", "arsip?alat=buat_spt", kode=400)
        proto.minta("GET", "cari?q=rapat&kelompok=arsip-lembur", kode=400)
        # Hak yang dicabut Admin langsung berlaku
        self.db("DELETE FROM akses_fitur WHERE modul = 'boarding_pass'")
        self.assertEqual(self.semua(proto, "arsip"), [])
        proto.minta("GET", sorted(boleh)[0].removeprefix(V1), kode=404)
        for jalur in ("berkas/buat_spt/0/pdf", "berkas/buat_spt/1/exe", "berkas/buat_spt/999999/pdf", "berkas/../1/pdf", "berkas/tidakada/1/pdf",
                      f"berkas/buat_spt/{'9' * 40}/pdf", "berkas/buat_spt/1%2F..%2F2/pdf", "tidakada", "", "saya/"):
            admin.minta("GET", jalur, kode=404)

    def test_token(self):
        hp = self.hp
        hp.masuk()
        akses, penyegar = hp.akses, hp.penyegar
        ((a, b, s),) = self.db("SELECT akses_hash, penyegar_hash, sandi_sidik FROM perangkat")      # yang tersimpan hanya hash
        self.assertEqual((a, b), tuple(hashlib.sha256(x.encode()).hexdigest() for x in (akses, penyegar)))
        self.assertNotIn(akses, self.keluaran())
        for salah in ("salah", penyegar, a, "x" * 5000):                    # token penyegar tidak bisa dipakai sebagai token akses
            self.assertEqual(hp.minta("GET", "saya", token=salah, kode=401).headers["WWW-Authenticate"], "Bearer")
        hp.minta("GET", "saya", kode=401, Authorization=f"Basic {akses}")
        hp.segarkan(akses, kode=401)
        # Kedaluwarsa, lalu disegarkan
        self.db("UPDATE perangkat SET akses_sampai = ?", int(time.time()) - 1)
        hp.minta("GET", "saya", kode=401)
        r = hp.segarkan()
        hp.minta("GET", "saya", token=akses, kode=401)
        hp.simpan(r)
        hp.minta("GET", "saya")
        self.assertNotIn(penyegar, (hp.penyegar, hp.akses))
        # Jawaban yang hilang di jaringan boleh diulang; yang sudah lama berarti token bocor: perangkat dikeluarkan
        hp.simpan(hp.segarkan(penyegar))
        hp.minta("GET", "saya")
        self.db("UPDATE perangkat SET disegarkan = disegarkan - 61")
        hp.segarkan(penyegar, kode=401)
        hp.minta("GET", "saya", kode=401)
        hp.segarkan(kode=401)
        self.assertEqual(self.db("SELECT COUNT(*) FROM perangkat"), [(0,)])
        self.assertEqual(self.db("SELECT status FROM log_proses WHERE aksi LIKE '%token lama dipakai lagi'"), [("gagal",)])
        # Penyegar kedaluwarsa
        hp.masuk()
        self.db("UPDATE perangkat SET penyegar_sampai = ?", int(time.time()) - 1)
        hp.segarkan(kode=401)
        # Keluar hanya mengeluarkan perangkat itu
        lain = Ponsel(self, self.port)
        lain.masuk(), hp.masuk()
        self.assertEqual(hp.minta("POST", "keluar", kode=204).badan, b"")
        hp.minta("GET", "saya", kode=401), hp.segarkan(kode=401), lain.minta("GET", "saya")

    def test_token_mati_bersama_akun(self):
        hp = self.hp
        admin = Peramban(self.port)
        admin.masuk("adminuji", data_uji.SANDI)
        ((uid,),) = self.db("SELECT id FROM pengguna WHERE nama_pengguna = 'dokpimuji'")
        alamat = f"/pengaturan/pengguna/{uid}"
        # Dinonaktifkan: tetap keluar walau akunnya diaktifkan lagi
        hp.masuk()
        self.assertEqual(admin.kirim(alamat, {"aksi": "nonaktif"}, "/pengaturan/pengguna").status, 302)
        hp.minta("GET", "saya", kode=401)
        self.assertEqual(Ponsel(self, self.port).masuk(kode=403).json["galat"]["kode"], "akun_nonaktif")
        admin.kirim(alamat, {"aksi": "aktif"}, "/pengaturan/pengguna")
        hp.minta("GET", "saya", kode=401), hp.segarkan(kode=401)
        # Sandi diganti sendiri
        hp.masuk()
        web = Peramban(self.port)
        web.masuk("dokpimuji", data_uji.SANDI)
        self.assertEqual(web.kirim("/akun", {"sandi_lama": data_uji.SANDI, "sandi_baru": "baru-Kantor-88", "konfirmasi": "baru-Kantor-88"}).status, 302)
        hp.minta("GET", "saya", kode=401), hp.segarkan(kode=401)
        # Sandi diatur ulang di luar program Go (perintah reset-sandi)
        hp.masuk(sandi="baru-Kantor-88")
        self.db("UPDATE pengguna SET sandi_hash = ? WHERE id = ?", generate_password_hash(data_uji.SANDI), uid)
        hp.minta("GET", "saya", kode=401)
        # Diatur ulang Admin: sandi sementara diganti dulu di website
        admin.kirim(alamat, {"aksi": "sandi", f"sandi_{uid}": "sementara-Ktr-5", f"konfirmasi_{uid}": "sementara-Ktr-5"}, "/pengaturan/pengguna")
        self.assertEqual(hp.masuk(sandi="sementara-Ktr-5", kode=403).json["galat"]["kode"], "wajib_ganti_sandi")
        self.assertEqual(self.db("SELECT COUNT(*) FROM perangkat WHERE dibuat > '2099'"), [(0,)])

    def test_masuk_dibatasi(self):
        """Pembatas yang sama dengan halaman Masuk, juga untuk kiriman serentak."""
        with ThreadPoolExecutor(12) as kolam:
            def coba(_):
                s = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
                s.request("POST", V1 + "masuk", json.dumps({"nama_pengguna": "dokpimuji", "sandi": "salah"}), {"Content-Type": "application/json"})
                r = s.getresponse()
                r.read(), s.close()
                return r.status
            kode = list(kolam.map(coba, range(12)))
        self.assertEqual((kode.count(401), kode.count(429)), (5, 7))
        r = self.hp.masuk(kode=429)
        self.assertGreater(int(r.headers["Retry-After"]), 0)
        self.assertEqual(Peramban(self.port).masuk("dokpimuji", data_uji.SANDI).status, 429)
        self.assertEqual(self.db("SELECT COUNT(*) FROM log_proses WHERE aksi LIKE 'Percobaan masuk gagal%'"), [(5,)])
        self.hp.masuk("adminuji")
        a, b = self.hp.masuk("tidakada", kode=401).json, self.hp.masuk("adminuji", "salah", kode=401).json
        self.assertEqual(a, b)                                              # tidak memberi tahu akun mana yang ada

    def test_kiriman_cacat(self):
        hp = self.hp
        for mentah in ("", "{", "[]", "null x", '{"nama_pengguna": 1}', '{"sandi": "a"}{"sandi": "b"}', "\x00"):
            hp.minta("POST", "masuk", mentah=mentah.encode(), kode=400)
        hp.minta("POST", "masuk", mentah=b'{"sandi": "' + b"a" * 20000 + b'"}', kode=413)
        hp.minta("POST", "masuk", mentah=b"sandi=x", Content_Type="application/x-www-form-urlencoded", kode=415)   # tidak bisa dikirim formulir situs lain
        self.assertEqual(hp.minta("GET", "masuk", kode=405).headers["Allow"], "POST")
        hp.masuk(perangkat="<b>HP</b>\n\x00" + "é" * 200)
        ((nama,),) = self.db("SELECT nama FROM perangkat")
        self.assertEqual((nama[:10], len(nama)), ("<b>HP</b> ", 80))
        web = Peramban(self.port)
        web.masuk("dokpimuji", data_uji.SANDI)
        self.assertIn("&lt;b&gt;HP", web.minta("GET", "/pengaturan/perangkat").teks)
        for q in ("arsip?hal=0", "arsip?hal=x", "arsip?hal=" + "9" * 30, "arsip?bulan=2026-13", "arsip?alat=x", "cari?q=rapat&kelompok=x"):
            hp.minta("GET", q, kode=400)
        for q in ("%", "%FF", "' OR 1=1 --", "a" * 5000):
            hp.minta("GET", "cari?q=" + urllib.parse.quote(q, safe="%"))
            hp.minta("GET", "arsip?q=" + urllib.parse.quote(q, safe="%"))

    def test_cookie_tidak_berlaku_di_api(self):
        """Token hanya untuk API dan cookie hanya untuk website: tidak ada celah CSRF."""
        web = Peramban(self.port)
        web.masuk("dokpimuji", data_uji.SANDI)
        self.hp.minta("GET", "saya", kode=401, Cookie=f"session={web.cookie}")
        self.hp.masuk()
        r = Peramban(self.port).minta("GET", "/arsip", Authorization=f"Bearer {self.hp.akses}")
        self.assertIn("/masuk", r.headers["Location"])

    def test_perangkat_milik_sendiri(self):
        self.hp.masuk()
        ((id_,),) = self.db("SELECT id FROM perangkat")
        for nama in ("adminuji", "kosonguji"):
            web = Peramban(self.port)
            web.masuk(nama, data_uji.SANDI)
            self.assertNotIn("Ponsel Uji", web.minta("GET", "/pengaturan/perangkat").teks)
            self.assertNotIn("/pengaturan/perangkat", web.minta("GET", "/pengaturan?tab=umum").teks)
            token = re.search(r'name="csrf_token" value="([^"]+)"', web.minta("GET", "/akun").teks)[1]
            self.assertEqual(web.minta("POST", f"/pengaturan/perangkat/{id_}", {"csrf_token": token}).status, 404)
            self.assertEqual(web.minta("POST", f"/pengaturan/perangkat/{id_}", {}).status, 400)
        self.hp.minta("GET", "saya")
        for _ in range(20):                                                 # paling banyak 20 per akun; yang terlama dikeluarkan
            self.db("UPDATE perangkat SET terakhir_dipakai = datetime(terakhir_dipakai, '-1 minute')")
            Ponsel(self, self.port).masuk()
        self.assertEqual(self.db("SELECT COUNT(*) FROM perangkat"), [(20,)])
        self.hp.minta("GET", "saya", kode=401)

    def test_penyegaran_serentak(self):
        """Beberapa permintaan ponsel menyegarkan bersamaan: tidak ada galat server, dan token dari jawaban terakhir berlaku."""
        self.hp.masuk()
        with ThreadPoolExecutor(6) as kolam:
            r = list(kolam.map(lambda _: self.hp.segarkan(self.hp.penyegar, kode=200), range(2)))
        berlaku = [x for x in r if hashlib.sha256(x.json["token_akses"].encode()).hexdigest() == self.db("SELECT akses_hash FROM perangkat")[0][0]]
        self.assertEqual(len(berlaku), 1)

    def test_berkas_hilang_dan_python_mati(self):
        self.hp.masuk("adminuji")
        b = next(b for b in self.semua(self.hp, "arsip?alat=gabung_dokumen"))
        self.assertEqual(self.hp.minta("GET", b["unduh"][0]["alamat"].removeprefix(V1), kode=404).json["galat"]["kode"], "tidak_ada")


@unittest.skipUnless(GO, "Go tidak terpasang")
class UjiApiServer(DasarGo):
    def test_mode_server(self):
        """Di server alat beta tidak ada, juga untuk Admin."""
        with mock.patch.dict(os.environ, {"SUPERAPP_SERVER": "1"}):
            _, port, _ = self.nyalakan(isi=isi)
        hp = Ponsel(self, port)
        hp.masuk("adminuji")
        beta = {"kata_sambutan", "surat_disposisi", "absensi_os", "kontak_opd"}
        saya = {a["id"] for a in hp.minta("GET", "saya").json["alat"]}
        self.assertTrue(saya)
        self.assertFalse(beta & saya)
        self.assertFalse(beta & {b["alat"] for b in hp.minta("GET", "arsip").json["berkas"]})
        hp.minta("GET", "arsip?alat=kata_sambutan", kode=400)
        hp.minta("GET", "berkas/kata_sambutan/1/asli", kode=404)


class UjiKontrak(unittest.TestCase):
    def test_rute_sama_dengan_dokumen(self):
        kode = re.findall(r'\{"(GET|POST)", "(/api/v1/[^"]+)", (true|false),', (AKAR / "inti" / "api.go").read_text(encoding="utf-8"))
        dokumen = [(m.upper(), p, str(o.get("security") == []).lower()) for p, x in KONTRAK["paths"].items() for m, o in x.items()]
        self.assertEqual(sorted(kode), sorted(dokumen))
        rujukan = set(re.findall(r'"#/components/(\w+)/(\w+)"', json.dumps(KONTRAK)))
        for bagian, nama in rujukan:
            self.assertIn(nama, KONTRAK["components"][bagian])

    def test_token_tidak_hidup_lagi_setelah_pemulihan(self):
        from app import skema
        with tempfile.TemporaryDirectory() as f:
            jalur = Path(f, "a.db")
            with closing(sqlite3.connect(jalur)) as db, db:
                skema.terapkan(db)
                db.execute("INSERT INTO pengguna (id, nama_lengkap, nama_pengguna, sandi_hash, sesi_token) VALUES (1, 'A', 'a', 'x', 't')")
                db.execute("INSERT INTO perangkat (pengguna_id, nama, akses_hash, akses_sampai, penyegar_hash, penyegar_sampai, disegarkan, sandi_sidik, "
                           "dibuat, terakhir_dipakai) VALUES (1, 'HP', 'a', 1, 'b', 1, 1, 's', 'x', 'x')")
            basisdata.siapkan_untuk_pasang(jalur, f)
            with closing(sqlite3.connect(jalur)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM perangkat").fetchone()[0], 0)
