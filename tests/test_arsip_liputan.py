"""Uji modul Arsip Liputan. Jalankan: python -m unittest -v"""
import io
import re
import shutil
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from docx import Document
from docx.shared import Pt
from PIL import Image
from werkzeug.test import EnvironBuilder

from app import create_app
from app.modul.arsip_liputan import ekspor
from app.modul.arsip_liputan.foto import BATAS_OLAH, GalatFoto, olah_foto
from app.modul.arsip_liputan.kelengkapan import daftar_kelengkapan
from app.modul.arsip_liputan.teks import nama_ekspor, paragraf_berita
from tests import fixture_liputan as fl
from tests import fixture_spt as fx

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class UjiTeks(unittest.TestCase):
    def test_normalisasi_berita(self):
        self.assertEqual(paragraf_berita(fl.ISI_CONTOH), [
            "Wali Kota Medan, Rico Tri Putra Bayu Waas, mengikuti Zoom Meeting bersama Kementerian Dalam Negeri dari Rumah Dinas.",
            "“Kita harus bergerak cepat dan terukur,” ujar Wali Kota.",
            "Rapat diikuti seluruh perangkat daerah.",
        ])
        self.assertEqual(paragraf_berita(""), [])
        self.assertEqual(paragraf_berita("a\r\nb\rc"), ["a", "b", "c"])

    def test_nama_ekspor(self):
        self.assertEqual(nama_ekspor("2026-10-13", "Wali", "Zoom Meeting"), "13 Oktober Wali - Zoom Meeting")
        self.assertEqual(nama_ekspor("2026-10-13", "", "Zoom Meeting"), "13 Oktober - Zoom Meeting")
        self.assertEqual(nama_ekspor("2026-03-05", "Wakil", "", "Rapat"), "5 Maret Wakil - Rapat")
        self.assertEqual(nama_ekspor("2026-10-13", "Wali", 'Rapat: "A/B" <C>?'), "13 Oktober Wali - Rapat A-B C")
        self.assertLessEqual(len(nama_ekspor("2026-10-13", "Wali", "x" * 300)), 100)


class UjiKelengkapan(unittest.TestCase):
    def status(self, *a, **k):
        return {b["kunci"]: b["lengkap"] for b in daftar_kelengkapan(*a, **k)}

    def test_kosong_semua_belum_kecuali_tanggal(self):
        hasil = self.status({"tanggal": "2026-10-13", "status": "draf"})
        self.assertTrue(hasil["tanggal"])
        self.assertFalse(any(v for k, v in hasil.items() if k != "tanggal"))

    def test_lengkap(self):
        foto = [{"keterangan": "a", "sumber": "IG"}, {"keterangan": "b", "sumber": "Web"}]
        hasil = self.status({"tanggal": "2026-10-13", "judul": "J", "isi": "x", "kegiatan": "Rapat",
                             "spt_id": 3, "status": "final",
                             "tautan_sumber": "https://contoh.go.id/berita/1"}, foto, ada_ekspor=True)
        self.assertTrue(all(hasil.values()), hasil)

    def test_keterangan_sebagian_dan_isi_hanya_spasi(self):
        foto = [{"keterangan": "a", "sumber": ""}, {"keterangan": " ", "sumber": ""}]
        daftar = daftar_kelengkapan({"tanggal": "2026-10-13", "judul": "J", "isi": " \n\u00a0\n"}, foto)
        butir = {b["kunci"]: b for b in daftar}
        self.assertFalse(butir["isi"]["lengkap"])
        self.assertFalse(butir["keterangan"]["lengkap"])
        self.assertEqual(butir["keterangan"]["detail"], "1 dari 2 foto")
        self.assertTrue(butir["foto"]["lengkap"])

    def test_tujuan_klik_ke_isian_foto_kosong_pertama(self):
        foto = [{"id": 7, "keterangan": "a", "sumber": ""}, {"id": 9, "keterangan": "", "sumber": ""}]
        butir = {b["kunci"]: b for b in daftar_kelengkapan({"tanggal": "2026-10-13"}, foto)}
        self.assertEqual(butir["keterangan"]["target"], "ket-9")
        self.assertEqual(butir["sumber"]["target"], "sum-7")
        foto_butir = next(b for b in daftar_kelengkapan({}) if b["kunci"] == "foto")
        self.assertEqual(foto_butir["target"], "bagian-foto")

    def test_urutan_mengikuti_formulir(self):
        daftar = daftar_kelengkapan({})
        self.assertEqual([b["kunci"] for b in daftar if b["wajib"]], ["tanggal", "kegiatan", "judul", "isi", "foto"])
        self.assertEqual([b["kunci"] for b in daftar if not b["wajib"]],
                         ["status", "spt", "tautan", "keterangan", "sumber", "word"])

    def test_word_perlu_dibuat_ulang(self):
        hasil = daftar_kelengkapan({"tanggal": "2026-10-13"}, ada_ekspor=True, perlu_ekspor_ulang=True)
        word = next(b for b in hasil if b["kunci"] == "word")
        self.assertFalse(word["lengkap"])
        self.assertEqual(word["detail"], "perlu dibuat ulang")

    def test_wajib_dan_pelengkap(self):
        wajib = {b["kunci"] for b in daftar_kelengkapan({}) if b["wajib"]}
        self.assertEqual(wajib, {"tanggal", "judul", "isi", "foto", "kegiatan"})


class UjiFoto(unittest.TestCase):
    def test_jpg_png_kecil_tidak_diubah(self):
        for fmt, akhiran in (("JPEG", ".jpg"), ("PNG", ".png")):
            data = fl.foto(800, 600, fmt)
            hasil = olah_foto(data)
            self.assertFalse(hasil.diolah)
            self.assertEqual(hasil.data, data)
            self.assertEqual(hasil.akhiran, akhiran)

    def test_foto_besar_dikompres(self):
        data = fl.foto(2400, 1800, derau=True)
        self.assertGreater(len(data), BATAS_OLAH)
        hasil = olah_foto(data)
        self.assertTrue(hasil.diolah)
        self.assertLessEqual(len(hasil.data), BATAS_OLAH)
        self.assertLessEqual(max(hasil.lebar, hasil.tinggi), 1920)
        self.assertEqual(Image.open(io.BytesIO(hasil.data)).format, "JPEG")

    def test_webp_dikonversi(self):
        hasil = olah_foto(fl.foto(500, 500, "WEBP"))
        self.assertTrue(hasil.diolah)
        self.assertIn(Image.open(io.BytesIO(hasil.data)).format, ("JPEG", "PNG"))

    def test_rgba_jadi_rgb(self):
        data = fl.foto(500, 500, "WEBP", mode="RGBA")
        with Image.open(io.BytesIO(data)) as asli:
            self.assertEqual(asli.mode, "RGBA")
        with Image.open(io.BytesIO(olah_foto(data).data)) as hasil:
            self.assertEqual(hasil.mode, "RGB")

    def test_exif_orientasi_diterapkan(self):
        hasil = olah_foto(fl.foto(1200, 900, exif_orientasi=6))   # 6 = putar 90 derajat
        self.assertTrue(hasil.diolah)
        self.assertEqual((hasil.lebar, hasil.tinggi), (900, 1200))

    def test_bukan_gambar_ditolak(self):
        with self.assertRaises(GalatFoto):
            olah_foto(b"bukan gambar sama sekali")
        with self.assertRaises(GalatFoto):
            olah_foto(b"%PDF-1.4 palsu")

    def test_terlalu_besar_ditolak(self):
        with self.assertRaisesRegex(GalatFoto, "15 MB"):
            olah_foto(b"0" * (15 * 1024 * 1024 + 1))


