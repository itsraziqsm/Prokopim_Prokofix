"""Uji Absensi OS (kelompok Kepegawaian, beta): hitungan hari kerja, templat nota tanpa data contoh, Excel F4, konversi PDF
(ukuran kertas, satu halaman per lembar), Pengaturan > Daftar pegawai OS (Admin saja), alur web, bentrok, Cari, Arsip,
Cadangan. Semua data fiktif.
Jalankan: python -m unittest -v tests.test_absensi_os"""
import io
import json
import os
import re
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from docx import Document
from lxml import etree
from pypdf import PdfReader

from app import create_app
from app.cadangan import basisdata
from app.modul.kepegawaian.absensi_os import excel, layanan, teks
from app.modul.pemecah_spt import pdf
from tests.test_cari_berita import AKAR, DasarWeb
from tests.test_multi_akun import DasarMultiAkun

ALAMAT = "/kepegawaian/absensi-os"
DAFTAR = "/pengaturan/pegawai-os"
TTD = {"jabatan": "Kepala Bagian\nProtokol dan Komunikasi Pimpinan", "nama": "Contoh Pejabat, S.STP, M.M.",
       "pangkat": "Pembina (IV/a)", "nip": "19000101 200001 1 001"}
N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def orang(nama, sakit=0, izin=0, tanpa=0, keterangan=""):
    return {"nama": nama, "sakit": sakit, "izin": izin, "tanpa": tanpa, "keterangan": keterangan}


def data(jumlah=8, bulan="2026-12", libur=("2026-12-24", "2026-12-25")):
    return {"bulan": bulan, "libur": list(libur), "penandatangan": TTD,
            "pegawai": [orang(f"Pegawai Contoh {i}") for i in range(1, jumlah + 1)]}


def lembar(z, nomor):
    """{alamat sel: (teks, nomor gaya)} satu lembar kerja."""
    akar = etree.fromstring(z.read(f"xl/worksheets/sheet{nomor}.xml"))
    return akar, {c.get("r"): ("".join(t.text or "" for t in c.iter(N + "t", N + "v")), int(c.get("s"))) for c in akar.iter(N + "c")}


class UjiTeks(unittest.TestCase):
    def test_hari_kerja(self):
        self.assertEqual(teks.hari_kerja("2026-12", []), 23)
        self.assertEqual(teks.hari_kerja("2026-12", ["2026-12-24", "2026-12-25"]), 21)
        self.assertEqual(teks.libur_sah(["2026-12-25", "2026-12-26", "2026-11-02", "x", "2026-12-25"], "2026-12"), ["2026-12-25"])
        self.assertEqual(len(teks.tanggal_bulan("2028-02")), 29)

    def test_teks(self):
        self.assertEqual(teks.tanggal_nota("2026-12-31", "2026-12"), "31 Desember 2026")
        self.assertTrue(teks.tanggal_nota("", "2026-12").endswith("\u00a02026"))
        dua = ["Kepala Bagian Protokol dan Komunikasi Pimpinan", "Sekretariat Daerah Kota Medan"]
        self.assertEqual(teks.baris_jabatan(TTD["jabatan"]), dua)
        self.assertEqual(teks.baris_jabatan(TTD["jabatan"] + "\nSekretariat Daerah Kota Medan"), dua)
        self.assertEqual(teks.baris_jabatan("a.n. Contoh\nKepala X"), ["a.n. Contoh", "Kepala X"])


