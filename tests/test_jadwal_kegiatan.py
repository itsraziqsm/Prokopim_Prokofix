"""Uji Jadwal Kegiatan (kelompok Protokol): teks & tanggal, templat (tanpa data contoh & font tertanam), pengisi Word (satu
baris per kegiatan, nomor per tanggal, Titik Kumpul, tanggal panjang dibagi per halaman), tata letak PDF dengan font lebar,
alur web (beberapa tanggal, validasi, urut tanggal, duplikat, hapus), data BERSAMA pemegang fitur + penjaga bentrok,
Cari, Arsip, cetak, Cadangan. Semua data fiktif.
Jalankan: python -m unittest -v tests.test_jadwal_kegiatan"""
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from lxml import etree

from app import cetak
from app.cadangan import basisdata
from app.modul.arsip_liputan import buka_word as bw
from app.modul.pemecah_spt import pdf
from app.modul.protokol.jadwal_kegiatan import dokumen, routes, teks
from tests.test_cari_berita import AKAR, DasarWeb
from tests.test_multi_akun import DasarMultiAkun

TEMPLAT = AKAR / "app/templat_docx/jadwal_kegiatan.docx"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ALAMAT = "/protokol/jadwal"
JUDUL_KOLOM = ["HARI / TANGGAL", "NO", "WAKTU", "RENCANA HADIR", "ASAL UNDANGAN", "ACARA", "TEMPAT", "DISPOSISI WALIKOTA",
               "KETERANGAN", "PENDAMPING"]


def keg(acara, **lain):
    return {**dict.fromkeys(teks.KOLOM, ""), "acara": acara, **lain}


def baca(jalur, nama="word/document.xml"):
    with zipfile.ZipFile(jalur) as z:
        return etree.fromstring(z.read(nama))


class UjiTeks(unittest.TestCase):
    def test_tanggal_dan_judul(self):
        self.assertEqual(teks.hari_tanggal("2026-12-24"), "Kamis, 24 Desember 2026")
        self.assertEqual(teks.judul_bawaan(["2026-12-24"]), "KEGIATAN WALIKOTA 2026")
        self.assertEqual(teks.judul_bawaan(["2027-01-01", "2026-12-31"]), "KEGIATAN WALIKOTA 2026-2027")
        for daftar, hasil in ((["2026-12-24"], "24 Desember 2026"), (["2026-12-26", "2026-12-24"], "24 - 26 Desember 2026"),
                              (["2026-11-30", "2026-12-02"], "30 November - 2 Desember 2026"),
                              (["2026-12-31", "2027-01-01"], "31 Desember 2026 - 1 Januari 2027"), ([], "")):
            self.assertEqual(teks.rentang(daftar), hasil)
        self.assertEqual(teks.nama_dasar("KEGIATAN WALIKOTA 2026", ["2026-12-24"]), "KEGIATAN WALIKOTA 24 Desember 2026")
        self.assertEqual(teks.nama_dasar("2026", ["2026-12-24"]), "2026 24 Desember 2026")
        for salah in ("", None, "2026-02-30", "20261224", "24/12/2026"):
            self.assertFalse(teks.tanggal_sah(salah), salah)

    def test_rapikan(self):
        self.assertEqual(teks.rapikan("  Aula   A \r\n\r\n\r\n\r\n- Balai\x0b\x00 B  \n\n"), "Aula A\n\n- Balai B")
        self.assertEqual(teks.satu_baris(" KEGIATAN\n  WAKIL ", 120), "KEGIATAN WAKIL")
        self.assertEqual(len(teks.rapikan("x" * 5000)), teks.MAKS_TEKS)


