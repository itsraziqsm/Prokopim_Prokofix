"""Uji Buat SPT: teks kalimat (hari, jam, tempat), pengisi Word (penanda terpecah run, baris petugas, NIP opsional,
jabatan beberapa baris), templat (penanda, header tabel berulang, baris tidak terpotong, blok tanda tangan utuh,
ukuran halaman), Pengaturan petugas & penandatangan, alur web (buat, edit ulang, duplikat, hapus, unduh, nomor kembar,
SPT terkait Arsip Lembur, isian awal kegiatan Lembur), hak akses, Cadangan, fungsi murni app.js bagian 24 (node),
dan tata letak PDF 1/13/40 baris (LibreOffice; dilewati bila tidak ada).
Jalankan: python -m unittest -v tests.test_buat_spt"""
import json
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import closing
from datetime import date
from unittest import mock
from pathlib import Path

from lxml import etree

from app import create_app
from app.cadangan import basisdata, pulihkan
from app.modul.arsip_liputan import buka_word as bw
from app.modul.buat_spt import dokumen, teks
from app.modul.pemecah_spt import pdf
from tests.test_cadangan import SANDI, DasarCadangan
from tests.test_cari_berita import AKAR, NODE, DasarWeb
from tests.test_aplikasi import jadikan_pengguna_biasa

TEMPLAT = AKAR / "app/templat_docx/spt.docx"
W = dokumen.W


def xml_templat():
    with zipfile.ZipFile(TEMPLAT) as z:
        return etree.fromstring(z.read("word/document.xml"))


NILAI = {"nomor": "800/1/SPT/2026", "sebutan": "Wakil Walikota Medan", "tahun": "2026",
         "hari_tanggal": "Minggu 6 Desember 2026", "jam": "14.30-15.30 WIB", "kegiatan": "Rapat Koordinasi",
         "di_tempat": " di Balai Kota", "tanggal_penetapan": "5 Desember 2026",
         "ttd_jabatan": "Kepala Bagian\nProtokol dan Komunikasi Pimpinan", "ttd_nama": "Penanda Tangan",
         "ttd_pangkat": "Pembina (IV/a)", "ttd_nip": "197001012000011001"}


def petugas(n):
    return [{"nama": f"Petugas {i}", "nip": "199001012020011001" if i % 2 else "", "jabatan": "Staf",
             "uraian": "Dokumentasi"} for i in range(1, n + 1)]


# ====================== Teks ======================
class UjiTeks(unittest.TestCase):
    def test_tanggal_dan_jam(self):
        self.assertEqual(teks.hari_tanggal(date(2026, 12, 6)), "Minggu 6 Desember 2026")
        self.assertEqual(teks.tanggal_teks(date(2026, 12, 5)), "5 Desember 2026")
        self.assertEqual(teks.jam_teks("14:30", "15:30"), "14.30-15.30 WIB")
        self.assertEqual(teks.jam_teks("08:00"), "08.00 WIB s.d. selesai")
        self.assertEqual(teks.baca_jam("14.30"), "14:30")
        self.assertEqual(teks.baca_jam(""), "")
        self.assertIsNone(teks.baca_jam("25:00"))
        self.assertIsNone(teks.baca_jam("jam dua"))

    def test_tempat_dan_jabatan(self):
        self.assertEqual(teks.di_tempat("  Asrama   Haji "), " di Asrama Haji")
        self.assertEqual(teks.di_tempat(""), "")     # kata "di" ikut dibuang
        self.assertEqual(teks.rapikan_baris(" Kepala  Bagian \r\n\n Protokol "), "Kepala Bagian\nProtokol")


# ====================== Pengisi Word ======================
class UjiNamaRapi(unittest.TestCase):
    def test_huruf_besar_semua_dibakukan(self):
        for masuk, keluar in (("BUDI SANTOSO", "Budi Santoso"),
                              ("M. TAUFIQ RIZAL, S.KOM, M.SI", "M. Taufiq Rizal, S.Kom, M.Si"),
                              ("DRS. H. AHMAD SYAH, M.AP", "Drs. H. Ahmad Syah, M.AP"),
                              ("NUR'AINI LUBIS, SE", "Nur'aini Lubis, S.E."),
                              ("SITI BR. SITEPU, S.H.", "Siti br. Sitepu, S.H."),
                              ("ABD. RAHMAN BIN ALI", "Abd. Rahman bin Ali"),
                              ("RAHMAT  HIDAYAT ,  S.STP", "Rahmat Hidayat, S.STP"),
                              ("budi santoso, s.sos", "Budi Santoso, S.Sos"),          # huruf kecil semua juga
                              ("SITI-AMINAH", "Siti-Aminah"),
                              ("IR SUTOMO", "Ir Sutomo")):                              # tanpa titik = bagian nama
            self.assertEqual(teks.nama_rapi(masuk), keluar, masuk)

    def test_campuran_dianggap_sengaja(self):
        for nama in ("Budi Santoso, MAP", "McDonald Tarigan", "Siti Aminah, S.Sos., M.Si", "", "123"):
            self.assertEqual(teks.nama_rapi(nama), nama)


