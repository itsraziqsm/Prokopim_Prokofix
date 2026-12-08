"""Uji Utilitas > Perkecil Berkas: pengecil (PDF/Word/foto), mode tingkat & target, alur web, keamanan, kebersihan."""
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

from lxml import etree
from PIL import Image
from pypdf import PdfReader
from werkzeug.test import EnvironBuilder

from app import create_app
from app.cadangan import basisdata
from app.cari import registri
from app.modul.utilitas.perkecil_berkas import layanan, pekerja, pengecil
from tests import fixture_perkecil as fx

SANDI = "rahasia123"
P = pengecil.Pengaturan


# ====================== Pengecil (tanpa Flask) ======================
class DasarBerkas(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def kecilkan(self, nama, data, pengaturan=None):
        sumber = self.folder / nama
        sumber.write_bytes(data)
        tujuan = self.folder / f"hasil-{nama}"
        hasil = pengecil.perkecil(sumber, pengecil.jenis_dari_nama(nama), tujuan, pengaturan or P())
        self.assertEqual(sumber.read_bytes(), data, "berkas asli tidak boleh berubah")
        return hasil, tujuan


class UjiAturan(unittest.TestCase):
    def test_tangga_target_dan_lantai(self):
        tangga = pengecil.tangga_target()
        self.assertEqual(tangga[0], (2400, 85))
        self.assertEqual(tangga[-1], (pengecil.LANTAI_SISI, pengecil.LANTAI_KUALITAS))
        self.assertLessEqual(len(tangga), pengecil.MAKS_PERCOBAAN)
        self.assertTrue(all(s >= pengecil.LANTAI_SISI and q >= pengecil.LANTAI_KUALITAS for s, q in tangga))
        self.assertEqual(P(tingkat="kuat").langkah(), [(1280, 60)])
        self.assertEqual(P(mode="target", target_byte=1).langkah(), tangga)

    def test_target_dari_isian(self):
        t = pengecil.target_dari_isian
        self.assertEqual(t("500k"), 500 * 1024)
        self.assertEqual(t("2m"), 2 * 1024 * 1024)
        self.assertEqual(t("lain", "800", "KB"), 800 * 1024)
        self.assertEqual(t("lain", "1,5", "MB"), int(1.5 * 1024 * 1024))
        for angka, pesan in (("", "angka"), ("abc", "angka"), ("0", "lebih dari 0"), ("-5", "lebih dari 0"),
                             ("10", "50 KB"), ("nan", "lebih dari 0")):
            with self.subTest(angka=angka), self.assertRaises(ValueError) as k:
                t("lain", angka, "KB")
            self.assertIn(pesan, str(k.exception))
        with self.assertRaises(ValueError):
            t("lain", "51", "MB")

    def test_jenis_berkas(self):
        self.assertEqual(pengecil.jenis_dari_nama("A.PDF"), "pdf")
        self.assertEqual(pengecil.jenis_dari_nama("b.docx"), "docx")
        self.assertEqual(pengecil.jenis_dari_nama("c.jpeg"), "foto")
        for nama, pesan in (("x.doc", ".docx"), ("x.docm", "makro"), ("x.exe", "bukan")):
            with self.subTest(nama=nama), self.assertRaises(pengecil.GalatBerkas) as k:
                pengecil.jenis_dari_nama(nama)
            self.assertIn(pesan, str(k.exception))


class UjiPdf(DasarBerkas):
    def test_scan_per_tingkat_bookmark_metadata_tetap(self):
        data = fx.pdf_scan()
        ukuran = {}
        for tingkat in pengecil.TINGKAT:
            hasil, tujuan = self.kecilkan("scan.pdf", data, P(tingkat=tingkat))
            self.assertEqual(hasil.status, "diperkecil", tingkat)
            self.assertEqual(hasil.ukuran, tujuan.stat().st_size)
            ukuran[tingkat] = hasil.ukuran
            pembaca = PdfReader(tujuan)
            self.assertEqual(len(pembaca.pages), 2)
            self.assertEqual(pembaca.metadata.title, "Scan SPT")
            self.assertEqual([o.title for o in pembaca.outline], ["Halaman satu"])
        self.assertLess(ukuran["ringan"], len(data))
        self.assertLess(ukuran["sedang"], ukuran["ringan"])
        self.assertLess(ukuran["kuat"], ukuran["sedang"])
        # gambar tidak melebihi sisi tingkat
        gambar = next(iter(PdfReader(self.folder / "hasil-scan.pdf").pages[0].images)).image
        self.assertLessEqual(max(gambar.size), pengecil.TINGKAT["kuat"]["sisi"])

    def test_pdf_teks_tetap_terbaca(self):
        hasil, tujuan = self.kecilkan("teks.pdf", fx.pdf_teks())
        self.assertIn(hasil.status, ("diperkecil", "optimal"))
        self.assertIn("halaman 1 baris 0", PdfReader(tujuan).pages[0].extract_text())

    def test_terenkripsi_dan_bertanda_tangan_dilewati(self):
        for nama, data, pesan in (("enk.pdf", fx.pdf_terenkripsi(), "terenkripsi"),
                                  ("tte.pdf", fx.pdf_bertanda_tangan(), "tanda tangan")):
            for pengaturan in (P(tingkat="kuat"), P(mode="target", target_byte=50 * 1024)):
                with self.subTest(nama=nama, mode=pengaturan.mode):
                    hasil, tujuan = self.kecilkan(nama, data, pengaturan)
                    self.assertEqual(hasil.status, "dilewati")
                    self.assertIn(pesan, hasil.keterangan)
                    self.assertFalse(tujuan.exists())

    def test_deteksi_tanda_tangan(self):
        self.assertTrue(pengecil.ada_tanda_tangan(PdfReader(io.BytesIO(fx.pdf_bertanda_tangan()))))
        self.assertFalse(pengecil.ada_tanda_tangan(PdfReader(io.BytesIO(fx.pdf_scan(1)))))

    def test_pdf_rusak_ditolak_saat_diperiksa(self):
        jalur = self.folder / "rusak.pdf"
        jalur.write_bytes(b"%PDF-1.4\nbukan pdf")
        with self.assertRaises(pengecil.GalatBerkas):
            pengecil.periksa_berkas(jalur, "pdf")


class UjiTarget(DasarBerkas):
    def test_target_tercapai_dan_di_bawah_target(self):
        hasil, _ = self.kecilkan("scan.pdf", fx.pdf_scan(), P(mode="target", target_byte=500 * 1024))
        self.assertEqual(hasil.status, "diperkecil")
        self.assertLessEqual(hasil.ukuran, 500 * 1024)
        hasil, tujuan = self.kecilkan("teks.pdf", fx.pdf_teks(), P(mode="target", target_byte=500 * 1024))
        self.assertEqual(hasil.status, "optimal")
        self.assertIn("di bawah target", hasil.keterangan)
        self.assertEqual(tujuan.read_bytes(), fx.pdf_teks())

    def test_target_tak_tercapai_memberi_hasil_terkecil(self):
        data = fx.docx_bergambar()
        dengan_target, _ = self.kecilkan("lap.docx", data, P(mode="target", target_byte=50 * 1024))
        self.assertEqual(dengan_target.status, "target")
        self.assertIn("batas kualitas", dengan_target.keterangan)
        lantai, _ = self.kecilkan("lap.docx", data, P(tingkat="kuat"))
        self.assertLessEqual(dengan_target.ukuran, lantai.ukuran * 1.05)

    def test_jumlah_percobaan_dibatasi(self):
        with mock.patch.object(pengecil, "_coba_foto", wraps=pengecil._coba_foto) as coba:
            hasil, _ = self.kecilkan("foto.png", fx.png_transparan(), P(mode="target", target_byte=50 * 1024))
        self.assertEqual(hasil.status, "target")
        self.assertLessEqual(coba.call_count, pengecil.MAKS_PERCOBAAN)


class UjiFoto(DasarBerkas):
    def test_jpg_per_tingkat_dan_exif_dipertahankan(self):
        data = fx.jpg(exif_orientasi=6)
        for tingkat, aturan in pengecil.TINGKAT.items():
            hasil, tujuan = self.kecilkan("foto.jpg", data, P(tingkat=tingkat))
            self.assertEqual((hasil.status, hasil.ekstensi), ("diperkecil", ".jpg"))
            with Image.open(tujuan) as g:
                self.assertLessEqual(max(g.size), aturan["sisi"])
                self.assertEqual(g.getexif().get(0x0112), 6)

    def test_ubah_ke_jpg_dan_transparan_tetap_png(self):
        hasil, tujuan = self.kecilkan("foto.png", fx.png(), P(format_foto="jpg"))
        self.assertEqual(hasil.ekstensi, ".jpg")
        with Image.open(tujuan) as g:
            self.assertEqual(g.format, "JPEG")
        hasil, tujuan = self.kecilkan("trans.png", fx.png_transparan(), P(tingkat="kuat", format_foto="jpg"))
        self.assertEqual(hasil.ekstensi, ".png")
        self.assertIn("transparan", " ".join(hasil.catatan))
        with Image.open(tujuan) as g:
            self.assertEqual(g.format, "PNG")
            self.assertIn(g.mode, ("RGBA", "LA", "P"))
            self.assertLess(g.convert("RGBA").getextrema()[3][0], 255)

    def test_webp_format_sama(self):
        hasil, tujuan = self.kecilkan("foto.webp", fx.webp())
        self.assertEqual((hasil.status, hasil.ekstensi), ("diperkecil", ".webp"))
        with Image.open(tujuan) as g:
            self.assertEqual(g.format, "WEBP")

    def test_hasil_lebih_besar_memakai_salinan_asli(self):
        kecil = fx.jpg(400, 300, kualitas=30)
        hasil, tujuan = self.kecilkan("kecil.jpg", kecil, P(tingkat="ringan"))
        self.assertEqual(hasil.status, "optimal")
        self.assertEqual(tujuan.read_bytes(), kecil)


class UjiWord(DasarBerkas):
    def test_gambar_header_rels_dan_content_types(self):
        data = fx.docx_bergambar()
        hasil, tujuan = self.kecilkan("lap.docx", data, P(tingkat="sedang"))
        self.assertEqual((hasil.status, hasil.ekstensi), ("diperkecil", ".docx"))
        self.assertLess(hasil.ukuran, len(data))
        with zipfile.ZipFile(io.BytesIO(data)) as lama, zipfile.ZipFile(tujuan) as baru:
            nama_lama, nama_baru = lama.namelist(), baru.namelist()
            # semua target gambar di setiap .rels (termasuk header) ada di arsip
            for rels in (n for n in nama_baru if n.endswith(".rels")):
                bagian = rels.replace("_rels/", "").removesuffix(".rels")
                folder = bagian.rsplit("/", 1)[0] if "/" in bagian else ""
                for rel in etree.fromstring(baru.read(rels)):
                    if rel.get("TargetMode") == "External" or "image" not in rel.get("Type", ""):
                        continue
                    target = os.path.normpath(os.path.join(folder, rel.get("Target"))).replace("\\", "/")
                    self.assertIn(target, nama_baru, rels)
            header_rels = baru.read("word/_rels/header1.xml.rels").decode()
            self.assertIn(".jpeg", header_rels)              # PNG header tanpa transparansi -> JPEG
            self.assertNotIn(".png", header_rels)
            ct = baru.read("[Content_Types].xml").decode()
            self.assertIn('Extension="jpeg"', ct)
            self.assertTrue(any(n.endswith(".png") for n in nama_baru if n.startswith("word/media/")),
                            "PNG transparan tetap PNG")
            self.assertEqual(len(nama_lama), len(nama_baru))
        from docx import Document
        dokumen = Document(str(tujuan))
        self.assertIn("Laporan kegiatan", dokumen.paragraphs[0].text)
        self.assertGreaterEqual(len(dokumen.inline_shapes), 2)

    def test_docx_rusak_dan_makro_ditolak(self):
        jalur = self.folder / "rusak.docx"
        jalur.write_bytes(b"PK\x03\x04bukan zip")
        with self.assertRaises(pengecil.GalatBerkas):
            pengecil.periksa_berkas(jalur, "docx")


# ====================== Web ======================
def jalankan_serentak(app, token, pengguna_id):
    """Pengganti thread latar di uji: kerjakan langsung agar hasil bisa diperiksa."""
    pekerja._kerjakan(app, token, pengguna_id)


class DasarWeb(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.app = create_app({"TESTING": True}, instance_path=str(self.folder))
        self.klien = self.app.test_client()
        self.klien.post("/siapkan", data={"csrf_token": self.token("/siapkan"), "nama_lengkap": "Budi",
                                          "nama_pengguna": "budi", "sandi": SANDI, "konfirmasi": SANDI})
        tambalan = mock.patch.object(pekerja, "jalankan_latar", side_effect=jalankan_serentak)
        tambalan.start()
        self.addCleanup(tambalan.stop)

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def token(self, url="/akun", klien=None):
        html = (klien or self.klien).get(url).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def db(self):
        koneksi = sqlite3.connect(self.folder / "superapp.db")
        koneksi.row_factory = sqlite3.Row
        return closing(koneksi)

    def kirim(self, berkas=(), url="/utilitas/perkecil/unggah", **data):
        isian = {"csrf_token": self.token(), "mode": "tingkat", "tingkat": "sedang", "format_foto": "sama", **data}
        if berkas:
            isian["berkas"] = [(io.BytesIO(isi), nama) for nama, isi in berkas]
        pembangun = EnvironBuilder(path=url, method="POST", data=isian)
        environ = pembangun.get_environ()
        try:
            r = self.klien.open(environ)
            r.close()
        finally:
            environ["wsgi.input"].close()
            pembangun.close()
        return r

    def unggah(self, berkas, **data):
        r = self.kirim(berkas, **data)
        token = r.location.rstrip("/").split("/")[-1] \
            if r.status_code == 302 and r.location.rstrip("/") != "/utilitas/perkecil" else None
        return r, token

    def akar(self):
        return self.folder / "tmp" / "perkecil_berkas"

    def sesi(self, token):
        return json.loads((self.akar() / token / "sesi.json").read_text(encoding="utf-8"))

    def pesan_flash(self):
        with self.klien.session_transaction() as s:
            return " ".join(p for _, p in s.get("_flashes", []))


class UjiAlurWeb(DasarWeb):
    def test_halaman_awal(self):
        html = self.klien.get("/utilitas/perkecil").get_data(as_text=True)
        self.assertIn("Perkecil Berkas", html)
        self.assertIn('name="berkas"', html)
        self.assertIn("data-tombol-progres", html)
        self.assertIn('name="csrf_token"', html)

    def test_alur_penuh_hasil_unduh_zip_log(self):
        r, token = self.unggah([("Scan SPT.pdf", fx.pdf_scan()), ("foto.jpg", fx.jpg()),
                                ("tte.pdf", fx.pdf_bertanda_tangan())])
        self.assertIsNotNone(token)
        sesi = self.sesi(token)
        self.assertEqual(sesi["status"], "selesai")
        status = {b["nama"]: b["status"] for b in sesi["berkas"]}
        self.assertEqual(status, {"Scan SPT.pdf": "diperkecil", "foto.jpg": "diperkecil", "tte.pdf": "dilewati"})
        self.assertEqual(list((self.akar() / token / "sumber").iterdir()), [], "unggahan dihapus setelah diproses")
        html = self.klien.get(f"/utilitas/perkecil/{token}").get_data(as_text=True)
        for teks in ("Hasil perkecil berkas", "Diperkecil", "Dilewati", "Unduh semua (ZIP)", "tanda tangan elektronik"):
            self.assertIn(teks, html)
        scan = next(b for b in sesi["berkas"] if b["nama"] == "Scan SPT.pdf")
        self.assertEqual(scan["nama_hasil"], "Scan SPT (kecil).pdf")
        r = self.klien.get(f"/utilitas/perkecil/{token}/unduh/{scan['id']}")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Scan SPT (kecil).pdf", r.headers["Content-Disposition"])
        self.assertEqual(len(r.data), scan["ukuran_hasil"])
        r.close()
        tte = next(b for b in sesi["berkas"] if b["nama"] == "tte.pdf")
        self.assertEqual(self.klien.get(f"/utilitas/perkecil/{token}/unduh/{tte['id']}").status_code, 404)
        r = self.klien.get(f"/utilitas/perkecil/{token}/zip")
        with zipfile.ZipFile(io.BytesIO(r.data)) as arsip:
            self.assertEqual(sorted(arsip.namelist()), ["Scan SPT (kecil).pdf", "foto (kecil).jpg"])
        r.close()
        status_json = self.klien.get(f"/utilitas/perkecil/{token}/status")
        self.assertTrue(status_json.json["selesai"])
        self.assertEqual(status_json.json["jenis"], "sukses")
        self.assertEqual(status_json.headers["Cache-Control"], "no-store")
        with self.db() as d:
            log = d.execute("SELECT * FROM log_proses WHERE modul = 'perkecil_berkas'").fetchall()
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["status"], "sukses")
        self.assertIsNone(log[0]["lokasi"])
        self.assertRegex(log[0]["detail"], r"^2 berkas · [\d,]+ (KB|MB) → [\d,]+ (KB|MB)$")

    def test_halaman_progres_selama_proses(self):
        r, token = self.unggah([("foto.jpg", fx.jpg())])
        jalur = self.akar() / token / "sesi.json"
        sesi = self.sesi(token)
        sesi.update(status="proses", progres=0, total=1, tahap="Memperkecil berkas 1 dari 1")
        jalur.write_text(json.dumps(sesi), encoding="utf-8")
        html = self.klien.get(f"/utilitas/perkecil/{token}").get_data(as_text=True)
        self.assertIn("data-pantau-progres", html)
        self.assertNotIn("Unduh semua", html)
        self.assertFalse(self.klien.get(f"/utilitas/perkecil/{token}/status").json["selesai"])

    def test_nama_hasil_disanitasi_dan_unik(self):
        _, token = self.unggah([("a:b.jpg", fx.jpg(800, 600)), ("a:b.jpg", fx.jpg(800, 600, kualitas=90))],
                               format_foto="jpg")
        nama = sorted(b["nama_hasil"] for b in self.sesi(token)["berkas"])
        self.assertEqual(nama, ["a-b (kecil) (1).jpg", "a-b (kecil).jpg"])

    def test_target_dan_galat_target_inline(self):
        _, token = self.unggah([("scan.pdf", fx.pdf_scan())], mode="target", target="500k")
        b = self.sesi(token)["berkas"][0]
        self.assertEqual(self.sesi(token)["pengaturan"]["target_byte"], 500 * 1024)
        self.assertLessEqual(b["ukuran_hasil"], 500 * 1024)
        r = self.kirim([("scan.pdf", fx.pdf_scan(1))], mode="target", target="lain", target_angka="abc")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(self.akar().iterdir()), [d for d in self.akar().iterdir() if d.name == token])

    def test_berkas_ditolak_per_file(self):
        _, token = self.unggah([("ok.jpg", fx.jpg(800, 600)), ("lama.doc", b"\xd0\xcf\x11\xe0"),
                                ("makro.docm", b"PK\x03\x04"), ("palsu.pdf", b"bukan pdf"),
                                ("rusak.png", b"\x89PNG\r\n\x1a\nrusak")])
        self.assertIsNotNone(token)
        self.assertEqual([b["nama"] for b in self.sesi(token)["berkas"]], ["ok.jpg"])
        pesan = self.pesan_flash()
        for nama in ("lama.doc", "makro.docm", "palsu.pdf", "rusak.png"):
            self.assertIn(nama, pesan)

    def test_semua_ditolak_tidak_membuat_sesi(self):
        r, token = self.unggah([("x.exe", b"MZ")])
        self.assertIsNone(token)
        self.assertEqual(list(self.akar().iterdir()), [])
        r = self.kirim([])
        self.assertEqual(r.status_code, 400)

    def test_batas_jumlah_dan_ukuran(self):
        with mock.patch.object(layanan, "MAKS_BERKAS", 2):
            _, token = self.unggah([(f"{i}.jpg", fx.jpg(300, 200)) for i in range(3)])
        self.assertEqual(len(self.sesi(token)["berkas"]), 2)
        self.assertIn("batas 2 berkas", self.pesan_flash())
        with mock.patch.object(layanan, "MAKS_BYTE_BERKAS", 1000):
            r, token = self.unggah([("besar.jpg", fx.jpg(800, 600))])
        self.assertIsNone(token)
        with mock.patch.object(layanan, "MAKS_BYTE_SESI", len(fx.jpg(800, 600)) + 10):
            _, token = self.unggah([("a.jpg", fx.jpg(800, 600)), ("b.jpg", fx.jpg(800, 600))])
        self.assertEqual(len(self.sesi(token)["berkas"]), 1)
        self.assertIn("200 MB", self.pesan_flash())

    def test_batas_kiriman_dipasang_sebelum_penjaga_login(self):
        self.app.config["MAX_CONTENT_LENGTH"] = 10
        _, token = self.unggah([("a.jpg", fx.jpg(300, 200))])
        self.assertIsNotNone(token)

    def test_sesi_lama_dibersihkan_dan_proses_terputus_ditandai(self):
        _, token = self.unggah([("a.jpg", fx.jpg(300, 200))])
        folder = self.akar() / token
        lama = time.time() - layanan.UMUR_SESI_DETIK - 60
        os.utime(folder, (lama, lama))
        self.assertEqual(self.klien.get(f"/utilitas/perkecil/{token}").status_code, 404)
        self.assertFalse(folder.exists())
        _, token = self.unggah([("a.jpg", fx.jpg(300, 200))])
        folder = self.akar() / token
        os.utime(folder, (lama, lama))
        self.klien.get("/utilitas/perkecil")
        self.assertFalse(folder.exists())
        # sesi yang tertinggal "proses" saat aplikasi mati -> gagal saat aplikasi dinyalakan lagi
        _, token = self.unggah([("a.jpg", fx.jpg(300, 200))])
        sesi = self.sesi(token)
        sesi["status"] = "proses"
        sesi["berkas"][0]["status"] = ""
        (self.akar() / token / "sesi.json").write_text(json.dumps(sesi), encoding="utf-8")
        create_app({"TESTING": True}, instance_path=str(self.folder))
        sesi = self.sesi(token)
        self.assertEqual(sesi["status"], "gagal")
        self.assertEqual(sesi["berkas"][0]["status"], "gagal")
        self.assertIn("terhenti", self.klien.get(f"/utilitas/perkecil/{token}").get_data(as_text=True))