class UjiExcel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def buat(self, d):
        jalur = self.tmp / "hadir.xlsx"
        excel.buat_excel(jalur, d)
        return zipfile.ZipFile(jalur)

    def test_isi(self):
        d = data()
        d["pegawai"][1] = orang("Contoh & Kawan", sakit=2, izin=1, keterangan="Rawat <inap>")
        with self.buat(d) as z:
            akar, hadir = lembar(z, 1)
            _, rekap = lembar(z, 2)
            gaya = etree.fromstring(z.read("xl/styles.xml"))
        ps = akar.find(N + "pageSetup")
        self.assertEqual((ps.get("paperSize"), ps.get("orientation")), ("14", "landscape"))     # Folio/F4 mendatar
        self.assertEqual([hadir[k][0] for k in ("D5", "AH5")], ["1", "31"])
        self.assertNotIn("AI5", hadir)
        self.assertEqual((hadir["B6"][0], hadir["C6"][0], hadir["C7"][0]), ("Pegawai Contoh 1", "Pagi", "Sore"))
        merah = {k for k, (_t, s) in hadir.items() if gaya.find(N + "cellXfs")[s].get("fillId") == "2" and re.fullmatch("[A-Z]+6", k)}
        self.assertEqual(merah, {f"{excel.kolom(3 + t)}6" for t in (5, 6, 12, 13, 19, 20, 24, 25, 26, 27)})
        self.assertTrue(all(hadir[k][0] == "" for k in ("D6", "D7", "H6")))                           # kotak paraf kosong
        self.assertEqual([rekap[f"{k}8"][0] for k in "BCDEFGHI"],
                         ["Contoh & Kawan", "21", "18", "3", "2", "1", "0", "Rawat <inap>"])
        self.assertIn("KEPALA BAGIAN PROTOKOL DAN KOMUNIKASI PIMPINAN", [t for t, _s in rekap.values()])

    def test_lembar_tambahan(self):
        with self.buat(data(20, "2027-02", ())) as z:
            buku = etree.fromstring(z.read("xl/workbook.xml"))
            self.assertEqual([s.get("name") for s in buku.iter(N + "sheet")], ["Daftar Hadir", "Daftar Hadir 2", "Rekap"])
            satu, dua = lembar(z, 1)[1], lembar(z, 2)[1]
        self.assertEqual(dua["A6"][0], "17")
        self.assertNotIn("Mengetahui,", [t for t, _s in satu.values()])
        self.assertIn("Mengetahui,", [t for t, _s in dua.values()])
        self.assertNotIn("AF5", satu)                                                                 # Februari: 28 kolom

    @unittest.skipUnless(pdf.cari_soffice(), "LibreOffice tidak tersedia")
    def test_pdf_f4(self):
        for jumlah, halaman in ((8, 2), (30, 3)):
            with self.subTest(jumlah=jumlah):
                d = data(jumlah)
                d["pegawai"][0] = orang("Nama Pegawai Contoh Yang Sangat Panjang Sekali", izin=1, keterangan="Keperluan keluarga " * 4)
                self.buat(d).close()
                pdf.konversi_ke_pdf([self.tmp / "hadir.xlsx"], self.tmp)
                jalur = self.tmp / "hadir.pdf"
                layanan.pas_f4(jalur)
                hal = PdfReader(jalur).pages
                self.assertEqual(len(hal), halaman)
                for h in hal:
                    self.assertEqual([round(float(x) / 72 * 25.4) for x in (h.mediabox.width, h.mediabox.height)], [330, 210])
                self.assertIn("Contoh Pejabat", hal[-1].extract_text())
                self.assertIn("Contoh Pejabat", hal[-2].extract_text())
                jalur.unlink()


class UjiTemplat(unittest.TestCase):
    def test_tanpa_data_contoh(self):
        jalur = AKAR / "app/templat_docx/absensi_os_nota.docx"
        dok = Document(jalur)
        semua = "\n".join([p.text for p in dok.paragraphs] + [c.text for t in dok.tables for r in t.rows for c in r.cells])
        for penanda in ("{nomor}", "{tanggal}", "{ttd_jabatan}", "{ttd_nama}", "{ttd_pangkat}", "{ttd_nip}"):
            self.assertEqual(semua.count(penanda), 1, penanda)
        self.assertEqual(semua.count("Bulan {periode}"), 2)
        self.assertIn("Sumatera Utara", semua)
        self.assertIsNone(re.search(r"\d{8} ?\d{6}|S\.STP", semua))
        s = dok.sections[0]
        self.assertEqual((round(s.page_width.cm, 1), round(s.page_height.cm, 1)), (21.0, 29.7))