class UjiDokumen(unittest.TestCase):
    def paragraf(self, *potongan):
        runs = "".join(f'<w:r><w:t xml:space="preserve">{t}</w:t></w:r>' for t in potongan)
        return etree.fromstring(f'<w:p xmlns:w="{W}">{runs}</w:p>')

    def test_penanda_terpecah_beberapa_run(self):
        p = self.paragraf("NOMOR : {no", "mo", "r} dan {ke", "giatan}{di_tempat}.")
        self.assertEqual(dokumen.ganti_penanda(p, {"nomor": "800/1", "kegiatan": "Rapat", "di_tempat": ""}), 3)
        self.assertEqual(dokumen.teks_paragraf(p), "NOMOR : 800/1 dan Rapat.")

    def test_penanda_tak_dikenal_dibiarkan_dan_nilai_berkurung(self):
        p = self.paragraf("{a}{lain}{a}")
        dokumen.ganti_penanda(p, {"a": "{a}"})       # nilai berisi penanda tidak diganti berulang
        self.assertEqual(dokumen.teks_paragraf(p), "{a}{lain}{a}")

    def test_baris_baru_menjadi_br(self):
        p = self.paragraf("{ttd_jabatan}")
        dokumen.ganti_penanda(p, {"ttd_jabatan": "Kepala Bagian\nProtokol"})
        self.assertEqual(len(p.findall(f".//{{{W}}}br")), 1)
        self.assertEqual(dokumen.teks_paragraf(p), "Kepala BagianProtokol")

    def isi(self, daftar, **ubah):
        tujuan = Path(tempfile.mkdtemp()) / "hasil.docx"
        self.addCleanup(shutil.rmtree, tujuan.parent, ignore_errors=True)
        dokumen.buat_word(TEMPLAT, tujuan, {**NILAI, **ubah}, daftar)
        return tujuan

    def test_isi_lengkap(self):
        jalur = self.isi(petugas(3))
        baris = dokumen.teks_dokumen(jalur)
        semua = "\n".join(baris)
        self.assertNotRegex(semua, r"\{[a-z_]+\}")
        self.assertIn("NOMOR : 800/1/SPT/2026", baris)
        self.assertIn("Sehubungan dengan Jadwal Kegiatan Wakil Walikota Medan Tahun 2026, pada hari Minggu 6 Desember "
                      "2026, pukul 14.30-15.30 WIB dengan kegiatan Rapat Koordinasi di Balai Kota, maka ditugaskan "
                      "kepada nama-nama sebagai berikut :", baris)
        self.assertIn("NIP 197001012000011001", baris)
        # Satu sel "Nama / NIP" seperti SPT kantor; tanpa NIP = nama saja (petugas 2)
        self.assertEqual([b for b in baris if b.startswith("Petugas ")],
                         ["Petugas 1 / 199001012020011001", "Petugas 2", "Petugas 3 / 199001012020011001"])
        with zipfile.ZipFile(jalur) as z:
            akar = etree.fromstring(z.read("word/document.xml"))
        tabel = next(akar.iter(f"{{{W}}}tbl"))
        self.assertEqual(len(tabel.findall(f"{{{W}}}tr")), 4)        # header + 3, tanpa baris pengisi
        # Entri ZIP selain document.xml tetap ada (kop: gambar logo & header)
        with zipfile.ZipFile(jalur) as a, zipfile.ZipFile(TEMPLAT) as b:
            self.assertEqual(a.namelist(), b.namelist())
            self.assertEqual(a.read("word/media/image1.jpeg"), b.read("word/media/image1.jpeg"))

    def test_pangkat_dan_nip_penandatangan_kosong_dibuang(self):
        baris = dokumen.teks_dokumen(self.isi(petugas(1), ttd_pangkat="", ttd_nip=""))
        self.assertNotIn("NIP ", baris)
        self.assertIn("Penanda Tangan", baris)

    def test_templat_rusak(self):
        rusak = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, rusak, ignore_errors=True)
        (rusak / "x.docx").write_bytes(b"bukan zip")
        with self.assertRaises(dokumen.GalatTemplat):
            dokumen.buat_word(rusak / "x.docx", rusak / "y.docx", NILAI, petugas(1))
        with self.assertRaises(dokumen.GalatTemplat):
            dokumen.buat_word(rusak / "tidak-ada.docx", rusak / "y.docx", NILAI, petugas(1))


class UjiTemplat(unittest.TestCase):
    def test_penanda_dan_tata_letak(self):
        akar = xml_templat()
        teks_semua = " ".join(dokumen.teks_paragraf(p) for p in akar.iter(f"{{{W}}}p"))
        for nama in ("nomor", "sebutan", "tahun", "hari_tanggal", "jam", "kegiatan", "di_tempat", "tanggal_penetapan",
                     "ttd_jabatan", "ttd_nama", "ttd_pangkat", "ttd_nip", "no", "nama_nip", "jabatan", "uraian"):
            self.assertEqual(teks_semua.count("{" + nama + "}"), 1, nama)
        baris = next(akar.iter(f"{{{W}}}tbl")).findall(f"{{{W}}}tr")
        self.assertEqual(len(baris), 2)
        self.assertIsNotNone(baris[0].find(f"{{{W}}}trPr/{{{W}}}tblHeader"))    # header diulang tiap halaman
        for tr in baris:
            self.assertIsNotNone(tr.find(f"{{{W}}}trPr/{{{W}}}cantSplit"))     # baris tidak terpotong
        # Blok "Untuk" s.d. NIP: semua keepNext kecuali paragraf terakhir; keepLines semua
        body = akar.find(f"{{{W}}}body")
        par = [p for p in body if p.tag == f"{{{W}}}p"]
        awal = next(i for i, p in enumerate(par) if dokumen.teks_paragraf(p).startswith("Untuk"))
        blok = par[awal:]
        for p in blok[:-1]:
            self.assertIsNotNone(p.find(f"{{{W}}}pPr/{{{W}}}keepNext"), dokumen.teks_paragraf(p))
        self.assertEqual(dokumen.teks_paragraf(blok[-1]), "NIP {ttd_nip}")
        # Kertas F4 21 x 33 cm (semua dokumen Lembur) & margin dari dokumen contoh
        sect = body.find(f"{{{W}}}sectPr")
        self.assertEqual((sect.find(f"{{{W}}}pgSz").get(f"{{{W}}}w"), sect.find(f"{{{W}}}pgSz").get(f"{{{W}}}h")),
                         ("11907", "18711"))
        self.assertEqual(sect.find(f"{{{W}}}pgMar").get(f"{{{W}}}top"), "1985")
        # Kop (paragraf pertama) tetap berisi gambar & kotak teks, tanpa huruf sisa di luar kotak teks
        self.assertIsNotNone(par[0].find(f".//{{{W}}}drawing"))
        self.assertEqual([t.text for r in par[0].findall(f"{{{W}}}r") for t in r.findall(f"{{{W}}}t")], [])

    def test_format_sesuai_spt_kantor(self):
        """Disamakan dengan SPT kantor yang dicetak (contoh pindaian)."""
        akar = xml_templat()
        body = akar.find(f"{{{W}}}body")
        anak = [e for e in body if e.tag in (f"{{{W}}}p", f"{{{W}}}tbl")]
        tbl = next(e for e in anak if e.tag == f"{{{W}}}tbl")
        # Tabel menempel langsung di bawah kalimat pembuka
        self.assertTrue(dokumen.teks_paragraf(anak[anak.index(tbl) - 1]).startswith("Sehubungan"))
        # Header serapat baris isi
        header = tbl.find(f"{{{W}}}tr")
        self.assertEqual({sp.get(f"{{{W}}}after") for sp in header.iter(f"{{{W}}}spacing")}, {"100"})
        # Tanpa garis di bawah "Pada Tanggal": tidak ada gambar/garis setelah kop
        par = [p for p in body if p.tag == f"{{{W}}}p"]
        i = next(i for i, p in enumerate(par) if dokumen.teks_paragraf(p).startswith("Pada Tanggal"))
        self.assertIsNone(par[i + 1].find(f".//{{{W}}}drawing"))
        # Ruang tanda tangan = 4 baris kosong
        j = next(i for i, p in enumerate(par) if "{ttd_jabatan}" in dokumen.teks_paragraf(p))
        k = next(i for i, p in enumerate(par) if "{ttd_nama}" in dokumen.teks_paragraf(p))
        self.assertEqual(k - j - 1, 4)
        self.assertEqual(teks.jam_teks("15:00", "16:00"), "15.00-16.00 WIB")

    def test_rapikan_idempoten(self):
        from app.modul.buat_spt import templat
        salinan = Path(tempfile.mkdtemp()) / "spt.docx"
        self.addCleanup(shutil.rmtree, salinan.parent, ignore_errors=True)
        shutil.copy(TEMPLAT, salinan)
        templat.rapikan_templat(salinan)
        with zipfile.ZipFile(salinan) as a, zipfile.ZipFile(TEMPLAT) as b:
            self.assertEqual(a.read("word/document.xml"), b.read("word/document.xml"))

    def test_tanpa_data_contoh(self):
        with zipfile.ZipFile(TEMPLAT) as z:
            for nama in z.namelist():
                data = z.read(nama)
                for kata in (b"Arafat", b"Bambang", b"Pernikahan", b"RED_DEVIL"):
                    self.assertNotIn(kata, data, nama)