class UjiKeamanan(DasarWeb):
    def test_sesi_pengguna_lain_ditolak(self):
        _, token = self.unggah([("a.jpg", fx.jpg(300, 200))])
        id_berkas = self.sesi(token)["berkas"][0]["id"]
        jalur = self.akar() / token / "sesi.json"
        sesi = json.loads(jalur.read_text(encoding="utf-8"))
        sesi["pengguna_id"] = 2
        jalur.write_text(json.dumps(sesi), encoding="utf-8")
        for url in (f"/utilitas/perkecil/{token}", f"/utilitas/perkecil/{token}/status",
                    f"/utilitas/perkecil/{token}/zip", f"/utilitas/perkecil/{token}/unduh/{id_berkas}"):
            self.assertEqual(self.klien.get(url).status_code, 404, url)
        self.assertEqual(self.klien.get("/utilitas/perkecil/" + "x" * 30).status_code, 404)
        self.assertEqual(self.klien.get("/utilitas/perkecil/..%2F..%2Fsecret_key").status_code, 404)

    def test_path_traversal_unduhan_ditolak(self):
        _, token = self.unggah([("a.jpg", fx.jpg(300, 200))])
        jalur = self.akar() / token / "sesi.json"
        sesi = json.loads(jalur.read_text(encoding="utf-8"))
        id_berkas = sesi["berkas"][0]["id"]
        for nama in ("../../../secret_key", "..\\..\\secret_key", "../sesi.json", "/etc/passwd"):
            sesi["berkas"][0]["nama_hasil"] = nama
            jalur.write_text(json.dumps(sesi), encoding="utf-8")
            self.assertEqual(self.klien.get(f"/utilitas/perkecil/{token}/unduh/{id_berkas}").status_code, 404, nama)
            self.assertEqual(self.klien.get(f"/utilitas/perkecil/{token}/zip").status_code, 404, nama)

    def test_wajib_login_dan_csrf(self):
        _, token = self.unggah([("a.jpg", fx.jpg(300, 200))])
        tamu = self.app.test_client()
        for url in ("/utilitas/perkecil", f"/utilitas/perkecil/{token}", f"/utilitas/perkecil/{token}/status",
                    f"/utilitas/perkecil/{token}/zip"):
            r = tamu.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn("/masuk", r.location)
        r = tamu.post("/utilitas/perkecil/unggah", data={"csrf_token": self.token("/masuk", klien=tamu)})
        self.assertIn("/masuk", r.location)
        self.assertEqual(self.klien.post("/utilitas/perkecil/unggah", data={"mode": "tingkat"}).status_code, 400)