class UjiKonversiExcel(unittest.TestCase):
    def test_skrip_excel(self):
        """Skrip Excel = skrip Word dengan SEMUA panggilan khusus Word terganti."""
        for kata in ("Word.Application", "'Documents'", "@($bagian[1], 17)", "'DisplayAlerts' 0", "@(0)"):
            self.assertIn(kata, pdf.SKRIP_WORD)
            self.assertNotIn(kata, pdf.SKRIP_EXCEL)

    def test_berkas_ke_program_yang_sesuai(self):
        with tempfile.TemporaryDirectory() as t:
            berkas = [Path(t) / "a.docx", Path(t) / "b.xlsx"]
            panggilan = []

            def tiru(daftar, _kerja, _pantau, skrip):
                panggilan.append((daftar, skrip))
                for d in daftar:
                    d.with_suffix(".pdf").write_bytes(b"x")
                return []
            with mock.patch.object(pdf, "word_tersedia", return_value=True), mock.patch.object(pdf, "excel_tersedia", return_value=True), \
                    mock.patch.object(pdf, "_konversi_word", tiru):
                self.assertIsNone(pdf.konversi_ke_pdf(berkas, t).galat)
            self.assertEqual(panggilan, [([berkas[0]], pdf.SKRIP_WORD), ([berkas[1]], pdf.SKRIP_EXCEL)])


def konversi_tiruan(daftar, folder, saat_progres=None):
    from pypdf import PdfWriter
    for d in daftar:
        w = PdfWriter()
        w.add_blank_page(936, 612) if d.suffix == ".xlsx" else w.add_blank_page(595, 842)
        w.write(str(Path(folder) / f"{d.stem}.pdf"))
    return pdf.HasilKonversi("Tiruan", None)


