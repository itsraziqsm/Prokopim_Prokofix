"""Uji Kata Sambutan (kelompok Protokol, beta): pemeriksaan isi naskah, Word F5 tanpa kop, tata letak PDF (teks tidak keluar
dari batas kertas berkop, paragraf pindah utuh, sama dengan pembagian halaman app.js), alur web, data bersama + penjaga
bentrok, Cari, Arsip, Cadangan. Semua data fiktif.
Jalankan: python -m unittest -v tests.test_kata_sambutan"""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from docx import Document

from app.cadangan import basisdata
from app.modul.arsip_liputan import buka_word as bw
from app.modul.pemecah_spt import pdf
from app.modul.protokol.kata_sambutan import dokumen, naskah
from tests.test_cari_berita import AKAR, DasarWeb
from tests.test_multi_akun import DasarMultiAkun

ALAMAT = "/protokol/kata-sambutan"
KALIMAT = "Hadirin yang saya hormati, kebersihan kota memerlukan kerja sama seluruh warga dan dunia usaha. "


def par(*potongan, rata="penuh"):
    return {"rata": rata, "potongan": [{"t": p} if isinstance(p, str) else p for p in potongan]}


ISI = [par({"t": "SAMBUTAN", "b": 1}, rata="tengah"), par(), par("\tHadirin yang ", {"t": "berbahagia", "i": 1, "u": 1})]


class UjiNaskah(unittest.TestCase):
    def test_urai(self):
        self.assertEqual(naskah.urai(json.dumps([par(), *ISI, par("  "), par()])), ISI)
        self.assertEqual(naskah.urai(""), [])
        kotor = [{"rata": "melayang", "potongan": [{"t": "a\x00\u200b", "b": 0, "x": 9}, {"t": "b\u00a0c\nd"}, {"t": 5}, "teks", None]}, "bukan paragraf",
                 {"potongan": 7}, {"potongan": [{"t": "z", "b": "ya"}]}]
        self.assertEqual(naskah.urai(json.dumps(kotor)), [par("ab c d"), par(), par({"t": "z", "b": 1})])
        for salah in ("{", "{}", '"teks"', "[" * 5000, json.dumps([par()] * (naskah.MAKS_PARAGRAF + 1)),
                      json.dumps([par("x" * (naskah.MAKS_HURUF_NASKAH + 1))])):
            with self.assertRaises(naskah.GalatNaskah):
                naskah.urai(salah)
        self.assertEqual(naskah.urai('[{"potongan": [{"t": "a\\ud800b"}]}]'), [par("ab")])
        self.assertEqual(naskah.teks_polos(ISI), "SAMBUTAN\nHadirin yang berbahagia")
        self.assertEqual(naskah.tinggi_baris(12, "1.5"), 414)


def fungsi_js():
    js = (AKAR / "app/static/js/app.js").read_text(encoding="utf-8")
    return re.search(r"/\* <naskah-murni>.*?\*/(.*?)/\* </naskah-murni> \*/", js, re.S).group(1)


def jalankan_js(ekspresi):
    hasil = subprocess.run(["node", "-e", f"{fungsi_js()}\nconsole.log(JSON.stringify({ekspresi}))"], capture_output=True, text=True, check=True)
    return json.loads(hasil.stdout)


@unittest.skipUnless(shutil.which("node"), "node tidak tersedia")
class UjiJs(unittest.TestCase):
    def halaman(self, *arg):
        return [[(b["p"], b["awal"], b["n"]) for b in h] for h in jalankan_js(f"bagiHalaman({json.dumps(arg[0])}, {arg[1]}, {arg[2]})")]

    def test_bagi_halaman(self):
        self.assertEqual(self.halaman([], 5, 8), [[]])
        self.assertEqual(self.halaman([3, 2], 5, 8), [[(0, 0, 3), (1, 0, 2)]])
        self.assertEqual(self.halaman([3, 3, 5], 5, 8), [[(0, 0, 3)], [(1, 0, 3), (2, 0, 5)]])          # pindah utuh
        self.assertEqual(self.halaman([1, 18, 1], 5, 8), [[(0, 0, 1)], [(1, 0, 8)], [(1, 8, 8)], [(1, 16, 2), (2, 0, 1)]])
        self.assertEqual(self.halaman([7], 5, 8), [[(0, 0, 5)], [(0, 5, 2)]])

    def test_pangkas_sama_dengan_server(self):
        for isi in ([par(), *ISI, par(" ")], [par(" "), par()], ISI):
            self.assertEqual(jalankan_js(f"pangkasNaskah({json.dumps(isi)})"), naskah.urai(json.dumps(isi)))


