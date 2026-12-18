"""Uji impor Daftar petugas dari Excel/CSV dan "Ambil dari daftar petugas" di Penandatangan SPT.

Berkas contoh dibangun di sini dengan data FIKTIF mengikuti format daftar absensi kantor (judul di atas, kolom
"NAMA/NIP", "PANGKAT/ GOL. RUANG", baris judul bagian bergabung, tugas dipisah "/"). Berkas asli tidak di-commit.
"""
import io
import re
import sqlite3
import unittest
import zipfile
from contextlib import closing
from xml.sax.saxutils import escape

from app.modul.buat_spt import impor_excel as ie
from app.nama import nama_rapi
from tests.test_cari_berita import DasarWeb

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

# Baris format absensi kantor (fiktif). None = sel kosong; ("n", "...") = sel ANGKA; ("i", "...") = inlineStr.
BARIS_ABSENSI = [
    ["ABSENSI"],
    ["BAGIAN CONTOH"],
    [],
    [],
    ["NO", "NAMA/NIP", "PANGKAT/ GOL. RUANG", "JABATAN", "URAIAN TUGAS"],
    [("n", "1"), "BUDI SANTOSO, S.STP, M.M. / 199001012015011001", "Pembina (IV/a)", "Kepala Bagian", "Kepala Bagian "],
    ["PROTOKOL"],
    [("n", "2"), "CITRA LESTARI, S.Sos. / 199202022020122002", "Gol. IX", "Staf  Protokol ( BKO )",
     "Persiapan Lokasi Acara/Master Of Ceremony (MC)"],
    [("n", "3"), "DEDI PURNAMA", None, "Operator Layanan Operasional", "Persiapan Lokasi Acara"],
    ["DOKUMENTASI"],
    [("n", "4"), ("i", "EKA PUTRI /198001012005012003"), None, "Penelaah Teknis Kebijakan", "Fotografer"],
    [("n", "5"), "FAJAR", None, None, "Reporter"],                       # jabatan kosong -> dilewati
    [("n", "6"), "Budi Santoso, S.STP, M.M.", None, "Staf", "Reporter"],   # nama sama dengan baris 6
    [],
]


def _kolom(i):
    return chr(65 + i)


def buat_xlsx(baris, judul_lembar="daftar hadir lembur", lembar_lain=False, bersama_ekstra=""):
    """.xlsx minimal dengan sharedStrings (satu entri rich text), inlineStr, sel angka, dan mergeCell."""
    bersama, indeks = [], {}

    def ss(teks):
        if teks not in indeks:
            indeks[teks] = len(bersama)
            bersama.append(teks)
        return indeks[teks]

    xml_baris = []
    for r, isi in enumerate(baris, start=1):
        sel = []
        for c, nilai in enumerate(isi):
            ref = f"{_kolom(c)}{r}"
            if nilai is None:
                sel.append(f'<c r="{ref}"/>')
            elif isinstance(nilai, tuple) and nilai[0] == "n":
                sel.append(f'<c r="{ref}"><v>{nilai[1]}</v></c>')
            elif isinstance(nilai, tuple) and nilai[0] == "i":
                sel.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(nilai[1])}</t></is></c>')
            else:
                sel.append(f'<c r="{ref}" t="s"><v>{ss(nilai)}</v></c>')
        xml_baris.append(f'<row r="{r}">{"".join(sel)}</row>')
    # Entri sharedStrings: teks biasa, kecuali "Kepala Bagian " sebagai rich text dua run + teks fonetik
    si = []
    for t in bersama:
        if t == "Kepala Bagian ":
            si.append('<si><r><rPr><b/></rPr><t>Kepala </t></r><r><t xml:space="preserve">Bagian </t></r>'
                      '<rPh sb="0" eb="1"><t>X</t></rPh></si>')
        else:
            si.append(f'<si><t xml:space="preserve">{escape(t)}</t></si>')
    lembar = (f'<worksheet xmlns="{NS}"><sheetData>{"".join(xml_baris)}</sheetData>'
              '<mergeCells count="1"><mergeCell ref="A7:E7"/></mergeCells></worksheet>')
    sheets = f'<sheet name="{judul_lembar}" sheetId="1" r:id="rId9"/>'
    rels = ('<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'worksheet" Target="worksheets/lembar_utama.xml"/>')
    berkas = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        "xl/workbook.xml": (f'<workbook xmlns="{NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/'
                            f'relationships"><sheets>{sheets}</sheets></workbook>'),
        "xl/_rels/workbook.xml.rels": ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                                       f'relationships">{rels}</Relationships>'),
        "xl/sharedStrings.xml": f'{bersama_ekstra}<sst xmlns="{NS}">{"".join(si)}</sst>',
        "xl/worksheets/lembar_utama.xml": lembar,
    }
    if lembar_lain:     # lembar kedua (tidak ikut dibaca) di urutan nama berkas "sheet1.xml"
        berkas["xl/worksheets/sheet1.xml"] = (f'<worksheet xmlns="{NS}"><sheetData><row r="1"><c r="A1" '
                                              't="inlineStr"><is><t>SALAH</t></is></c></row></sheetData></worksheet>')
    keluaran = io.BytesIO()
    with zipfile.ZipFile(keluaran, "w") as z:
        for nama, isi in berkas.items():
            z.writestr(nama, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + isi
                       if not isi.startswith("<!DOCTYPE") and not isi.startswith("<?xml") else isi)
    return keluaran.getvalue()


