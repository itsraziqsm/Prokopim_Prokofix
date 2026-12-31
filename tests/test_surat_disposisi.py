"""Uji Surat Disposisi (kelompok Protokol, beta): pembagian baris & pemeriksaan muat (server = app.js), Word hanya berisi isi
kolom, letak kata di PDF (tiap kolom di dalam areanya setelah digeser, minimal 2 mm dari garis & judul, bagian tulisan tangan kosong), alur web, data bersama, Cari, Arsip,
Cadangan. Semua data fiktif.
Jalankan: python -m unittest -v tests.test_surat_disposisi"""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from PIL import Image, ImageChops, ImageFilter

from app.cadangan import basisdata
from app.modul.arsip_liputan import buka_word as bw
from app.modul.pemecah_spt import pdf
from app.modul.protokol.surat_disposisi import dokumen, lembar
from tests.test_cari_berita import AKAR, DasarWeb
from tests.test_multi_akun import DasarMultiAkun

ALAMAT = "/protokol/surat-disposisi"
CONTOH = {"indeks": "UM", "kode": "400.14.1.3", "nomor_urut": "1234", "tgl_penyelesaian": "31/12/2026",
          "perihal": "Permohonan kesediaan membuka pameran kerajinan warga di Lapangan Contoh", "asal": "Dinas Contoh Kota Medan",
          "tanggal": "29/12/2026", "nomor": "500.13.3/1234/DISCON/XII/2026", "lampiran": "1 berkas"}


def isian(**ubah):
    return {**dict.fromkeys(lembar.KOLOM, ""), **lembar.BAWAAN, **ubah}


class UjiLembar(unittest.TestCase):
    def test_rapikan(self):
        self.assertEqual(lembar.rapikan("  a \x00 b\nc ", "kode"), "a b c")
        self.assertEqual(lembar.rapikan(" a\r\n b  c \n", "asal"), "a\nb c")
        self.assertEqual(len(lembar.rapikan("x" * 5000, "perihal")), 1000)
        self.assertEqual(lembar.rapikan(None, "kode"), "")

    def test_nomor_panjang_patah_di_garis_miring(self):
        baris = lembar.bagi_baris(CONTOH["nomor"], "nomor", "Arial", 11)
        self.assertEqual("".join(baris), CONTOH["nomor"])
        self.assertGreater(len(baris), 1)
        self.assertTrue(all(b.endswith("/") for b in baris[:-1]), baris)
        self.assertEqual("".join(lembar.bagi_baris("W" * 60, "indeks", "Arial", 14)), "W" * 60)
        self.assertEqual(lembar.bagi_baris("", "kode", "Arial", 11), [])

    def test_tidak_muat(self):
        self.assertEqual(lembar.tidak_muat(isian(**CONTOH)), {})
        galat = lembar.tidak_muat(isian(**{**CONTOH, "nomor": "500.13.3/1234/DISCON/SEKRE/XII/2026"}, ukuran=14))
        self.assertEqual(list(galat), ["nomor"])
        self.assertIn("pakai ukuran huruf", galat["nomor"])
        self.assertTrue(lembar.tidak_muat(isian(perihal="kata " * 200))["perihal"].endswith("Ringkas isinya."))

    def test_nama(self):
        self.assertEqual(lembar.nama(isian(**CONTOH)), "Disposisi 1234 - Dinas Contoh Kota Medan")
        self.assertEqual(lembar.nama(isian(perihal="Undangan")), "Disposisi Undangan")


@unittest.skipUnless(shutil.which("node"), "node tidak tersedia")
class UjiJs(unittest.TestCase):
    def test_sama_dengan_server(self):
        js = (AKAR / "app/static/js/app.js").read_text(encoding="utf-8")
        murni = re.search(r"/\* <disposisi-murni>.*?\*/(.*?)/\* </disposisi-murni> \*/", js, re.S).group(1)
        teks = [*CONTOH.values(), "", "  a  b ", "satu\ndua\n\ntiga", "W" * 90, "a/" * 40, "Café – “rapat” " * 9, "kata " * 150, "x-y/z" * 20]
        kasus = [(t, k, h, u) for t in teks for k in lembar.KOLOM for h in lembar.LEBAR_HURUF for u in (8, 11, 14)]
        kode = (f"{murni}\nvar L = {json.dumps(lembar.data_js())}, K = {json.dumps(kasus)};\nconsole.log(JSON.stringify(K.map(function (x) "
                "{ var h = periksaKolom(x[0], L, x[1], x[2], x[3]); return [h.baris, h.tersedia, h.saran, jarakAtas(L, x[1], h.baris.length, x[3])]; })))")
        berkas = Path(tempfile.mkdtemp(prefix="superapp-uji-"))
        self.addCleanup(shutil.rmtree, berkas, ignore_errors=True)
        (berkas / "u.js").write_text(kode, encoding="utf-8")
        hasil = json.loads(subprocess.run(["node", str(berkas / "u.js")], capture_output=True, text=True, check=True).stdout)
        for (t, k, h, u), (baris, tersedia, saran, atas) in zip(kasus, hasil):
            rapi = "\n".join(" ".join(b.split()) for b in t.strip().split("\n"))
            self.assertEqual(baris, lembar.bagi_baris(rapi, k, h, u), (t, k, h, u))
            self.assertEqual(tersedia, lembar.muat(k, u))
            self.assertAlmostEqual(atas / 72 * 2.54, lembar.jarak_atas(k, len(baris), u), 6)
            galat = lembar.tidak_muat(isian(**{k: rapi}, huruf=h, ukuran=u)).get(k)
            self.assertEqual(bool(galat), len(baris) > tersedia)
            self.assertEqual(saran, int(m.group(1)) if (m := re.search(r"huruf (\d+)", galat or "")) else None)