class UjiTemplat(unittest.TestCase):
    def test_bersih_dan_bentuk(self):
        self.assertLess(TEMPLAT.stat().st_size, 60_000)                    # contoh asli ~8 MB karena font tertanam
        with zipfile.ZipFile(TEMPLAT) as z:
            nama = z.namelist()
            self.assertFalse([n for n in nama if n.startswith(("word/fonts/", "customXml/"))])
            self.assertNotIn(b"customXml", z.read("word/_rels/document.xml.rels") + z.read("[Content_Types].xml"))
            self.assertNotIn(b"w:embed", z.read("word/fontTable.xml") + z.read("word/settings.xml"))
            self.assertNotIn(b"lastModifiedBy", z.read("docProps/core.xml"))
        baris = dokumen.teks_dokumen(TEMPLAT)
        self.assertEqual(baris, [JUDUL_KOLOM, [str(n) for n in range(1, 11)],
                                 ["{hari_tanggal}", "{no}"] + [f"{{{k}}}" for k in teks.KOLOM]])
        akar = baca(TEMPLAT)
        self.assertEqual("".join(akar.find(f"{W}body/{W}p").itertext()), "{judul}")      # tidak ada isi contoh yang tersisa
        self.assertEqual([tr.find(f"{W}trPr/{W}tblHeader") is not None for tr in akar.iter(f"{W}tr")], [True, True, False])
        pg = akar.find(f"{W}body/{W}sectPr/{W}pgSz")
        self.assertEqual((pg.get(f"{W}w"), pg.get(f"{W}h"), pg.get(f"{W}orient")), ("18709", "11906", "landscape"))