class UjiWeb(DasarWeb):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(pdf, "konversi_ke_pdf", konversi_tiruan)
        p.start()
        self.addCleanup(p.stop)
        self.sql("DELETE FROM spt_penandatangan")
        self.sql("INSERT INTO spt_penandatangan (jabatan, nama, pangkat, nip, bawaan) VALUES (?, ?, ?, ?, 1)", tuple(TTD.values()))

    def sql(self, sql, param=()):
        from app.db import ambil_db
        with self.app.app_context():
            hasil = [dict(b) for b in ambil_db().execute(sql, param)]
            ambil_db().commit()
            return hasil

    def kirim(self, url, data):
        return self.klien.post(url, data={"csrf_token": self.token(ALAMAT + "/baru"), **data})

    def isi_daftar(self, *nama):
        for n in nama:
            r = self.kirim(DAFTAR, {"nama_os_baru": n, "jabatan_os_baru": "Staf"})
        return r

    def baru(self, bulan=12):
        r = self.kirim(ALAMAT + "/baru", {"bulan": str(bulan), "tahun": "2026"})
        self.assertEqual(r.status_code, 302)
        return int(r.headers["Location"].rsplit("/", 1)[1])

    def form(self, id_, **ubah):
        a = self.sql("SELECT * FROM absensi_os WHERE id = ?", (id_,))[0]
        ids = [str(b["id"]) for b in self.sql("SELECT id FROM pegawai_os")]
        return {"versi": a["diubah"], "nomor": "2725", "tanggal": "2026-12-31", "penandatangan_id": str(a["penandatangan_id"]),
                "libur": ["2026-12-24", "2026-12-25"], "ikut": ids, **{f"ada_{i}": "1" for i in ids}, **ubah}

    def test_daftar_pegawai(self):
        self.assertEqual(self.kirim(DAFTAR, {"nama_os_baru": "BUDI CONTOH", "bagian_os_baru": "Bagian Contoh", "uraian_os_baru": "Pramusaji",
                                             "jabatan_os_baru": "Staf"}).status_code, 302)
        self.assertEqual([tuple(p.values()) for p in self.sql("SELECT nama, bagian, uraian, jabatan FROM pegawai_os")],
                         [("Budi Contoh", "Bagian Contoh", "Pramusaji", "Staf")])
        r = self.isi_daftar("budi contoh")                                   # nama kembar: modal Tambah tetap terbuka
        self.assertEqual(r.status_code, 400)
        self.assertRegex(r.get_data(as_text=True), r'id="dialog-tambah-os"[^>]*open')
        self.assertIn("sudah ada di daftar", r.get_data(as_text=True))
        r = self.kirim(DAFTAR + "/1", {"aksi": "simpan", "nama_os_1": "", "jabatan_os_1": ""})
        self.assertEqual(r.status_code, 400)
        for harap in ("Isi nama lengkap.", "Isi jabatan.", 'id="dialog-ubah-os"'):
            self.assertIn(harap, r.get_data(as_text=True))
        self.assertIn('value="Pramusaji"', self.klien.get(DAFTAR + "?ubah=1").get_data(as_text=True))
        self.kirim(DAFTAR + "/1", {"aksi": "simpan", "nama_os_1": "Budi Contoh Jr", "jabatan_os_1": "Koordinator"})
        self.isi_daftar("Andi Contoh", "Citra Contoh")
        html = self.klien.get(DAFTAR).get_data(as_text=True)
        for harap in ("Nama Lengkap", "Bagian", "Uraian Tugas", "Jabatan", "Budi Contoh Jr", '<option value="Koordinator">'):
            self.assertIn(harap, html)
        self.kirim(DAFTAR + "/hapus", {"pegawai": ["2", "3", "x"]})
        self.assertEqual([p["nama"] for p in self.sql("SELECT nama FROM pegawai_os")], ["Budi Contoh Jr"])
        self.assertEqual(self.kirim(DAFTAR + "/1", {"aksi": "naik"}).status_code, 400)
        self.assertEqual(self.kirim(DAFTAR + "/99", {"aksi": "hapus"}).status_code, 404)
        self.assertIn("Daftar pegawai OS", self.klien.get("/pengaturan?tab=daftar-nama").get_data(as_text=True))

    def test_tabel_versi_pertama(self):
        """Tabel pegawai_os yang hanya berkolom nama mendapat kolom baru tanpa kehilangan isi."""
        self.isi_daftar("Andi Contoh")
        for k in ("bagian", "uraian", "jabatan"):
            self.sql(f"ALTER TABLE pegawai_os DROP COLUMN {k}")
        create_app({"TESTING": True}, instance_path=self.app.instance_path)
        self.assertEqual([tuple(p.values()) for p in self.sql("SELECT nama, bagian, uraian, jabatan FROM pegawai_os")], [("Andi Contoh", "", "", "Staf")])

    def test_alur(self):
        self.isi_daftar("Andi Contoh", "Budi Contoh")
        id_ = self.baru()
        self.assertEqual(self.baru(), id_)                                  # satu rekaman per bulan
        html = self.klien.get(f"{ALAMAT}/{id_}").get_data(as_text=True)
        self.assertIn("Andi Contoh", html)
        self.assertIn('value="2026-12-24"', html)
        self.assertNotIn('value="2026-12-26"', html)                       # Sabtu tidak perlu ditandai
        r = self.kirim(f"{ALAMAT}/{id_}/proses", self.form(id_, nomor="800/2725", izin_1="2", keterangan_1="Acara keluarga"))
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:500])
        a = self.sql("SELECT * FROM absensi_os")[0]
        self.assertEqual((a["nomor"], a["status"], a["perlu_buat"], json.loads(a["libur"])), ("2725", "sukses", 0, ["2026-12-24", "2026-12-25"]))
        berkas = self.sql("SELECT * FROM absensi_os_berkas ORDER BY id")
        self.assertEqual([b["jenis"] for b in berkas], ["nota", "daftar", "gabungan"])
        dok = Document(io.BytesIO(self.klien.get(f"{ALAMAT}/unduh/{berkas[0]['id']}/asli").data))
        isi = "\n".join([p.text for p in dok.paragraphs] + [c.text for t in dok.tables for b in t.rows for c in b.cells])
        for harap in ("800/2725", "31 Desember 2026", "Absensi Bulan Desember 2026", "NIP. 19000101 200001 1 001",
                      "Kepala Bagian Protokol dan Komunikasi Pimpinan\nSekretariat Daerah Kota Medan"):
            self.assertIn(harap, isi)
        self.assertNotIn("{", isi)
        with zipfile.ZipFile(io.BytesIO(self.klien.get(f"{ALAMAT}/unduh/{berkas[1]['id']}/asli").data)) as z:
            rekap = lembar(z, 2)[1]
        self.assertEqual([rekap[f"{k}7"][0] for k in "BGI"], ["Andi Contoh", "2", "Acara keluarga"])
        hal = PdfReader(io.BytesIO(self.klien.get(f"{ALAMAT}/unduh/{berkas[2]['id']}/pdf").data)).pages
        self.assertEqual([round(float(h.mediabox.width) / 72 * 25.4) for h in hal], [210, 330])       # A4 lalu F4
        with zipfile.ZipFile(io.BytesIO(self.klien.get(f"{ALAMAT}/{id_}/zip").data)) as z:
            self.assertEqual(len(z.namelist()), 5)
        arsip = self.klien.get("/arsip").get_data(as_text=True)
        self.assertIn("2. Daftar Hadir OS Prokopim Desember 2026.xlsx", arsip)
        self.assertIn(">Excel</a>", arsip)
        self.assertIn(f"{ALAMAT}/{id_}", self.klien.get("/cari/saran?q=andi").get_data(as_text=True))
        self.kirim(f"{ALAMAT}/hapus", {"absensi": str(id_)})
        self.assertEqual((self.sql("SELECT 1 FROM absensi_os"), self.sql("SELECT 1 FROM absensi_os_berkas")), ([], []))
        self.assertFalse((Path(self.app.instance_path) / "data" / "absensi_os" / str(id_)).exists())

    def test_validasi(self):
        self.isi_daftar("Andi Contoh")
        id_ = self.baru()
        for ubah, pesan in (({"izin_1": "22"}, "melebihi 21 hari kerja"), ({"sakit_1": "dua"}, "Isi dengan angka"), ({"tanggal": "31-12"}, "Tanggal tidak valid")):
            r = self.kirim(f"{ALAMAT}/{id_}/simpan", self.form(id_, **ubah))
            self.assertEqual(r.status_code, 400)
            self.assertIn(pesan, r.get_data(as_text=True))
        self.kirim(f"{ALAMAT}/{id_}/proses", self.form(id_, ikut=[]))
        self.assertEqual(self.sql("SELECT 1 FROM absensi_os_berkas"), [])
        self.assertEqual(self.kirim(ALAMAT + "/baru", {"bulan": "13", "tahun": "2026"}).status_code, 400)

    def test_pegawai_berubah(self):
        """Pegawai baru ikut otomatis hanya sebelum berkas dibuat; yang dihapus tetap ada di absensi yang memuatnya."""
        self.isi_daftar("Andi Contoh")
        id_ = self.baru()
        self.isi_daftar("Budi Contoh")
        self.assertEqual(self.klien.get(f"{ALAMAT}/{id_}").get_data(as_text=True).count("data-ikut aria-label"), 2)
        self.kirim(f"{ALAMAT}/{id_}/proses", self.form(id_))
        self.isi_daftar("Citra Contoh")
        self.kirim(DAFTAR + "/1", {"aksi": "hapus"})
        html = self.klien.get(f"{ALAMAT}/{id_}").get_data(as_text=True)
        self.assertRegex(html, r'aria-label="Sertakan Andi Contoh" checked')
        self.assertRegex(html, r'aria-label="Sertakan Citra Contoh" >')

    def test_pdf_gagal_dan_terkunci(self):
        self.isi_daftar("Andi Contoh")
        id_ = self.baru()
        with mock.patch.object(pdf, "konversi_ke_pdf", return_value=pdf.HasilKonversi(None, "Tidak ada pengonversi.")):
            self.kirim(f"{ALAMAT}/{id_}/proses", self.form(id_))
        self.assertEqual(self.sql("SELECT status FROM absensi_os")[0]["status"], "sebagian")
        self.assertEqual([b["nama_pdf"] for b in self.sql("SELECT * FROM absensi_os_berkas")], [None, None])
        with mock.patch.object(layanan, "_ganti_isi_folder", side_effect=layanan.GalatBerkas("Sedang dibuka.")):
            self.kirim(f"{ALAMAT}/{id_}/proses", self.form(id_))
        self.assertEqual(len(self.sql("SELECT 1 FROM absensi_os_berkas")), 2)

    def test_cadangan_mengenal_tabel(self):
        for t in ("pegawai_os", "absensi_os", "absensi_os_berkas"):
            self.assertIn(t, basisdata.TABEL_UTAMA)
            self.assertIn(t, basisdata.LABEL_TABEL)