class UjiLembar(unittest.TestCase):
    def f(self, n, baru=()):
        return [{"id": i, "lembar_baru": i in baru} for i in range(1, n + 1)]

    def test_tujuh_foto_tiga_per_lembar(self):
        lembar = ekspor.bagi_lembar(self.f(7), 3)
        self.assertEqual([len(l) for l in lembar], [3, 3, 1])

    def test_mulai_lembar_baru_memecah(self):
        lembar = ekspor.bagi_lembar(self.f(7, baru={3, 6}), 3)
        self.assertEqual([[x["id"] for x in l] for l in lembar], [[1, 2], [3, 4, 5], [6, 7]])

    def test_tidak_pernah_lebih_dari_tiga(self):
        for per in (1, 2, 3, 5, 0, None, "x"):
            for l in ekspor.bagi_lembar(self.f(10), per):
                self.assertLessEqual(len(l), 3)
        self.assertEqual(len(ekspor.bagi_lembar(self.f(4), 1)), 4)

    def test_potongan_isi_tengah(self):
        self.assertEqual(ekspor.potongan_isi(1500, 1000), (0, 0, 0, 0))
        self.assertEqual(ekspor.potongan_isi(3000, 1000), (25000, 0, 25000, 0))     # 3:1 -> sisakan 50% lebar
        self.assertEqual(ekspor.potongan_isi(1000, 1500), (0, 27778, 0, 27778))    # tegak -> potong atas/bawah
        self.assertEqual(ekspor.potongan_isi(0, 0), (0, 0, 0, 0))


