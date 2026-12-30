"""Uji perbaikan temuan uji keamanan (pentest):
  B3 — Keluar memutar sesi_token (cookie lama tidak berlaku lagi)
  B4 — Token CSRF non-ASCII dijawab 400, bukan Error 500
  D1 — Penyaring open redirect (jalur_lokal_aman) menolak bentuk yang diringkas peramban jadi //host
  E4 — Masukan angka cacat (raksasa / "²") dijawab 404/400/diabaikan, bukan Error 500
  F1 — Konversi .docx->PDF memakai profil LibreOffice yang menolak konten luar (file://, http://)
Semua data uji fiktif. Jalankan: python -m unittest -v tests.test_keamanan_perbaikan
"""
import io
import sqlite3
import unittest
import zipfile
from contextlib import closing
from pathlib import Path

from app.auth import jalur_lokal_aman
from app.modul.pemecah_spt import pdf
from tests.test_aplikasi import SANDI, DasarUji


class UjiKeluarMemutarToken(DasarUji):
    def test_cookie_lama_tidak_berlaku_setelah_keluar(self):
        self.buat_akun()
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as db:
            token_lama = db.execute("SELECT sesi_token FROM pengguna").fetchone()[0]
        cookie = self.klien.get_cookie("session").value
        self.keluar(self.klien)
        with closing(sqlite3.connect(f"{self.folder}/superapp.db")) as db:
            token_baru = db.execute("SELECT sesi_token FROM pengguna").fetchone()[0]
        self.assertNotEqual(token_lama, token_baru)                 # token diputar
        lain = self.app.test_client()
        lain.set_cookie("session", cookie)
        self.assertIn("/masuk", lain.get("/alat").location)         # cookie lama ditolak


class UjiCsrfNonAscii(DasarUji):
    def test_token_non_ascii_400_bukan_500(self):
        self.app.config["PROPAGATE_EXCEPTIONS"] = False
        # Pra-login di /masuk (bisa dipicu siapa pun)
        r = self.klien.post("/masuk", data={"csrf_token": "é", "nama_pengguna": "x", "sandi": "y"})
        self.assertEqual(r.status_code, 400)
        # Setelah login juga
        self.buat_akun()
        r = self.klien.post("/alat/sematkan", data={"csrf_token": "angka²", "modul": "buat_spt"})
        self.assertEqual(r.status_code, 400)


class UjiOpenRedirect(DasarUji):
    def test_jalur_lokal_aman(self):
        aman = ["/", "/liputan", "/pengaturan?tab=umum", "/liputan/5#hasil", "/%09/evil.com", "/.well-known/x"]
        for t in aman:
            self.assertTrue(jalur_lokal_aman(t), t)
        bahaya = ["//evil.com", "///evil.com", "/\\evil.com", "/\t/evil.com", "/\n/evil.com", "\\\\evil.com",
                  "https://evil.com", "http:evil.com", "/.//evil.com", "/..//evil.com", "/./\tx", "", None,
                  "evil.com", "/%5c%5cevil.com".replace("%5c", "\\")]
        for t in bahaya:
            self.assertFalse(jalur_lokal_aman(t), repr(t))

    def test_next_di_masuk_tidak_ke_situs_luar(self):
        self.buat_akun()
        self.keluar(self.klien)
        r = self.klien.post("/masuk", data={"csrf_token": self.token(self.klien, "/masuk"),
                                            "nama_pengguna": "budi", "sandi": SANDI, "next": "/.//evil.com"})
        self.assertEqual(r.location, "/")                           # jatuh ke Beranda, bukan //evil.com
        self.keluar(self.klien)
        r = self.klien.post("/masuk", data={"csrf_token": self.token(self.klien, "/masuk"),
                                            "nama_pengguna": "budi", "sandi": SANDI, "next": "/liputan"})
        self.assertEqual(r.location, "/liputan")                   # tujuan internal yang sah tetap dipakai

    def test_kembali_sematkan_tidak_ke_situs_luar(self):
        self.buat_akun()
        r = self.klien.post("/alat/sematkan", data={"csrf_token": self.token(self.klien, "/akun"),
                                                    "modul": "buat_spt", "aksi": "sematkan", "kembali": "/.//evil.com"})
        self.assertEqual(r.location, "/alat")