class UjiDokumen(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="superapp-uji-"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def buat(self, isi, huruf="Times New Roman", ukuran=12, spasi="1.5", lanjutan="polos", nama="n.docx"):
        dokumen.buat_word(self.folder / nama, "Judul", isi, huruf, ukuran, spasi, lanjutan)
        return self.folder / nama

    def test_word(self):
        jalur = self.buat(ISI)
        dok = Document(jalur)
        s = dok.sections[0]
        self.assertEqual((round(s.page_width.cm, 1), round(s.page_height.cm, 1)), naskah.KERTAS)
        self.assertEqual([p.text for p in dok.paragraphs], ["SAMBUTAN", "", "\tHadirin yang berbahagia"])
        self.assertEqual([p.alignment for p in dok.paragraphs], [dokumen._RATA[r] for r in ("tengah", "penuh", "penuh")])
        r = dok.paragraphs[2].runs
        self.assertEqual([(x.bold, x.italic, x.underline) for x in r], [(None, None, None), (None, True, True)])
        self.assertTrue(dok.paragraphs[0].runs[0].bold)
        self.assertEqual((dok.styles["Normal"].font.name, dok.styles["Normal"].font.size.pt), ("Times New Roman", 12))
        with zipfile.ZipFile(jalur) as z:                       # kop tidak pernah ikut
            self.assertFalse([n for n in z.namelist() if n.startswith("word/media")])
            self.assertNotIn("WALI KOTA", "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("word/header")))

    @unittest.skipUnless(pdf.pengonversi_tersedia() and shutil.which("pdftotext"), "LibreOffice/pdftotext tidak tersedia")
    def test_teks_di_dalam_batas(self):
        """Semua kata di dalam area kertas berkop di setiap halaman; paragraf tidak terputus kecuali lebih dari satu halaman."""
        isi = [par(f"\tAWAL{i:02d} " + KALIMAT * (1 + i * 3 % 4) + f"AKHIR{i:02d}") for i in range(12)]
        kasus = {"polos.docx": dict(isi=isi), "berkop.docx": dict(isi=isi, lanjutan="berkop", spasi="1"),
                 "besar.docx": dict(isi=isi, huruf="Arial", ukuran=18, spasi="1.15"),
                 "panjang.docx": dict(isi=[par("AWAL00 pembuka AKHIR00"), par("AWAL01 " + KALIMAT * 40 + "AKHIR01"), par("x" * 500)])}
        jalur = [self.buat(nama=nama, **k) for nama, k in kasus.items()]
        self.assertIsNone(pdf.konversi_ke_pdf(jalur, self.folder).galat)
        for j in jalur:
            with self.subTest(j.stem):
                xml = subprocess.run(["pdftotext", "-bbox", str(j.with_suffix(".pdf")), "-"], capture_output=True, text=True, check=True).stdout
                halaman = re.split(r"<page ", xml)[1:]
                self.assertGreater(len(halaman), 1)
                for i, h in enumerate(halaman):
                    atas = naskah.ATAS_BERKOP if i == 0 or j.stem == "berkop" else naskah.ATAS_POLOS
                    kotak = [[float(v) / 72 * 2.54 for v in m] for m in re.findall(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)"', h)]
                    self.assertTrue(kotak)
                    self.assertGreaterEqual(min(k[0] for k in kotak), naskah.MARGIN_SAMPING - 0.05)
                    self.assertGreaterEqual(min(k[1] for k in kotak), atas - 0.05)
                    self.assertLess(min(k[1] for k in kotak), atas + 0.8)                       # dan mulai tepat di batas atas
                    self.assertLessEqual(max(k[2] for k in kotak), naskah.KERTAS[0] - naskah.MARGIN_SAMPING + 0.15)
                    self.assertLessEqual(max(k[3] for k in kotak), naskah.KERTAS[1] - naskah.MARGIN_BAWAH + 0.05)
                    if j.stem != "panjang":
                        self.assertEqual(re.findall(r"AWAL(\d\d)", h), re.findall(r"AKHIR(\d\d)", h))


# ====================== Web ======================
def formulir(isi=ISI, judul="Sambutan lomba", format="word", **lain):
    return {"judul": judul, "format": format, "isi": isi if isinstance(isi, str) else json.dumps(isi), **naskah.BAWAAN, **lain}


class UjiAlur(DasarWeb):
    def kirim(self, url=f"{ALAMAT}/proses", **ubah):
        return self.klien.post(url, data={"csrf_token": self.token(f"{ALAMAT}/baru"), **formulir(**ubah)})

    def buat(self, **ubah):
        r = self.kirim(**ubah)
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[-2000:])
        return int(re.search(r"/kata-sambutan/(\d+)", r.location).group(1))

    def html(self, url):
        r = self.klien.get(url)
        self.assertEqual(r.status_code, 200, url)
        return r.get_data(as_text=True)

    def test_buat_ulang_duplikat_hapus(self):
        nid = self.buat(ukuran="14", spasi="2", lanjutan="berkop")
        folder = self.instance / "data/kata_sambutan" / str(nid)
        self.assertEqual([f.name for f in folder.iterdir()], ["Sambutan lomba.docx"])
        html = self.html(f"{ALAMAT}/{nid}")
        for teks in ("SAMBUTAN", 'value="14" selected', 'value="2" selected', 'value="berkop" selected', "kop-wali-kota.png"):
            self.assertIn(teks, html)
        self.assertEqual(self.klien.get(f"{ALAMAT}/{nid}/unduh/docx").status_code, 200)
        self.assertEqual(self.klien.get(f"{ALAMAT}/{nid}/unduh/pdf").status_code, 404)
        self.assertEqual(self.kirim(f"{ALAMAT}/{nid}/proses", judul="Nama: baru/2").status_code, 302)
        self.assertEqual(len(list(folder.iterdir())), 1)
        self.assertIn("berbahagia", self.html(f"{ALAMAT}/baru?salin={nid}"))
        for url in ("/cari?q=berbahagia", "/arsip", ALAMAT, f"{ALAMAT}?q=berbahagia"):
            self.assertIn(f"{ALAMAT}/{nid}", self.html(url), url)
        self.assertNotIn(f"{ALAMAT}/{nid}", self.html(f"{ALAMAT}?q=tidakada"))
        self.klien.post(f"{ALAMAT}/hapus", data={"csrf_token": self.token(f"{ALAMAT}/baru"), "naskah": nid})
        self.assertFalse(folder.exists())
        self.assertEqual(self.klien.get(f"{ALAMAT}/{nid}").status_code, 404)

    def test_validasi(self):
        for ubah, pesan in (({"judul": " "}, "Isi nama naskah."), ({"isi": [par(" ")]}, "Isi naskah masih kosong."), ({"isi": "{"}, "tidak terbaca")):
            r = self.kirim(**ubah)
            self.assertEqual(r.status_code, 400)
            self.assertIn(pesan, r.get_data(as_text=True))
        r = self.kirim(judul="", isi=[par('"><script>alert(1)</script>')])                   # isian tetap ada & di-escape
        self.assertNotIn("<script>alert(1)", r.get_data(as_text=True))
        self.assertIn("alert(1)", r.get_data(as_text=True))
        nid = self.buat(huruf="Wingdings", ukuran="999", spasi="9", lanjutan="x", format="y", isi=[par("panjang " * 6000)])
        self.assertIn("Times New Roman", self.html(f"{ALAMAT}/{nid}"))

    def test_pdf_gagal_tetap_word(self):
        with mock.patch.object(pdf, "konversi_ke_pdf", return_value=mock.Mock(galat="Tidak ada pengonversi.")):
            nid = self.buat(format="pdf")
        self.assertIn("Hasil tersedia dalam bentuk Word", self.html(f"{ALAMAT}/{nid}"))
        self.assertEqual(self.klien.get(f"{ALAMAT}/{nid}/unduh/docx").status_code, 200)

    def test_cetak_dan_buka(self):
        nid = self.buat()
        data = {"csrf_token": self.token(f"{ALAMAT}/baru"), **formulir(judul="")}
        self.assertEqual(self.klien.post(f"{ALAMAT}/{nid}/cetak", data=data).status_code, 422)
        with mock.patch.object(bw, "buka_berkas") as buka:
            self.klien.post(f"{ALAMAT}/{nid}/buka/docx", data=data)
        self.assertTrue(buka.call_args[0][0].parent.name.startswith(f"ks{nid}-"))


class UjiBersama(DasarMultiAkun):
    def kirim(self, k, url, **lain):
        return k.post(url, data={"csrf_token": self.token(k, f"{ALAMAT}/baru"), **formulir(**lain)})

    def test_akses_jejak_bentrok(self):
        self.tambah("citra", "dokpim", fitur=["kata_sambutan"])
        self.tambah("eka", "protokol", fitur=["jadwal_kegiatan"])
        citra, eka = self.klien_baru("citra"), self.klien_baru("eka")
        self.assertEqual(self.kirim(self.klien, f"{ALAMAT}/proses").status_code, 302)
        nid = self.db("SELECT id FROM kata_sambutan")[0][0]
        for url in (ALAMAT, f"{ALAMAT}/{nid}", f"{ALAMAT}/{nid}/unduh/docx"):
            self.assertEqual(citra.get(url).status_code, 200, url)
            self.assertEqual(eka.get(url).status_code, 403, url)
        for url in ("/arsip", "/cari?q=berbahagia", "/alat"):
            self.assertIn(ALAMAT, citra.get(url).get_data(as_text=True), url)
            self.assertNotIn(ALAMAT, eka.get(url).get_data(as_text=True), url)
        self.assertEqual(self.kirim(citra, f"{ALAMAT}/{nid}/proses", judul="Versi Citra").status_code, 302)
        self.assertIn("Diubah terakhir oleh Citra", self.klien.get(f"{ALAMAT}/{nid}").get_data(as_text=True))
        r = self.kirim(self.klien, f"{ALAMAT}/{nid}/proses", judul="Versi Admin", versi="2020-01-01 00:00:00")
        self.assertEqual(r.status_code, 409)
        self.assertIn("baru saja diubah oleh Citra", r.get_data(as_text=True))
        self.assertEqual(self.db("SELECT judul FROM kata_sambutan"), [("Versi Citra",)])

    def test_tabel_ikut_cadangan(self):
        self.assertIn("kata_sambutan", basisdata.TABEL_UTAMA)
        self.assertIn("kata_sambutan", basisdata.LABEL_TABEL)


if __name__ == "__main__":
    unittest.main()
