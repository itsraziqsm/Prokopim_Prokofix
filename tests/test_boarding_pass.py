"""Uji Penggantian Boarding Pass (kelompok Protokol): templat (penanda, contoh tidak tersisa, header tabel berulang,
blok tanda tangan utuh), pengisi Word (baris digandakan, ukuran A4/F4), alur web (buat, validasi, edit ulang,
duplikat, hapus, unduh, nama kapital dirapikan), hak akses, halaman Alat, Cari global, Cadangan, dan tata letak PDF
lewat LibreOffice (dilewati bila tidak ada).
Jalankan: python -m unittest -v tests.test_boarding_pass"""
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest import mock

from lxml import etree

from app import create_app
from app.cadangan import basisdata, pulihkan
from app.modul.arsip_liputan import buka_word as bw
from app.modul.pemecah_spt import pdf
from app.modul.protokol.boarding_pass import dokumen
from tests.test_cadangan import SANDI, DasarCadangan
from tests.test_cari_berita import AKAR, DasarWeb
from tests.test_aplikasi import jadikan_pengguna_biasa

TEMPLAT = AKAR / "app/templat_docx/boarding_pass.docx"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NILAI = {"nomor": "900/1172", "tanggal_surat": "25 Agustus 2025", "kepada": "General Manager PT. Lion Air",
         "maskapai": "Lion Air"}


def baris(n):
    return [{"nama": f"Pejabat {i}", "tanggal_teks": "08 Agustus 2025", "rute": "CGK-UPG / GA 640", "kelas": "Y",
             "tiket": f"126 21422590{i:02d}"} for i in range(1, n + 1)]


def xml(jalur):
    with zipfile.ZipFile(jalur) as z:
        return etree.fromstring(z.read("word/document.xml"))


def w(tag):
    return f"{{{W}}}{tag}"


class UjiTemplat(unittest.TestCase):
    def test_penanda_dan_contoh_tidak_tersisa(self):
        teks = "\n".join(dokumen.teks_dokumen(TEMPLAT))
        for penanda in ("Medan, {tanggal_surat}", "Nomor\t: {nomor}", "{kepada}", "Maskapai {maskapai}, dengan rincian", "{no}", "{nama_pejabat}",
                        "{tanggal_terbang}", "{rute}", "{kelas}", "{tiket}"):
            self.assertIn(penanda, teks)
        for contoh in ("900/1172", "25 Agustus 2025", "M Fitrah", "126 2142259056", "08 Agustus", "General Manager", "Garuda"):
            self.assertNotIn(contoh, teks)
        # Bagian templat tetap
        for tetap in ("Mohon Surat Pernyataan/Pengganti Boardingpass", "Kepada Yth:", "a.n. Sekretaris Daerah",
                      "Kepala Bagian Protokol dan Komunikasi"):
            self.assertIn(tetap, teks)
        with zipfile.ZipFile(TEMPLAT) as z:
            self.assertNotIn(b"Un-named", z.read("docProps/core.xml"))

    def test_tabel_dan_tanda_tangan(self):
        akar = xml(TEMPLAT)
        tabel = [t for t in akar.iter(w("tbl")) if any("Nama Pejabat" in "".join(x.itertext()) for x in t.findall(w("tr")))]
        tr = tabel[0].findall(w("tr"))
        self.assertEqual(len(tr), 2)                                       # judul + SATU baris model
        self.assertIsNotNone(tr[0].find(f"{w('trPr')}/{w('tblHeader')}"))
        self.assertIsNotNone(tr[1].find(f"{w('trPr')}/{w('cantSplit')}"))
        # Blok tanda tangan di tabel 1 sel yang barisnya tidak boleh terpecah
        ttd = [t for t in akar.iter(w("tbl")) if "a.n. Sekretaris Daerah" in "".join(t.itertext())]
        self.assertEqual(len(ttd), 1)
        self.assertIsNotNone(ttd[0].find(f"{w('tr')}/{w('trPr')}/{w('cantSplit')}"))
        self.assertIn("NIP.", "".join(ttd[0].itertext()))
        badan = akar.find(w("body"))
        self.assertEqual(etree.QName(badan[-2]).localname, "p")             # badan diakhiri paragraf, bukan tabel