class UjiAngkaCacat(DasarUji):
    def setUp(self):
        super().setUp()
        self.app.config["PROPAGATE_EXCEPTIONS"] = False             # seperti produksi (bukan mode uji)
        self.buat_akun()

    def test_tidak_pernah_500(self):
        alamat = [
            "/liputan/99999999999999999999999",          # id raksasa di jalur -> 404 (konverter int terbatas)
            "/buat-spt/99999999999999999999999",
            "/log?hal=99999999999999999999999",          # id raksasa di query -> OverflowError ditangkap
            "/arsip?hal=99999999999999999999999",
            "/liputan?hal=99999999999999999999999",
            "/liputan/zip?id=99999999999999999999999",
            "/buat-spt/baru?salin=\u00b2",               # "²" lolos str.isdigit() -> jangan 500
            "/protokol/boarding-pass/baru?salin=\u00b2",
            "/protokol/jadwal/baru?salin=\u00b2",
            "/pengaturan/petugas?ubah=\u00b2",
            "/liputan?bulan=\u00b2&tahun=\u00b2",
            "/liputan/baru?spt_id=\u00b2",
            "/buat-spt/cek-nomor?nomor=a&kecuali=\u00b2",
        ]
        for u in alamat:
            kode = self.klien.get(u).status_code
            self.assertNotEqual(kode, 500, f"{u} -> {kode}")
            self.assertLess(kode, 500, f"{u} -> {kode}")

    def test_jalur_int_raksasa_404(self):
        self.assertEqual(self.klien.get("/liputan/99999999999999999999999").status_code, 404)

    def test_param_opsional_cacat_tetap_memuat_halaman(self):
        # "²" di parameter opsional GET diabaikan: halaman tetap tampil 200 (bukan galat)
        self.assertEqual(self.klien.get("/pengaturan/petugas?ubah=\u00b2").status_code, 200)
        self.assertEqual(self.klien.get("/buat-spt/baru?salin=\u00b2").status_code, 200)


class UjiProfilLibreOfficeAman(unittest.TestCase):
    """F1: profil konversi menolak penarikan konten luar dari dokumen."""

    def test_profil_ditulis_dengan_setelan_penolak(self):
        import tempfile
        folder = Path(tempfile.mkdtemp())
        try:
            pdf._siapkan_profil_aman(folder / "profil")
            xcu = (folder / "profil" / "user" / "registrymodifications.xcu").read_text(encoding="utf-8")
        finally:
            import shutil
            shutil.rmtree(folder, ignore_errors=True)
        # Taut tidak pernah diperbarui + konten tak tepercaya diblokir + makro ditolak
        self.assertIn('/org.openoffice.Office.Writer/Content/Update/Link', xcu)
        self.assertIn('oor:name="Mode"', xcu)
        self.assertIn('BlockUntrustedRefererLinks', xcu)
        self.assertIn('MacroSecurityLevel', xcu)

    def _docx_gambar_bertaut(self, target):
        from docx import Document
        d = Document()
        d.add_paragraph("JUDUL UJI")
        buf = io.BytesIO()
        d.save(buf)
        gbr = ('<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/'
               'wordprocessingDrawing"><wp:extent cx="1800000" cy="1800000"/><wp:docPr id="9" name="g"/>'
               '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData '
               'uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic xmlns:pic="http://'
               'schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="1" name="x"/>'
               '<pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip xmlns:r="http://schemas.openxmlformats.org/'
               'officeDocument/2006/relationships" r:link="rIdX"/><a:stretch><a:fillRect/></a:stretch></pic:'
               'blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="1800000" cy="1800000"/></a:xfrm>'
               '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
               '</wp:inline></w:drawing></w:r></w:p>')
        rel = (f'<Relationship Id="rIdX" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
               f'relationships/image" Target="{target}" TargetMode="External"/>')
        z = zipfile.ZipFile(buf)
        out = io.BytesIO()
        o = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED)
        for i in z.namelist():
            x = z.read(i)
            if i == "word/document.xml":
                po = x.rfind(b"<w:sectPr")                 # sisipkan SEBELUM sectPr agar .docx tetap valid
                x = x[:po] + gbr.encode() + x[po:]
            if i == "word/_rels/document.xml.rels":
                x = x.replace(b"</Relationships>", rel.encode() + b"</Relationships>")
            o.writestr(i, x)
        o.close()
        return out.getvalue()

    @unittest.skipIf(pdf.cari_soffice() is None, "LibreOffice tidak tersedia")
    def test_berkas_lokal_tidak_tertanam_ke_pdf(self):
        import shutil
        import tempfile
        from PIL import Image
        folder = Path(tempfile.mkdtemp())
        try:
            rahasia = folder / "rahasia.png"
            Image.new("RGB", (280, 280), (255, 0, 0)).save(rahasia)   # "berkas lokal" penanda merah
            (folder / "jahat.docx").write_bytes(self._docx_gambar_bertaut(rahasia.resolve().as_uri()))
            keluar = folder / "keluar"
            keluar.mkdir()
            pdf.konversi_ke_pdf([folder / "jahat.docx"], keluar)
            pdf_hasil = keluar / "jahat.pdf"
            self.assertTrue(pdf_hasil.is_file())
            import pypdf
            gambar = [i.image.convert("RGB").getpixel((5, 5)) for pg in pypdf.PdfReader(str(pdf_hasil)).pages
                      for i in pg.images]
            self.assertNotIn((255, 0, 0), gambar)                     # berkas lokal TIDAK bocor ke PDF
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