class UjiPembacaExcel(unittest.TestCase):
    def baris(self, **k):
        return ie.baris_petugas(ie.baca_tabel(buat_xlsx(BARIS_ABSENSI, **k), "Absensi.XLSX"))

    def test_format_absensi_kantor(self):
        b = self.baris(lembar_lain=True)
        self.assertEqual([x["baris"] for x in b], [6, 8, 9, 11, 12, 13])     # judul bagian & baris kosong dilewati
        self.assertEqual(b[0], {"baris": 6, "nama": "BUDI SANTOSO, S.STP, M.M.", "nip": "199001012015011001",
                                "pangkat": "Pembina (IV/a)", "jabatan": "Kepala Bagian",
                                "tugas": ["Kepala Bagian"]})              # rich text digabung, rPh dibuang
        self.assertEqual(b[1]["tugas"], ["Persiapan Lokasi Acara", "Master Of Ceremony (MC)"])   # "/" = tugas ke-2
        self.assertEqual(b[1]["jabatan"], "Staf  Protokol (BKO)")
        self.assertEqual((b[2]["nama"], b[2]["nip"]), ("DEDI PURNAMA", ""))  # tanpa NIP
        self.assertEqual((b[3]["nama"], b[3]["nip"]), ("EKA PUTRI", "198001012005012003"))   # inlineStr, "/" rapat

    def test_pisah_nama_nip_dan_tugas(self):
        self.assertEqual(ie.pisah_nama_nip("A, S.E / 1990 0101 2015"), ("A, S.E", "199001012015"))
        self.assertEqual(ie.pisah_nama_nip("NAMA / "), ("NAMA", ""))
        self.assertEqual(ie.pisah_nama_nip("NAMA S/O BUDI"), ("NAMA S/O BUDI", ""))   # "/" tanpa angka = bagian nama
        self.assertEqual(ie.pisah_tugas(" a / b //c "), ["a", "b", "c"])

    def test_kolom_terpisah_dan_tugas_beberapa_kolom(self):
        tabel = [["Nama", "NIP", "Golongan", "Jabatan", "Uraian Tugas 1", "Uraian Tugas 2", "Catatan"],
                 ["Budi", "1990", "III/a", "Staf", "Foto", "Video/Reels", "x"]]
        self.assertEqual(ie.baris_petugas(tabel)[0]["tugas"], ["Foto", "Video", "Reels"])
        self.assertEqual(ie.baris_petugas(tabel)[0]["pangkat"], "III/a")

    def test_angka_excel_dan_nip_rusak(self):
        self.assertEqual(ie._angka("1"), "1")
        self.assertEqual(ie._angka("199001012"), "199001012")
        self.assertEqual(ie._angka("2.5"), "2.5")
        self.assertEqual(ie._angka("1.99001012015011E+17"), "1.99001012015011E+17")
        self.assertTrue(ie.nip_rusak("1.99001012015011E+17"))
        self.assertFalse(ie.nip_rusak("199001012015011001"))
        b = ie.baris_petugas(ie.baca_tabel(buat_xlsx(
            [["Nama", "NIP", "Jabatan"], ["Budi", ("n", "1.99001012015011E+17"), "Staf"]]), "a.xlsx"))
        self.assertTrue(ie.nip_rusak(b[0]["nip"]))

    def test_csv_titik_koma(self):
        data = "Nama;NIP;Jabatan;Uraian Tugas\nBudi;199001012015011001;Staf;Foto/Video\n".encode("utf-8-sig")
        b = ie.baris_petugas(ie.baca_tabel(data, "petugas.csv"))
        self.assertEqual((b[0]["nama"], b[0]["nip"], b[0]["tugas"]), ("Budi", "199001012015011001", ["Foto", "Video"]))

    def test_berkas_ditolak_dengan_pesan(self):
        for data, nama, pesan in ((b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 50, "lama.xls", ".xls"),
                                  (b"bukan zip", "a.xlsx", "bukan Excel"),
                                  (b"PK\x03\x04rusak", "a.xlsx", "rusak"),
                                  (b"x", "a.pdf", "Pilih berkas Excel")):
            with self.assertRaisesRegex(ie.GalatImpor, re.escape(pesan)):
                ie.baca_tabel(data, nama)
        with self.assertRaisesRegex(ie.GalatImpor, "Nama"):
            ie.baris_petugas([["No", "Pegawai"], ["1", "Budi"]])
        with self.assertRaisesRegex(ie.GalatImpor, "Tidak ada baris"):
            ie.baris_petugas([["No", "Nama", "Jabatan"], [], ["SEKSI"]])
        with self.assertRaisesRegex(ie.GalatImpor, "lebih dari"):
            ie.baris_petugas([["Nama", "Jabatan"]] + [[f"P{i}", "Staf"] for i in range(ie.BARIS_MAKS + 1)])

    def test_entitas_xml_tidak_dibaca(self):
        """XXE: entitas eksternal di sharedStrings tidak boleh membaca berkas lokal."""
        ekstra = '<?xml version="1.0"?><!DOCTYPE sst [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
        data = buat_xlsx([["Nama", "Jabatan"], ["Budi", "Staf"]], bersama_ekstra=ekstra)
        try:
            tabel = ie.baca_tabel(data, "a.xlsx")
        except ie.GalatImpor:
            return
        self.assertNotIn("root:", repr(tabel))

    def test_templat_bisa_dibaca_ulang(self):
        tabel = ie.baca_tabel(ie.templat_xlsx(), "Templat.xlsx")
        self.assertEqual(tabel, [list(ie.JUDUL_TEMPLAT)])
        _, peta = ie.petakan_kolom(tabel)
        self.assertEqual((peta["nama"], peta["nip"], peta["jabatan"], peta["tugas"]), (1, 2, 4, [5, 6, 7]))
        with zipfile.ZipFile(io.BytesIO(ie.templat_xlsx())) as z:
            self.assertIn('numFmtId="49"', z.read("xl/styles.xml").decode())   # kolom NIP berformat Teks

    def test_nama_huruf_besar_dengan_gelar_campuran(self):
        self.assertEqual(nama_rapi("CITRA LESTARI, S.Sos."), "Citra Lestari, S.Sos")
        self.assertEqual(nama_rapi("Budi Santoso, MAP"), "Budi Santoso, MAP")     # nama campuran tetap