class UjiDokumen(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def test_isi_dan_ukuran(self):
        for ukuran, tinggi in (("a4", "16838"), ("f4", "18709")):
            j = self.folder / f"{ukuran}.docx"
            dokumen.buat_word(TEMPLAT, j, NILAI, baris(3), ukuran)
            teks = dokumen.teks_dokumen(j)
            self.assertIn("Medan, 25 Agustus 2025", teks)
            self.assertIn("Nomor\t: 900/1172", teks)
            self.assertIn("General Manager PT. Lion Air", teks)
            self.assertTrue(any("menggunakan Maskapai Lion Air, dengan rincian" in t for t in teks))
            i = teks.index("1.")
            self.assertEqual(teks[i:i + 6], ["1.", "Pejabat 1", "08 Agustus 2025", "CGK-UPG / GA 640", "Y",
                                             "126 2142259001"])
            self.assertIn("3.", teks)
            self.assertNotRegex("\n".join(teks), r"\{[a-z_]+\}")
            pg = xml(j).find(f"{w('body')}/{w('sectPr')}/{w('pgSz')}")
            self.assertEqual((pg.get(w("w")), pg.get(w("h"))), ("11906", tinggi))

    def test_templat_tidak_ada(self):
        with self.assertRaises(dokumen.GalatTemplat):
            dokumen.buat_word(self.folder / "tidak-ada.docx", self.folder / "x.docx", NILAI, baris(1))


@unittest.skipUnless(pdf.pengonversi_tersedia(), "LibreOffice/Word tidak tersedia")
class UjiTataLetakPdf(unittest.TestCase):
    """Judul tabel berulang di halaman berikut dan blok tanda tangan tidak terpecah ke dua halaman."""

    def test_a4_banyak_baris(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        jalur = []
        for n, ukuran in ((1, "f4"), (2, "a4"), (14, "a4")):
            j = folder / f"bp-{n}-{ukuran}.docx"
            dokumen.buat_word(TEMPLAT, j, NILAI, baris(n), ukuran)
            jalur.append(j)
        self.assertIsNone(pdf.konversi_ke_pdf(jalur, folder).galat)
        for j in jalur:
            halaman = subprocess.run(["pdftotext", "-layout", str(j.with_suffix(".pdf")), "-"],
                                     capture_output=True, text=True, check=True).stdout.split("\f")
            halaman = [h for h in halaman if h.strip()]
            if j.name == "bp-1-f4.docx":
                self.assertEqual(len(halaman), 1)
            ttd = [h for h in halaman if "a.n. Sekretaris Daerah" in h]
            self.assertEqual(len(ttd), 1, j.name)
            self.assertIn("NIP.", ttd[0], f"{j.name}: NIP terpisah dari blok tanda tangan")
            self.assertTrue(all("Nama Pejabat" in h for h in halaman if re.search(r"Pejabat \d", h)), j.name)


# ====================== Web ======================
class DasarBp(DasarWeb):
    def data(self, **ubah):
        d = {"nomor": "900/1172", "tanggal_surat": "2025-08-25", "kepada": "General Manager PT. Garuda Indonesia",
             "maskapai": "Garuda Indonesia", "ukuran": "f4", "format": "word",
             "pj_nama": ["M FITRAH JOSA RITONGA", "Budi"], "pj_tanggal": ["2025-08-08", "2025-08-09"],
             "pj_rute": ["CGK-UPG / GA 640", "UPG-CGK / GA 641"], "pj_kelas": ["Y", "Y"],
             "pj_tiket": ["126 2142259056", "126 2142259057"]}
        d.update(ubah)
        return d

    def kirim(self, url="/protokol/boarding-pass/proses", **ubah):
        return self.klien.post(url, data={"csrf_token": self.token("/protokol/boarding-pass/baru"), **self.data(**ubah)})

    def buat(self, **ubah):
        r = self.kirim(**ubah)
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:500])
        return int(re.search(r"/boarding-pass/(\d+)", r.location).group(1))

    def folder_surat(self, sid):
        return self.instance / "data" / "boarding_pass" / str(sid)


