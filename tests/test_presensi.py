"""Uji Laporan Presensi Mandiri (kelompok Kepegawaian): teks & tebakan waktu, templat tanpa data contoh, tabel surat
keterangan (satu baris per tanggal, sel gabung), PDF foto 2 per halaman A4 mendatar, alur web lengkap, hak akses, Cari,
Arsip, Cadangan, tata letak lewat LibreOffice (dilewati bila tidak ada). Semua data FIKTIF.
Jalankan: python -m unittest -v tests.test_presensi"""
import io
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from lxml import etree
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app import create_app
from app.db import ambil_db
from app.cadangan import basisdata
from app.modul.buat_spt import pengaturan
from app.modul.buat_spt.dokumen import teks_paragraf
from app.modul.kepegawaian.presensi import dokumen, foto_pdf, gabungan, layanan, teks
from app.modul.kepegawaian.presensi.templat import NAMA_TEMPLAT
from app.modul.pemecah_spt import pdf
from tests.test_aplikasi import jadikan_pengguna_biasa
from tests.test_cari_berita import AKAR, DasarWeb

TEMPLAT = {j: AKAR / "app/templat_docx" / n for j, n in NAMA_TEMPLAT.items()}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NILAI = {"periode": "September 2026", "nomor": "7", "tanggal": "1 Oktober 2026", "ttd_jabatan": "Kepala Bagian Contoh\nKota Uji",
         "ttd_nama": "Rudi Pejabat", "ttd_pangkat": "Pembina", "ttd_nip": "199001012012011001"}


def orang(nama, tanggal=(), resign=0, nip="197701102025210001"):
    return {"nama": nama, "nip": nip, "pangkat": "", "jabatan": "Operator Layanan Operasional", "resign": resign,
            "tanggal": [{"tanggal": t, "sesi": s, "ada_foto": f} for t, s, f in tanggal]}


def gambar(lebar=600, tinggi=800, fmt="JPEG", warna=(90, 120, 150)):
    b = io.BytesIO()
    Image.new("RGB", (lebar, tinggi), warna).save(b, fmt)
    return b.getvalue()


def badan(jalur):
    with zipfile.ZipFile(jalur) as z:
        return etree.fromstring(z.read("word/document.xml"))


def semua_teks(jalur):
    return "\n".join(teks_paragraf(p) for p in badan(jalur).iter(W + "p"))


class UjiTeks(unittest.TestCase):
    def test_tanggal_dan_nama(self):
        self.assertEqual(teks.hari_tanggal("2026-09-04"), "Jum’at / 04 September 2026")
        self.assertEqual(teks.tanggal_surat("2026-10-12", "2026-09"), "12 Oktober 2026")
        self.assertRegex(teks.tanggal_surat("", "2026-09"), "^\u00a0+2026$")
        self.assertRegex(teks.tanggal_surat("", "2026-12"), "^\u00a0+2027$")        # ditandatangani bulan berikutnya
        self.assertEqual(teks.nama_berkas("nota", "2026-09"), "1. Nota Dinas Gaji PPPK Paruh Waktu September 2026")
        minggu = teks.minggu_kalender("2026-09")
        self.assertEqual((minggu[0][0], minggu[0][1].day, minggu[-1][2].day), (None, 1, 30))

    def test_tebak_waktu(self):
        for nama, hasil in (("WhatsApp Image 2026-09-28 at 08.00.37.jpeg", ("2026-09-28", "masuk")),
                            ("IMG_20260918_171322.jpg", ("2026-09-18", "pulang")),
                            ("IMG-20260904-WA0012.jpg", ("2026-09-04", None)),
                            ("20260231_080000.jpg", None), ("foto.jpg", None), ("", None)):
            self.assertEqual(teks.tebak_waktu(nama), hasil, nama)