class UjiHakAkses(DasarMultiAkun):
    def kirim(self, k, url, **data):
        return k.post(url, data={"csrf_token": self.token(k, ALAMAT + "/baru"), **data})

    def test_bersama_dan_daftar_khusus_admin(self):
        self.tambah("citra", "dokpim", fitur=["absensi_os"])
        self.tambah("eka", "protokol", fitur=["jadwal_kegiatan"])
        citra, eka = self.klien_baru("citra"), self.klien_baru("eka")
        self.assertEqual(self.kirim(self.klien, DAFTAR, nama_os_baru="Andi Contoh", jabatan_os_baru="Staf").status_code, 302)
        self.assertEqual(self.kirim(citra, DAFTAR, nama_os_baru="Budi Contoh").status_code, 403)      # hanya Admin
        self.assertEqual(self.kirim(citra, DAFTAR + "/1", aksi="hapus").status_code, 403)
        html = citra.get(DAFTAR).get_data(as_text=True)
        self.assertIn("Andi Contoh", html)
        self.assertNotIn("nama_os_baru", html)
        self.assertEqual(self.kirim(citra, ALAMAT + "/baru", bulan="12", tahun="2026").status_code, 302)
        for url in (ALAMAT, ALAMAT + "/1"):
            self.assertEqual(self.klien.get(url).status_code, 200)
            self.assertEqual(eka.get(url).status_code, 403)
        # Citra menyimpan; Admin yang formulirnya sudah usang diberi tahu dan tidak langsung menimpa
        isian = {"nomor": "11", "ikut": "1", "ada_1": "1"}
        self.assertEqual(self.kirim(citra, ALAMAT + "/1/simpan", **isian).status_code, 302)
        r = self.kirim(self.klien, ALAMAT + "/1/simpan", **{**isian, "nomor": "22"}, versi="2020-01-01 00:00:00")
        self.assertEqual(r.status_code, 409)
        self.assertIn("baru saja diubah oleh Citra", r.get_data(as_text=True))
        self.assertEqual(self.db("SELECT nomor FROM absensi_os"), [("11",)])

    def test_server_ikut_mati(self):
        with mock.patch.dict(os.environ, {"SUPERAPP_SERVER": "1"}):
            app = create_app({"TESTING": True}, instance_path=self.folder)
        k = app.test_client()
        self.masuk(k)
        self.assertEqual(k.get(DAFTAR).status_code, 404)
        self.assertNotIn(DAFTAR, k.get("/pengaturan?tab=daftar-nama").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