class UjiDokumen(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def foto_siap(self, daftar):
        hasil = []
        for i, (nama, data) in enumerate(daftar):
            f = olah_foto(data)
            jalur = self.folder / f"{i}{f.akhiran}"
            jalur.write_bytes(f.data)
            hasil.append({"jalur": jalur, "lebar": f.lebar, "tinggi": f.tinggi, "keterangan": f"Foto {nama}",
                          "sumber": "Instagram @akun" if i % 2 else "", "lembar_baru": False})
        return hasil

    def test_word_valid_f4_gaya_dan_media(self):
        foto = self.foto_siap(fl.tujuh_foto())
        tujuan = self.folder / "hasil.docx"
        info = ekspor.buat_dokumen({"judul": "Judul Berita", "isi": fl.ISI_CONTOH, "foto_per_lembar": 3}, foto, tujuan)
        self.assertEqual(info["lembar"], 3)
        doc = Document(str(tujuan))
        # Bagian berita: F4, margin 1440; bagian foto: F4, margin atas/bawah 1 cm
        self.assertEqual(len(doc.sections), 2)
        for seksi in doc.sections:
            self.assertEqual((seksi.page_width.twips, seksi.page_height.twips), (11907, 18711))
            self.assertEqual((seksi.left_margin.twips, seksi.right_margin.twips), (1440, 1440))
        self.assertEqual((doc.sections[0].top_margin.twips, doc.sections[0].bottom_margin.twips), (1440, 1440))
        self.assertEqual((doc.sections[1].top_margin.twips, doc.sections[1].bottom_margin.twips), (567, 567))
        self.assertEqual(doc.paragraphs[0].style.name, "Title")
        self.assertEqual(doc.paragraphs[0].text, "Judul Berita")
        self.assertEqual(doc.paragraphs[1].text, "")   # satu "enter" antara judul dan isi
        self.assertEqual(doc.paragraphs[2].text, "Medan (\t\t\t)")   # seperti dokumen yang disetujui
        self.assertEqual([p.text for p in doc.paragraphs[3:6]], paragraf_berita(fl.ISI_CONTOH))
        self.assertTrue(all(p.style.name == "Normal" for p in doc.paragraphs[1:6]))
        # Format penulisan: judul 20 pt, isi 14 pt (run dan tanda paragraf)
        self.assertEqual(doc.paragraphs[0].runs[0].font.size, Pt(20))
        for p in doc.paragraphs[3:6]:
            self.assertEqual(p.runs[0].font.size, Pt(14))
            self.assertEqual(p._p.find(f"{W}pPr/{W}rPr/{W}sz").get(f"{W}val"), "28")
        self.assertEqual(len(doc.tables), 3)
        with zipfile.ZipFile(tujuan) as z:
            media = [n for n in z.namelist() if n.startswith("word/media/")]
            xml = z.read("word/document.xml").decode()
        self.assertEqual(len(media), 7)
        # Keterangan & sumber foto TIDAK dicetak
        self.assertNotIn("Foto lanskap", xml)
        self.assertNotIn("Sumber:", xml)
        self.assertTrue(all(tr.find(f"{W}trPr/{W}cantSplit") is not None for tr in doc.element.body.iter(f"{W}tr")))

    def test_foto_di_word_dikecilkan_seukuran_cetak(self):
        """Foto di Word = JPEG ±1200 px untuk bagian yang tampil; foto asli di folder tidak berubah."""
        import hashlib
        from PIL import Image
        foto = self.foto_siap([("besar.jpg", fl.foto(2400, 1600, derau=True))])
        asli = foto[0]["jalur"].read_bytes()
        sidik = hashlib.sha256(asli).hexdigest()
        tujuan = self.folder / "kecil.docx"
        ekspor.buat_dokumen({"judul": "J", "isi": "Isi", "foto_per_lembar": 3}, foto, tujuan)
        self.assertEqual(hashlib.sha256(foto[0]["jalur"].read_bytes()).hexdigest(), sidik)
        with zipfile.ZipFile(tujuan) as z:
            media = [n for n in z.namelist() if n.startswith("word/media/")]
            self.assertEqual(len(media), 1)
            data = z.read(media[0])
        self.assertTrue(media[0].endswith((".jpg", ".jpeg")))
        self.assertLess(len(data), len(asli))
        with Image.open(io.BytesIO(data)) as g:
            self.assertEqual(g.size, (ekspor.SISI_WORD_PX, ekspor.SISI_WORD_PX * 2 // 3))

    def test_foto_word_skala_dari_bagian_tampil(self):
        """Foto sangat lebar dipotong ke 3:2: yang dihitung tinggi x 1,5, bukan lebar total."""
        from PIL import Image
        jalur = self.folder / "panorama.jpg"
        jalur.write_bytes(fl.foto(4000, 1000, derau=True))
        hasil = ekspor.foto_untuk_word(jalur)
        with Image.open(hasil) as g:
            self.assertEqual(g.size, (3200, 800))     # bagian tampil 1500 px -> 1200 px

    def test_foto_word_pakai_asli_bila_tidak_lebih_kecil_atau_rusak(self):
        jalur = self.folder / "polos.png"
        jalur.write_bytes(fl.foto(300, 200, format_="PNG"))
        self.assertEqual(ekspor.foto_untuk_word(jalur), str(jalur))
        rusak = self.folder / "rusak.jpg"
        rusak.write_bytes(b"bukan gambar")
        self.assertEqual(ekspor.foto_untuk_word(rusak), str(rusak))

    def test_lembar_baru_tanpa_page_break_manual(self):
        """Regresi halaman kosong di Microsoft Word: lembar pertama mulai lewat section break, lembar berikutnya
        lewat 'Page break before' di baris pertama tabel — bukan page break manual di paragraf terpisah."""
        foto = self.foto_siap(fl.tujuh_foto()[:5])
        tujuan = self.folder / "lima.docx"
        ekspor.buat_dokumen({"judul": "J", "isi": "Isi", "foto_per_lembar": 3}, foto, tujuan)
        body = Document(str(tujuan)).element.body
        self.assertFalse(any(b.get(f"{W}type") == "page" for b in body.iter(f"{W}br")))
        tabel = body.findall(f"{W}tbl")
        self.assertEqual(len(tabel), 2)
        pbb = [t.find(f"{W}tr/{W}tc/{W}p/{W}pPr/{W}pageBreakBefore") is not None for t in tabel]
        self.assertEqual(pbb, [False, True])
        # Tinggi tabel per halaman muat di area bagian foto (33 - 2 x 1 cm) dengan sisa untuk paragraf penutup
        for t in tabel:
            tinggi = sum(int(h.get(f"{W}val")) for h in t.iter(f"{W}trHeight")) / 567
            self.assertLessEqual(tinggi, 31.0 - 1.0)

    def test_foto_seragam_garis_potong_di_tepi(self):
        """Foto 14,25 x 9,5 cm berimpit atas-bawah; hanya garis potong putus-putus di tepi foto (tanpa kotak lurus,
        tanpa jarak sel), foto berproporsi beda dipotong tengah lewat a:srcRect."""
        emu_cm, twip_cm = 360000, 567
        foto = self.foto_siap(fl.tujuh_foto()[:3])
        tujuan = self.folder / "garis.docx"
        ekspor.buat_dokumen({"judul": "J", "isi": "Isi", "foto_per_lembar": 3}, foto, tujuan)
        body = Document(str(tujuan)).element.body
        tabel = body.find(f"{W}tbl")
        self.assertIsNotNone(tabel.find(f"{W}tblPr/{W}tblCellMar"))
        semua = tabel.findall(f"{W}tr")
        # foto, jeda 0,5 cm tanpa garis, foto, jeda, foto
        self.assertEqual(len(semua), 5)
        for tr in semua[1::2]:
            self.assertAlmostEqual(int(tr.find(f"{W}trPr/{W}trHeight").get(f"{W}val")) / twip_cm, 0.5, delta=0.01)
            self.assertIsNone(tr.find(f".//{W}drawing"))
            self.assertTrue(all(b.get(f"{W}val") == "nil" for b in tr.find(f"{W}tc/{W}tcPr/{W}tcBorders")))
        baris = semua[0::2]
        for tr in baris:
            tinggi = int(tr.find(f"{W}trPr/{W}trHeight").get(f"{W}val")) / twip_cm
            self.assertAlmostEqual(tinggi, 9.6, delta=0.01)
            sel = tr.find(f"{W}tc")
            self.assertIsNone(sel.find(f"{W}tbl"), "tanpa tabel dalam")
            self.assertTrue(all(b.get(f"{W}val") == "dashed" for b in sel.find(f"{W}tcPr/{W}tcBorders")))
            self.assertTrue(all(m.get(f"{W}w") == "0" for m in sel.find(f"{W}tcPr/{W}tcMar")))
            inline = sel.find(".//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}inline")
            self.assertEqual([inline.get(k) for k in ("distT", "distB", "distL", "distR")], ["0"] * 4)
            ext = inline.find("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent")
            self.assertAlmostEqual(int(ext.get("cx")) / emu_cm, 14.25, places=2)
            self.assertAlmostEqual(int(ext.get("cy")) / emu_cm, 9.5, places=2)
        self.assertFalse(any(b.get(f"{W}val") == "single" for b in body.iter(f"{W}top")))
        # foto 1 (lanskap 4:3) & 2 (potret) dipotong atas/bawah; berkas foto tidak diubah
        rect = body.findall(".//{http://schemas.openxmlformats.org/drawingml/2006/main}srcRect")
        self.assertEqual(len(rect), 3)
        self.assertTrue(all(r.get("t") and r.get("b") and not r.get("l") for r in rect))


    def test_tanpa_foto_hanya_berita(self):
        tujuan = self.folder / "berita.docx"
        info = ekspor.buat_dokumen({"judul": "J", "isi": "Satu\nDua"}, [], tujuan)
        doc = Document(str(tujuan))
        self.assertEqual((info["lembar"], len(doc.tables), [p.text for p in doc.paragraphs]), (0, 0, ["J", "", "Medan (\t\t\t)", "Satu", "Dua"]))

    def test_gambar_contoh_templat_tidak_ikut(self):
        # Templat dengan gambar contoh: gambar & relasinya harus dibuang
        templat = self.folder / "berita.docx"
        doc = ekspor.templat_sementara()
        doc.add_paragraph("Judul contoh", style="Title")
        gambar = self.folder / "contoh.png"
        gambar.write_bytes(fl.foto(1500, 1000, "PNG"))
        doc.add_picture(str(gambar))
        doc.save(str(templat))
        asli = ekspor.JALUR_TEMPLAT
        ekspor.JALUR_TEMPLAT = templat
        try:
            tujuan = self.folder / "hasil.docx"
            info = ekspor.buat_dokumen({"judul": "Baru", "isi": "Isi"}, [], tujuan)
        finally:
            ekspor.JALUR_TEMPLAT = asli
        self.assertFalse(info["templat_sementara"])
        with zipfile.ZipFile(tujuan) as z:
            self.assertEqual([n for n in z.namelist() if n.startswith("word/media/")], [])
            self.assertNotIn(b"image", z.read("word/_rels/document.xml.rels"))
        self.assertEqual([p.text for p in Document(str(tujuan)).paragraphs], ["Baru", "", "Medan (\t\t\t)", "Isi"])


# ---------- Alur web ----------
class DasarWebLembur(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.app = create_app({"TESTING": True}, instance_path=str(self.folder / "instance"))
        self.klien = self.app.test_client()
        self.klien.post("/siapkan", data={"csrf_token": self.token("/siapkan"), "nama_lengkap": "Budi Santoso",
                                          "nama_pengguna": "budi", "sandi": "rahasia123", "konfirmasi": "rahasia123"})

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def token(self, url, klien=None):
        html = (klien or self.klien).get(url).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def db(self):
        if not hasattr(self, "_db"):
            self._db = sqlite3.connect(self.folder / "instance" / "superapp.db")
            self.addCleanup(self._db.close)
        return self._db

    def buat(self, **ubah):
        data = {"csrf_token": self.token("/liputan/baru"), "tanggal": "2026-10-13", "tokoh": "Wali",
                "kegiatan": "Zoom Meeting", "judul": "Wali Kota Ikuti Zoom Meeting", "isi": fl.ISI_CONTOH,
                "foto_per_lembar": "3", "status": "draf", "spt_id": ""}
        data.update(ubah)
        r = self.klien.post("/liputan/baru", data=data)
        return r, int(r.location.split("/liputan/")[1].split("#")[0]) if r.status_code == 302 else None

    def unggah(self, lid, daftar):
        # Request dibangun manual agar berkas sementara milik alat uji Werkzeug (badan > 500 KB) ikut ditutup
        pembangun = EnvironBuilder(path=f"/liputan/{lid}/foto", method="POST", data={
            "csrf_token": self.token(f"/liputan/{lid}"),
            "foto": [(io.BytesIO(data), nama) for nama, data in daftar]})
        environ = pembangun.get_environ()
        try:
            r = self.klien.open(environ)
            r.close()
        finally:
            environ["wsgi.input"].close()
            pembangun.close()
        return r

    def folder_kegiatan(self, lid):
        """Folder berkas kegiatan: instance/data/liputan/<tahun>/<bulan>/<id> (dari tanggal kegiatan)."""
        tanggal = self.db().execute("SELECT tanggal FROM liputan WHERE id=?", (lid,)).fetchone()[0]
        tahun, bulan = int(tanggal[:4]), int(tanggal[5:7])
        nama_bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
                      "September", "Oktober", "November", "Desember"][bulan - 1]
        return self.folder / "instance" / "data" / "liputan" / str(tahun) / f"{bulan:02d}-{nama_bulan}" / str(lid)

    def ekspor(self, lid, siapkan_foto=True):
        if siapkan_foto and not self.db().execute("SELECT COUNT(*) FROM liputan_foto WHERE liputan_id=?", (lid,)).fetchone()[0]:
            self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        return self.klien.post(f"/liputan/{lid}/ekspor", data={"csrf_token": self.token(f"/liputan/{lid}")})


class UjiWeb(DasarWebLembur):
    def test_word_ditolak_bila_wajib_belum_lengkap(self):
        _, lid = self.buat(kegiatan="")
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertRegex(html, r"data-butuh-wajib[^>]*disabled")
        self.assertRegex(html, r'id="syarat-word"[^>]*data-syarat-word\s*>')   # pesan syarat terlihat
        r = self.ekspor(lid, siapkan_foto=False)
        self.assertIn("#panel-laporan", r.location)
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertIn("Word belum dapat dibuat. Lengkapi dulu: nama kegiatan, foto dokumentasi.", html)
        self.assertIsNone(self.db().execute("SELECT berkas_ekspor FROM liputan").fetchone()[0])
        self.assertFalse((self.folder_kegiatan(lid) / "ekspor").exists())
        # Isian yang dikirim bersama tombol tetap tersimpan walau Word ditolak
        data = {"csrf_token": self.token(f"/liputan/{lid}"), "tanggal": "2026-10-13", "tokoh": "Wali", "kegiatan": "Rapat",
                "judul": "Judul Baru", "isi": "Isi", "foto_per_lembar": "2", "status": "draf", "spt_id": ""}
        self.klien.post(f"/liputan/{lid}/ekspor", data=data)
        self.assertEqual(self.db().execute("SELECT judul, kegiatan FROM liputan").fetchone(), ("Judul Baru", "Rapat"))
        self.assertIsNone(self.db().execute("SELECT berkas_ekspor FROM liputan").fetchone()[0])   # foto masih kurang
        # Setelah lengkap, Word dibuat dan tombol aktif
        self.ekspor(lid)
        self.assertIsNotNone(self.db().execute("SELECT berkas_ekspor FROM liputan").fetchone()[0])
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertNotRegex(html, r"data-butuh-wajib[^>]*disabled")

    def test_alur_lengkap(self):
        r, lid = self.buat()
        self.assertEqual(r.status_code, 302)
        self.unggah(lid, fl.tujuh_foto())
        foto = self.db().execute("SELECT nama_berkas, nama_asli, diolah, urutan FROM liputan_foto ORDER BY urutan").fetchall()
        self.assertEqual(len(foto), 7)
        # Diolah: > 800 KB, WebP (tidak didukung Word), EXIF orientasi. PNG/GIF/JPG kecil tidak disentuh.
        self.assertEqual({f[1] for f in foto if f[2]}, {"besar.jpg", "medsos.webp", "kamera.jpg"})
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{24}\.(jpg|png|gif)", f[0]) for f in foto))
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertIn("Lembar 3", html)
        r = self.ekspor(lid)
        self.assertEqual(r.status_code, 302)
        unduh = self.klien.get(f"/liputan/{lid}/unduh")
        self.addCleanup(unduh.close)
        self.assertIn("13 Oktober Wali - Zoom Meeting.docx", unduh.headers["Content-Disposition"])
        doc = Document(io.BytesIO(unduh.data))
        self.assertEqual(len(doc.tables), 3)
        log = [b[0] for b in self.db().execute("SELECT aksi FROM log_proses WHERE modul='arsip_liputan'")]
        self.assertEqual(log, ["Simpan kegiatan", "Unggah foto", "Ekspor Word"])
        self.assertIn("Arsip Lembur", self.klien.get("/log").get_data(as_text=True))

    def test_tanggal_baru_kosong(self):
        html = self.klien.get("/liputan/baru").get_data(as_text=True)
        self.assertRegex(html, r'id="f-tanggal" name="tanggal" type="date" class="input"\s*value=""')
        self.assertRegex(html, r'data-wadah-spt\s+hidden')            # bawaan: Tanpa SPT, daftar tersembunyi

    def test_pilihan_tanpa_dan_dengan_spt(self):
        sumber = fx.batch_contoh(self.folder / "batch.docx")
        r = self.klien.post("/spt/analisis", content_type="multipart/form-data", data={
            "csrf_token": self.token("/spt"), "format": "word", "berkas": (io.BytesIO(sumber.read_bytes()), "b.docx")})
        r = self.klien.post("/spt/proses", data={"csrf_token": self.token(r.location),
                                                 "token": r.location.rsplit("/", 1)[1], "pilih": ["1"]})
        for _ in range(200):
            if self.klien.get(f"{r.location}/status").get_json()["selesai"]:
                break
        spt_id = self.db().execute("SELECT id FROM spt").fetchone()[0]
        # Tanpa SPT: spt_id yang ikut terkirim diabaikan
        _, lid = self.buat(pakai_spt="tidak", spt_id=str(spt_id))
        self.assertIsNone(self.db().execute("SELECT spt_id FROM liputan WHERE id=?", (lid,)).fetchone()[0])
        # Dengan SPT tetapi belum memilih: ditolak dengan pesan
        r, lid2 = self.buat(pakai_spt="ya", spt_id="")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Pilih SPT dari daftar, atau pilih Tanpa SPT.", r.get_data(as_text=True))
        self.assertRegex(r.get_data(as_text=True), r'data-wadah-spt\s+>')     # daftar tetap terbuka
        # Dengan SPT + pilih: tersimpan, dan halaman membuka daftar SPT
        _, lid3 = self.buat(pakai_spt="ya", spt_id=str(spt_id))
        self.assertEqual(self.db().execute("SELECT spt_id FROM liputan WHERE id=?", (lid3,)).fetchone()[0], spt_id)
        html = self.klien.get(f"/liputan/{lid3}").get_data(as_text=True)
        self.assertRegex(html, r'name="pakai_spt" value="ya"[^>]*checked')

    def test_validasi_form(self):
        r, lid = self.buat(tanggal="", judul="")
        self.assertEqual(r.status_code, 400)
        self.assertIsNone(lid)
        html = r.get_data(as_text=True)
        self.assertIn("Isi tanggal kegiatan", html)
        self.assertIn("Isi judul berita", html)

    def test_unggahan_bukan_gambar_ditolak(self):
        _, lid = self.buat()
        self.unggah(lid, [("palsu.jpg", b"bukan gambar"), ("asli.png", fl.foto(300, 200, "PNG"))])
        self.assertEqual(self.db().execute("SELECT COUNT(*) FROM liputan_foto").fetchone()[0], 1)
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertIn("palsu.jpg", html)

    def test_geser_simpan_hapus_foto(self):
        _, lid = self.buat()
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG")), ("b.png", fl.foto(200, 300, "PNG"))])
        ids = [b[0] for b in self.db().execute("SELECT id FROM liputan_foto ORDER BY urutan")]
        tok = self.token(f"/liputan/{lid}")
        self.klien.post(f"/liputan/{lid}/foto/{ids[1]}/geser", data={"csrf_token": tok, "arah": "naik",
                                                                     f"keterangan_{ids[0]}": "Ket A", f"sumber_{ids[0]}": "IG"})
        urut = [b[0] for b in self.db().execute("SELECT id FROM liputan_foto ORDER BY urutan")]
        self.assertEqual(urut, [ids[1], ids[0]])
        self.assertEqual(self.db().execute("SELECT keterangan, sumber FROM liputan_foto WHERE id=?", (ids[0],)).fetchone(), ("Ket A", "IG"))
        nama = self.db().execute("SELECT nama_berkas FROM liputan_foto WHERE id=?", (ids[0],)).fetchone()[0]
        berkas = self.folder_kegiatan(lid) / "foto" / nama
        self.assertTrue(berkas.exists())
        self.klien.post(f"/liputan/{lid}/foto/{ids[0]}/hapus", data={"csrf_token": tok})
        self.assertFalse(berkas.exists())
        self.assertEqual(self.db().execute("SELECT COUNT(*) FROM liputan_foto").fetchone()[0], 1)

    def test_tampil_foto_wajib_login_dan_jalur_aman(self):
        _, lid = self.buat()
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        fid = self.db().execute("SELECT id FROM liputan_foto").fetchone()[0]
        r = self.klien.get(f"/liputan/{lid}/foto/{fid}")
        self.addCleanup(r.close)
        self.assertEqual(r.status_code, 200)
        self.assertIn("/masuk", self.app.test_client().get(f"/liputan/{lid}/foto/{fid}").location)
        db = self.db()
        db.execute("UPDATE liputan_foto SET nama_berkas = '../../../secret_key'")
        db.commit()
        self.assertEqual(self.klien.get(f"/liputan/{lid}/foto/{fid}").status_code, 404)

    def test_unduhan_di_luar_folder_ditolak(self):
        _, lid = self.buat()
        self.ekspor(lid)
        db = self.db()
        for nama in ("../../../secret_key", "../foto/../../../superapp.db"):
            db.execute("UPDATE liputan SET berkas_ekspor = ?", (nama,))
            db.commit()
            self.assertEqual(self.klien.get(f"/liputan/{lid}/unduh").status_code, 404)
        self.assertEqual(self.klien.get(f"/liputan/{lid}/paket").status_code, 302)

    def test_pencarian_dan_filter(self):
        self.buat(judul="Rapat Posyandu", tanggal="2026-10-04")
        self.buat(judul="Upacara Hari Pahlawan", tokoh="Wakil", tanggal="2025-11-10", status="final")
        self.buat(judul="Zoom Kemendagri", isi="Membahas tata kelola posyandu", tanggal="2026-03-01")
        def judul(url):
            html = self.klien.get(url).get_data(as_text=True)
            return sorted(j for j in ("Rapat Posyandu", "Upacara Hari Pahlawan", "Zoom Kemendagri") if j in html)
        self.assertEqual(judul("/liputan?q=posyandu"), ["Rapat Posyandu", "Zoom Kemendagri"])
        self.assertEqual(judul("/liputan?q=Wakil"), ["Upacara Hari Pahlawan"])
        self.assertEqual(judul("/liputan?tahun=2026"), ["Rapat Posyandu", "Zoom Kemendagri"])
        self.assertEqual(judul("/liputan?tahun=2026&bulan=3"), ["Zoom Kemendagri"])
        self.assertEqual(judul("/liputan?status=final"), ["Upacara Hari Pahlawan"])

    def test_unduh_zip_banyak_kegiatan(self):
        _, a = self.buat()
        _, b = self.buat()                                  # nama Word sama -> folder kedua diberi " (2)"
        _, c = self.buat(kegiatan="Rapat", judul="Rapat Pleno")
        _, tanpa_word = self.buat(kegiatan="Apel", judul="Apel Pagi")
        for lid in (a, b, c):
            self.ekspor(lid)
        html = self.klien.get("/liputan").get_data(as_text=True)
        self.assertIn('action="/liputan/zip"', html)
        self.assertIn("Unduh terpilih (ZIP)", html)
        self.assertRegex(html, rf'value="{tanpa_word}"[^>]*disabled[^>]*belum ada Word')
        r = self.klien.get(f"/liputan/zip?id={a}&id={b}&id={c}&id={tanpa_word}&id={a}&id=x&id=999")
        self.addCleanup(r.close)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Arsip Lembur", r.headers["Content-Disposition"])
        with zipfile.ZipFile(io.BytesIO(r.data)) as arsip:
            nama = sorted(arsip.namelist())
            self.assertIsNone(arsip.testzip())
        self.assertEqual(nama, ["13 Oktober Wali - Rapat/13 Oktober Wali - Rapat.docx",
                                "13 Oktober Wali - Zoom Meeting (2)/13 Oktober Wali - Zoom Meeting.docx",
                                "13 Oktober Wali - Zoom Meeting/13 Oktober Wali - Zoom Meeting.docx"])
        log = self.db().execute("SELECT detail, lokasi FROM log_proses WHERE aksi = 'Unduh ZIP'").fetchone()
        self.assertEqual(log, ("3 kegiatan, 1 dilewati (belum ada Word)", None))

    def test_unduh_zip_tanpa_word_atau_terlalu_banyak(self):
        _, lid = self.buat()
        r = self.klien.get(f"/liputan/zip?id={lid}")
        self.assertEqual(r.status_code, 302)
        self.assertIn("Buat Word di halaman kegiatannya dulu", self.klien.get(r.location).get_data(as_text=True))
        self.assertEqual(self.klien.get("/liputan/zip").status_code, 302)
        from app.modul.arsip_liputan import routes as rute
        r = self.klien.get("/liputan/zip?" + "&".join(f"id={i}" for i in range(1, rute.MAKS_ZIP + 2)))
        self.assertEqual(r.status_code, 302)
        self.assertIn(f"paling banyak {rute.MAKS_ZIP}", self.klien.get("/liputan").get_data(as_text=True))
        self.assertEqual(self.app.test_client().get(f"/liputan/zip?id={lid}").status_code, 302)   # wajib login

    def test_spt_terhubung_dan_paket(self):
        # Buat SPT lewat Pemecah SPT
        sumber = fx.batch_contoh(self.folder / "batch.docx")
        r = self.klien.post("/spt/analisis", content_type="multipart/form-data", data={
            "csrf_token": self.token("/spt"), "format": "word", "berkas": (io.BytesIO(sumber.read_bytes()), "b.docx")})
        lokasi = r.location
        r = self.klien.post("/spt/proses", data={"csrf_token": self.token(lokasi), "token": lokasi.rsplit("/", 1)[1], "pilih": ["1"]})
        for _ in range(200):
            if self.klien.get(f"{r.location}/status").get_json()["selesai"]:
                break
        spt_id, nomor = self.db().execute("SELECT id, nomor FROM spt").fetchone()
        r, lid = self.buat(spt_id=str(spt_id), q=nomor)
        self.assertIn(nomor, self.klien.get(f"/liputan?q={nomor}").get_data(as_text=True))
        self.ekspor(lid)
        paket = self.klien.get(f"/liputan/{lid}/paket")
        nama = zipfile.ZipFile(io.BytesIO(paket.data)).namelist()
        self.assertEqual(len(nama), 2)
        self.assertTrue(any(n.startswith("SPT/") and n.endswith(".docx") for n in nama))
        unduh = self.klien.get(f"/liputan/spt/{spt_id}/docx")
        self.addCleanup(unduh.close)
        self.assertEqual(unduh.status_code, 200)
        # Menghapus batch SPT melepas tautan (ON DELETE SET NULL), arsip tetap ada
        self.klien.post("/spt/hapus", data={"csrf_token": self.token("/spt"), "batch": ["1"]})
        self.assertEqual(self.db().execute("SELECT spt_id FROM liputan").fetchone()[0], None)

    def test_hapus_kegiatan_menghapus_berkas(self):
        _, lid = self.buat()
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        self.ekspor(lid)
        folder = self.folder_kegiatan(lid)
        self.assertTrue((folder / "ekspor").is_dir() and (folder / "foto").is_dir())
        r = self.klien.post(f"/liputan/{lid}/hapus", data={"csrf_token": self.token(f"/liputan/{lid}")})
        self.assertTrue(r.location.endswith("/liputan"))
        self.assertFalse(folder.exists())
        self.assertFalse(folder.parent.exists(), "folder bulan yang kosong ikut dibersihkan")
        self.assertEqual(self.db().execute("SELECT COUNT(*) FROM liputan_foto").fetchone()[0], 0)
        self.assertEqual(self.klien.get(f"/liputan/{lid}").status_code, 404)

    @staticmethod
    def potong_panel(html):
        awal = html.index('id="panel-laporan"')
        return html[awal:html.index("</aside>", awal)]

    def test_panel_kelengkapan_dan_ekspor(self):
        html = self.klien.get("/liputan/baru").get_data(as_text=True)
        self.assertIn('id="panel-laporan"', html)
        self.assertIn("Word dapat dibuat setelah kegiatan disimpan", html)
        self.assertNotIn("Buat Word", html)
        _, lid = self.buat()
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        panel = self.potong_panel(html)
        for teks in ("Kelengkapan", "Buat Word", "Hapus kegiatan"):
            self.assertIn(teks, panel)
        self.assertRegex(panel, r">4</span> dari 5 wajib")   # tanggal, judul, isi, kegiatan; foto belum
        self.assertNotIn("Unduh Word", panel)
        # butir pelengkap yang belum diisi bertanda netral (opsional), bukan silang merah seperti butir wajib
        self.assertIn(": belum diisi (opsional)", panel)
        pelengkap = panel[panel.index('data-kelengkapan="spt"'):]
        pelengkap = pelengkap[:pelengkap.index("</li>")]
        self.assertIn("text-redup", pelengkap.split("data-tanda-belum")[0].rsplit("<span", 1)[1])
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        self.ekspor(lid)
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        panel = self.potong_panel(html)
        for teks in ("Buat ulang Word", "Buka Word", "Unduh Word"):   # paket ZIP digantikan Buka Word (lihat test_buka_word)
            self.assertIn(teks, panel)
        self.assertRegex(panel, r">5</span> dari 5 wajib")   # foto ada (keterangan hanya pelengkap)
        self.assertRegex(panel, r'data-kelengkapan="word"\s+data-lengkap="1"')

    # ---------- Susunan per bulan kegiatan ----------
    def test_berkas_disimpan_per_bulan_kegiatan(self):
        _, lid = self.buat(tanggal="2026-10-13")
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        self.ekspor(lid)
        folder = self.folder / "instance" / "data" / "liputan" / "2026" / "10-Oktober" / str(lid)
        self.assertTrue((folder / "foto").is_dir() and (folder / "ekspor").is_dir())
        log = self.db().execute("SELECT lokasi FROM log_proses WHERE aksi='Ekspor Word'").fetchone()[0]
        self.assertIn("10-Oktober", log)

    def test_ganti_bulan_memindahkan_folder(self):
        _, lid = self.buat(tanggal="2026-10-13")
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        lama = self.folder_kegiatan(lid)
        data = {"csrf_token": self.token(f"/liputan/{lid}"), "tanggal": "2026-11-02", "tokoh": "Wali",
                "kegiatan": "Rapat", "judul": "Judul", "isi": "Isi", "foto_per_lembar": "2", "status": "draf", "spt_id": ""}
        self.klien.post(f"/liputan/{lid}/simpan", data=data)
        baru = self.folder_kegiatan(lid)
        self.assertIn("11-November", str(baru))
        self.assertTrue((baru / "foto").is_dir())
        self.assertFalse(lama.exists())
        self.assertFalse(lama.parent.exists(), "folder Oktober yang kosong dibersihkan")
        fid = self.db().execute("SELECT id FROM liputan_foto").fetchone()[0]
        r = self.klien.get(f"/liputan/{lid}/foto/{fid}")
        self.addCleanup(r.close)
        self.assertEqual(r.status_code, 200)

    def test_gagal_pindah_folder_tanggal_tidak_berubah(self):
        _, lid = self.buat(tanggal="2026-10-13")
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        data = {"csrf_token": self.token(f"/liputan/{lid}"), "tanggal": "2026-12-01", "tokoh": "Wali",
                "kegiatan": "Rapat", "judul": "Judul", "isi": "Isi", "foto_per_lembar": "2", "status": "draf", "spt_id": ""}
        with mock.patch("app.modul.arsip_liputan.layanan.shutil.move", side_effect=PermissionError("terkunci")):
            r = self.klien.post(f"/liputan/{lid}/simpan", data=data)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.db().execute("SELECT tanggal FROM liputan").fetchone()[0], "2026-10-13")
        self.assertTrue((self.folder_kegiatan(lid) / "foto").is_dir())

    def test_folder_versi_lama_dipindah_saat_aplikasi_dinyalakan(self):
        _, lid = self.buat(tanggal="2025-03-05")
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        baru = self.folder_kegiatan(lid)
        lama = self.folder / "instance" / "data" / "liputan" / str(lid)
        shutil.move(str(baru), str(lama))                      # tiru susunan versi lama
        create_app({"TESTING": True}, instance_path=str(self.folder / "instance"))
        self.assertTrue((baru / "foto").is_dir())
        self.assertFalse(lama.exists())

    def test_arsip_dikelompokkan_per_bulan(self):
        self.buat(judul="Rapat A", tanggal="2026-10-04")
        self.buat(judul="Rapat B", tanggal="2026-10-20")
        self.buat(judul="Upacara", tanggal="2026-11-10")
        self.buat(judul="Zoom Lama", tanggal="2025-03-01")
        html = self.klien.get("/liputan").get_data(as_text=True)
        posisi = [html.index(t) for t in ("November 2026", "Oktober 2026", "Maret 2025")]
        self.assertEqual(posisi, sorted(posisi), "bulan terbaru di atas")
        self.assertRegex(html, r"Oktober 2026</h2>\s*<p[^>]*>2 kegiatan")
        self.assertLess(html.index("Rapat B"), html.index("Rapat A"))   # dalam bulan: tanggal terbaru dulu
        html = self.klien.get("/liputan?q=Upacara").get_data(as_text=True)
        self.assertIn("November 2026", html)
        self.assertNotIn("Oktober 2026", html)   # bulan tanpa hasil pencarian tidak ditampilkan

    def test_tanda_perlu_ekspor_ulang(self):
        _, lid = self.buat()
        self.ekspor(lid)
        self.assertNotIn("Ada perubahan setelah Word", self.klien.get(f"/liputan/{lid}").get_data(as_text=True))
        db = self.db()
        db.execute("UPDATE liputan SET diekspor = '2000-01-01 00:00:00'")
        db.commit()
        self.assertIn("Ada perubahan setelah Word", self.klien.get(f"/liputan/{lid}").get_data(as_text=True))

    # ---------- Buat ulang Word massal ----------
    def _thread_serentak(self):
        """Jalankan thread buat ulang langsung (serentak) agar uji tidak bergantung waktu."""
        class Serentak:
            def __init__(self, target, args, **_):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args)
        return mock.patch("app.modul.arsip_liputan.buat_ulang.threading.Thread", Serentak)

    def test_buat_ulang_massal_tombol_di_arsip(self):
        _, lid = self.buat()
        self.ekspor(lid)
        html = self.klien.get("/liputan").get_data(as_text=True)
        form = re.search(r'<form method="post" action="/liputan/zip" id="form-zip">.*?</form>', html, re.S).group(0)
        self.assertIn('name="csrf_token"', form)
        self.assertRegex(form, r'formaction="/liputan/buat-ulang"\s+data-perlu-pilihan data-tombol-progres=')
        self.assertIn("Buat ulang Word terpilih", form)
        # Unduh ZIP tetap jalan lewat POST (formulir yang sama)
        r = self.klien.post("/liputan/zip", data={"csrf_token": self.token("/liputan"), "id": [str(lid)]})
        self.addCleanup(r.close)
        self.assertEqual((r.status_code, r.mimetype), (200, "application/zip"))

    def test_buat_ulang_massal_alur(self):
        _, a = self.buat(kegiatan="Rapat", judul="Rapat Pleno")
        _, b = self.buat(kegiatan="Apel", judul="Apel Pagi")
        _, c = self.buat(kegiatan="Upacara", judul="Upacara Bendera")
        for lid in (a, b, c):
            self.ekspor(lid)
        db = self.db()
        db.execute("UPDATE liputan SET diekspor = '2000-01-01 00:00:00', kegiatan = 'Rapat Paripurna' WHERE id = ?", (a,))
        db.execute("DELETE FROM liputan_foto WHERE liputan_id = ?", (c,))     # c jadi belum lengkap -> dilewati
        db.commit()
        with self._thread_serentak():
            r = self.klien.post("/liputan/buat-ulang", data={
                "csrf_token": self.token("/liputan"), "id": [str(a), str(b), str(c), "999", str(a), "x"]})
        self.assertEqual(r.status_code, 302)
        token = r.location.rsplit("/", 1)[1]
        status = self.klien.get(f"/liputan/buat-ulang/{token}/status")
        self.assertEqual(status.headers["Cache-Control"], "no-store")
        j = status.get_json()
        self.assertEqual((j["selesai"], j["progres"], j["total"], j["persen"]), (True, 4, 4, 100))
        self.assertEqual((j["pesan"], j["jenis"]), ("2 Word dibuat ulang, 2 dilewati.", "info"))
        # Word a dibuat ulang dengan nama baru (kegiatan berubah), waktu ekspor diperbarui
        baris = db.execute("SELECT berkas_ekspor, diekspor FROM liputan WHERE id = ?", (a,)).fetchone()
        self.assertEqual(baris[0], "13 Oktober Wali - Rapat Paripurna.docx")
        self.assertNotEqual(baris[1], "2000-01-01 00:00:00")
        self.assertTrue((self.folder_kegiatan(a) / "ekspor" / baris[0]).is_file())
        html = self.klien.get(r.location).get_data(as_text=True)
        self.assertIn("Hasil buat ulang Word", html)
        self.assertNotIn("data-pantau-progres", html)
        for teks in ("Rapat Pleno", "Apel Pagi", "Upacara Bendera", "Kegiatan #999", "Kegiatan sudah dihapus.",
                     "Belum lengkap: foto dokumentasi.", "Dibuat ulang", "Dilewati"):
            self.assertIn(teks, html)
        log = db.execute("SELECT status, detail, lokasi FROM log_proses WHERE aksi = 'Buat ulang Word massal'").fetchone()
        self.assertEqual(log, ("sukses", "2 dari 4 kegiatan, 2 dilewati", None))

    def test_buat_ulang_massal_progres_dan_gagal(self):
        from app.modul.arsip_liputan import buat_ulang
        _, a = self.buat()
        self.ekspor(a)
        # Selama berjalan: halaman menampilkan bilah progres (thread tidak dijalankan)
        with mock.patch("app.modul.arsip_liputan.buat_ulang.threading.Thread"):
            r = self.klien.post("/liputan/buat-ulang", data={"csrf_token": self.token("/liputan"), "id": [str(a)]})
        html = self.klien.get(r.location).get_data(as_text=True)
        self.assertIn("Membuat ulang Word", html)
        self.assertIn(f'data-pantau-progres="{r.location}/status"', html)
        self.assertFalse(self.klien.get(r.location + "/status").get_json()["selesai"])
        # Pekerjaan macet (aplikasi ditutup di tengah jalan) -> dianggap gagal, tidak menunggu selamanya
        token = r.location.rsplit("/", 1)[1]
        jalur = self.folder / "instance" / "tmp" / "buat_ulang_lembur" / f"{token}.json"
        lama = jalur.stat().st_mtime - buat_ulang.MACET_DETIK - 5
        import os
        os.utime(jalur, (lama, lama))
        j = self.klien.get(r.location + "/status").get_json()
        self.assertEqual((j["selesai"], j["jenis"]), (True, "galat"))
        # Word yang gagal dibuat (mis. sedang dibuka) tidak menghentikan kegiatan lain
        _, b = self.buat(kegiatan="Apel")
        self.ekspor(b)
        asli = buat_ulang.layanan.ekspor
        def ekspor_sebagian(liputan):
            if liputan["id"] == a:
                raise PermissionError("terkunci")
            return asli(liputan)
        with self._thread_serentak(), mock.patch.object(buat_ulang.layanan, "ekspor", ekspor_sebagian):
            r = self.klien.post("/liputan/buat-ulang", data={"csrf_token": self.token("/liputan"), "id": [str(a), str(b)]})
        j = self.klien.get(r.location + "/status").get_json()
        self.assertEqual((j["pesan"], j["jenis"]), ("1 Word dibuat ulang, 1 gagal.", "info"))
        self.assertIn("Word lama sedang dibuka", self.klien.get(r.location).get_data(as_text=True))

    def test_buat_ulang_massal_batas_dan_hak_akses(self):
        from app.modul.arsip_liputan import buat_ulang
        r = self.klien.post("/liputan/buat-ulang", data={"csrf_token": self.token("/liputan/baru")})
        self.assertEqual(r.status_code, 302)
        self.assertIn("Pilih dulu kegiatan", self.klien.get("/liputan").get_data(as_text=True))
        r = self.klien.post("/liputan/buat-ulang", data={
            "csrf_token": self.token("/liputan/baru"), "id": [str(i) for i in range(1, buat_ulang.MAKS_KEGIATAN + 2)]})
        self.assertIn(f"paling banyak {buat_ulang.MAKS_KEGIATAN}", self.klien.get("/liputan").get_data(as_text=True))
        self.assertEqual(self.klien.post("/liputan/buat-ulang", data={"id": ["1"]}).status_code, 400)   # tanpa CSRF
        _, a = self.buat()
        with self._thread_serentak():
            r = self.klien.post("/liputan/buat-ulang", data={"csrf_token": self.token("/liputan"), "id": [str(a)]})
        # Token tak dikenal / jalur aneh -> 404
        for token in ("tidakada1234567890", "..%2F..%2Fsecret_key", "a"):
            self.assertEqual(self.klien.get(f"/liputan/buat-ulang/{token}").status_code, 404)
        # Pengguna lain tidak bisa melihat pekerjaan ini; tanpa login dialihkan ke halaman masuk
        db = self.db()
        db.execute("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token) "
                   "VALUES ('Ani', 'ani', (SELECT sandi_hash FROM pengguna WHERE id = 1), 'x')")
        db.commit()
        lain = self.app.test_client()
        lain.post("/masuk", data={"csrf_token": self.token("/masuk", lain), "nama_pengguna": "ani", "sandi": "rahasia123"})
        self.assertEqual(lain.get(r.location).status_code, 404)
        self.assertEqual(lain.get(r.location + "/status").status_code, 404)
        self.assertEqual(self.app.test_client().get(r.location).status_code, 302)


class UjiSimpanOtomatis(DasarWebLembur):
    """Pengaturan > Arsip Lembur "Simpan otomatis" + rute JSON /liputan/<id>/simpan-otomatis."""

    def aktifkan(self, nyala=True):
        r = self.klien.post("/pengaturan/arsip-lembur", data={
            "csrf_token": self.token("/pengaturan/arsip-lembur"), **({"simpan_otomatis": "1"} if nyala else {})})
        self.assertEqual(r.status_code, 302)

    def kirim(self, lid, **ubah):
        data = {"csrf_token": self.token(f"/liputan/{lid}"), "tanggal": "2026-10-13", "tokoh": "Wali",
                "kegiatan": "Zoom Meeting", "judul": "Wali Kota Ikuti Zoom Meeting", "isi": "Isi baru",
                "foto_per_lembar": "3", "status": "draf", "pakai_spt": "tidak"}
        data.update(ubah)
        return self.klien.post(f"/liputan/{lid}/simpan-otomatis", data=data)

    def baris(self, sql, *param):
        return self.db().execute(sql, param).fetchall()

    def test_mati_secara_bawaan(self):
        _, lid = self.buat()
        self.assertEqual(self.baris("SELECT nilai FROM pengaturan WHERE nama = 'lembur_simpan_otomatis'"), [])
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertNotIn("data-simpan-otomatis", html)
        self.assertNotIn("data-indikator-simpan", html)
        r = self.kirim(lid, isi="Tidak boleh tersimpan")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json(), {"ok": False, "sebab": "simpan otomatis tidak aktif"})
        self.assertEqual(self.baris("SELECT isi FROM liputan"), [(fl.ISI_CONTOH,)])
        teks = self.klien.get("/pengaturan?tab=lembur").get_data(as_text=True)
        self.assertIn('href="/pengaturan/arsip-lembur"', teks)
        self.assertIn("Simpan otomatis mati", teks)
        self.assertNotRegex(self.klien.get("/pengaturan/arsip-lembur").get_data(as_text=True),
                            r'name="simpan_otomatis"[^>]*checked')

    def test_pengaturan_global_dan_formulir(self):
        _, lid = self.buat()
        self.aktifkan()
        self.assertEqual(self.baris("SELECT nilai FROM pengaturan WHERE nama = 'lembur_simpan_otomatis'"), [("1",)])
        self.assertRegex(self.klien.get("/pengaturan/arsip-lembur").get_data(as_text=True),
                         r'name="simpan_otomatis"[^>]*checked')
        self.assertIn("Simpan otomatis aktif", self.klien.get("/pengaturan?tab=lembur").get_data(as_text=True))
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertIn(f'data-simpan-otomatis="/liputan/{lid}/simpan-otomatis"', html)
        self.assertIn("data-indikator-simpan", html)
        # Halaman "Baru" tidak memakai simpan otomatis
        self.assertNotIn("data-simpan-otomatis", self.klien.get("/liputan/baru").get_data(as_text=True))
        # Pengguna lain melihat pengaturan yang sama (global)
        with self.app.app_context():
            from app.modul.arsip_liputan import layanan
            self.assertTrue(layanan.simpan_otomatis_aktif())
        self.aktifkan(False)
        self.assertEqual(self.baris("SELECT nilai FROM pengaturan WHERE nama = 'lembur_simpan_otomatis'"), [("0",)])
        self.assertNotIn("data-simpan-otomatis", self.klien.get(f"/liputan/{lid}").get_data(as_text=True))

    def test_simpan_tanpa_perubahan_tidak_memicu_buat_ulang_word(self):
        _, lid = self.buat()
        self.aktifkan()
        isian = {"isi": fl.ISI_CONTOH, "spt_id": ""}
        self.klien.post(f"/liputan/{lid}/ekspor", data={
            "csrf_token": self.token(f"/liputan/{lid}"), "tanggal": "2026-10-13", "tokoh": "Wali",
            "kegiatan": "Zoom Meeting", "judul": "Wali Kota Ikuti Zoom Meeting", "foto_per_lembar": "3",
            "status": "draf", "pakai_spt": "tidak", **isian})
        # Mundurkan waktu agar perubahan "diubah" pasti terlihat walau dalam detik yang sama
        db = self.db()
        db.execute("UPDATE liputan SET diubah = '2026-01-01 00:00:00', diekspor = '2026-01-01 00:00:00'")
        db.commit()
        self.assertTrue(self.kirim(lid, **isian).get_json()["ok"])
        self.assertEqual(self.baris("SELECT diubah FROM liputan"), [("2026-01-01 00:00:00",)])
        self.assertNotIn("Buat ulang agar Word", self.klien.get(f"/liputan/{lid}").get_data(as_text=True))
        # Perubahan nyata tetap memajukan "diubah" -> peringatan buat ulang Word
        self.assertTrue(self.kirim(lid, isi="Isi diganti").get_json()["ok"])
        self.assertNotEqual(self.baris("SELECT diubah FROM liputan"), [("2026-01-01 00:00:00",)])
        self.assertIn("Buat ulang agar Word", self.klien.get(f"/liputan/{lid}").get_data(as_text=True))

    def test_simpan_tanpa_flash_log_dan_tokoh(self):
        _, lid = self.buat()
        self.aktifkan()
        self.klien.get(f"/liputan/{lid}")                         # kosongkan flash dari langkah sebelumnya
        log_awal = self.baris("SELECT COUNT(*) FROM log_proses")[0][0]
        tokoh_awal = self.baris("SELECT nama, jumlah_pakai, terakhir_dipakai FROM tokoh ORDER BY nama")
        r = self.kirim(lid, tokoh="Kepala Dinas Baru", tokoh_tambah="Kepala Dinas Baru", kegiatan="Rapat",
                       judul="Judul Otomatis", isi="")                # isi kosong boleh
        self.assertEqual(r.status_code, 200)
        hasil = r.get_json()
        self.assertTrue(hasil["ok"])
        self.assertRegex(hasil["waktu"], r"^\d{2}\.\d{2}$")
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(self.baris("SELECT tokoh, kegiatan, judul, isi FROM liputan"),
                         [("Kepala Dinas Baru", "Rapat", "Judul Otomatis", "")])
        self.assertEqual(self.baris("SELECT COUNT(*) FROM log_proses")[0][0], log_awal)          # tanpa log
        self.assertEqual(self.baris("SELECT nama, jumlah_pakai, terakhir_dipakai FROM tokoh ORDER BY nama"),
                         tokoh_awal)                                                          # tanpa catat tokoh
        with self.klien.session_transaction() as sesi:
            self.assertNotIn("_flashes", sesi)                                                # tanpa flash
        # Simpan manual tetap mendaftarkan tokoh baru
        self.klien.post(f"/liputan/{lid}/simpan", data={
            "csrf_token": self.token(f"/liputan/{lid}"), "tanggal": "2026-10-13", "tokoh": "Kepala Dinas Baru",
            "tokoh_tambah": "Kepala Dinas Baru", "kegiatan": "Rapat", "judul": "Judul Otomatis", "isi": "",
            "foto_per_lembar": "3", "status": "draf", "pakai_spt": "tidak"})
        self.assertIn(("Kepala Dinas Baru",), self.baris("SELECT nama FROM tokoh"))

    def test_galat_validasi_tidak_menyimpan(self):
        _, lid = self.buat()
        self.aktifkan()
        r = self.kirim(lid, judul="  ", tanggal="13-10-2026", isi="Jangan tersimpan")
        self.assertEqual(r.status_code, 422)
        self.assertFalse(r.get_json()["ok"])
        self.assertEqual(r.get_json()["sebab"], "tanggal salah, judul kosong")
        r = self.kirim(lid, pakai_spt="ya", spt_id="")
        self.assertEqual(r.get_json()["sebab"], "SPT belum dipilih")
        self.assertEqual(self.baris("SELECT judul, isi FROM liputan"), [("Wali Kota Ikuti Zoom Meeting", fl.ISI_CONTOH)])
        self.assertEqual(self.klien.post("/liputan/999/simpan-otomatis",
                                         data={"csrf_token": self.token(f"/liputan/{lid}")}).status_code, 404)

    def test_folder_terkunci(self):
        _, lid = self.buat()
        self.aktifkan()
        from app.modul.arsip_liputan import layanan
        with mock.patch.object(layanan, "pindahkan_folder", side_effect=PermissionError("terkunci")):
            r = self.kirim(lid, tanggal="2026-11-02", isi="Pindah bulan")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json(), {"ok": False, "sebab": "folder terkunci"})
        self.assertEqual(self.baris("SELECT tanggal, isi FROM liputan"), [("2026-10-13", fl.ISI_CONTOH)])

    def test_tanpa_csrf_ditolak(self):
        _, lid = self.buat()
        self.aktifkan()
        r = self.klien.post(f"/liputan/{lid}/simpan-otomatis", data={"judul": "X", "tanggal": "2026-10-13"})
        self.assertNotEqual(r.status_code, 200)
        self.assertEqual(self.baris("SELECT judul FROM liputan"), [("Wali Kota Ikuti Zoom Meeting",)])

    def test_editor_isi(self):
        _, lid = self.buat()
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        # Satu textarea name="isi" (tetap teks polos) di dalam kartu editor, tombol ikon berlabel
        self.assertEqual(html.count('name="isi"'), 1)
        self.assertRegex(html, r'<dialog open id="kartu-isi"[^>]*data-editor-isi')
        for atribut, label in (("data-isi-salin", "Salin isi berita"), ("data-isi-gunting", "Potong isi berita"),
                               ("data-isi-perbesar", "Perbesar isi berita")):
            self.assertRegex(html, f'{atribut} aria-label="{label}"')
        self.assertLess(html.index("data-isi-salin"), html.index("data-isi-gunting"))
        self.assertLess(html.index("data-isi-gunting"), html.index("data-isi-perbesar"))
        # Formulir kegiatan dijaga dari perubahan yang belum tersimpan
        self.assertRegex(html, r'<form id="form-kegiatan"[^>]*data-jaga-perubahan')


if __name__ == "__main__":
    unittest.main()