class UjiImporWeb(DasarWeb):
    def impor(self, data, nama="Absensi.xlsx", **form):
        return self.klien.post("/pengaturan/petugas/impor", data={
            "csrf_token": self.token("/pengaturan/petugas"), "berkas": (io.BytesIO(data), nama), **form},
            content_type="multipart/form-data", follow_redirects=True)

    def petugas(self):
        return self.sql("SELECT nama, nip, pangkat, jabatan, uraian, aktif, selalu_ikut FROM spt_petugas ORDER BY urutan")

    def test_impor_absensi_lalu_lewati_dan_perbarui(self):
        self.post("/pengaturan/petugas", nama_pt_baru="Dedi Purnama", jabatan_pt_baru="Lama", selalu_ikut_pt_baru="1")
        r = self.impor(buat_xlsx(BARIS_ABSENSI))
        self.assertEqual(r.status_code, 200)
        teks = r.get_data(as_text=True)
        self.assertIn("Impor selesai: 3 ditambah · 0 diperbarui · 3 dilewati.", teks)
        self.assertIn("baris 9 (“Dedi Purnama” sudah ada)", teks)
        self.assertIn("baris 12 (jabatan kosong)", teks)
        self.assertIn("baris 13 (nama sama dengan baris 6)", teks)
        self.assertEqual(self.petugas(), [
            ("Dedi Purnama", "", "", "Lama", "", 1, 1),
            ("Budi Santoso, S.STP, M.M.", "199001012015011001", "Pembina (IV/a)", "Kepala Bagian", "Kepala Bagian", 1, 0),
            ("Citra Lestari, S.Sos", "199202022020122002", "Gol. IX", "Staf Protokol (BKO)",
             "Persiapan Lokasi Acara\nMaster Of Ceremony (MC)", 1, 0),
            ("Eka Putri", "198001012005012003", "", "Penelaah Teknis Kebijakan", "Fotografer", 1, 0)])
        self.assertEqual(self.sql("SELECT aksi, detail FROM log_proses WHERE aksi = 'Impor petugas'"),
                         [("Impor petugas", "3 ditambah · 0 diperbarui · 3 dilewati")])
        # Perbarui: data berkas yang terisi menggantikan; nama, selalu ikut & aktif tetap; kolom kosong tidak menghapus
        r = self.impor(buat_xlsx(BARIS_ABSENSI), bila_ada="perbarui")
        self.assertIn("0 ditambah · 4 diperbarui · 2 dilewati", r.get_data(as_text=True))
        self.assertEqual(self.petugas()[0], ("Dedi Purnama", "", "", "Operator Layanan Operasional",
                                             "Persiapan Lokasi Acara", 1, 1))
        self.assertEqual(len(self.petugas()), 4)

    def test_nip_rusak_dikosongkan_dengan_catatan(self):
        r = self.impor(buat_xlsx([["Nama", "NIP", "Jabatan"], ["Budi", ("n", "1.99001012015011E+17"), "Staf"]]))
        self.assertIn("Periksa NIP: baris 2 (NIP tersimpan sebagai angka", r.get_data(as_text=True))
        self.assertEqual(self.petugas(), [("Budi", "", "", "Staf", "", 1, 0)])

    def test_galat_berkas_kembali_ke_dialog(self):
        r = self.klien.post("/pengaturan/petugas/impor", data={
            "csrf_token": self.token("/pengaturan/petugas"), "berkas": (io.BytesIO(b"x"), "lama.xls")},
            content_type="multipart/form-data")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/pengaturan/petugas?impor=1"))
        teks = self.klien.get(r.headers["Location"]).get_data(as_text=True)
        self.assertIn("Simpan Sebagai .xlsx", teks)
        self.assertRegex(teks, r'<dialog id="dialog-impor-petugas"[^>]*open data-dialog-awal')
        self.assertEqual(self.petugas(), [])
        # tanpa berkas & tanpa CSRF
        r = self.klien.post("/pengaturan/petugas/impor", data={"csrf_token": self.token("/pengaturan/petugas")})
        self.assertEqual(r.status_code, 302)
        r = self.klien.post("/pengaturan/petugas/impor", data={"berkas": (io.BytesIO(b"x"), "a.csv")},
                            content_type="multipart/form-data")
        self.assertEqual(r.status_code, 400)

    def test_batas_ukuran_unggahan(self):
        r = self.klien.post("/pengaturan/petugas/impor", data={
            "csrf_token": self.token("/pengaturan/petugas"),
            "berkas": (io.BytesIO(b"0" * (6 * 1024 * 1024)), "besar.csv")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 413)

    def test_tombol_dialog_dan_templat(self):
        teks = self.klien.get("/pengaturan/petugas").get_data(as_text=True)
        self.assertIn('data-buka-dialog="#dialog-impor-petugas"', teks)
        self.assertIn('href="/pengaturan/petugas?impor=1"', teks)
        self.assertIn('enctype="multipart/form-data"', teks)
        self.assertNotRegex(teks, r'<dialog id="dialog-impor-petugas"[^>]*open')
        r = self.klien.get("/pengaturan/petugas/templat.xlsx")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertEqual(ie.baca_tabel(r.data, "t.xlsx"), [list(ie.JUDUL_TEMPLAT)])
        r.close()

    def test_tanpa_tabel_baru(self):
        """Impor tidak menambah tabel/kolom/pengaturan (Cadangan tidak terdampak)."""
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d:
            sebelum = d.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall()
        self.impor(buat_xlsx(BARIS_ABSENSI))
        with closing(sqlite3.connect(self.instance / "superapp.db")) as d:
            self.assertEqual(d.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall(), sebelum)


class UjiPenandatanganDariPetugas(DasarWeb):
    def setUp(self):
        super().setUp()
        self.post("/pengaturan/petugas", nama_pt_baru="Budi Santoso", nip_pt_baru="199001012015011001",
                  pangkat_pt_baru="Pembina (IV/a)", jabatan_pt_baru="Kepala Bagian Contoh")
        self.pid = self.sql("SELECT id FROM spt_petugas")[0][0]

    def test_pilihan_tampil(self):
        teks = self.klien.get("/pengaturan/penandatangan").get_data(as_text=True)
        self.assertIn('name="dari_petugas_ttd_baru"', teks)
        self.assertIn('data-isi-dari-petugas="_ttd_baru"', teks)
        self.assertIn(f'<option value="{self.pid}" data-nama="Budi Santoso" data-nip="199001012015011001" '
                      'data-pangkat="Pembina (IV/a)"', teks)

    def test_tanpa_petugas_tanpa_pilihan(self):
        self.sql("DELETE FROM spt_petugas")
        self.assertNotIn("dari_petugas", self.klien.get("/pengaturan/penandatangan").get_data(as_text=True))

    def test_kolom_kosong_diisi_dari_petugas_isian_menang(self):
        self.post("/pengaturan/penandatangan", dari_petugas_ttd_baru=str(self.pid), jabatan_ttd_baru="Kepala Bagian\nUmum",
                  nama_ttd_baru="", pangkat_ttd_baru="", nip_ttd_baru="")
        self.assertEqual(self.sql("SELECT jabatan, nama, pangkat, nip FROM spt_penandatangan"),
                         [("Kepala Bagian\nUmum", "Budi Santoso", "Pembina (IV/a)", "199001012015011001")])
        # id asing / bukan angka diabaikan -> galat biasa
        r = self.post("/pengaturan/penandatangan", dari_petugas_ttd_baru="999", jabatan_ttd_baru="X", nama_ttd_baru="")
        self.assertEqual(r.status_code, 400)
        r = self.post("/pengaturan/penandatangan", dari_petugas_ttd_baru="x", jabatan_ttd_baru="X", nama_ttd_baru="")
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