@unittest.skipUnless(pdf.cari_soffice() and shutil.which("pdftotext"), "LibreOffice/pdftotext tidak tersedia")
class UjiTataLetakPdf(unittest.TestCase):
    """Render lewat LibreOffice: header tabel berulang dan blok tanda tangan tidak terpisah halaman."""

    def test_1_13_40_baris(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        jalur = []
        for n in (1, 13, 40):
            j = folder / f"spt-{n}.docx"
            dokumen.buat_word(TEMPLAT, j, NILAI, petugas(n))
            jalur.append(j)
        hasil = pdf.konversi_ke_pdf(jalur, folder)
        self.assertIsNone(hasil.galat)
        for n, halaman_maks in ((1, 1), (13, 1), (40, 3)):
            halaman = subprocess.run(["pdftotext", "-layout", str(folder / f"spt-{n}.pdf"), "-"],
                                     capture_output=True, text=True, check=True).stdout.split("\f")
            halaman = [h for h in halaman if h.strip()]
            self.assertLessEqual(len(halaman), halaman_maks, n)
            ada_tabel = [h for h in halaman if re.search(r"Petugas \d+", h)]
            self.assertTrue(all("Nama/NIP" in h for h in ada_tabel), "header tabel tidak berulang")
            ttd = [i for i, h in enumerate(halaman) if "Ditetapkan" in h]
            self.assertEqual(len(ttd), 1)
            akhir = halaman[ttd[0]]
            for kata in ("Ditetapkan", "Pada Tanggal", "Kepala Bagian", "Penanda Tangan", "NIP 197001012000011001"):
                self.assertIn(kata, akhir, f"{n} baris: {kata} terpisah halaman")
            self.assertIn(f"Petugas {n}", "".join(halaman))


# ====================== Web ======================
class DasarSpt(DasarWeb):
    def setUp(self):
        super().setUp()
        self.post("/pengaturan/penandatangan", jabatan_ttd_baru="Kepala Bagian\nProtokol",
                  nama_ttd_baru="Penanda Tangan", pangkat_ttd_baru="Pembina (IV/a)", nip_ttd_baru="197001012000011001")
        for nama, nip, jab, ur, ikut in (("Kepala Bagian", "", "Kepala Bagian Prokopim", "Penanggung jawab", "1"),
                                         ("M. Taufiq Rizal", "198501012010011002", "Staf Prokopim", "Dokumentasi", "")):
            self.post("/pengaturan/petugas", nama_pt_baru=nama, nip_pt_baru=nip, jabatan_pt_baru=jab,
                      uraian_pt_baru=ur, **({"selalu_ikut_pt_baru": ikut} if ikut else {}))

    def ttd_id(self):
        ada = self.sql("SELECT id FROM spt_penandatangan")
        return ada[0][0] if ada else ""

    def data(self, **ubah):
        d = {"nomor": "800/1/SPT/2026", "tokoh": "Wakil Wali", "tanggal": "2026-12-06", "jam_mulai": "14:30",
             "jam_selesai": "", "kegiatan": "Rapat Koordinasi", "tempat": "", "tanggal_penetapan": "2026-12-05",
             "penandatangan_id": str(self.ttd_id()), "format": "word",
             "petugas_id": ["", ""], "petugas_nama": ["m taufiq rizal", "Orang Luar"],
             "petugas_jabatan": ["", "Wartawan"], "petugas_uraian": ["", "Liputan"]}
        d.update(ubah)
        return d

    def buat(self, url="/buat-spt/proses", **ubah):
        r = self.klien.post(url, data={"csrf_token": self.token("/buat-spt/baru"), **self.data(**ubah)})
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:500])
        return int(re.search(r"/buat-spt/(\d+)", r.location).group(1))

    def berkas(self, spt_buat_id):
        folder, docx, pdf_ = self.sql("SELECT b.folder, s.nama_docx, s.nama_pdf FROM spt_buat sb JOIN spt_batch b "
                                      "ON b.id = sb.batch_id JOIN spt s ON s.batch_id = b.id WHERE sb.id = ?",
                                      spt_buat_id)[0]
        return Path(folder), docx, pdf_