class UjiBukaCetakBp(DasarBp):
    """Panel Hasil: "Buka dokumen" (salinan read-only; Word bawaan, pilihan bila Word & PDF ada) + "Cetak dokumen"."""

    def setUp(self):
        super().setUp()
        self.pembuka = mock.patch.object(bw, "buka_berkas").start()
        mock.patch.object(bw, "jadwalkan_hapus").start()
        self.addCleanup(mock.patch.stopall)

    def tambah_pdf(self, sid):
        nama = "Boarding Pass 900-1172.pdf"
        (self.folder_surat(sid) / nama).write_bytes(b"%PDF-1.4 contoh")
        self.sql("UPDATE boarding_pass SET nama_pdf = ? WHERE id = ?", nama, sid)

    def buka(self, sid, jenis):
        url = f"/protokol/boarding-pass/{sid}"
        return self.klien.post(f"{url}/buka/{jenis}", data={"csrf_token": self.token(url)})

    def test_tombol(self):
        sid = self.buat()
        html = self.klien.get(f"/protokol/boarding-pass/{sid}").get_data(as_text=True)
        self.assertIn(f'action="/protokol/boarding-pass/{sid}/buka/docx"', html)
        self.assertNotIn("data-menu", html)
        self.assertIn("data-tombol-cetak", html)
        self.tambah_pdf(sid)
        html = self.klien.get(f"/protokol/boarding-pass/{sid}").get_data(as_text=True)
        self.assertIn(f'action="/protokol/boarding-pass/{sid}/buka/docx"', html)
        self.assertIn(f'formaction="/protokol/boarding-pass/{sid}/buka/pdf"', html)

    def test_buka_salinan(self):
        sid = self.buat()
        self.tambah_pdf(sid)
        for jenis, nama in (("docx", "Boarding Pass 900-1172.docx"), ("pdf", "Boarding Pass 900-1172.pdf")):
            self.assertEqual(self.buka(sid, jenis).status_code, 302)
            dibuka = Path(self.pembuka.call_args[0][0])
            self.assertEqual(dibuka.name, nama)
            self.assertTrue(dibuka.parent.name.startswith(f"bp{sid}-"))
            self.assertNotEqual(dibuka.parent.resolve(), self.folder_surat(sid).resolve())
        self.assertEqual(self.sql("SELECT aksi, lokasi FROM log_proses WHERE aksi LIKE 'Buka%' ORDER BY id"),
                         [("Buka Word", None), ("Buka PDF", None)])

    def test_tanpa_pdf_mode_server_dan_milik_lain(self):
        jadikan_pengguna_biasa(self.app)     # Admin melihat milik semua
        sid = self.buat()
        self.buka(sid, "pdf")
        self.pembuka.assert_not_called()
        self.assertEqual(self.buka(sid, "exe").status_code, 404)
        self.app.config["IZINKAN_BUKA_FOLDER"] = False
        self.assertEqual(self.buka(sid, "docx").status_code, 404)
        self.assertNotIn("/buka/docx", self.klien.get(f"/protokol/boarding-pass/{sid}").get_data(as_text=True))
        self.app.config["IZINKAN_BUKA_FOLDER"] = True
        token = self.token(f"/protokol/boarding-pass/{sid}")
        self.sql("UPDATE boarding_pass SET pengguna_id = 99")
        r = self.klien.post(f"/protokol/boarding-pass/{sid}/buka/docx", data={"csrf_token": token})
        self.assertEqual(r.status_code, 404)
        self.pembuka.assert_not_called()