class UjiTanpaJejakPermanen(DasarWeb):
    def test_tanpa_tabel_data_dan_cadangan_tetap(self):
        self.unggah([("a.jpg", fx.jpg(300, 200))])
        self.assertFalse((self.folder / "data" / "perkecil_berkas").exists())
        with self.db() as d:
            tabel = {r[0] for r in d.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertFalse(any("perkecil" in t for t in tabel))
        self.assertNotIn("perkecil_berkas", basisdata.KOLOM_JALUR)
        self.assertFalse(any("perkecil" in t for t in basisdata.TABEL_UTAMA))

    def test_kartu_ditemukan_cari_halaman_tanpa_penyedia_baru(self):
        self.assertFalse(any("perkecil" in p for p in registri.PENDAFTAR))
        data = self.klien.get("/cari/saran?q=perkecil").json
        halaman = next(k for k in data["kelompok"] if k["id"] == "halaman")
        self.assertIn("/utilitas/perkecil", [h["url"].split("?")[0] for h in halaman["hasil"]])

    def test_kartu_di_kelompok_utilitas(self):
        alat = self.klien.get("/alat").get_data(as_text=True)
        self.assertIn('href="/utilitas/perkecil"', alat)
        self.assertEqual(self.klien.get("/modul/perkecil_berkas").location, "/utilitas/perkecil")


if __name__ == "__main__":
    unittest.main()
