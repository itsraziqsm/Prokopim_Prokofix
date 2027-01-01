"""Uji Buka Pratinjau (cetak.jawab_pratinjau + rute "pratinjau" kesembilan alat): PDF dari isian yang dikirim, TANPA menyimpan.
Konversi PDF di-mock agar cepat & tanpa Word."""
import re
import unittest
from pathlib import Path
from unittest import mock

from pypdf import PdfWriter

from app import cetak
from app.db import ambil_db
from app.modul.arsip_liputan import ekspor
from app.modul.data_podcast.materi import layanan as materi
from tests import fixture_liputan as fl, test_jadwal_kegiatan as jk, test_kata_sambutan as ks, test_surat_disposisi as sd
from tests.test_arsip_liputan import DasarWebLembur
from tests.test_boarding_pass import DasarBp
from tests.test_buat_spt import DasarSpt
from tests.test_materi_podcast import DasarWeb
from tests.test_presensi import DasarPresensi


def konversi_palsu(daftar, folder_keluar, saat_progres=None):
    for d in daftar:
        w = PdfWriter()
        w.add_blank_page(595, 842)
        w.write(str(Path(folder_keluar) / f"{Path(d).stem}.pdf"))
    return cetak.pdf.HasilKonversi("Palsu", None)


def konversi_gagal(daftar, folder_keluar, saat_progres=None):
    return cetak.pdf.HasilKonversi(None, "Microsoft Word dan LibreOffice tidak ditemukan.")