class UjiDokumen(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def test_templat_tanpa_data_contoh(self):
        for jenis, jalur in TEMPLAT.items():
            isi = semua_teks(jalur)
            for penanda in ("{periode}", "{nomor}", "{tanggal}", "{ttd_nama}", "{ttd_nip}"):
                self.assertIn(penanda, isi, jenis)
            self.assertIsNone(re.search(r"\b(19|20)\d{16}\b", isi), f"{jenis}: ada NIP di templat")
            with zipfile.ZipFile(jalur) as z:
                inti = z.read("docProps/core.xml").decode() if "docProps/core.xml" in z.namelist() else ""
            self.assertIsNone(re.search(r"<(dc:creator|cp:lastModifiedBy)>[^<]+<", inti), jenis)

    def test_isi_semua_penanda(self):
        for jenis, jalur in TEMPLAT.items():
            hasil = self.folder / f"{jenis}.docx"
            dokumen.buat_word(jalur, hasil, NILAI, [orang("Andi", [("2026-09-01", "masuk", 0)])] if jenis == "keterangan" else None)
            isi = semua_teks(hasil)
            self.assertNotRegex(isi, r"\{[a-z_]+\}")
            self.assertIn("September 2026", isi)
            self.assertIn("Rudi Pejabat", isi)

    def test_tabel_satu_baris_per_tanggal(self):
        hasil = self.folder / "k.docx"
        dokumen.buat_word(TEMPLAT["keterangan"], hasil, NILAI, [
            orang("Andi", [("2026-09-01", "masuk", 1), ("2026-09-01", "pulang", 1), ("2026-09-04", "pulang", 0)]),
            orang("Budi", resign=1), orang("Citra", [("2026-09-07", "masuk", 0)])])
        baris = [[" ".join(teks_paragraf(p) for p in tc.iter(W + "p")).strip() for tc in tr.findall(W + "tc")]
                 for tr in badan(hasil).iter(W + "tr")]
        i = next(n for n, b in enumerate(baris) if b[0] == "1")
        self.assertEqual([b[4:6] for b in baris[i:i + 5]], [
            ["Selasa / 01 September 2026", "Masuk (Pagi)"], ["Selasa / 01 September 2026", "Pulang (Sore)"],
            ["Jum’at / 04 September 2026", "Pulang (Sore)"], ["RESIGN", "RESIGN"], ["Senin / 07 September 2026", "Masuk (Pagi)"]])
        self.assertEqual([b[6] for b in baris[i:i + 5]], [teks.ALASAN_FOTO, "", teks.ALASAN, "RESIGN", teks.ALASAN])
        self.assertEqual([b[0] for b in baris[i:i + 5]], ["1", "", "", "2", "3"])

    def test_foto_utuh_dengan_nama_di_bawahnya(self):
        """2x2, 2x3, 3x3 di A4 tegak: foto utuh, tidak tumpang tindih, nama muat di dalam margin 0,8 cm."""
        ukuran = [(600, 800), (1600, 900), (900, 1600)]
        daftar = []
        for n, u in enumerate(ukuran * 2):
            jalur = self.folder / f"{n}.jpg"
            jalur.write_bytes(gambar(*u))
            daftar.append((jalur, ("Andi Contoh, S.Kom", "Zoë (Uji) \\ Contoh", "Nama Sangat Panjang " * 12)[n % 3]))
        margin = foto_pdf.MARGIN - 0.1
        self.assertAlmostEqual(foto_pdf.MARGIN / 72 * 2.54, 0.8)
        for per, jumlah in ((4, [4, 2]), (6, [6]), (9, [6])):
            lebar_hal, tinggi_hal = foto_pdf.LEBAR, foto_pdf.TINGGI
            for geser in range(3):
                kotak = []
                for n in range(per):
                    u = ukuran[(n + geser) % 3]
                    x, y, lb, tg = foto_pdf.kotak_foto(n, *u, per)
                    self.assertAlmostEqual(lb / tg, u[0] / u[1], places=4)                # proporsi asli
                    y, tg = y - foto_pdf.RUANG_NAMA, tg + foto_pdf.RUANG_NAMA             # termasuk ruang nama
                    self.assertTrue(x >= margin and y >= margin and x + lb <= lebar_hal - margin and y + tg <= tinggi_hal - margin)
                    for a, b, c, d in kotak:
                        self.assertTrue(x >= a + c or a >= x + lb or y >= b + d or b >= y + tg)
                    kotak.append((x, y, lb, tg))
            tujuan = self.folder / f"f{per}.pdf"
            foto_pdf.buat_pdf(daftar, tujuan, "Foto", per)
            hal = PdfReader(tujuan).pages
            self.assertEqual([len(h.images) for h in hal], jumlah)
            self.assertLess(hal[0].mediabox.width, hal[0].mediabox.height)                # tegak
            isi = "\n".join(h.extract_text() for h in hal)
            for nama in ("Andi Contoh, S.Kom", "Zoë (Uji) \\ Contoh", "Nama Sangat Panjang"):
                self.assertEqual(isi.count(nama) >= 2, True, (per, nama, isi))
            self.assertIn("...", isi)                                                    # terlalu panjang -> dipotong

    def test_nama_tidak_terpotong_di_bawah_foto_sempit(self):
        (self.folder / "s.jpg").write_bytes(gambar(100, 1600))
        for per in foto_pdf.TATA_LETAK:
            foto_pdf.buat_pdf([(self.folder / "s.jpg", "Nama Pegawai Contoh, S.Kom")], self.folder / "s.pdf", "Foto", per)
            self.assertEqual(PdfReader(self.folder / "s.pdf").pages[0].extract_text().strip(), "Nama Pegawai Contoh, S.Kom")

    def test_gabungan_di_bawah_1_mb(self):
        """Foto penuh derau (paling sulit dikecilkan) tetap muat; sedikit foto -> mutu lebih tinggi; urutan surat lalu foto."""
        surat = []
        for n in range(3):
            w = PdfWriter()
            w.add_blank_page(595 + n, 842)
            w.write(self.folder / f"s{n}.pdf")
            surat.append(self.folder / f"s{n}.pdf")
        foto = []
        for n in range(12):
            derau = Image.effect_noise((600, 800), 8 + n).convert("RGB")
            derau.save(self.folder / f"d{n}.jpg", quality=90)
            foto.append((self.folder / f"d{n}.jpg", f"Pegawai {n}"))
        batas = 400_000
        isi = gabungan.buat(surat, foto, "Paket", batas=batas)
        self.assertTrue(batas * 0.85 < len(isi) <= batas, len(isi))
        hal = PdfReader(io.BytesIO(isi)).pages
        self.assertEqual([round(h.mediabox.width) for h in hal[:3]], [595, 596, 597])
        self.assertEqual([len(h.images) for h in hal[3:]], [9, 3])
        self.assertIn("Pegawai 11", hal[4].extract_text())
        self.assertEqual({o["/Filter"] for o in (x.get_object() for x in hal[3]["/Resources"]["/XObject"].values())}, {"/JPXDecode"})
        self.assertGreater(len(gabungan.buat(surat, foto, "Paket", batas=50_000)), 50_000)      # mustahil -> yang terkecil, tidak gagal
        self.assertLess(len(gabungan.buat(surat, [], "Paket")), 10_000)                   # tanpa foto

    def test_nomor_sk_nota_dinas(self):
        isi = semua_teks(TEMPLAT["nota"])
        self.assertIn("dengan nomor: 800.1.13.2/1545.K tanggal 1 Oktober 2026. Dengan ini", isi)
        self.assertNotIn("1530.K", isi)

    @unittest.skipUnless(pdf.pengonversi_tersedia(), "LibreOffice/Word tidak tersedia")
    def test_tata_letak_pdf(self):
        """Nota & pengantar satu halaman; pegawai tidak terpecah antarhalaman, judul tabel berulang, tanda tangan utuh."""
        banyak = [orang(f"Pegawai {n:02d}", [(f"2026-09-{d:02d}", "masuk", d % 2) for d in range(1, 2 + n % 6)]) for n in range(1, 21)]
        jalur = []
        for jenis, t in TEMPLAT.items():
            jalur.append(self.folder / f"{jenis}.docx")
            dokumen.buat_word(t, jalur[-1], NILAI, banyak if jenis == "keterangan" else None)
        # Server tanpa font Calibri/Carlito memakai font pengganti yang lebih lebar: tabel tetap harus muat
        jalur.append(self.folder / "lebar.docx")
        with zipfile.ZipFile(self.folder / "keterangan.docx") as asal, zipfile.ZipFile(jalur[-1], "w") as z:
            for e in asal.infolist():
                z.writestr(e, asal.read(e).replace(b"Calibri", b"Liberation Sans"))
        self.assertIsNone(pdf.konversi_ke_pdf(jalur, self.folder).galat)
        halaman = {j.stem: [h for h in subprocess.run(["pdftotext", "-layout", str(j.with_suffix(".pdf")), "-"], capture_output=True,
                            text=True, check=True).stdout.split("\f") if h.strip()] for j in jalur}
        self.assertEqual((len(halaman["nota"]), len(halaman["pengantar"])), (1, 1))
        for jenis in ("keterangan", "lebar"):
            with self.subTest(jenis):
                ket = halaman[jenis]
                self.assertGreater(len(ket), 1)
                for o in banyak:
                    hal = [h for h in ket if o["nama"] in h]
                    self.assertEqual(len(hal), 1)
                for h in ket:                                     # jumlah tanggal di halaman = tanggal pegawai yang namanya di situ
                    harap = sum(len(o["tanggal"]) for o in banyak if o["nama"] in h)
                    self.assertEqual(len(re.findall(r"/ \d\d September 2026", h)), harap)
                    self.assertTrue(not harap or ("JABATAN" in h and "PANGKAT/" in h))
                self.assertEqual([("Rudi Pejabat" in h, "199001012012011001" in h) for h in ket][-1], (True, True))


class DasarPresensi(DasarWeb):
    URL = "/kepegawaian/presensi"

    def setUp(self):
        super().setUp()
        with self.app.app_context():
            for nama, nip, pangkat in (("Citra Lestari", "198801102025212002", ""), ("Andi Pratama", "197701102025211001", ""),
                                       ("Eko Penuh", "199001102025211003", "Gol. IX"), ("Rudi Pejabat", "199001012012011001", "Pembina")):
                pengaturan.impor_petugas([{"baris": 1, "nama": nama, "nip": nip, "pangkat": pangkat, "jabatan": "Operator Layanan Operasional", "tugas": []}])
            ambil_db().execute("INSERT INTO spt_penandatangan (nama, nip, pangkat, jabatan, bawaan, urutan) "
                               "VALUES ('Rudi Pejabat', '199001012012011001', 'Pembina', 'Kepala Bagian Contoh', 1, 1)")
            ambil_db().commit()

    def kirim(self, url, **data):
        return self.klien.post(self.URL + url, data={"csrf_token": self.token(self.URL + "/baru"), **data},
                               content_type="multipart/form-data")

    def paket(self, bulan="9", **data):
        r = self.kirim("/baru", bulan=bulan, tahun="2026", **data)
        self.assertEqual(r.status_code, 302)
        return int(r.location.rsplit("/", 1)[1])

    def petugas(self, nama):
        return str(self.sql("SELECT id FROM spt_petugas WHERE nama = ?", nama)[0][0])

    def orang(self, nama="Andi Pratama"):
        return self.sql("SELECT p.id FROM presensi_pegawai p LEFT JOIN spt_petugas s ON s.id = p.petugas_id "
                        "WHERE COALESCE(s.nama, p.nama) = ? ORDER BY p.id DESC", nama)[0][0]

    def isi(self, pid, nama="Andi Pratama", foto=(), **data):
        berkas = {"foto": [(io.BytesIO(b), n) for n, b in foto]} if foto else {}
        return self.kirim(f"/{pid}/pegawai/{self.orang(nama)}", **{"aksi": "simpan", **data}, **berkas)

    def teks(self, url):
        return self.klien.get(self.URL + url).get_data(as_text=True)


class UjiWeb(DasarPresensi):
    def test_alur_lengkap(self):
        pid = self.paket()
        teks_detail = self.teks(f"/{pid}")
        self.assertIn("Belum ada pegawai", teks_detail)
        self.assertRegex(teks_detail, r'data-saring-teks="Andi Pratama[^>]*data-saring-kelompok="pw"')
        self.assertRegex(teks_detail, r'data-saring-teks="Eko Penuh[^>]*data-saring-kelompok="lain"')     # PPPK penuh waktu
        self.kirim(f"/{pid}/pegawai", petugas=[self.petugas("Citra Lestari"), self.petugas("Andi Pratama")])
        daftar = self.teks(f"/{pid}")
        self.assertLess(daftar.index(">Andi Pratama<"), daftar.index(">Citra Lestari<"))                  # urut NIP
        # Belum lengkap -> tidak ada berkas
        r = self.kirim(f"/{pid}/proses", format="word", penandatangan_id="1")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM presensi_berkas")[0][0], 0)
        # Tanggal (di luar periode & sampah dibuang) + dua foto: satu dipasangkan dari nama berkas
        self.isi(pid, hari=["2026-09-02:masuk", "2026-09-04:pulang", "2026-10-01:masuk", "x:masuk", "2026-09-03:siang"],
                 foto=[("WhatsApp Image 2026-09-02 at 07.58.11.jpeg", gambar()), ("lain.png", gambar(fmt="PNG")), ("a.txt", b"bukan")])
        self.assertEqual(self.sql("SELECT tanggal, sesi FROM presensi_tanggal ORDER BY tanggal"),
                         [("2026-09-02", "masuk"), ("2026-09-04", "pulang")])
        foto = self.sql("SELECT id, tanggal_id IS NOT NULL FROM presensi_foto ORDER BY id")
        self.assertEqual([f[1] for f in foto], [1, 0])
        self.assertIn("1 foto belum dipasangkan", self.teks(f"/{pid}"))
        self.assertRegex(self.teks(f"/{pid}"), r'data-tombol-progres="Membuat berkas…" disabled')
        r = self.isi(pid, aksi="berikut", hari=["2026-09-02:masuk", "2026-09-04:pulang"],
                     **{f"foto_{foto[0][0]}": "2026-09-02:masuk", f"foto_{foto[1][0]}": "2026-09-04:pulang"})
        self.assertTrue(r.location.endswith(f"/pegawai/{self.orang('Citra Lestari')}"))
        self.isi(pid, "Citra Lestari", resign="1")
        r = self.kirim(f"/{pid}/proses", format="word", penandatangan_id="1", nota_nomor="800.1.13.2/112", pengantar_nomor="800.1.11.1/45",
                       pengantar_tanggal="2026-10-12")
        self.assertTrue(r.location.endswith("#hasil"))
        self.assertEqual(self.sql("SELECT nota_nomor, status, perlu_buat FROM presensi_paket"), [("112", "sukses", 0)])
        folder = self.instance / "data/presensi" / str(pid) / "hasil"
        self.assertEqual(sorted(f.suffix for f in folder.iterdir()), [".docx", ".docx", ".docx", ".pdf"])
        self.assertIn("800.1.13.2/112", semua_teks(folder / (teks.nama_berkas("nota", "2026-09") + ".docx")))
        # Surat keterangan = lampiran surat pengantar: nomornya sama
        self.assertIn("Nomor: 800.1.11.1/45", semua_teks(folder / (teks.nama_berkas("pengantar", "2026-09") + ".docx")))
        self.assertIn("Lampiran : 800.1.11.1/45", semua_teks(folder / (teks.nama_berkas("keterangan", "2026-09") + ".docx")))
        self.assertNotIn('name="keterangan_nomor"', self.teks(f"/{pid}"))
        ket = semua_teks(folder / (teks.nama_berkas("keterangan", "2026-09") + ".docx"))
        self.assertEqual((ket.count("(Timestamp)"), ket.count("RESIGN")), (1, 3))
        self.assertIn("12 Oktober 2026", semua_teks(folder / (teks.nama_berkas("pengantar", "2026-09") + ".docx")))
        self.assertEqual(len(PdfReader(folder / (teks.nama_berkas("foto", "2026-09") + ".pdf")).pages), 1)
        # Unduh satuan, ZIP, foto
        for b in self.sql("SELECT id, nama_docx IS NOT NULL FROM presensi_berkas"):
            r = self.klien.get(f"{self.URL}/unduh/{b[0]}/{'docx' if b[1] else 'pdf'}")
            self.assertEqual(r.status_code, 200)
            r.close()
        r = self.klien.get(f"{self.URL}/{pid}/zip")
        self.assertEqual(len(zipfile.ZipFile(io.BytesIO(r.data)).namelist()), 4)
        r = self.klien.get(f"{self.URL}/{pid}/foto/{foto[0][0]}")
        self.assertEqual(r.mimetype, "image/jpeg")
        r.close()
        # Muncul di Arsip & Cari; perubahan menandai "perlu dibuat ulang"
        self.assertIn("Surat Pengantar Tidak Melakukan", self.klien.get("/arsip").get_data(as_text=True))
        for q in ("Andi Pratama", "September 2026", "presensi"):
            kelompok = {k["id"]: k for k in self.klien.get("/cari/saran", query_string={"q": q}).get_json()["kelompok"]}
            self.assertEqual(kelompok["presensi_mandiri"]["total"], 1, q)
        self.isi(pid, hari=["2026-09-02:masuk"])
        self.assertEqual(self.sql("SELECT perlu_buat FROM presensi_paket"), [(1,)])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM presensi_foto WHERE tanggal_id IS NULL")[0][0], 1)  # tanggal dilepas
        # Simpan tanpa perubahan tidak menandai apa pun
        self.sql("UPDATE presensi_paket SET perlu_buat = 0")
        self.isi(pid, hari=["2026-09-02:masuk"])
        self.assertEqual(self.sql("SELECT perlu_buat FROM presensi_paket"), [(0,)])

    def test_periode_salah_dan_tanggal_salah(self):
        r = self.kirim("/baru", bulan="9", tahun="26")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Pilih bulan dan isi tahun", r.get_data(as_text=True))
        r = self.kirim(f"/{self.paket()}/simpan", nota_tanggal="2026-13-40", format="word", penandatangan_id="1")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Tanggal tidak valid.", r.get_data(as_text=True))

    def test_pegawai_manual_kembar_dan_resign_terbawa(self):
        pid = self.paket()
        r = self.kirim(f"/{pid}/pegawai", nama_manual="DEDI KURNIAWAN", nip_manual="198801102025211009", jabatan_manual="Penata")
        self.assertIn("/pegawai/", r.location)                                       # satu orang -> langsung ke halamannya
        self.assertIn("Dedi Kurniawan", self.teks(f"/{pid}"))
        self.kirim(f"/{pid}/pegawai", nama_manual="dedi kurniawan")
        self.kirim(f"/{pid}/pegawai", nama_manual="andi pratama")                     # ternyata terdaftar
        self.assertEqual(self.sql("SELECT COUNT(*), COUNT(petugas_id) FROM presensi_pegawai")[0], (2, 1))
        self.isi(pid, "Dedi Kurniawan", resign="1", nama_manual="Dedi Kurniawan", nip_manual="1", jabatan_manual="Penata Baru")
        self.assertIn("Sertakan pegawai RESIGN", self.teks("/baru"))
        baru = self.paket(bulan="10", resign="1")
        self.assertEqual(self.sql("SELECT nama, jabatan, resign FROM presensi_pegawai WHERE paket_id = ?", baru),
                         [("Dedi Kurniawan", "Penata Baru", 1)])
        # NIP petugas diperbaiki di Pengaturan -> langsung ikut
        self.sql("UPDATE spt_petugas SET nip = '111' WHERE nama = 'Andi Pratama'")
        self.assertIn("111", self.teks(f"/{pid}/pegawai/{self.orang()}"))

    def test_hapus_foto_pegawai_paket(self):
        pid = self.paket()
        self.kirim(f"/{pid}/pegawai", petugas=self.petugas("Andi Pratama"))
        self.isi(pid, foto=[("a.jpg", gambar()), ("b.jpg", gambar())])
        folder = self.instance / "data/presensi" / str(pid) / "foto"
        fid = self.sql("SELECT id FROM presensi_foto")[0][0]
        self.isi(pid, aksi=f"hapus-foto:{fid}")
        self.assertEqual((len(list(folder.iterdir())), self.sql("SELECT COUNT(*) FROM presensi_foto")[0][0]), (1, 1))
        self.kirim(f"/{pid}/pegawai/{self.orang()}/hapus")
        self.assertEqual((len(list(folder.iterdir())), self.sql("SELECT COUNT(*) FROM presensi_foto")[0][0]), (0, 0))
        self.kirim("/hapus", paket=str(pid))
        self.assertFalse(folder.parent.exists())
        self.assertEqual(self.sql("SELECT COUNT(*) FROM presensi_paket")[0][0], 0)

    def test_nomor_lama_disatukan_saat_aplikasi_dinyalakan(self):
        self.paket()
        for lama, hasil in ((("", "45"), "45"), (("800.1.11.1/7", ""), "7"), (("8", "9"), "8"), (("3", "3"), "3")):
            self.sql(f"UPDATE presensi_paket SET pengantar_nomor = '{lama[0]}', keterangan_nomor = '{lama[1]}', perlu_buat = 0")
            for _ in range(2):
                create_app(instance_path=str(self.instance))
            self.assertEqual(self.sql("SELECT pengantar_nomor, keterangan_nomor, perlu_buat FROM presensi_paket"),
                             [(hasil, hasil, int(lama != ("3", "3")))])

    def test_tanggal_foto_lewat_modal_satu_presensi_satu_foto(self):
        pid = self.paket()
        self.kirim(f"/{pid}/pegawai", petugas=self.petugas("Andi Pratama"))
        self.isi(pid, hari=["2026-09-02:masuk", "2026-09-02:pulang"], foto=[("a.jpg", gambar()), ("b.jpg", gambar())])
        a, b = [f[0] for f in self.sql("SELECT id FROM presensi_foto ORDER BY id")]
        html = self.teks(f"/{pid}/pegawai/{self.orang()}")
        self.assertNotIn("<select", html[html.index("<main"):])                        # tombol + modal, bukan dropdown
        self.assertIn('id="dialog-pasangan"', html)
        self.assertEqual(html.count("data-pilih-pasangan"), 2)
        self.assertRegex(html, rf'type="hidden" name="foto_{a}" value=""')
        # Presensi yang sama untuk dua foto: hanya yang pertama yang dipakai
        hari = ["2026-09-02:masuk", "2026-09-02:pulang"]
        pasangan = lambda: self.sql("SELECT f.id, t.sesi FROM presensi_foto f LEFT JOIN presensi_tanggal t ON t.id = f.tanggal_id ORDER BY f.id")  # noqa: E731
        self.isi(pid, hari=hari, **{f"foto_{a}": hari[0], f"foto_{b}": hari[0]})
        self.assertEqual(pasangan(), [(a, "masuk"), (b, None)])
        self.isi(pid, hari=hari, **{f"foto_{b}": hari[0]})                             # foto a tidak ikut dikirim -> tetap
        self.assertEqual(pasangan(), [(a, "masuk"), (b, None)])
        self.isi(pid, hari=hari, **{f"foto_{a}": hari[1], f"foto_{b}": hari[0]})       # bertukar
        self.assertEqual(pasangan(), [(a, "pulang"), (b, "masuk")])
        self.assertIn("Rabu 2 Sep · Pulang</button>", self.teks(f"/{pid}/pegawai/{self.orang()}"))

    def test_berkas_terkunci_dan_pdf_gagal(self):
        pid = self.paket()
        self.kirim(f"/{pid}/pegawai", petugas=self.petugas("Andi Pratama"))
        self.isi(pid, hari=["2026-09-02:masuk"], foto=[("2026-09-02 08.00.jpg", gambar())])
        with mock.patch.object(pdf, "konversi_ke_pdf", return_value=mock.Mock(galat="Word macet.")):
            self.kirim(f"/{pid}/proses", format="pdf", penandatangan_id="1")
        self.assertEqual(self.sql("SELECT status FROM presensi_paket"), [("sebagian",)])
        self.assertEqual(self.sql("SELECT COUNT(nama_docx), COUNT(nama_pdf) FROM presensi_berkas"), [(3, 1)])     # lembar foto tetap PDF
        lama = self.sql("SELECT id FROM presensi_berkas")
        with mock.patch.object(layanan, "_ganti_isi_folder", side_effect=layanan.GalatBerkas("Sedang dibuka.")):
            self.kirim(f"/{pid}/proses", format="word", penandatangan_id="1")
        self.assertEqual(self.sql("SELECT id FROM presensi_berkas"), lama)
        self.assertEqual(list((self.instance / "tmp/presensi").iterdir()), [])

    @unittest.skipUnless(pdf.pengonversi_tersedia(), "LibreOffice/Word tidak tersedia")
    def test_pdf_gabungan_lewat_web(self):
        pid = self.paket()
        self.kirim(f"/{pid}/pegawai", petugas=self.petugas("Andi Pratama"))
        self.isi(pid, hari=["2026-09-02:masuk"], foto=[("2026-09-02 08.00.jpg", gambar())])
        self.kirim(f"/{pid}/proses", format="keduanya", penandatangan_id="1")
        self.assertEqual(self.sql("SELECT status FROM presensi_paket"), [("sukses",)])
        bid = self.sql("SELECT id FROM presensi_berkas WHERE jenis = 'gabungan'")[0][0]
        r = self.klien.get(f"{self.URL}/unduh/{bid}/pdf")
        self.assertLess(len(r.data), 1_000_000)
        hal = PdfReader(io.BytesIO(r.data)).pages
        self.assertEqual(len(hal), 4)
        self.assertIn("NOTA DINAS", hal[0].extract_text())
        self.assertIn("Andi Pratama", hal[3].extract_text())
        r.close()
        self.assertIn("PDF gabungan", self.teks(f"/{pid}"))
        # "Unduh PDF saja" = seluruh PDF tanpa Word
        self.assertIn("Unduh PDF saja (ZIP)", self.teks(f"/{pid}"))
        r = self.klien.get(f"{self.URL}/{pid}/zip?jenis=pdf")
        self.assertIn("(PDF).zip", r.headers["Content-Disposition"])
        nama = zipfile.ZipFile(io.BytesIO(r.data)).namelist()
        self.assertEqual((len(nama), {n[-4:] for n in nama}), (5, {".pdf"}))
        # Format Word saja -> tidak ada PDF surat, jadi tidak ada gabungan
        self.kirim(f"/{pid}/proses", format="word", penandatangan_id="1")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM presensi_berkas WHERE jenis = 'gabungan'"), [(0,)])
        self.assertNotIn("Unduh PDF saja", self.teks(f"/{pid}"))

    def test_jumlah_foto_harus_sama_dengan_presensi(self):
        """Kurang/lebih = peringatan: isian tetap tersimpan, tetapi berkas tidak bisa dibuat."""
        pid = self.paket()
        self.kirim(f"/{pid}/pegawai", petugas=[self.petugas("Andi Pratama"), self.petugas("Citra Lestari")])
        self.isi(pid, "Citra Lestari", resign="1")                                     # RESIGN tidak memakai foto
        hal = f"/{pid}/pegawai/{self.orang()}"
        foto = [(f"2026-09-0{h} 08.00.jpg", gambar()) for h in (2, 3)]
        for hari, unggah, pesan, lencana in (((2, 3, 4), foto, "2 foto untuk 3 presensi, kurang 1", "Kurang 1 foto"),
                                             ((2,), (), "2 foto untuk 1 presensi, lebih 1", "Lebih 1 foto")):
            r = self.isi(pid, hari=[f"2026-09-0{h}:masuk" for h in hari], foto=unggah)
            self.assertEqual(r.status_code, 302)
            self.assertEqual(self.sql("SELECT (SELECT COUNT(*) FROM presensi_tanggal), (SELECT COUNT(*) FROM presensi_foto)"),
                             [(len(hari), 2)])                                         # tersimpan
            html = self.teks(hal)
            self.assertIn(f"Andi Pratama: {pesan}. Berkas belum bisa dibuat.", html)
            self.assertIn(f"<span data-teks-selisih>{pesan}</span>", html)
            self.kirim(f"/{pid}/proses", format="word", penandatangan_id="1")
            self.assertEqual(self.sql("SELECT COUNT(*) FROM presensi_berkas"), [(0,)])
            html = self.teks(f"/{pid}")
            self.assertIn(f"Berkas belum dibuat: Andi Pratama: {pesan}.", html)
            self.assertIn(lencana, html)
            self.assertRegex(html, r'data-tombol-progres="Membuat berkas…" disabled')
        a, b = [f[0] for f in self.sql("SELECT id FROM presensi_foto ORDER BY id")]
        self.isi(pid, hari=["2026-09-02:masuk", "2026-09-03:masuk"], **{f"foto_{b}": "2026-09-03:masuk"})
        self.assertRegex(self.teks(hal), r"data-selisih-foto hidden")
        self.assertNotRegex(self.teks(f"/{pid}"), r'data-tombol-progres="Membuat berkas…" disabled')
        self.kirim(f"/{pid}/proses", format="word", penandatangan_id="1")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM presensi_berkas"), [(4,)])

    def test_tata_letak_foto_dipilih_dan_dilihat(self):
        pid = self.paket()
        self.kirim(f"/{pid}/pegawai", petugas=self.petugas("Andi Pratama"))
        self.assertNotIn("lembar-foto", self.teks(f"/{pid}"))                          # belum ada foto
        self.assertEqual(self.klien.get(f"{self.URL}/{pid}/lembar-foto/9").status_code, 404)
        self.isi(pid, hari=[f"2026-09-{h:02d}:masuk" for h in range(1, 6)],
                 foto=[(f"2026-09-{h:02d} 08.00.jpg", gambar()) for h in range(1, 6)])
        for per, halaman in ((4, [4, 1]), (6, [5]), (9, [5])):
            r = self.klien.get(f"{self.URL}/{pid}/lembar-foto/{per}")
            self.assertEqual((r.mimetype, r.headers["Cache-Control"]), ("application/pdf", "no-store"))
            self.assertNotIn("attachment", r.headers.get("Content-Disposition", ""))
            self.assertEqual([len(h.images) for h in PdfReader(io.BytesIO(r.data)).pages], halaman)
        self.assertEqual(self.klien.get(f"{self.URL}/{pid}/lembar-foto/5").status_code, 404)
        self.assertEqual(self.sql("SELECT foto_per_halaman FROM presensi_paket"), [(9,)])                 # melihat tidak menyimpan
        self.kirim(f"/{pid}/proses", format="word", penandatangan_id="1", foto_per_halaman="4")
        berkas = self.instance / "data/presensi" / str(pid) / "hasil" / (teks.nama_berkas("foto", "2026-09") + ".pdf")
        self.assertEqual(len(PdfReader(berkas).pages), 2)
        self.kirim(f"/{pid}/simpan", format="word", penandatangan_id="1", foto_per_halaman="7")           # tak dikenal -> tetap
        self.assertEqual(self.sql("SELECT foto_per_halaman, perlu_buat FROM presensi_paket"), [(4, 0)])
        self.kirim("/baru", tahun="2026", bulan="10")                                  # paket baru mengikuti yang terakhir
        self.assertEqual(self.sql("SELECT foto_per_halaman FROM presensi_paket ORDER BY id"), [(4,), (4,)])

    def test_milik_pengguna_lain(self):
        pid = self.paket()
        self.kirim(f"/{pid}/pegawai", petugas=self.petugas("Andi Pratama"))
        self.isi(pid, hari=["2026-09-02:masuk"], foto=[("2026-09-02 08.00.jpg", gambar())])
        self.kirim(f"/{pid}/proses", format="word", penandatangan_id="1")
        fid, bid = self.sql("SELECT id FROM presensi_foto")[0][0], self.sql("SELECT id FROM presensi_berkas")[0][0]
        jadikan_pengguna_biasa(self.app)
        self.sql("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token) VALUES ('Lain', 'lain', 'x', 'y')")
        self.sql("UPDATE presensi_paket SET pengguna_id = (SELECT id FROM pengguna WHERE nama_pengguna = 'lain')")
        for url in (f"/{pid}", f"/{pid}/zip", f"/{pid}/foto/{fid}", f"/{pid}/lembar-foto/9", f"/{pid}/pegawai/{self.orang()}", f"/unduh/{bid}/docx"):
            self.assertEqual(self.klien.get(self.URL + url).status_code, 404, url)
        for url in (f"/{pid}/simpan", f"/{pid}/proses", f"/{pid}/pegawai", f"/{pid}/pegawai/{self.orang()}",
                    f"/{pid}/pegawai/{self.orang()}/hapus"):
            self.assertEqual(self.kirim(url).status_code, 404, url)
        self.kirim("/hapus", paket=str(pid))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM presensi_paket")[0][0], 1)
        self.assertNotIn(f"/{pid}\"", self.teks(""))
        # Foto/pegawai milik paket lain tidak bisa dibuka lewat paket sendiri
        sendiri = self.paket()
        self.assertEqual(self.klien.get(f"{self.URL}/{sendiri}/foto/{fid}").status_code, 404)
        self.assertEqual(self.klien.get(f"{self.URL}/{sendiri}/pegawai/{self.orang()}").status_code, 404)

    def test_tabel_ikut_cadangan(self):
        for t in ("presensi_paket", "presensi_pegawai", "presensi_tanggal", "presensi_foto", "presensi_berkas"):
            self.assertIn(t, basisdata.TABEL_UTAMA)
            self.assertIn(t, basisdata.LABEL_TABEL)


if __name__ == "__main__":
    unittest.main()