class UjiPengaturanSpt(DasarSpt):
    def test_petugas(self):
        self.assertEqual(self.sql("SELECT nama, selalu_ikut, urutan FROM spt_petugas ORDER BY urutan"),
                         [("Kepala Bagian", 1, 1), ("M. Taufiq Rizal", 0, 2)])
        # Nama kembar (bentuk normal) ditolak dengan galat inline
        r = self.post("/pengaturan/petugas", nama_pt_baru="m taufiq  rizal", jabatan_pt_baru="X")
        self.assertEqual(r.status_code, 400)
        self.assertIn("sudah ada di daftar petugas", r.get_data(as_text=True))
        r = self.post("/pengaturan/petugas", nama_pt_baru="Tanpa Jabatan")
        self.assertIn("Isi jabatan.", r.get_data(as_text=True))
        pid = self.sql("SELECT id FROM spt_petugas WHERE nama = 'M. Taufiq Rizal'")[0][0]
        self.post(f"/pengaturan/petugas/{pid}", aksi="naik")
        self.assertEqual(self.sql("SELECT nama FROM spt_petugas ORDER BY urutan")[0][0], "M. Taufiq Rizal")
        self.post(f"/pengaturan/petugas/{pid}", aksi="simpan", **{f"nama_pt_{pid}": "M. Taufiq Rizal",
                  f"jabatan_pt_{pid}": "Staf", f"nonaktif_pt_{pid}": "1"})
        self.assertEqual(self.sql("SELECT aktif, jabatan FROM spt_petugas WHERE id = ?", pid), [(0, "Staf")])
        self.post(f"/pengaturan/petugas/{pid}", aksi="hapus")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spt_petugas")[0][0], 1)

    def test_tabel_pangkat_dan_beberapa_tugas(self):
        html = self.klien.get("/pengaturan/petugas").get_data(as_text=True)
        for kolom in ("Nama", "NIP", "Pangkat", "Jabatan", "Uraian Tugas 1", "Uraian Tugas 2"):
            self.assertIn(f">{kolom}</th>", html)
        self.assertNotIn("Uraian Tugas 3", html)           # tidak ada yang punya > 2 tugas
        self.assertIn('data-urut-pilih="#tabel-petugas"', html)          # urutkan abjad lewat bilah alat
        # Halaman tabel (app.js bagian 34): nav tersembunyi tanpa JS, semua baris tetap dirender server
        self.assertRegex(html, r'<nav[^>]*data-halaman-tabel="#tabel-petugas"[^>]*hidden>')
        self.assertIn("data-ukuran-halaman", html)
        self.assertIn('data-saring-kunci="status"', html)
        self.assertIn('data-buka-dialog="#dialog-tambah-petugas"', html)
        self.assertNotIn("data-dialog-awal", html)                       # modal tertutup bawaan
        self.post("/pengaturan/petugas", nama_pt_baru="Siti", pangkat_pt_baru="Penata (III/c)", jabatan_pt_baru="Staf",
                  uraian_pt_baru="  Dokumentasi foto \r\n\nDokumentasi video\nDOKUMENTASI FOTO\nPeliputan")
        self.assertEqual(self.sql("SELECT pangkat, uraian FROM spt_petugas WHERE nama = 'Siti'"),
                         [("Penata (III/c)", "Dokumentasi foto\nDokumentasi video\nPeliputan")])   # kembar dibuang
        html = self.klien.get("/pengaturan/petugas").get_data(as_text=True)
        self.assertIn(">Uraian Tugas 3</th>", html)
        self.assertNotIn("Uraian Tugas 4", html)
        self.assertIn("Penata (III/c)", html)
        # Formulir SPT memakai tugas PERTAMA sebagai uraian bawaan
        sid = self.buat(petugas_id=[""], petugas_nama=["Siti"], petugas_jabatan=[""], petugas_uraian=[""])
        petugas = json.loads(self.sql("SELECT petugas FROM spt_buat WHERE id = ?", sid)[0][0])
        self.assertIn(("Siti", "Dokumentasi foto"), [(b["nama"], b["uraian"]) for b in petugas])
        html_form = self.klien.get("/buat-spt/baru").get_data(as_text=True).replace("&#34;", '"')
        self.assertIn('"uraian": "Dokumentasi foto"', html_form)
        # ...dan semua tugas tersimpan ikut sebagai pilihan menu kolom Uraian
        self.assertIn('"tugas": ["Dokumentasi foto", "Dokumentasi video", "Peliputan"]', html_form)
        self.assertIn("data-menu-tugas", html_form)
        # Uraian boleh diganti tugas lain (atau teks bebas) untuk SPT ini; daftar petugas tidak berubah
        sid = self.buat(petugas_id=[""], petugas_nama=["Siti"], petugas_jabatan=[""], petugas_uraian=["Peliputan"])
        petugas = json.loads(self.sql("SELECT petugas FROM spt_buat WHERE id = ?", sid)[0][0])
        self.assertIn(("Siti", "Peliputan"), [(b["nama"], b["uraian"]) for b in petugas])
        self.assertEqual(self.sql("SELECT uraian FROM spt_petugas WHERE nama = 'Siti'")[0][0],
                         "Dokumentasi foto\nDokumentasi video\nPeliputan")

    def test_satu_isian_per_tugas(self):
        # Formulir: satu isian per tugas + tombol Tambah tugas
        html = self.klien.get("/pengaturan/petugas").get_data(as_text=True)
        self.assertIn('name="tugas_pt_baru"', html)
        self.assertIn("data-tambah-tugas", html)
        self.assertNotIn('name="uraian_pt_baru"', html)
        r = self.klien.post("/pengaturan/petugas", data={"csrf_token": self.token("/pengaturan/petugas"),
                            "nama_pt_baru": "Rina", "jabatan_pt_baru": "Staf",
                            "tugas_pt_baru": ["Dokumentasi foto ", "", "Drone", "dokumentasi FOTO"]})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sql("SELECT uraian FROM spt_petugas WHERE nama = 'Rina'")[0][0], "Dokumentasi foto\nDrone")
        pid = self.sql("SELECT id FROM spt_petugas WHERE nama = 'Rina'")[0][0]
        html = self.klien.get(f"/pengaturan/petugas?ubah={pid}").get_data(as_text=True)
        self.assertEqual(html.count(f'name="tugas_pt_{pid}"'), 3)          # 2 tugas + cetakan <template>
        # Isian ditolak: tugas yang sudah diketik tetap tampil satu per isian
        r = self.klien.post("/pengaturan/petugas", data={"csrf_token": self.token("/pengaturan/petugas"),
                            "nama_pt_baru": "", "jabatan_pt_baru": "Staf", "tugas_pt_baru": ["Satu", "Dua"]})
        self.assertEqual(r.status_code, 400)
        teks = r.get_data(as_text=True)
        self.assertIn('value="Satu"', teks)
        self.assertIn('value="Dua"', teks)

    def test_ubah_lewat_formulir_atas_dan_hapus_terpilih(self):
        pid = self.sql("SELECT id FROM spt_petugas WHERE nama = 'M. Taufiq Rizal'")[0][0]
        html = self.klien.get(f"/pengaturan/petugas?ubah={pid}").get_data(as_text=True)
        self.assertIn("Ubah petugas", html)
        self.assertIn(f'name="nama_pt_{pid}"', html)
        self.assertIn('id="dialog-ubah-petugas" aria-labelledby="judul-dialog-ubah-petugas" open data-dialog-awal', html)
        self.assertNotIn('id="dialog-tambah-petugas" aria-labelledby="judul-dialog-tambah-petugas" open', html)
        # Tambah tanpa JS (?tambah=1) & isian ditolak -> modal Tambah terbuka
        self.assertIn("open data-dialog-awal", self.klien.get("/pengaturan/petugas?tambah=1").get_data(as_text=True))
        r = self.post("/pengaturan/petugas", nama_pt_baru="", jabatan_pt_baru="Staf")
        self.assertIn('id="dialog-tambah-petugas" aria-labelledby="judul-dialog-tambah-petugas" open data-dialog-awal',
                      r.get_data(as_text=True))
        r = self.post(f"/pengaturan/petugas/{pid}", aksi="simpan", **{f"nama_pt_{pid}": "", f"jabatan_pt_{pid}": "Staf"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Ubah petugas", r.get_data(as_text=True))      # galat: formulir ubah tetap terbuka
        ids = [str(b[0]) for b in self.sql("SELECT id FROM spt_petugas")]
        self.post("/pengaturan/petugas/hapus", petugas=ids)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spt_petugas")[0][0], 0)

    def test_nama_kapital_disimpan_rapi(self):
        self.post("/pengaturan/petugas", nama_pt_baru="SITI AMINAH, S.SOS", jabatan_pt_baru="STAF")
        self.post("/pengaturan/penandatangan", jabatan_ttd_baru="Sekretaris", nama_ttd_baru="DRS. JOKO WIDODO, M.SI")
        self.assertIn(("Siti Aminah, S.Sos", "STAF"), self.sql("SELECT nama, jabatan FROM spt_petugas"))   # jabatan tidak diubah
        self.assertIn(("Drs. Joko Widodo, M.Si",), self.sql("SELECT nama FROM spt_penandatangan"))

    def test_penandatangan_bawaan(self):
        self.post("/pengaturan/penandatangan", jabatan_ttd_baru="Sekretaris", nama_ttd_baru="Kedua")
        self.assertEqual(self.sql("SELECT nama, bawaan FROM spt_penandatangan ORDER BY id"),
                         [("Penanda Tangan", 1), ("Kedua", 0)])
        kedua = self.sql("SELECT id FROM spt_penandatangan WHERE nama = 'Kedua'")[0][0]
        self.post(f"/pengaturan/penandatangan/{kedua}", aksi="bawaan")
        self.assertEqual(self.sql("SELECT nama FROM spt_penandatangan WHERE bawaan = 1"), [("Kedua",)])
        self.post(f"/pengaturan/penandatangan/{kedua}", aksi="hapus")
        self.assertEqual(self.sql("SELECT nama, bawaan FROM spt_penandatangan"), [("Penanda Tangan", 1)])
        r = self.post("/pengaturan/penandatangan", nama_ttd_baru="Tanpa Jabatan")
        self.assertIn("Isi jabatan penandatangan.", r.get_data(as_text=True))

    def test_sebutan_tokoh(self):
        self.post("/pengaturan/tokoh", tokoh_baru="Wakil Wali")
        tid = self.sql("SELECT id FROM tokoh")[0][0]
        self.post(f"/pengaturan/tokoh/{tid}", aksi="ubah", **{f"nama_{tid}": "Wakil Wali",
                  f"sebutan_{tid}": "Wakil Walikota  Medan"})
        self.assertEqual(self.sql("SELECT nama, sebutan FROM tokoh"), [("Wakil Wali", "Wakil Walikota Medan")])
        self.assertIn("Di SPT: Wakil Walikota Medan", self.klien.get("/pengaturan/tokoh").get_data(as_text=True))


class UjiAlurSpt(DasarSpt):
    def test_formulir_baru(self):
        teks_ = self.klien.get("/buat-spt/baru").get_data(as_text=True)
        self.assertIn('value="Kepala Bagian"', teks_)            # petugas "selalu ikut" sudah ada
        self.assertIn(f'value="{date.today().isoformat()}"', teks_)   # tanggal penetapan = hari ini
        self.assertIn("data-combobox-tokoh", teks_)
        self.assertIn("data-editor-petugas", teks_)

    def test_buat_dan_isi_word(self):
        self.post("/pengaturan/tokoh", tokoh_baru="Wakil Wali")
        tid = self.sql("SELECT id FROM tokoh")[0][0]
        self.post(f"/pengaturan/tokoh/{tid}", aksi="ubah", **{f"nama_{tid}": "Wakil Wali",
                  f"sebutan_{tid}": "Wakil Walikota Medan"})
        sid = self.buat(tokoh="wakil wali")
        folder, docx, _ = self.berkas(sid)
        self.assertEqual(docx, "800-1-SPT-2026.docx")
        baris = dokumen.teks_dokumen(folder / docx)
        self.assertIn("Sehubungan dengan Jadwal Kegiatan Wakil Walikota Medan Tahun 2026, pada hari Minggu 6 Desember "
                      "2026, pukul 14.30 WIB s.d. selesai dengan kegiatan Rapat Koordinasi, maka ditugaskan kepada "
                      "nama-nama sebagai berikut :", baris)
        # Petugas terdaftar: penulisan, jabatan & uraian dari daftar, "Nama / NIP"; sekali pakai: isian sendiri
        i = baris.index("M. Taufiq Rizal / 198501012010011002")
        self.assertEqual(baris[i:i + 3], ["M. Taufiq Rizal / 198501012010011002", "Staf Prokopim", "Dokumentasi"])
        j = baris.index("Orang Luar")
        self.assertEqual(baris[j:j + 3], ["Orang Luar", "Wartawan", "Liputan"])
        self.assertIn("Pada Tanggal:      5 Desember 2026", baris)
        tersimpan = json.loads(self.sql("SELECT petugas FROM spt_buat WHERE id = ?", sid)[0][0])
        self.assertEqual([p["petugas_id"] is not None for p in tersimpan], [True, False])
        # Daftar petugas TIDAK berubah oleh formulir
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spt_petugas")[0][0], 2)
        # Batch jenis "buat": tampil di SPT terkait Arsip Lembur, tidak di riwayat Pemecah SPT
        self.assertEqual(self.sql("SELECT jenis, status FROM spt_batch"), [("buat", "sukses")])
        self.assertIn("800/1/SPT/2026", self.klien.get("/liputan/baru").get_data(as_text=True))
        self.assertNotIn("800-1", self.klien.get("/spt").get_data(as_text=True))
        # Log
        self.assertEqual(self.sql("SELECT aksi FROM log_proses WHERE modul = 'buat_spt' AND aksi LIKE 'Buat%'"),
                         [("Buat SPT",)])

    def test_nama_kapital_di_word_spt(self):
        # Data lama yang terlanjur tersimpan HURUF BESAR tetap tercetak rapi; sekali pakai juga dirapikan
        self.sql("UPDATE spt_penandatangan SET nama = 'PENANDA TANGAN, S.H.'")
        self.sql("UPDATE spt_petugas SET nama = 'M. TAUFIQ RIZAL' WHERE nama = 'M. Taufiq Rizal'")
        sid = self.buat(petugas_nama=["M. TAUFIQ RIZAL", "ORANG LUAR, S.KOM"])
        folder, docx, _ = self.berkas(sid)
        baris = dokumen.teks_dokumen(folder / docx)
        for nama in ("M. Taufiq Rizal / 198501012010011002", "Orang Luar, S.Kom", "Penanda Tangan, S.H."):
            self.assertIn(nama, baris)
        self.assertNotIn("ORANG LUAR, S.KOM", baris)

    def test_validasi(self):
        r = self.klien.post("/buat-spt/proses", data={"csrf_token": self.token("/buat-spt/baru"), **self.data(
            nomor="", jam_mulai="25:00", jam_selesai="xx", petugas_nama=["", ""],
            petugas_jabatan=["Ada jabatan", ""], petugas_uraian=["", ""])})
        self.assertEqual(r.status_code, 400)
        teks_ = r.get_data(as_text=True)
        for pesan in ("Isi nomor surat.", "Isi jam mulai", "Jam tidak valid", "Isi minimal satu petugas.",
                      "Isi nama, atau hapus baris ini."):
            self.assertIn(pesan, teks_)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spt_buat")[0][0], 0)

    def test_tanpa_penandatangan(self):
        self.sql("DELETE FROM spt_penandatangan")
        r = self.klien.post("/buat-spt/proses", data={"csrf_token": self.token("/buat-spt/baru"),
                                                      **self.data(penandatangan_id="")})
        self.assertIn("Belum ada penandatangan.", r.get_data(as_text=True))

    def test_edit_ulang_duplikat_hapus(self):
        sid = self.buat()
        spt_id = self.sql("SELECT id FROM spt")[0][0]
        self.sql("INSERT INTO liputan (pengguna_id, tanggal, judul, spt_id) VALUES (1, '2026-12-06', 'J', ?)", spt_id)
        folder, docx_lama, _ = self.berkas(sid)
        # Edit ulang dengan nomor baru: spt.id tetap, berkas lama diganti
        self.buat(f"/buat-spt/{sid}/proses", nomor="800/2/SPT/2026", jam_selesai="15:30")
        self.assertEqual(self.sql("SELECT id, nomor FROM spt"), [(spt_id, "800/2/SPT/2026")])
        self.assertEqual(sorted(f.name for f in folder.iterdir()), ["800-2-SPT-2026.docx"])
        self.assertIn("14.30-15.30 WIB", " ".join(dokumen.teks_dokumen(folder / "800-2-SPT-2026.docx")))
        self.assertEqual(self.sql("SELECT spt_id FROM liputan"), [(spt_id,)])
        # Duplikat: isian tersalin, nomor kosong
        teks_ = self.klien.get(f"/buat-spt/baru?salin={sid}").get_data(as_text=True)
        self.assertIn('value="Rapat Koordinasi"', teks_)
        self.assertRegex(teks_, r'name="nomor" type="text" class="input"\s+value=""')
        self.assertIn('action="/buat-spt/proses"', teks_)
        # Nomor kembar: peringatan (tidak menolak)
        r = self.klien.get("/buat-spt/cek-nomor?nomor=800-2-spt-2026")
        self.assertEqual(r.get_json()["jumlah"], 1)
        self.assertEqual(self.klien.get(f"/buat-spt/cek-nomor?nomor=800/2/SPT/2026&kecuali={sid}").get_json()["jumlah"], 0)
        # Unduh
        r = self.klien.get(f"/buat-spt/{sid}/unduh/docx")
        self.assertEqual(r.status_code, 200)
        r.close()
        self.assertEqual(self.klien.get(f"/buat-spt/{sid}/unduh/pdf").status_code, 404)
        # Hapus: berkas, batch, spt, isian; kegiatan Lembur menjadi tanpa SPT
        self.post("/buat-spt/hapus", spt=str(sid))
        self.assertFalse(folder.exists())
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spt_buat")[0][0] + self.sql("SELECT COUNT(*) FROM spt")[0][0], 0)
        self.assertEqual(self.sql("SELECT spt_id FROM liputan"), [(None,)])

    def test_kegiatan_lembur_dari_spt(self):
        sid = self.buat()
        spt_id = self.sql("SELECT id FROM spt")[0][0]
        detail = self.klien.get(f"/buat-spt/{sid}").get_data(as_text=True)
        self.assertIn(f"spt_id={spt_id}", detail)
        teks_ = self.klien.get(f"/liputan/baru?tokoh=Wakil+Wali&tanggal=2026-12-06&kegiatan=Rapat+Koordinasi"
                               f"&spt_id={spt_id}").get_data(as_text=True)
        self.assertIn('value="Wakil Wali"', teks_)
        self.assertIn('value="2026-12-06"', teks_)
        self.assertIn('value="Rapat Koordinasi"', teks_)
        self.assertRegex(teks_, rf'name="spt_id" value="{spt_id}"[^>]*checked')
        # Nilai tidak valid diabaikan
        teks_ = self.klien.get("/liputan/baru?tanggal=kemarin&spt_id=999").get_data(as_text=True)
        self.assertNotIn("kemarin", teks_)

    def test_milik_pengguna_lain(self):
        jadikan_pengguna_biasa(self.app)     # Admin melihat milik semua
        sid = self.buat()
        self.sql("UPDATE spt_buat SET pengguna_id = 99")
        for url in (f"/buat-spt/{sid}", f"/buat-spt/{sid}/unduh/docx", f"/buat-spt/baru?salin={sid}"):
            self.assertEqual(self.klien.get(url).status_code, 404, url)
        self.klien.post("/buat-spt/hapus", data={"csrf_token": self.token("/buat-spt/baru"), "spt": str(sid)})
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spt_buat")[0][0], 1)

    def test_cari_global(self):
        sid = self.buat()
        data = self.klien.get("/cari/saran?q=orang+luar").get_json()
        url = [h["url"] for k in data["kelompok"] if k["id"] == "spt" for h in k["hasil"]]
        self.assertEqual(len(url), 1)
        self.assertTrue(url[0].startswith(f"/buat-spt/{sid}?cari="), url)


class UjiTemplatDaftarHadir(unittest.TestCase):
    """Templat Daftar Hadir Lembur (templat_hadir.py) & pengisinya (dokumen.py, sama dengan SPT)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_templat_tercommit_sama_dengan_pembuat(self):
        from app.modul.buat_spt import templat_hadir
        baru = templat_hadir.buat_templat(self.tmp / "dh.docx")
        lihat = lambda j: [dokumen.teks_paragraf(x) for x in etree.fromstring(  # noqa: E731
            zipfile.ZipFile(j).read("word/document.xml")).iter(f"{{{W}}}p")]
        self.assertEqual(lihat(baru), lihat(AKAR / "app/templat_docx/daftar_hadir.docx"))
        teks_ = lihat(baru)
        for isi in ("DAFTAR HADIR LEMBUR", "HARI/TANGGAL:{hari_tanggal}", "PUKUL:{jam}", "NO", "NAMA", "JABATAN",
                    "PANGKAT/GOL", "T. TANGAN", "{nama_nip}", "{pangkat}", "{no_ttd}", "Mengetahui,", "{ttd_jabatan}",
                    "PEJABAT PELAKSANA TEKNIS KEGIATAN", "{pptk_nama}", "NIP. {pptk_nip}"):
            self.assertIn(isi, teks_)
        akar = etree.fromstring(zipfile.ZipFile(baru).read("word/document.xml"))
        ukuran = akar.find(f".//{{{W}}}pgSz")
        self.assertEqual((ukuran.get(f"{{{W}}}w"), ukuran.get(f"{{{W}}}h")), ("11907", "18711"))   # F4
        self.assertEqual(len(akar.findall(f".//{{{W}}}tblHeader")), 1)

    def test_isi_bergantian_dan_pptk_opsional(self):
        tujuan = self.tmp / "hasil.docx"
        nilai = {**NILAI, "pptk_nama": "Pejabat Teknis", "pptk_pangkat": "", "pptk_nip": ""}
        orang = [dict(o, pangkat="Penata (III/c)" if i == 0 else "") for i, o in enumerate(petugas(4))]
        dokumen.buat_word(AKAR / "app/templat_docx/daftar_hadir.docx", tujuan, nilai, orang)
        baris = dokumen.teks_dokumen(tujuan)
        self.assertIn("HARI/TANGGAL:Minggu 6 Desember 2026", baris)
        self.assertIn("KEGIATAN:Rapat Koordinasi di Balai Kota, maka ditugaskan kepada nama-nama sebagai berikut :", baris)
        self.assertEqual([b for b in baris if re.fullmatch(r"\d\.", b)], ["1.", "2.", "3.", "4."])
        self.assertIn("Petugas 1 / 199001012020011001", baris)
        self.assertIn("Penata (III/c)", baris)
        self.assertIn("Pejabat Teknis", baris)
        self.assertNotIn("NIP. ", [b for b in baris if b.startswith("NIP. ") and not b[5:]])   # NIP PPTK kosong dibuang
        self.assertEqual(sum(1 for b in baris if b.startswith("NIP. ")), 1)                     # hanya NIP kiri
        # Nomor tanda tangan genap rata tengah (bergantian kiri-tengah seperti daftar hadir kantor)
        akar = etree.fromstring(zipfile.ZipFile(tujuan).read("word/document.xml"))
        rata = {dokumen.teks_paragraf(x): (x.find(f"{{{W}}}pPr/{{{W}}}jc").get(f"{{{W}}}val")
                                           if x.find(f"{{{W}}}pPr/{{{W}}}jc") is not None else None)
                for x in akar.iter(f"{{{W}}}p") if re.fullmatch(r"\d\.", dokumen.teks_paragraf(x))}
        self.assertEqual(rata, {"1.": None, "2.": "center", "3.": None, "4.": "center"})


class UjiDaftarHadir(DasarSpt):
    def setUp(self):
        super().setUp()
        self.post("/pengaturan/penandatangan", jabatan_ttd_baru="Pejabat Pelaksana Teknis Kegiatan",
                  nama_ttd_baru="Pejabat Teknis", pangkat_ttd_baru="Penata Tk I (III/d)", nip_ttd_baru="197001012007011001")
        self.sql("UPDATE spt_petugas SET pangkat = 'Penata (III/c)' WHERE nama = 'M. Taufiq Rizal'")
        self.pptk = self.sql("SELECT id FROM spt_penandatangan WHERE nama = 'Pejabat Teknis'")[0][0]

    def hadir(self, sid):
        return self.sql("SELECT daftar_hadir, pptk_id, hadir_docx, hadir_pdf FROM spt_buat WHERE id = ?", sid)[0]

    def test_buat_bersama_spt(self):
        sid = self.buat(daftar_hadir="1", pptk_id=str(self.pptk))
        folder, docx, _ = self.berkas(sid)
        self.assertEqual(self.hadir(sid), (1, self.pptk, "800-1-SPT-2026 - Daftar Hadir.docx", None))
        baris = dokumen.teks_dokumen(folder / "800-1-SPT-2026 - Daftar Hadir.docx")
        self.assertIn("M. Taufiq Rizal / 198501012010011002", baris)
        self.assertIn("Penata (III/c)", baris)        # pangkat dari daftar petugas
        self.assertIn("Pejabat Teknis", baris)
        self.assertIn("Penanda Tangan", baris)        # kiri = penandatangan SPT
        self.assertTrue((folder / docx).is_file())   # SPT tetap dibuat
        r = self.klien.get(f"/buat-spt/{sid}/daftar-hadir/unduh/docx")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Daftar Hadir.docx", r.headers["Content-Disposition"])
        r.close()
        self.assertEqual(self.klien.get(f"/buat-spt/{sid}/daftar-hadir/unduh/pdf").status_code, 404)
        halaman = self.klien.get(f"/buat-spt/{sid}").get_data(as_text=True)
        self.assertIn('id="hasil-hadir"', halaman)
        self.assertIn("Unduh Word daftar hadir", halaman)
        # Halaman alat & Arsip
        daftar = self.klien.get("/daftar-hadir").get_data(as_text=True)
        self.assertIn(f"/buat-spt/{sid}/daftar-hadir/unduh/docx", daftar)
        self.assertIn("Daftar Hadir.docx", self.klien.get("/arsip?alat=daftar_hadir").get_data(as_text=True))
        # PPTK terakhir jadi pilihan bawaan SPT baru; ?daftar_hadir=1 mencentang
        baru = self.klien.get("/buat-spt/baru?daftar_hadir=1").get_data(as_text=True)
        self.assertRegex(baru, rf'<option value="{self.pptk}" selected>')
        self.assertRegex(baru, r'name="daftar_hadir" value="1"[^>]*\n?\s*checked')
        # Buat ulang tanpa centang: berkas daftar hadir hilang
        self.buat(url=f"/buat-spt/{sid}/proses", pptk_id=str(self.pptk))
        self.assertEqual(self.hadir(sid)[0::2], (0, None))
        self.assertFalse((folder / "800-1-SPT-2026 - Daftar Hadir.docx").exists())
        self.assertIn(f"/buat-spt/{sid}?daftar_hadir=1#keluaran", self.klien.get("/daftar-hadir").get_data(as_text=True))

    def test_wajib_pptk(self):
        r = self.klien.post("/buat-spt/proses", data={"csrf_token": self.token("/buat-spt/baru"),
                                                      **self.data(daftar_hadir="1", pptk_id="")})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Pilih pejabat pelaksana teknis untuk daftar hadir.", r.get_data(as_text=True))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM spt_buat")[0][0], 0)
        # Tanpa daftar hadir, PPTK tidak wajib
        self.buat(pptk_id="")

    def test_pdf_daftar_hadir(self):
        def palsu(daftar, folder, saat_progres=None):
            for d in daftar:
                (Path(folder) / f"{Path(d).stem}.pdf").write_bytes(b"%PDF-1.4 palsu")
            return pdf.HasilKonversi("palsu", None)
        with mock.patch.object(pdf, "konversi_ke_pdf", palsu):
            sid = self.buat(daftar_hadir="1", pptk_id=str(self.pptk), format="pdf")
        self.assertEqual(self.hadir(sid)[2:], (None, "800-1-SPT-2026 - Daftar Hadir.pdf"))
        r = self.klien.get(f"/buat-spt/{sid}/daftar-hadir/unduh/pdf")
        self.assertEqual(r.status_code, 200)
        r.close()

    def test_milik_pengguna_lain(self):
        jadikan_pengguna_biasa(self.app)     # Admin melihat milik semua
        sid = self.buat(daftar_hadir="1", pptk_id=str(self.pptk))
        self.sql("UPDATE spt_buat SET pengguna_id = 99")
        self.assertEqual(self.klien.get(f"/buat-spt/{sid}/daftar-hadir/unduh/docx").status_code, 404)
        self.assertNotIn("800/1/SPT/2026", self.klien.get("/daftar-hadir").get_data(as_text=True))
        self.assertEqual(self.klien.post(f"/buat-spt/{sid}/daftar-hadir/buka/docx",
                                         data={"csrf_token": self.token("/buat-spt/baru")}).status_code, 404)

    def test_templat_hilang_dibuat_ulang(self):
        # Mis. setelah memulihkan cadangan lama tanpa daftar_hadir.docx: templat dibuat otomatis
        folder = self.folder / "templat"
        folder.mkdir()
        shutil.copy(TEMPLAT, folder / "spt.docx")
        self.app.config["FOLDER_TEMPLAT"] = str(folder)
        sid = self.buat(daftar_hadir="1", pptk_id=str(self.pptk))
        self.assertTrue((folder / "daftar_hadir.docx").is_file())
        self.assertIsNotNone(self.hadir(sid)[2])


class UjiBukaCetakSpt(DasarSpt):
    """Panel Hasil: "Buka dokumen" (salinan read-only; Word bawaan, pilihan Word/PDF bila keduanya ada) + "Cetak dokumen"."""

    def setUp(self):
        super().setUp()
        self.pembuka = mock.patch.object(bw, "buka_berkas").start()
        mock.patch.object(bw, "jadwalkan_hapus").start()
        self.addCleanup(mock.patch.stopall)

    def tambah_pdf(self, sid):
        folder, docx, _ = self.berkas(sid)
        nama = docx.replace(".docx", ".pdf")
        (folder / nama).write_bytes(b"%PDF-1.4 contoh")
        self.sql("UPDATE spt SET nama_pdf = ? WHERE batch_id = (SELECT batch_id FROM spt_buat WHERE id = ?)", nama, sid)

    def buka(self, sid, jenis):
        return self.klien.post(f"/buat-spt/{sid}/buka/{jenis}", data={"csrf_token": self.token(f"/buat-spt/{sid}")})

    def test_hanya_word_tanpa_pilihan(self):
        sid = self.buat()
        html = self.klien.get(f"/buat-spt/{sid}").get_data(as_text=True)
        self.assertIn(f'action="/buat-spt/{sid}/buka/docx"', html)
        self.assertIn("Buka dokumen", html)
        self.assertNotIn("Buka PDF", html)
        self.assertIn("data-tombol-cetak", html)

    def test_word_dan_pdf_ada_pilihan(self):
        sid = self.buat()
        self.tambah_pdf(sid)
        html = self.klien.get(f"/buat-spt/{sid}").get_data(as_text=True)
        self.assertIn(f'action="/buat-spt/{sid}/buka/docx"', html)      # bawaan = Word
        self.assertIn("data-menu", html)
        self.assertIn(f'formaction="/buat-spt/{sid}/buka/pdf"', html)
        self.assertIn("Buka PDF", html)

    def test_buka_salinan_word_dan_pdf(self):
        sid = self.buat()
        self.tambah_pdf(sid)
        folder, docx, pdf_ = self.berkas(sid)
        for jenis, nama in (("docx", docx), ("pdf", pdf_)):
            r = self.buka(sid, jenis)
            self.assertEqual(r.status_code, 302)
            dibuka = Path(self.pembuka.call_args[0][0])
            self.assertEqual(dibuka.name, nama)
            self.assertNotEqual(dibuka.parent.resolve(), folder.resolve())     # salinan, bukan asli
            self.assertTrue(dibuka.parent.name.startswith("spt"))
        self.assertEqual(self.sql("SELECT aksi, lokasi FROM log_proses WHERE aksi LIKE 'Buka%' ORDER BY id"),
                         [("Buka Word", None), ("Buka PDF", None)])

    def test_pdf_tidak_ada_dan_jenis_asing(self):
        sid = self.buat()
        self.buka(sid, "pdf")
        self.pembuka.assert_not_called()
        self.assertIn("Berkas PDF tidak ditemukan", self.klien.get(f"/buat-spt/{sid}").get_data(as_text=True))
        self.assertEqual(self.buka(sid, "exe").status_code, 404)

    def test_milik_lain_dan_mode_server(self):
        jadikan_pengguna_biasa(self.app)     # Admin melihat milik semua
        sid = self.buat()
        self.app.config["IZINKAN_BUKA_FOLDER"] = False
        self.assertEqual(self.buka(sid, "docx").status_code, 404)
        self.assertNotIn("/buka/docx", self.klien.get(f"/buat-spt/{sid}").get_data(as_text=True))
        self.app.config["IZINKAN_BUKA_FOLDER"] = True
        token = self.token(f"/buat-spt/{sid}")
        self.sql("UPDATE spt_buat SET pengguna_id = 99")
        r = self.klien.post(f"/buat-spt/{sid}/buka/docx", data={"csrf_token": token})
        self.assertEqual(r.status_code, 404)
        self.pembuka.assert_not_called()


class UjiCadanganSpt(DasarCadangan):
    def baca(self, folder, sql):
        with closing(sqlite3.connect(folder / "superapp.db")) as d:
            return d.execute(sql).fetchall()

    def test_tabel_baru_ikut(self):
        for tabel in ("spt_buat", "spt_petugas", "spt_penandatangan"):
            self.assertIn(tabel, basisdata.TABEL_UTAMA)
            self.assertIn(tabel, basisdata.LABEL_TABEL)
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d, d:
            d.execute("INSERT INTO spt_petugas (nama, jabatan) VALUES ('Budi', 'Staf')")
            d.execute("INSERT INTO tokoh (nama, sebutan) VALUES ('Wali', 'Walikota Medan')")
        self.siapkan_sandi()
        hasil = self.buat_cadangan(jenis="database")
        tujuan, templat_b, _, _ = self.instance_lain()
        pulihkan.pulihkan(jalur_zip=hasil["jalur"], instance=tujuan, folder_templat=templat_b, sandi=SANDI,
                          konfirmasi=lambda: "PULIHKAN", tampil=lambda b: None)
        self.assertEqual(self.baca(tujuan, "SELECT nama FROM spt_petugas"), [("Budi",)])
        self.assertEqual(self.baca(tujuan, "SELECT sebutan FROM tokoh"), [("Walikota Medan",)])

    def test_cadangan_lama_tanpa_tabel_spt(self):
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d, d:
            for tabel in ("spt_buat", "spt_petugas", "spt_penandatangan"):
                d.execute(f"DROP TABLE {tabel}")
            d.execute("DROP TABLE perangkat")
            d.execute("PRAGMA user_version = 0")      # dari sebelum skema bernomor
            d.execute("ALTER TABLE tokoh DROP COLUMN sebutan")
            d.execute("ALTER TABLE spt_batch DROP COLUMN jenis")
            d.execute("INSERT INTO spt_batch (pengguna_id, nama_berkas_asli, format_keluaran) VALUES (1, 'a.docx', 'word')")
        self.siapkan_sandi()
        hasil = self.buat_cadangan(jenis="database")
        tujuan, templat_b, _, _ = self.instance_lain()
        pulihkan.pulihkan(jalur_zip=hasil["jalur"], instance=tujuan, folder_templat=templat_b, sandi=SANDI,
                          konfirmasi=lambda: "PULIHKAN", tampil=lambda b: None)
        create_app({"TESTING": True, "FOLDER_TEMPLAT": str(templat_b)}, instance_path=str(tujuan))
        self.assertEqual(self.baca(tujuan, "SELECT jenis FROM spt_batch"), [("pecah",)])
        self.assertEqual(self.baca(tujuan, "SELECT COUNT(*) FROM spt_petugas"), [(0,)])


# ====================== Fungsi murni app.js bagian 24 (lewat node) ======================
@unittest.skipUnless(NODE, "node tidak tersedia")
class UjiFungsiPetugasJs(unittest.TestCase):
    def test_pecah_nama_tempel(self):
        js = (AKAR / "app/static/js/app.js").read_text("utf-8")
        kode = re.search(r"/\* <petugas-murni>.*?\*/(.*?)/\* </petugas-murni> \*/", js, re.S).group(1)
        teks_ = "1. Bambang  Hermawan\r\n\n- Azwira Rosa\t198501\n  M. Taufiq Rizal  \n2) Orang Luar\n"
        skrip = kode + f"\nconsole.log(JSON.stringify(pecahNamaTempel({json.dumps(teks_)})));"
        hasil = subprocess.run([NODE, "-e", skrip], capture_output=True, text=True, timeout=30, check=True)
        self.assertEqual(json.loads(hasil.stdout),
                         ["Bambang Hermawan", "Azwira Rosa", "M. Taufiq Rizal", "Orang Luar"])

    def test_pabrik_saran_dipakai_bersama(self):
        js = (AKAR / "app/static/js/app.js").read_text("utf-8")
        self.assertEqual(js.count("function pasangSaranTab("), 1)
        self.assertEqual(js.count("pasangSaranTab({"), 2)      # Tokoh + kolom Nama petugas


if __name__ == "__main__":
    unittest.main()