class Pratinjau:
    """Campuran: kirim isian ke rute pratinjau, buka tiap PDF, pastikan database & folder data tidak berubah."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(cetak.pdf, "konversi_ke_pdf", side_effect=konversi_palsu)
        self.konversi = p.start()
        self.addCleanup(p.stop)

    def keadaan(self):
        akar = Path(self.app.instance_path)
        with self.app.app_context():
            isi = list(ambil_db().iterdump())
        return isi, sorted((str(j), j.stat().st_mtime_ns) for j in (akar / "data").rglob("*") if j.is_file())

    def pratinjau(self, url, halaman, **data):
        html = self.klien.get(halaman).get_data(as_text=True)
        self.assertIn(f'data-tombol-pratinjau="{url}"', html)
        id_form = re.search(r'data-form-pratinjau="([^"]+)"', html).group(1)
        self.assertRegex(html, rf'<form[^>]*id="{id_form}"')
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        sebelum = self.keadaan()
        r = self.klien.post(url, data={"csrf_token": token, **data}, content_type="multipart/form-data")
        self.assertEqual(self.keadaan(), sebelum)                                   # tidak ada yang tersimpan
        self.assertEqual(list((Path(self.app.instance_path) / "tmp" / "pratinjau").glob("*")), [])
        return r

    def sah(self, r, *label):
        j = r.get_json()
        self.assertTrue(j["ok"], j)
        self.assertEqual([d["label"] for d in j["dokumen"]], list(label))
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        for d in j["dokumen"]:
            p = self.klien.get(d["url"])
            self.assertEqual((p.status_code, p.mimetype), (200, "application/pdf"))
            self.assertNotIn("attachment", p.headers["Content-Disposition"])
            self.assertNotIn("cetak.pdf", p.headers["Content-Disposition"])         # nama dokumennya sendiri
            p.close()


class UjiLembur(Pratinjau, DasarWebLembur):
    def test_isian_belum_disimpan_dan_foto_tersimpan(self):
        _, lid = self.buat()
        url, isian = f"/liputan/{lid}/pratinjau", {"tanggal": "2026-10-13", "judul": "Judul Belum Disimpan", "isi": "", "pakai_spt": "tidak"}
        self.sah(self.pratinjau(url, f"/liputan/{lid}", **isian), "Berita")         # tanpa foto & isi pun boleh dilihat
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        with mock.patch.object(ekspor, "buat_dokumen", side_effect=ekspor.buat_dokumen) as tulis:
            self.sah(self.pratinjau(url, f"/liputan/{lid}", **isian), "Berita")
        self.assertEqual(tulis.call_args[0][0]["judul"], "Judul Belum Disimpan")
        self.assertEqual(len(tulis.call_args[0][1]), 1)
        r = self.pratinjau(url, f"/liputan/{lid}", **{**isian, "judul": ""})
        self.assertEqual(r.status_code, 422)
        self.assertIn("Isi judul berita.", r.get_json()["pesan"])
        self.assertNotIn("data-tombol-pratinjau", self.klien.get("/liputan/baru").get_data(as_text=True))


class UjiSpt(Pratinjau, DasarSpt):
    URL = "/buat-spt/pratinjau"

    def test_spt_dan_daftar_hadir(self):
        self.sah(self.pratinjau(self.URL, "/buat-spt/baru", **self.data()), "SPT")
        sid = self.buat()
        self.sah(self.pratinjau(self.URL, f"/buat-spt/{sid}", **self.data(kegiatan="Diubah", daftar_hadir="1", pptk_id=str(self.ttd_id()))),
                 "SPT", "Daftar Hadir")

    def test_galat(self):
        r = self.pratinjau(self.URL, "/buat-spt/baru", **self.data(nomor=""))
        self.assertEqual(r.status_code, 422)
        self.assertIn("Isi nomor surat.", r.get_json()["pesan"])
        self.konversi.side_effect = konversi_gagal
        r = self.pratinjau(self.URL, "/buat-spt/baru", **self.data())
        self.assertEqual(r.status_code, 409)
        self.assertIn("LibreOffice tidak ditemukan", r.get_json()["pesan"])


class UjiBp(Pratinjau, DasarBp):
    def test_surat(self):
        self.sah(self.pratinjau("/protokol/boarding-pass/pratinjau", "/protokol/boarding-pass/baru", **self.data()), "Surat")


class UjiJadwal(Pratinjau, DasarWeb):
    def test_jadwal(self):
        self.sah(self.pratinjau(f"{jk.ALAMAT}/pratinjau", f"{jk.ALAMAT}/baru", **jk.formulir(*jk.DUA_HARI)), "Jadwal")


class UjiKataSambutan(Pratinjau, DasarWeb):
    def test_naskah(self):
        self.sah(self.pratinjau(f"{ks.ALAMAT}/pratinjau", f"{ks.ALAMAT}/baru", **ks.formulir()), "Naskah")


class UjiDisposisi(Pratinjau, DasarWeb):
    def test_lembar(self):
        url, baru = f"{sd.ALAMAT}/pratinjau", f"{sd.ALAMAT}/baru"
        self.sah(self.pratinjau(url, baru, **sd.formulir()), "Lembar")
        r = self.pratinjau(url, baru, **sd.formulir(kode="9" * 90))
        self.assertEqual(r.status_code, 422)
        self.assertIn("Kode: Tidak muat", r.get_json()["pesan"])


class UjiMateri(Pratinjau, DasarWeb):
    def test_judul_belum_disimpan(self):
        with self.app.app_context():
            mid = materi.buat_contoh(1)
        url, halaman = f"/data/materi/{mid}/pratinjau", f"/data/materi/{mid}"
        self.sah(self.pratinjau(url, halaman, judul="Judul Lain", keterangan=""), "Materi")
        self.assertEqual(self.pratinjau(url, halaman, judul="").status_code, 422)


class UjiPresensi(Pratinjau, DasarPresensi):
    def test_foto_boleh_belum_lengkap(self):
        pid = self.paket()
        url, halaman = f"{self.URL}/{pid}/pratinjau", f"{self.URL}/{pid}"
        self.assertIn("Belum ada pegawai", self.pratinjau(url, halaman).get_json()["pesan"])
        self.kirim(f"/{pid}/pegawai", petugas=[self.petugas("Andi Pratama")])
        ttd = str(self.sql("SELECT id FROM spt_penandatangan")[0][0])
        self.assertIn("tanggal belum diisi", self.pratinjau(url, halaman, penandatangan_id=ttd).get_json()["pesan"])
        self.isi(pid, hari=["2026-09-01:masuk", "2026-09-02:masuk"], foto=[("a.jpg", fl.foto(400, 300, "JPEG"))])
        surat = ("Nota dinas", "Surat pengantar", "Surat keterangan")
        self.sah(self.pratinjau(url, halaman, penandatangan_id=ttd, format="word"), *surat)      # foto belum berpasangan
        fid, tid = self.sql("SELECT id FROM presensi_foto")[0][0], self.sql("SELECT MIN(id) FROM presensi_tanggal")[0][0]
        self.sql("UPDATE presensi_foto SET tanggal_id = ? WHERE id = ?", tid, fid)
        self.sah(self.pratinjau(url, halaman, penandatangan_id=ttd), *surat, "Foto timestamp")


class UjiAbsensiOs(Pratinjau, DasarPresensi):
    URL = "/kepegawaian/absensi-os"

    def test_nota_dan_daftar_hadir(self):
        self.sql("INSERT INTO pegawai_os (nama) VALUES ('Andi Contoh')")
        r = self.klien.post(f"{self.URL}/baru", data={"csrf_token": self.token(f"{self.URL}/baru"), "bulan": "12", "tahun": "2026"})
        halaman = r.headers["Location"]
        pid = self.sql("SELECT MAX(id) FROM pegawai_os")[0][0]
        isian = {f"ada_{pid}": "1", "ikut": str(pid), "libur": ["2026-12-25"], "nomor": "1/2026", "tanggal": "2026-12-31"}
        self.sah(self.pratinjau(halaman + "/pratinjau", halaman, **isian), "Nota dinas", "Daftar hadir & rekap")
        r = self.pratinjau(halaman + "/pratinjau", halaman, **isian, **{f"sakit_{pid}": "99"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("Andi Contoh: Tidak hadir 99 hari", r.get_json()["pesan"])
        self.konversi.side_effect = konversi_gagal
        r = self.pratinjau(halaman + "/pratinjau", halaman, **isian)
        self.assertEqual(r.status_code, 409)
        self.assertNotIn("tetap tersedia", r.get_json()["pesan"])


class UjiTemplat(unittest.TestCase):
    def test_tepat_di_bawah_tombol_buat(self):
        akar = Path(__file__).resolve().parents[1] / "app" / "templates"
        ada = [j for j in akar.rglob("*.html") if "{{ tombol_pratinjau(" in j.read_text(encoding="utf-8")]
        self.assertEqual(len(ada), 9)
        for j in ada:
            self.assertRegex(j.read_text(encoding="utf-8"), r"</button>\s*(</form>\s*)?\{\{ tombol_pratinjau\(", j.name)


if __name__ == "__main__":
    unittest.main()