class UjiDokumen(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="superapp-uji-"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def test_word_hanya_isi(self):
        dokumen.buat_word(self.folder / "a.docx", isian(**{**CONTOH, "lampiran": ""}))
        with zipfile.ZipFile(self.folder / "a.docx") as z:
            xml = z.read("word/document.xml").decode("utf-8")
            self.assertFalse([n for n in z.namelist() if n.startswith("word/media")])
        self.assertEqual(xml.count("<w:framePr "), 8)
        for label in ("LEMBAR", "Perihal", "Asal Surat", "Lampiran", "Diajukan", "<w:tbl>"):
            self.assertNotIn(label, xml)

    @unittest.skipUnless(pdf.pengonversi_tersedia() and shutil.which("pdftotext"), "LibreOffice/pdftotext tidak tersedia")
    def test_letak_di_pdf(self):
        """Tiap kolom diisi sampai penuh: selalu satu halaman, setiap kata di dalam area kolomnya, jumlah baris sesuai hitungan."""
        jalur, isi, (gx, gy) = [], {}, lembar.GESER
        with Image.open(AKAR / "app/static/img/lembar-disposisi.png") as g:
            formulir_kosong = g.convert("L").resize(tuple(round(x * 100) for x in lembar.FORMULIR))      # 100 px/cm
        # Garis & judul kolom dilebarkan AMAN ke segala arah (dikurangi 0,1 mm = ketelitian piksel)
        terlarang = formulir_kosong.point(lambda v: 255 if v < 128 else 0).filter(ImageFilter.MaxFilter(2 * round(lembar.AMAN * 100 - 1) + 1))
        for h in lembar.LEBAR_HURUF:
            for u in (8, 10, 11, 14):
                data = {}
                for i, k in enumerate(lembar.KOLOM):
                    teks = ""                                                  # kata bertanda kolom: K<i>
                    while len(lembar.bagi_baris(f"{teks} K{i}Wjg".strip(), k, h, u)) <= lembar.muat(k, u):
                        teks = f"{teks} K{i}Wjg".strip()
                    data[k] = teks
                j = self.folder / f"{h[:5]}{u}.docx"
                isi[j] = isian(**data, huruf=h, ukuran=u)
                self.assertEqual(lembar.tidak_muat(isi[j]), {})
                dokumen.buat_word(j, isi[j])
                jalur.append(j)
        self.assertIsNone(pdf.konversi_ke_pdf(jalur, self.folder).galat)
        for j in jalur:
            with self.subTest(j.stem):
                xml = subprocess.run(["pdftotext", "-bbox", str(j.with_suffix(".pdf")), "-"], capture_output=True, text=True, check=True).stdout
                self.assertEqual(xml.count("<page "), 1)
                kata = [([float(v) / 72 * 2.54 for v in m[:4]], m[4]) for m in
                        re.findall(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)<', xml)]
                for i, k in enumerate(lembar.KOLOM):
                    kiri, atas, lebar, tinggi = lembar.area(k)
                    kiri, atas = kiri + gx, atas + gy
                    n = len(lembar.bagi_baris(isi[j][k], k, isi[j]["huruf"], isi[j]["ukuran"]))
                    awal = atas + lembar.jarak_atas(k, n, isi[j]["ukuran"])
                    milik = [c for c, t in kata if t.startswith(f"K{i}")]
                    self.assertEqual(len(milik), len(isi[j][k].split()), k)
                    self.assertGreaterEqual(min(c[0] for c in milik), kiri - 0.03, k)
                    self.assertLessEqual(max(c[2] for c in milik), kiri + lebar + 0.05, k)
                    self.assertGreaterEqual(min(c[1] for c in milik), awal - 0.05, k)
                    self.assertLess(min(c[1] for c in milik), awal + 0.15, k)
                    self.assertLessEqual(max(c[3] for c in milik), atas + tinggi + 0.08, k)
                    self.assertEqual(len({round(c[1], 1) for c in milik}), n, k)
                subprocess.run(["pdftoppm", "-r", "254", "-gray", "-singlefile", str(j.with_suffix(".pdf")), str(j.with_suffix(""))], check=True)
                with Image.open(j.with_suffix(".pgm")) as g:
                    tinta = ImageChops.offset(g.convert("L").point(lambda v: 255 if v < 128 else 0), -round(gx * 100), -round(gy * 100))
                sentuh = ImageChops.multiply(tinta.crop((0, 0, *terlarang.size)), terlarang).getbbox()
                self.assertIsNone(sentuh, f"teks < 2 mm dari garis/judul di {sentuh}")

    @unittest.skipUnless(pdf.pengonversi_tersedia() and shutil.which("pdftoppm"), "LibreOffice/pdftoppm tidak tersedia")
    def test_tengah_kotak_dan_rata_kiri(self):
        """Isi pendek: tepat di tengah kotak (mendatar & tegak); asal surat & perihal mulai di tepi kirinya."""
        teks = {**dict.fromkeys(lembar.KOLOM, "HOH"), "perihal": "Isi"}
        dokumen.buat_word(self.folder / "t.docx", isian(**teks))
        self.assertIsNone(pdf.konversi_ke_pdf([self.folder / "t.docx"], self.folder).galat)
        subprocess.run(["pdftoppm", "-r", "254", "-gray", "-singlefile", str(self.folder / "t.pdf"), str(self.folder / "t")], check=True)
        with Image.open(self.folder / "t.pgm") as g:
            tinta = g.convert("L").point(lambda v: 255 if v < 128 else 0)
        for k, (_l, kiri, kanan, (ga, gb, *_), *_r) in lembar.KOLOM.items():
            x0, x1, y0, y1 = (round((v / lembar.SKALA + g) * 100) for v, g in zip((kiri, kanan, ga, gb), (lembar.GESER[0],) * 2 + (lembar.GESER[1],) * 2))
            a, b, c, d = tinta.crop((x0, y0, x1, y1)).getbbox()
            if k in lembar.RATA_KIRI:
                tepi = (lembar.RATA_KIRI[k] - kiri) / lembar.SKALA * 100
                self.assertTrue(tepi - 1 <= a <= tepi + 5, (k, a, tepi))
            else:
                self.assertAlmostEqual((a + c) / 2, (x1 - x0) / 2, delta=2, msg=k)       # 0,2 mm
                self.assertAlmostEqual((b + d) / 2, (y1 - y0) / 2, delta=3, msg=k)


# ====================== Web ======================
def formulir(**ubah):
    return {**CONTOH, "huruf": "Arial", "ukuran": "11", "format": "word", **ubah}


class UjiAlur(DasarWeb):
    def kirim(self, url=f"{ALAMAT}/proses", **ubah):
        return self.klien.post(url, data={"csrf_token": self.token(f"{ALAMAT}/baru"), **formulir(**ubah)})

    def buat(self, **ubah):
        r = self.kirim(**ubah)
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[-2000:])
        return int(re.search(r"/surat-disposisi/(\d+)", r.location).group(1))

    def html(self, url):
        r = self.klien.get(url)
        self.assertEqual(r.status_code, 200, url)
        return r.get_data(as_text=True)

    def test_buat_ulang_duplikat_hapus(self):
        did = self.buat(ukuran="10", huruf="Times New Roman", asal="Dinas Contoh\nKota Medan")
        folder = self.instance / "data/surat_disposisi" / str(did)
        self.assertEqual([f.name for f in folder.iterdir()], ["Disposisi 1234 - Dinas Contoh Kota Medan.docx"])
        html = self.html(f"{ALAMAT}/{did}")
        for teks in ("lembar-disposisi.png", 'value="400.14.1.3"', 'value="10" selected', "Dinas Contoh\nKota Medan</textarea>"):
            self.assertIn(teks, html)
        self.assertEqual(self.klien.get(f"{ALAMAT}/{did}/unduh/docx").status_code, 200)
        self.assertEqual(self.klien.get(f"{ALAMAT}/{did}/unduh/pdf").status_code, 404)
        self.assertEqual(self.kirim(f"{ALAMAT}/{did}/proses", nomor_urut="12/34").status_code, 302)
        self.assertEqual(len(list(folder.iterdir())), 1)
        self.assertIn("pameran kerajinan", self.html(f"{ALAMAT}/baru?salin={did}"))
        for url in ("/cari?q=kerajinan", "/cari?q=DISCON", "/arsip", ALAMAT, f"{ALAMAT}?q=discon"):
            self.assertIn(f"{ALAMAT}/{did}", self.html(url), url)
        self.assertNotIn(f"{ALAMAT}/{did}", self.html(f"{ALAMAT}?q=tidakada"))
        self.klien.post(f"{ALAMAT}/hapus", data={"csrf_token": self.token(f"{ALAMAT}/baru"), "disposisi": did})
        self.assertFalse(folder.exists())
        self.assertEqual(self.klien.get(f"{ALAMAT}/{did}").status_code, 404)

    def test_validasi(self):
        for ubah, pesan in (({"perihal": " "}, "Isi perihal."), ({"perihal": "kata " * 190}, "Tidak muat: perlu"), ({"kode": "4" * 90}, "Tidak muat: perlu")):
            r = self.kirim(**ubah)
            self.assertEqual(r.status_code, 400)
            self.assertIn(pesan, r.get_data(as_text=True))
        r = self.kirim(perihal='</textarea><script>alert(1)</script>', kode="4" * 90)
        self.assertNotIn("<script>alert(1)", r.get_data(as_text=True))
        did = self.buat(huruf="Wingdings", ukuran="999", format="y", **{k: "" for k in CONTOH if k != "perihal"})     # selain perihal boleh kosong
        self.assertIn('value="11" selected', self.html(f"{ALAMAT}/{did}"))

    def test_pdf_gagal_tetap_word(self):
        with mock.patch.object(pdf, "konversi_ke_pdf", return_value=mock.Mock(galat="Tidak ada pengonversi.")):
            did = self.buat(format="pdf")
        self.assertIn("Hasil tersedia dalam bentuk Word", self.html(f"{ALAMAT}/{did}"))

    def test_cetak_dan_buka(self):
        did = self.buat()
        data = {"csrf_token": self.token(f"{ALAMAT}/baru"), **formulir(perihal="")}
        self.assertEqual(self.klien.post(f"{ALAMAT}/{did}/cetak", data=data).status_code, 422)
        with mock.patch.object(bw, "buka_berkas") as buka:
            self.klien.post(f"{ALAMAT}/{did}/buka/docx", data=data)
        self.assertTrue(buka.call_args[0][0].parent.name.startswith(f"sd{did}-"))


class UjiBersama(DasarMultiAkun):
    def kirim(self, k, url, **lain):
        return k.post(url, data={"csrf_token": self.token(k, f"{ALAMAT}/baru"), **formulir(**lain)})

    def test_akses_jejak_bentrok(self):
        self.tambah("citra", "dokpim", fitur=["surat_disposisi"])
        self.tambah("eka", "protokol", fitur=["kata_sambutan"])
        citra, eka = self.klien_baru("citra"), self.klien_baru("eka")
        self.assertEqual(self.kirim(self.klien, f"{ALAMAT}/proses").status_code, 302)
        did = self.db("SELECT id FROM surat_disposisi")[0][0]
        for url in (ALAMAT, f"{ALAMAT}/{did}", f"{ALAMAT}/{did}/unduh/docx"):
            self.assertEqual(citra.get(url).status_code, 200, url)
            self.assertEqual(eka.get(url).status_code, 403, url)
        for url in ("/arsip", "/cari?q=kerajinan", "/alat"):
            self.assertIn(ALAMAT, citra.get(url).get_data(as_text=True), url)
            self.assertNotIn(ALAMAT, eka.get(url).get_data(as_text=True), url)
        self.assertEqual(self.kirim(citra, f"{ALAMAT}/{did}/proses", kode="Versi Citra").status_code, 302)
        self.assertIn("Diubah terakhir oleh Citra", self.klien.get(f"{ALAMAT}/{did}").get_data(as_text=True))
        r = self.kirim(self.klien, f"{ALAMAT}/{did}/proses", kode="Versi Admin", versi="2020-01-01 00:00:00")
        self.assertEqual(r.status_code, 409)
        self.assertIn("baru saja diubah oleh Citra", r.get_data(as_text=True))
        self.assertEqual(self.db("SELECT kode FROM surat_disposisi"), [("Versi Citra",)])

    def test_tabel_ikut_cadangan(self):
        self.assertIn("surat_disposisi", basisdata.TABEL_UTAMA)
        self.assertIn("surat_disposisi", basisdata.LABEL_TABEL)


if __name__ == "__main__":
    unittest.main()