class UjiDokumen(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def buat(self, hari, judul="KEGIATAN WALIKOTA 2026", nama="j.docx"):
        dokumen.buat_word(TEMPLAT, self.folder / nama, judul, hari)
        return self.folder / nama

    def test_satu_baris_per_kegiatan(self):
        j = self.buat([
            {"tanggal": "2026-12-24", "kegiatan": [keg("Rapat <A> & B", waktu="11.00 – Selesai", hadir="11.00"),
                                                  keg("Resepsi", asal="Budi", tempat="Aula\n\nTITIK KUMPUL: Posko\n- Balai")]},
            {"tanggal": "2026-12-25", "kegiatan": [keg("Upacara", disposisi="Walikota", pendamping="Dishub")]}])
        baris = dokumen.teks_dokumen(j)
        self.assertEqual(baris[2], ["Kamis, 24 Desember 2026", "1.", "11.00 – Selesai", "11.00", "", "Rapat <A> & B", "", "", "", ""])
        self.assertEqual(baris[3], ["", "2.", "", "", "Budi", "Resepsi", "Aula\n\nTITIK KUMPUL: Posko\n- Balai", "", "", ""])
        self.assertEqual(baris[4][:2], ["Jumat, 25 Desember 2026", "1."])          # nomor mulai lagi dari 1
        self.assertEqual(len(baris), 5)
        akar = baca(j)
        self.assertEqual("".join(akar.find(f"{W}body/{W}p").itertext()), "KEGIATAN WALIKOTA 2026")
        tr = list(akar.iter(f"{W}tr"))[2:]
        vm = [t.find(f"{W}tc/{W}tcPr/{W}vMerge") for t in tr]
        self.assertEqual([None if v is None else v.get(f"{W}val", "") for v in vm], ["restart", "", None])
        garis = lambda t, s: {b.get(f"{W}val") for b in t.iterfind(f"{W}tc/{W}tcPr/{W}tcBorders/{W}{s}")}  # noqa: E731
        self.assertEqual([(garis(t, "top"), garis(t, "bottom")) for t in tr],
                         [({"single"}, {"nil"}), ({"nil"}, {"single"}), ({"single"}, {"single"})])
        self.assertEqual([t.find(f".//{W}keepNext") is not None for t in tr], [True, False, False])
        # Hanya "Titik Kumpul" yang tebal + bergaris bawah; semua teks hitam (warna Pasti/Tentatif belum ada)
        tanda = ["".join(r.itertext()) for r in akar.iter(f"{W}r") if r.find(f"{W}rPr/{W}u") is not None]
        self.assertEqual(tanda, ["TITIK KUMPUL"])
        self.assertEqual({c.get(f"{W}val") for t in tr for c in t.iter(f"{W}color")}, {"000000"})

    def test_titik_kumpul_hanya_di_tempat(self):
        akar = baca(self.buat([{"tanggal": "2026-12-24", "kegiatan": [keg("Titik Kumpul warga")]}]))
        self.assertIsNone(akar.find(f".//{W}u"))

    def test_tanggal_panjang_dibagi(self):
        lebar = [1404, 1262, 2107, 3650, 2387, 1965, 1687, 1826]
        self.assertEqual(len(dokumen.bagi_halaman([keg("Rapat")] * 5, lebar)), 1)
        bagian = dokumen.bagi_halaman([keg("Rapat")] * 45, lebar)
        self.assertEqual([no for b in bagian for no, _ in b], list(range(1, 46)))
        self.assertEqual(len(dokumen.bagi_halaman([keg("kata " * 2000)] * 2, lebar)), 2)     # satu kegiatan raksasa: tidak macet
        akar = baca(self.buat([{"tanggal": "2026-12-24", "kegiatan": [keg("Rapat")] * 45}, {"tanggal": "2026-12-25", "kegiatan": [keg("X")]}]))
        tabel = list(akar.iter(f"{W}tbl"))
        self.assertEqual(len(tabel), len(bagian))
        for t in tabel:
            self.assertEqual(len(t.findall(f"{W}tr/{W}trPr/{W}tblHeader")), 2)
        self.assertEqual(akar.xpath("count(//w:pageBreakBefore)", namespaces={"w": W[1:-1]}), len(bagian) - 1)
        self.assertIn("(lanjutan)", "".join(tabel[1].itertext()))
        self.assertIn("Jumat, 25 Desember 2026", "".join(tabel[-1].itertext()))

    def test_templat_rusak(self):
        with self.assertRaises(dokumen.GalatTemplat):
            dokumen.buat_word(self.folder / "tidak-ada.docx", self.folder / "x.docx", "J", [])
        (self.folder / "rusak.docx").write_bytes(b"bukan zip")
        with self.assertRaises(dokumen.GalatTemplat):
            dokumen.buat_word(self.folder / "rusak.docx", self.folder / "x.docx", "J", [])

    @unittest.skipUnless(pdf.pengonversi_tersedia(), "LibreOffice/Word tidak tersedia")
    def test_tata_letak_pdf(self):
        """Judul kolom utuh & berulang, tanggal terbaca di tiap halaman; juga bila Calibri diganti font yang lebih lebar."""
        isi = [keg(f"Agenda{i:02d} rapat persiapan kegiatan akhir tahun", waktu="11.00 – Selesai", tempat="Aula Contoh\n\nTitik Kumpul: Posko\n- Balai Warga",
                   pendamping="Ast. Pem, Pol PP, Dishub, Kominfo, Dispora") for i in range(1, 19)]
        asli = self.buat([{"tanggal": "2026-12-24", "kegiatan": isi}, {"tanggal": "2026-12-25", "kegiatan": isi[:1]}], nama="asli.docx")
        lebar = self.folder / "lebar.docx"
        with zipfile.ZipFile(asli) as a, zipfile.ZipFile(lebar, "w") as z:
            for e in a.infolist():
                z.writestr(e, a.read(e).replace(b"Calibri", b"Liberation Sans"))
        self.assertIsNone(pdf.konversi_ke_pdf([asli, lebar], self.folder).galat)
        for j in (asli, lebar):
            with self.subTest(j.stem):
                halaman = subprocess.run(["pdftotext", "-layout", str(j.with_suffix(".pdf")), "-"], capture_output=True, text=True,
                                         check=True).stdout.split("\f")
                halaman = [h for h in halaman if h.strip()]
                self.assertEqual(sum("Agenda" in h for h in halaman), len(halaman))             # tanpa halaman kosong
                self.assertEqual(len(re.findall(r"Agenda\d\d", "".join(halaman))), 19)
                for h in halaman:
                    for kata in ("TANGGAL", "NO", "RENCANA", "KETERANGAN", "PENDAMPING"):
                        self.assertRegex(h, rf"\b{kata}\b")
                    self.assertRegex(h, r"(Kamis, 24|Jumat, 25)")


# ====================== Web ======================
def formulir(*hari, judul="KEGIATAN WALIKOTA 2026", format="word", **lain):
    """hari = (tanggal, [kegiatan, ...]) -> isian paralel seperti yang dikirim browser."""
    data = {"judul": judul, "format": format, "jk_tanggal": [t for t, _ in hari], "jk_hari": [], **{f"jk_{k}": [] for k in teks.KOLOM}, **lain}
    for i, (_, daftar) in enumerate(hari):
        for k in daftar:
            data["jk_hari"].append(str(i))
            for kolom in teks.KOLOM:
                data[f"jk_{kolom}"].append(k[kolom])
    return data


DUA_HARI = (("2026-12-24", [keg("Kunjungan kerja", waktu="11.00 – Selesai", tempat="Aula\nTitik Kumpul: Posko"), keg("Resepsi", asal="Budi")]),
            ("2026-12-25", [keg("Upacara")]))


class DasarJadwal(DasarWeb):
    def kirim(self, *hari, url=f"{ALAMAT}/proses", **ubah):
        return self.klien.post(url, data={"csrf_token": self.token(f"{ALAMAT}/baru"), **formulir(*(hari or DUA_HARI), **ubah)})

    def buat(self, *hari, **ubah):
        r = self.kirim(*hari, **ubah)
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[-3000:])
        return int(re.search(r"/jadwal/(\d+)", r.location).group(1))

    def html(self, url):
        r = self.klien.get(url)
        self.assertEqual(r.status_code, 200, url)
        return r.get_data(as_text=True)

    def berkas(self, jid):
        return sorted(f.name for f in (self.instance / "data/jadwal_kegiatan" / str(jid)).iterdir())