class UjiAlurBp(DasarBp):
    def test_alat_dan_kelompok(self):
        teks = self.klien.get("/alat").get_data(as_text=True)
        self.assertIn('id="protokol"', teks)
        self.assertIn("Penggantian Boarding Pass", teks)
        self.assertIn('href="/protokol/boarding-pass"', teks)
        r = self.klien.get("/protokol")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.location.endswith("/alat#protokol"))

    def test_formulir_baru(self):
        teks = self.klien.get("/protokol/boarding-pass/baru").get_data(as_text=True)
        self.assertIn(f'value="{date.today().isoformat()}"', teks)
        self.assertIn('value="General Manager PT. Garuda Indonesia"', teks)
        self.assertRegex(teks, r'name="maskapai"[^>]*value="Garuda Indonesia"')
        self.assertRegex(teks, r'name="ukuran" value="f4"[^>]*checked')
        self.assertIn('name="ukuran" value="a4"', teks)
        self.assertIn("data-editor-penerbangan", teks)
        self.assertIn('id="cetakan-penerbangan"', teks)

    def test_buat_isi_word(self):
        sid = self.buat()
        folder = self.folder_surat(sid)
        self.assertEqual(sorted(f.name for f in folder.iterdir()), ["Boarding Pass 900-1172.docx"])
        teks = dokumen.teks_dokumen(folder / "Boarding Pass 900-1172.docx")
        self.assertIn("Medan, 25 Agustus 2025", teks)
        self.assertIn("Nomor\t: 900/1172", teks)
        self.assertTrue(any("menggunakan Maskapai Garuda Indonesia, dengan rincian" in t for t in teks))
        i = teks.index("1.")
        self.assertEqual(teks[i:i + 6], ["1.", "M Fitrah Josa Ritonga", "08 Agustus 2025", "CGK-UPG / GA 640", "Y",
                                         "126 2142259056"])           # nama HURUF BESAR SEMUA dirapikan
        self.assertIn("Budi", teks)
        self.assertEqual(self.sql("SELECT modul, aksi FROM log_proses WHERE modul = 'boarding_pass'"),
                         [("boarding_pass", "Buat surat boarding pass")])
        r = self.klien.get(f"/protokol/boarding-pass/{sid}/unduh/docx")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r.headers["Content-Disposition"])
        r.close()
        self.assertEqual(self.klien.get(f"/protokol/boarding-pass/{sid}/unduh/pdf").status_code, 404)
        self.assertIn("900/1172", self.klien.get("/protokol/boarding-pass").get_data(as_text=True))

    def test_ukuran_a4_tersimpan(self):
        sid = self.buat(ukuran="a4")
        self.assertEqual(self.sql("SELECT ukuran FROM boarding_pass")[0][0], "a4")
        pg = xml(self.folder_surat(sid) / "Boarding Pass 900-1172.docx").find(
            f"{w('body')}/{w('sectPr')}/{w('pgSz')}")
        self.assertEqual(pg.get(w("h")), "16838")
        self.assertRegex(self.klien.get(f"/protokol/boarding-pass/{sid}").get_data(as_text=True),
                         r'name="ukuran" value="a4"[^>]*checked')

    def test_validasi(self):
        r = self.kirim(nomor="", kepada="", maskapai=" ", tanggal_surat="x")
        self.assertEqual(r.status_code, 400)
        teks = r.get_data(as_text=True)
        for pesan in ("Isi nomor surat.", "Isi tanggal surat.", "Isi tujuan surat.", "Isi nama maskapai."):
            self.assertIn(pesan, teks)
        r = self.kirim(pj_nama=["", "Budi"], pj_tanggal=["2025-08-08", ""])
        self.assertEqual(r.status_code, 400)
        teks = r.get_data(as_text=True)
        self.assertIn("Isi nama pejabat, atau hapus baris ini.", teks)
        self.assertIn("Isi tanggal penerbangan.", teks)
        r = self.kirim(pj_nama=[""], pj_tanggal=[""], pj_rute=[""], pj_kelas=[""], pj_tiket=[""])
        self.assertIn("Isi minimal satu baris penerbangan.", r.get_data(as_text=True))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM boarding_pass")[0][0], 0)
        self.assertFalse((self.instance / "data" / "boarding_pass").exists()
                         and any((self.instance / "data" / "boarding_pass").iterdir()))

    def test_buat_ulang_duplikat_hapus(self):
        sid = self.buat()
        r = self.kirim(url=f"/protokol/boarding-pass/{sid}/proses", nomor="900/2000", pj_nama=["Citra"],
                       pj_tanggal=["2025-09-01"], pj_rute=["KNO-CGK"], pj_kelas=["C"], pj_tiket=["1"],
                       maskapai="Lion Air")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(any("Maskapai Lion Air," in t for t in dokumen.teks_dokumen(
            self.folder_surat(sid) / "Boarding Pass 900-2000.docx")))
        self.assertEqual(self.sql("SELECT COUNT(*), MAX(nomor) FROM boarding_pass")[0], (1, "900/2000"))
        self.assertEqual([f.name for f in self.folder_surat(sid).iterdir()], ["Boarding Pass 900-2000.docx"])
        teks = self.klien.get(f"/protokol/boarding-pass/baru?salin={sid}").get_data(as_text=True)
        self.assertIn('value="Citra"', teks)
        self.assertRegex(teks, r'name="nomor"[^>]*value=""')
        self.assertRegex(teks, r'name="maskapai"[^>]*value="Lion Air"')
        self.assertIn('<option value="Lion Air">', teks)
        r = self.klien.post("/protokol/boarding-pass/hapus",
                            data={"csrf_token": self.token("/protokol/boarding-pass"), "surat": str(sid)})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM boarding_pass")[0][0], 0)
        self.assertFalse(self.folder_surat(sid).exists())

    def test_milik_pengguna_lain(self):
        jadikan_pengguna_biasa(self.app)     # Admin melihat milik semua
        self.sql("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token) VALUES ('Lain', 'lain', 'x', 'y')")
        lain = self.sql("SELECT id FROM pengguna WHERE nama_pengguna = 'lain'")[0][0]
        self.sql("INSERT INTO boarding_pass (pengguna_id, nomor, tanggal_surat, kepada) VALUES (?, '1/2', '2025-01-01', 'GM')",
                 lain)
        sid = self.sql("SELECT id FROM boarding_pass")[0][0]
        for url in (f"/protokol/boarding-pass/{sid}", f"/protokol/boarding-pass/{sid}/unduh/docx",
                    f"/protokol/boarding-pass/baru?salin={sid}"):
            self.assertEqual(self.klien.get(url).status_code, 404, url)
        self.klien.post("/protokol/boarding-pass/hapus",
                        data={"csrf_token": self.token("/protokol/boarding-pass/baru"), "surat": str(sid)})
        self.assertEqual(self.sql("SELECT COUNT(*) FROM boarding_pass")[0][0], 1)
        html = self.klien.get("/protokol/boarding-pass").get_data(as_text=True)
        self.assertNotIn("1/2", html[html.index("<main"):])     # hanya konten (kelas CSS seperti left-1/2 diabaikan)

    def test_cari(self):
        sid = self.buat()
        hasil = self.klien.get("/cari/saran?q=2142259057").get_json()
        kelompok = {k["id"]: k for k in hasil["kelompok"]}
        self.assertEqual(kelompok["boarding_pass"]["total"], 1)
        self.assertTrue(kelompok["boarding_pass"]["hasil"][0]["url"].startswith(f"/protokol/boarding-pass/{sid}?cari="))
        self.assertIn(f'id="boarding-pass-{sid}"', self.klien.get("/protokol/boarding-pass?q=Budi").get_data(as_text=True))
        self.assertIn("Tidak ada surat yang cocok", self.klien.get("/protokol/boarding-pass?q=Zulkifli").get_data(as_text=True))


class UjiCadanganBp(DasarCadangan):
    def test_tabel_ikut_dan_cadangan_lama(self):
        self.assertIn("boarding_pass", basisdata.TABEL_UTAMA)
        self.assertIn("boarding_pass", basisdata.LABEL_TABEL)
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d, d:
            d.execute("DROP TABLE perangkat")
            d.execute("PRAGMA user_version = 0")      # dari sebelum skema bernomor
            d.execute("DROP TABLE boarding_pass")
        self.siapkan_sandi()
        hasil = self.buat_cadangan(jenis="database")
        tujuan, templat_b, _, _ = self.instance_lain()
        pulihkan.pulihkan(jalur_zip=hasil["jalur"], instance=tujuan, folder_templat=templat_b, sandi=SANDI,
                          konfirmasi=lambda: "PULIHKAN", tampil=lambda b: None)
        create_app({"TESTING": True, "FOLDER_TEMPLAT": str(templat_b)}, instance_path=str(tujuan))
        with closing(sqlite3.connect(tujuan / "superapp.db")) as d:
            self.assertEqual(d.execute("SELECT COUNT(*) FROM boarding_pass").fetchone(), (0,))


if __name__ == "__main__":
    unittest.main()
