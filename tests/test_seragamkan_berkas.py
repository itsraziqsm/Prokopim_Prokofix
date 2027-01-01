"""Uji Lembur > Seragamkan Berita: pengurai Word lama, alur unggah -> pratinjau -> masuk Arsip Lembur, keamanan."""
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest import mock

from docx import Document

from app import create_app
from app.modul.seragamkan_berkas import layanan, pengurai
from tests import fixture_seragamkan as fx

SANDI = "rahasia123"
NAMA = "18 Oktober Wali - Penutupan Festival.docx"


class UjiPengurai(unittest.TestCase):
    def test_urai_nama(self):
        u = pengurai.urai_nama
        self.assertEqual(u("18 Oktober Bu Wali - Penutupan MFCF.docx"), (18, 10, None, "Bu Wali", "Penutupan MFCF"))
        self.assertEqual(u("18_Oktober_Bu_Wali_-_Penutupan_MFCF.docx"), (18, 10, None, "Bu Wali", "Penutupan MFCF"))
        self.assertEqual(u("13 Oktober - Zoom Meeting.docx"), (13, 10, None, "", "Zoom Meeting"))
        self.assertEqual(u("5 Agu 2025 Wali - Apel.docx"), (5, 8, 2025, "Wali", "Apel"))
        self.assertEqual(u("C:\\Berkas\\7 nov Wakil – Rapat.docx"), (7, 11, None, "Wakil", "Rapat"))
        self.assertEqual(u("Rapat Paripurna.docx"), (None, None, None, "", "Rapat Paripurna"))

    def test_urai_isi_foto_keterangan(self):
        h = pengurai.urai(fx.word_lama(keterangan="Foto: Prokopim", foto_di_tabel=True), NAMA, 2030)
        self.assertEqual(h.judul, "Wali Kota Hadiri Penutupan Festival")
        # Baris "Medan (   )" dan paragraf kosong tidak masuk isi
        self.assertEqual(h.paragraf, ["Festival ditutup meriah di Medan, Minggu (18/10/2026).",
                                      "Wali Kota memberi apresiasi kepada para peserta."])
        self.assertEqual(len(h.foto), 3)                       # termasuk foto di dalam tabel
        self.assertEqual(h.foto[0].keterangan, "Foto: Prokopim")
        self.assertEqual(h.foto[0].data[:2], b"\xff\xd8")       # urutan letak: JPEG, PNG, JPEG
        self.assertEqual(h.foto[1].data[:4], b"\x89PNG")
        self.assertEqual((h.tanggal, h.tokoh, h.kegiatan), ("2026-10-18", "Wali", "Penutupan Festival"))
        self.assertEqual(h.asal_tanggal, "nama berkas + isi berita")

    def test_foto_sama_diambil_sekali(self):
        data = fx.word_lama(jumlah_foto=1)
        doc = Document(io.BytesIO(data))
        # Gambar yang sama dipasang dua kali -> satu foto
        blip = doc.inline_shapes[0]._inline.graphic.graphicData.pic.blipFill.blip.embed
        from docx.shared import Cm
        run = doc.add_paragraph().add_run()
        run.add_picture(io.BytesIO(doc.part.related_parts[blip].blob), width=Cm(5))
        keluar = io.BytesIO()
        doc.save(keluar)
        self.assertEqual(len(pengurai.urai(keluar.getvalue(), NAMA, 2030).foto), 1)

    def test_tahun_dan_tanggal(self):
        # Tahun dari isi (tanggal teks), lalu tanggal dokumen, lalu tahun bawaan
        h = pengurai.urai(fx.word_lama(paragraf=["Pada 18 Oktober 2025 acara digelar."]), NAMA, 2030)
        self.assertEqual(h.tanggal, "2025-10-18")
        h = pengurai.urai(fx.word_lama(paragraf=["Tanpa tanggal."], dibuat=2024), NAMA, 2030)
        self.assertEqual(h.tanggal, "2024-10-18")
        self.assertTrue(any("2024" in p for p in h.peringatan))
        # Nama berkas tanpa tanggal -> tanggal dari isi; kegiatan = nama berkas
        h = pengurai.urai(fx.word_lama(), "Penutupan Festival.docx", 2030)
        self.assertEqual((h.tanggal, h.kegiatan, h.asal_tanggal), ("2026-10-18", "Penutupan Festival", "isi berita"))
        h = pengurai.urai(fx.word_lama(paragraf=["Tanpa tanggal."]), "Rapat.docx", 2030)
        self.assertEqual(h.tanggal, "")
        self.assertTrue(any("Tanggal tidak dapat" in p for p in h.peringatan))
        # Tanggal mustahil di nama berkas -> kosong, bukan galat
        self.assertEqual(pengurai.urai(fx.word_lama(paragraf=["x"]), "31 Februari Wali - X.docx", 2030).tanggal, "")

    def test_peringatan_tanpa_foto_dan_isi(self):
        h = pengurai.urai(fx.word_lama(jumlah_foto=0), NAMA, 2030)
        self.assertIn("Tidak ada foto di dokumen.", h.peringatan)
        h = pengurai.urai(fx.word_lama(paragraf=[], jumlah_foto=1), NAMA, 2030)
        self.assertIn("Isi berita tidak ditemukan sebelum foto.", h.peringatan)

    def test_berkas_ditolak(self):
        for data in (b"\xd0\xcf\x11\xe0" + b"0" * 100, b"bukan word", b"PK\x03\x04rusak"):
            with self.assertRaises(pengurai.GalatBerkas):
                pengurai.urai(data, NAMA, 2030)
        # ZIP tanpa word/document.xml
        keluar = io.BytesIO()
        with zipfile.ZipFile(keluar, "w") as zf:
            zf.writestr("a.txt", "x")
        with self.assertRaises(pengurai.GalatBerkas):
            pengurai.urai(keluar.getvalue(), NAMA, 2030)
        # Dokumen kosong
        keluar = io.BytesIO()
        Document().save(keluar)
        with self.assertRaisesRegex(pengurai.GalatBerkas, "kosong"):
            pengurai.urai(keluar.getvalue(), NAMA, 2030)

    def test_xml_tanpa_entitas(self):
        """Entitas XML (XXE / "billion laughs") tidak diurai."""
        data = fx.word_lama(jumlah_foto=0)
        asal = zipfile.ZipFile(io.BytesIO(data))
        keluar = io.BytesIO()
        with zipfile.ZipFile(keluar, "w") as zf:
            for info in asal.infolist():
                isi = asal.read(info)
                if info.filename == "word/document.xml":
                    isi = isi.replace(b"<w:document", b'<!DOCTYPE d [<!ENTITY x SYSTEM "file:///etc/passwd">]><w:document', 1)
                    isi = isi.replace(b"Wali Kota Hadiri", b"&x;Wali Kota Hadiri", 1)
                zf.writestr(info, isi)
        h = pengurai.urai(keluar.getvalue(), NAMA, 2030)
        self.assertNotIn("root:", h.judul)