class UjiAlur(DasarJadwal):
    def test_buat_dan_isi(self):
        self.assertIn(f'href="{ALAMAT}"', self.html("/alat"))
        jid = self.buat()
        self.assertEqual(self.berkas(jid), ["KEGIATAN WALIKOTA 24 - 25 Desember 2026.docx"])
        baris = dokumen.teks_dokumen(self.instance / "data/jadwal_kegiatan" / str(jid) / self.berkas(jid)[0])
        self.assertEqual([b[:2] + [b[5]] for b in baris[2:]],
                         [["Kamis, 24 Desember 2026", "1.", "Kunjungan kerja"], ["", "2.", "Resepsi"], ["Jumat, 25 Desember 2026", "1.", "Upacara"]])
        html = self.html(f"{ALAMAT}/{jid}")
        self.assertEqual(re.findall(r'name="jk_tanggal"[^>]*value="([^"]+)"', html), ["2026-12-24", "2026-12-25"])
        self.assertEqual(re.findall(r'name="jk_hari" value="(\d+)"', html.split("<template")[0]), ["0", "0", "1"])
        self.assertIn("Aula\nTitik Kumpul: Posko</textarea>", html)
        self.assertIn("Dibuat oleh", html)
        r = self.klien.get(f"{ALAMAT}/{jid}/unduh/docx")
        self.assertIn("attachment", r.headers["Content-Disposition"])
        r.close()
        self.assertEqual(self.klien.get(f"{ALAMAT}/{jid}/unduh/pdf").status_code, 404)
        self.assertIn("24 - 25 Desember 2026", self.html(ALAMAT))
        self.assertEqual(self.sql("SELECT aksi FROM log_proses WHERE modul = 'jadwal_kegiatan'"), [("Buat jadwal kegiatan",)])

    def test_urut_tanggal_kosong_dibuang_dan_judul_otomatis(self):
        jid = self.buat(("2027-01-01", [keg("Akhir")]), ("", [keg("")]), ("2026-12-31", [keg("  "), keg("Awal")]), judul=" ")
        judul, hari = self.sql("SELECT judul, hari FROM jadwal_kegiatan WHERE id = ?", jid)[0]
        self.assertEqual(judul, "KEGIATAN WALIKOTA 2026-2027")
        self.assertEqual(re.findall(r'"acara": "([^"]*)"', hari), ["Awal", "Akhir"])

    def test_validasi(self):
        for hari, pesan in (
                ((("", [keg("A")]),), "Isi tanggal."),
                ((("2026-12-24", [keg("A")]), ("2026-12-24", [keg("B")])), "Tanggal ini sudah ada di atas."),
                ((("2026-12-24", []),), "Isi minimal satu kegiatan, atau hapus tanggal ini."),
                ((("2026-12-24", [keg("", tempat="Aula X")]),), "Isi acara."),
                ((("", []),), "Isi minimal satu tanggal dan satu kegiatan.")):
            r = self.kirim(*hari)
            self.assertEqual(r.status_code, 400, pesan)
            self.assertIn(pesan, r.get_data(as_text=True))
        self.assertIn("Aula X</textarea>", self.kirim(("2026-12-24", [keg("", tempat="Aula X")])).get_data(as_text=True))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM jadwal_kegiatan"), [(0,)])
        r = self.kirim(("2026-12-24", [keg("<script>alert(1)</script>")]), format="exe")          # format asing -> bawaan
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("<script>alert(1)", self.klien.get(r.location).get_data(as_text=True))

    def test_buat_ulang_duplikat_hapus(self):
        jid = self.buat()
        self.assertEqual(self.kirim(("2026-12-30", [keg("Ganti")]), url=f"{ALAMAT}/{jid}/proses", judul="KEGIATAN WAKIL WALIKOTA 2026").status_code, 302)
        self.assertEqual(self.berkas(jid), ["KEGIATAN WAKIL WALIKOTA 30 Desember 2026.docx"])
        salin = self.html(f"{ALAMAT}/baru?salin={jid}")
        self.assertIn("Ganti</textarea>", salin)
        self.assertIn(f'action="{ALAMAT}/proses"', salin)
        self.assertNotIn('name="versi"', salin)
        self.assertEqual(self.klien.get(f"{ALAMAT}/baru?salin=99").status_code, 404)
        r = self.klien.post(f"{ALAMAT}/hapus", data={"csrf_token": self.token(ALAMAT), "jadwal": str(jid)})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM jadwal_kegiatan"), [(0,)])
        self.assertFalse((self.instance / "data/jadwal_kegiatan" / str(jid)).exists())

    def test_pdf_gagal_tetap_word(self):
        with mock.patch.object(pdf, "konversi_ke_pdf", return_value=mock.Mock(galat="Tidak ada pengonversi.")):
            jid = self.buat(format="keduanya")
        self.assertEqual(self.sql("SELECT status, nama_pdf FROM jadwal_kegiatan"), [("sebagian", None)])
        self.assertIn("Tidak ada pengonversi.", self.html(f"{ALAMAT}/{jid}"))

    def test_banyak_kegiatan_lewat_multipart(self):
        """Ctrl+P mengirim multipart: lebih dari 1.000 isian tidak boleh ditolak (batas bawaan Werkzeug)."""
        jid = self.buat()
        data = formulir(("2026-12-24", [keg(f"Rapat {i}") for i in range(routes.MAKS_KEGIATAN)]))
        with mock.patch.object(cetak, "jawab_pdf", side_effect=lambda *a: cetak.jawab(True, "ok")):
            r = self.klien.post(f"{ALAMAT}/{jid}/cetak", data={"csrf_token": self.token(f"{ALAMAT}/{jid}"), **data},
                                content_type="multipart/form-data")
        self.assertEqual((r.status_code, r.get_json()["ok"]), (200, True))
        self.assertEqual(self.sql("SELECT hari FROM jadwal_kegiatan")[0][0].count('"acara"'), routes.MAKS_KEGIATAN)

    def test_cetak_isian_salah(self):
        jid = self.buat()
        r = self.kirim(("", [keg("A")]), url=f"{ALAMAT}/{jid}/cetak")
        self.assertEqual((r.status_code, r.get_json()["ok"]), (422, False))

    def test_buka_dokumen(self):
        jid = self.buat()
        with mock.patch.object(bw, "buka_berkas") as pembuka, mock.patch.object(bw, "jadwalkan_hapus"):
            url = f"{ALAMAT}/{jid}/buka/docx"
            token = self.token(f"{ALAMAT}/{jid}")
            self.assertEqual(self.klien.post(url, data={"csrf_token": token}).status_code, 302)
            self.assertTrue(Path(pembuka.call_args[0][0]).parent.name.startswith(f"jk{jid}-"))
            self.app.config["IZINKAN_BUKA_FOLDER"] = False
            self.assertEqual(self.klien.post(url, data={"csrf_token": token}).status_code, 404)

    def test_cari_dan_arsip(self):
        jid = self.buat()
        for q in ("resepsi", "24/12/2026", "budi upacara"):
            k = {x["id"]: x for x in self.klien.get(f"/cari/saran?q={q}").get_json()["kelompok"]}
            self.assertEqual(k["jadwal_kegiatan"]["hasil"][0]["url"].split("?")[0], f"{ALAMAT}/{jid}", q)
            self.assertIn(f'id="jadwal-{jid}"', self.html(f"{ALAMAT}?q={q}"))
        self.assertIn("Tidak ada jadwal yang cocok", self.html(f"{ALAMAT}?q=pendamping"))      # nama kolom bukan isi
        self.assertIn("KEGIATAN WALIKOTA 24 - 25 Desember 2026.docx", self.html("/arsip?alat=jadwal_kegiatan"))


class UjiBersama(DasarMultiAkun):
    """Bukan data tim: Admin + semua akun yang diberi fitur, apa pun perannya."""

    def kirim(self, k, url, **lain):
        return k.post(url, data={"csrf_token": self.token(k, f"{ALAMAT}/baru"), **formulir(*DUA_HARI, **lain)})

    def test_akses_dan_jejak(self):
        self.tambah("citra", "dokpim", fitur=["jadwal_kegiatan"])
        self.tambah("dedi", "kompim", fitur=["jadwal_kegiatan"])
        self.tambah("eka", "protokol", fitur=["boarding_pass"])            # tim Protokol tidak otomatis punya fitur ini
        citra, dedi, eka = (self.klien_baru(n) for n in ("citra", "dedi", "eka"))
        self.assertEqual(self.kirim(citra, f"{ALAMAT}/proses").status_code, 302)
        jid = self.db("SELECT id FROM jadwal_kegiatan")[0][0]
        for k in (self.klien, dedi):
            self.assertIn("Kunjungan kerja", k.get(f"{ALAMAT}/{jid}").get_data(as_text=True))
            for url in ("/arsip", "/cari?q=resepsi"):
                self.assertIn(f"{ALAMAT}/{jid}", k.get(url).get_data(as_text=True), url)
        self.assertNotIn("KEGIATAN WALIKOTA", dedi.get("/").get_data(as_text=True))                 # Beranda = buatan sendiri
        for url in (ALAMAT, f"{ALAMAT}/{jid}", f"{ALAMAT}/{jid}/unduh/docx"):
            self.assertEqual(eka.get(url).status_code, 403, url)
        self.assertEqual(eka.post(f"{ALAMAT}/hapus", data={"csrf_token": self.token(eka, "/akun"), "jadwal": jid}).status_code, 403)
        for url in ("/arsip", "/cari?q=resepsi", "/alat"):
            self.assertNotIn(ALAMAT, eka.get(url).get_data(as_text=True), url)
        self.assertEqual(self.kirim(dedi, f"{ALAMAT}/{jid}/proses", judul="KEGIATAN BARU").status_code, 302)
        self.assertIn("Diubah terakhir oleh Dedi", citra.get(f"{ALAMAT}/{jid}").get_data(as_text=True))

    def test_bentrok(self):
        """Dua orang membuka jadwal yang sama: simpan kedua tidak menimpa diam-diam."""
        self.tambah("citra", fitur=["jadwal_kegiatan"])
        citra = self.klien_baru("citra")
        self.kirim(self.klien, f"{ALAMAT}/proses")
        jid = self.db("SELECT id FROM jadwal_kegiatan")[0][0]
        self.db("UPDATE jadwal_kegiatan SET dibuat = '2026-12-01 08:00:00', diubah = '2026-12-01 08:00:00'")
        versi = "2026-12-01 08:00:00"
        self.assertIn(f'name="versi" value="{versi}"', self.klien.get(f"{ALAMAT}/{jid}").get_data(as_text=True))
        self.assertEqual(self.kirim(citra, f"{ALAMAT}/{jid}/proses", judul="PUNYA CITRA", versi=versi).status_code, 302)
        self.assertEqual(self.kirim(citra, f"{ALAMAT}/{jid}/proses", judul="PUNYA CITRA", versi=versi).status_code, 302)   # diri sendiri
        r = self.kirim(self.klien, f"{ALAMAT}/{jid}/proses", judul="PUNYA ADMIN", versi=versi)
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 409)
        self.assertIn("baru saja diubah oleh Citra", html)
        self.assertIn('value="PUNYA ADMIN"', html)                          # ketikan tidak hilang
        self.assertEqual(self.db("SELECT judul FROM jadwal_kegiatan"), [("PUNYA CITRA",)])
        self.assertEqual(self.kirim(self.klien, f"{ALAMAT}/{jid}/cetak", versi=versi).status_code, 409)
        # Isian salah tidak menghapus penjaga; kiriman ulang dari halaman peringatan = menimpa dengan sadar
        r = self.kirim(self.klien, f"{ALAMAT}/{jid}/proses", versi=versi, jk_tanggal=["", ""])
        self.assertIn(f'name="versi" value="{versi}"', r.get_data(as_text=True))
        baru = re.search(r'name="versi" value="([^"]+)"', html).group(1)
        self.assertEqual(self.kirim(self.klien, f"{ALAMAT}/{jid}/proses", judul="PUNYA ADMIN", versi=baru).status_code, 302)
        self.assertEqual(self.db("SELECT judul FROM jadwal_kegiatan"), [("PUNYA ADMIN",)])

    def test_tabel_ikut_cadangan(self):
        self.assertIn("jadwal_kegiatan", basisdata.TABEL_UTAMA)
        self.assertIn("jadwal_kegiatan", basisdata.LABEL_TABEL)


if __name__ == "__main__":
    unittest.main()