class UjiWeb(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.app = create_app({"TESTING": True}, instance_path=str(self.folder / "instance"))
        self.instance = Path(self.app.instance_path)
        self.klien = self.app.test_client()
        self.klien.post("/siapkan", data={"csrf_token": self.token("/siapkan"), "nama_lengkap": "Budi Santoso",
                                          "nama_pengguna": "budi", "sandi": SANDI, "konfirmasi": SANDI})

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def token(self, url, klien=None):
        html = (klien or self.klien).get(url).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def db(self):
        return closing(sqlite3.connect(self.instance / "superapp.db"))

    def unggah(self, berkas, klien=None):
        klien = klien or self.klien
        return klien.post("/seragamkan/unggah", content_type="multipart/form-data", data={
            "csrf_token": self.token("/seragamkan", klien),
            "berkas": [(io.BytesIO(d), n) for n, d in berkas]})

    def serentak(self):
        class Serentak:
            def __init__(self, target, args, **_):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args)
        return mock.patch("app.modul.seragamkan_berkas.impor.threading.Thread", Serentak)

    def isian(self, url, **ubah):
        data = {"csrf_token": self.token(url), "status_kegiatan": "final",
                "pilih_0": "1", "tanggal_0": "2026-10-18", "tokoh_0": "Wali", "kegiatan_0": "Penutupan Festival",
                "judul_0": "Wali Kota Hadiri Penutupan Festival"}
        data.update(ubah)
        return {k: v for k, v in data.items() if v is not None}

    def test_kartu_di_kelompok_lembur(self):
        html = self.klien.get("/alat").get_data(as_text=True)
        self.assertIn('href="/seragamkan"', html)
        bagian = html[html.index('id="berita"'):]
        self.assertIn("Seragamkan Berita", bagian)
        r = self.klien.get("/seragamkan")
        self.assertEqual(r.status_code, 200)
        self.assertIn('data-tombol-progres="Membaca berkas', r.get_data(as_text=True))

    def test_alur_lengkap(self):
        r = self.unggah([(NAMA, fx.word_lama(keterangan="Foto: Prokopim")), ("lama.doc", b"x"), ("a.txt", b"x")])
        self.assertEqual(r.status_code, 302)
        url = r.location
        html = self.klien.get(url).get_data(as_text=True)
        self.assertIn("lama.doc: format .doc belum didukung", html)
        self.assertIn("a.txt: bukan berkas Word", html)
        self.assertIn('value="2026-10-18"', html)
        self.assertIn('value="Penutupan Festival"', html)
        self.assertIn("Belum terdaftar", html)                 # tokoh "Wali" belum ada di daftar
        self.assertIn('data-tombol-progres="Memulai', html)
        foto = self.klien.get(url + "/foto/0/1")
        self.assertEqual((foto.status_code, foto.mimetype), (200, "image/jpeg"))
        self.assertEqual(self.klien.get(url + "/foto/0/9").status_code, 404)
        self.assertEqual(self.klien.get(url + "/foto/5/0").status_code, 404)

        with self.serentak():
            r = self.klien.post(url + "/proses", data=self.isian(url, judul_0="Judul  Baru   Rapi"))
        self.assertEqual(r.status_code, 302)
        with self.db() as db:
            lip = db.execute("SELECT id, tanggal, tokoh, kegiatan, judul, isi, status, foto_per_lembar, berkas_ekspor "
                             "FROM liputan").fetchall()
            foto = db.execute("SELECT keterangan FROM liputan_foto ORDER BY urutan").fetchall()
            tokoh = db.execute("SELECT nama FROM tokoh").fetchall()
            log = db.execute("SELECT modul, aksi, status, detail, lokasi FROM log_proses "
                             "WHERE modul = 'seragamkan_berkas'").fetchall()
        self.assertEqual(len(lip), 1)
        lid, tanggal, tok, keg, judul, isi, status, per_lembar, berkas = lip[0]
        self.assertEqual((tanggal, tok, keg, judul, status, per_lembar),
                         ("2026-10-18", "Wali", "Penutupan Festival", "Judul Baru Rapi", "final", 3))
        self.assertEqual(isi.split("\n")[1], "Wali Kota memberi apresiasi kepada para peserta.")
        self.assertEqual([f[0] for f in foto], ["Foto: Prokopim", "", ""])
        self.assertEqual(berkas, "18 Oktober Wali - Penutupan Festival.docx")
        self.assertIn(("Wali",), tokoh)
        self.assertEqual(log, [("seragamkan_berkas", "Seragamkan berkas", "sukses",
                                "1 dari 1 berkas masuk Arsip Lembur", None)])
        # Word dibuat dengan format seragam (lembar foto di section sendiri)
        word = next((self.instance / "data" / "liputan").rglob("*.docx"))
        doc = Document(word)
        self.assertEqual(len(doc.sections), 2)
        self.assertEqual(len(doc.inline_shapes), 3)
        # Hasil + status JSON; foto sementara sudah dibersihkan
        html = self.klien.get(url).get_data(as_text=True)
        self.assertIn("Masuk + Word", html)
        self.assertIn(f'/liputan/{lid}/unduh', html)
        status = self.klien.get(url + "/status")
        self.assertEqual(status.headers["Cache-Control"], "no-store")
        self.assertEqual(status.get_json()["jenis"], "sukses")
        token = url.rsplit("/", 1)[1]
        self.assertFalse((self.instance / "tmp" / "seragamkan_berkas" / token / "foto").exists())
        # Kirim ulang (klik ganda / tombol kembali) tidak membuat kegiatan kembar
        with self.serentak():
            r = self.klien.post(url + "/proses", data=self.isian("/seragamkan"))
        self.assertEqual(r.status_code, 302)
        with self.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM liputan").fetchone()[0], 1)
        # Unggah ulang berkas yang sama -> ditandai sudah ada & tidak dicentang
        r = self.unggah([(NAMA, fx.word_lama())])
        html = self.klien.get(r.location).get_data(as_text=True)
        self.assertIn("Sudah ada di arsip", html)
        self.assertNotIn('name="pilih_0" value="1" class="mt-1 size-4 shrink-0 accent-aksen" checked', html)

    def test_tanpa_foto_masuk_tanpa_word(self):
        r = self.unggah([(NAMA, fx.word_lama(jumlah_foto=0))])
        with self.serentak():
            self.klien.post(r.location + "/proses", data=self.isian(r.location, status_kegiatan="draf"))
        html = self.klien.get(r.location).get_data(as_text=True)
        self.assertIn("Masuk, tanpa Word", html)
        self.assertIn("belum lengkap: foto dokumentasi", html)
        with self.db() as db:
            self.assertEqual(db.execute("SELECT status, berkas_ekspor FROM liputan").fetchone(), ("draf", None))

    def test_validasi_pratinjau(self):
        r = self.unggah([(NAMA, fx.word_lama()), ("Rapat.docx", fx.word_lama(paragraf=["x"]))])
        url = r.location
        # Berkas kedua tanpa tanggal & dicentang -> galat inline, isian tersimpan
        r = self.klien.post(url + "/proses", data=self.isian(url, pilih_1="1", tanggal_1="", kegiatan_1="", judul_1=" "))
        self.assertEqual(r.status_code, 400)
        html = r.get_data(as_text=True)
        for pesan in ("Isi tanggal kegiatan.", "Isi nama kegiatan.", "Isi judul berita."):
            self.assertIn(pesan, html)
        # Tidak ada yang dicentang
        r = self.klien.post(url + "/proses", data=self.isian(url, pilih_0=None))
        self.assertEqual(r.status_code, 400)
        self.assertIn("Pilih minimal satu berkas", r.get_data(as_text=True))
        with self.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM liputan").fetchone()[0], 0)
        # Hanya berkas yang dicentang yang dimasukkan
        with self.serentak():
            self.klien.post(url + "/proses", data=self.isian(url))
        with self.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM liputan").fetchone()[0], 1)

    def test_semua_ditolak_kembali_ke_awal(self):
        r = self.unggah([("rusak.docx", b"PK\x03\x04xx")])
        self.assertTrue(r.location.endswith("/seragamkan"))
        self.assertFalse(any((self.instance / "tmp" / "seragamkan_berkas").iterdir()))
        r = self.klien.post("/seragamkan/unggah", data={"csrf_token": self.token("/seragamkan")})
        self.assertTrue(r.location.endswith("/seragamkan"))

    def test_keamanan(self):
        r = self.unggah([(NAMA, fx.word_lama())])
        url = r.location
        # Tanpa CSRF
        self.assertEqual(self.klien.post("/seragamkan/unggah", data={}).status_code, 400)
        self.assertEqual(self.klien.post(url + "/proses", data={"pilih_0": "1"}).status_code, 400)
        # Token aneh
        for token in ("tidakada1234567890xx", "..%2F..%2Fsecret_key", "a"):
            self.assertEqual(self.klien.get(f"/seragamkan/{token}").status_code, 404)
        # Pengguna lain
        with self.db() as db:
            db.execute("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token) "
                       "VALUES ('Ani', 'ani', (SELECT sandi_hash FROM pengguna WHERE id = 1), 'x')")
            db.commit()
        lain = self.app.test_client()
        lain.post("/masuk", data={"csrf_token": self.token("/masuk", lain), "nama_pengguna": "ani", "sandi": SANDI})
        for akhir in ("", "/status", "/foto/0/0"):
            self.assertEqual(lain.get(url + akhir).status_code, 404)
        self.assertEqual(lain.post(url + "/proses", data={"csrf_token": self.token("/seragamkan", lain),
                                                          "pilih_0": "1"}).status_code, 404)
        # Tanpa login
        self.assertEqual(self.app.test_client().get(url).status_code, 302)
        # Nama foto di sesi.json yang dirusak tidak dilayani
        token = url.rsplit("/", 1)[1]
        jalur = self.instance / "tmp" / "seragamkan_berkas" / token / "sesi.json"
        sesi = json.loads(jalur.read_text(encoding="utf-8"))
        sesi["berkas"][0]["foto"][0]["berkas"] = "../sesi.json"
        jalur.write_text(json.dumps(sesi), encoding="utf-8")
        self.assertEqual(self.klien.get(url + "/foto/0/0").status_code, 404)

    def test_batas_jumlah_berkas(self):
        with mock.patch.object(layanan, "MAKS_BERKAS", 2):
            r = self.unggah([(f"{i} Oktober Wali - A{i}.docx", fx.word_lama(jumlah_foto=0)) for i in range(1, 4)])
        html = self.klien.get(r.location).get_data(as_text=True)
        self.assertIn("2 berkas dibaca", html)
        self.assertIn("maks. 2 berkas", html)

    def test_sesi_lama_dibersihkan_dan_proses_terputus(self):
        r = self.unggah([(NAMA, fx.word_lama(jumlah_foto=0))])
        token = r.location.rsplit("/", 1)[1]
        folder = self.instance / "tmp" / "seragamkan_berkas" / token
        sesi = json.loads((folder / "sesi.json").read_text(encoding="utf-8"))
        sesi["status"] = "proses"
        (folder / "sesi.json").write_text(json.dumps(sesi), encoding="utf-8")
        layanan.tandai_proses_terputus(self.instance)
        self.assertEqual(json.loads((folder / "sesi.json").read_text(encoding="utf-8"))["status"], "gagal")
        lama = time.time() - layanan.UMUR_SESI_DETIK - 60
        os.utime(folder, (lama, lama))
        self.klien.get("/seragamkan")
        self.assertFalse(folder.exists())

    def test_tanpa_tabel_baru(self):
        """Seragamkan Berita tidak menambah tabel: hasilnya kegiatan Arsip Lembur biasa (ikut Cadangan)."""
        from app import skema
        self.assertNotIn("seragam", skema.daftar()[0].read_text(encoding="utf-8").lower())


if __name__ == "__main__":
    unittest.main()
