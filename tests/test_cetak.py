"""Uji cetak langsung Ctrl+P (app/cetak.py + rute cetak tiap alat). Konversi PDF di-mock agar cepat & tanpa Word."""
import os
import re
import time
import unittest
from pathlib import Path
from unittest import mock

from app import cetak
from tests import fixture_liputan as fl
from tests.test_arsip_liputan import DasarWebLembur
from tests.test_boarding_pass import DasarBp
from tests.test_buat_spt import DasarSpt

PDF_PALSU = b"%PDF-1.4\n%%EOF\n"


def konversi_palsu(daftar, folder_keluar, saat_progres=None):
    for d in daftar:
        (Path(folder_keluar) / f"{Path(d).stem}.pdf").write_bytes(PDF_PALSU)
    return cetak.pdf.HasilKonversi("Palsu", None)


def konversi_gagal(daftar, folder_keluar, saat_progres=None):
    return cetak.pdf.HasilKonversi(None, "Microsoft Word dan LibreOffice tidak ditemukan.")


class UjiCetakLembur(DasarWebLembur):
    def kirim_cetak(self, lid, **isian):
        return self.klien.post(f"/liputan/{lid}/cetak", data={"csrf_token": self.token(f"/liputan/{lid}"), **isian})

    def test_atribut_hanya_di_kegiatan_tersimpan(self):
        self.assertNotIn("data-cetak-url", self.klien.get("/liputan/baru").get_data(as_text=True))
        _, lid = self.buat()
        self.assertIn(f'data-cetak-url="/liputan/{lid}/cetak"', self.klien.get(f"/liputan/{lid}").get_data(as_text=True))

    def test_wajib_belum_lengkap_ditolak(self):
        _, lid = self.buat()
        r = self.kirim_cetak(lid)                                    # belum ada foto
        self.assertEqual(r.status_code, 422)
        self.assertFalse(r.get_json()["ok"])
        self.assertIn("foto", r.get_json()["pesan"])
        r = self.kirim_cetak(lid, judul="", tanggal="2026-10-13")
        self.assertEqual(r.status_code, 422)
        self.assertIn("judul kosong", r.get_json()["pesan"])

    @mock.patch.object(cetak.pdf, "konversi_ke_pdf", side_effect=konversi_palsu)
    def test_simpan_buat_ulang_word_lalu_pdf(self, _):
        _, lid = self.buat()
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        r = self.kirim_cetak(lid, tanggal="2026-10-13", tokoh="Wali", kegiatan="Zoom Meeting", judul="Judul Baru Cetak",
                       isi=fl.ISI_CONTOH, foto_per_lembar="3", status="draf", pakai_spt="tidak", spt_id="")
        j = r.get_json()
        self.assertTrue(j["ok"], j)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        baris = self.db().execute("SELECT judul, berkas_ekspor FROM liputan WHERE id=?", (lid,)).fetchone()
        self.assertEqual(baris[0], "Judul Baru Cetak")             # isian tersimpan
        self.assertTrue(baris[1])                                   # Word dibuat ulang
        pdf = self.klien.get(j["url"])
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.mimetype, "application/pdf")
        self.assertNotIn("attachment", pdf.headers.get("Content-Disposition", ""))   # inline -> bisa dicetak
        self.assertEqual(pdf.headers["Cache-Control"], "no-store")
        self.assertTrue(pdf.data.startswith(b"%PDF"))
        pdf.close()

    @mock.patch.object(cetak.pdf, "konversi_ke_pdf", side_effect=konversi_gagal)
    def test_tanpa_pengonversi_pesan_jelas(self, _):
        _, lid = self.buat()
        self.unggah(lid, [("a.png", fl.foto(300, 200, "PNG"))])
        r = self.kirim_cetak(lid)
        self.assertEqual(r.status_code, 409)
        self.assertIn("LibreOffice", r.get_json()["pesan"])
        self.assertEqual(list((self.folder / "instance" / "tmp" / "cetak").iterdir()), [])   # folder gagal dibersihkan


class UjiCetakSpt(DasarSpt):
    @mock.patch.object(cetak.pdf, "konversi_ke_pdf", side_effect=konversi_palsu)
    def test_buat_ulang_dan_cetak(self, _):
        sid = self.buat()
        html = self.klien.get(f"/buat-spt/{sid}").get_data(as_text=True)
        self.assertIn(f'data-cetak-url="/buat-spt/{sid}/cetak"', html)
        self.assertNotIn("data-cetak-url", self.klien.get("/buat-spt/baru").get_data(as_text=True))
        r = self.klien.post(f"/buat-spt/{sid}/cetak", data={"csrf_token": self.token(f"/buat-spt/{sid}"),
                                                             **self.data(kegiatan="Rapat Diubah Saat Cetak")})
        j = r.get_json()
        self.assertTrue(j["ok"], j)
        self.assertEqual(self.sql("SELECT kegiatan FROM spt_buat WHERE id = ?", sid)[0][0], "Rapat Diubah Saat Cetak")
        self.assertEqual(self.klien.get(j["url"]).status_code, 200)
        r = self.klien.post(f"/buat-spt/{sid}/cetak", data={"csrf_token": self.token(f"/buat-spt/{sid}"),
                                                             **self.data(nomor="")})
        self.assertEqual(r.status_code, 422)


class UjiCetakBp(DasarBp):
    @mock.patch.object(cetak.pdf, "konversi_ke_pdf", side_effect=konversi_palsu)
    def test_buat_ulang_dan_cetak(self, _):
        sid = self.buat()
        self.assertIn(f'data-cetak-url="/protokol/boarding-pass/{sid}/cetak"',
                      self.klien.get(f"/protokol/boarding-pass/{sid}").get_data(as_text=True))
        r = self.kirim(url=f"/protokol/boarding-pass/{sid}/cetak", nomor="900/9999")
        j = r.get_json()
        self.assertTrue(j["ok"], j)
        self.assertEqual(self.sql("SELECT nomor FROM boarding_pass WHERE id = ?", sid)[0][0], "900/9999")


class UjiTokenCetak(DasarBp):
    def test_milik_sendiri_kedaluwarsa_dan_token_salah(self):
        sumber = Path(self.instance) / "contoh.pdf"
        sumber.write_bytes(PDF_PALSU)
        with self.app.test_request_context():
            token = cetak.siapkan(sumber, 1)
            self.assertIsNotNone(cetak.jalur_pdf(token, 1))
            self.assertIsNone(cetak.jalur_pdf(token, 2))                      # milik pengguna lain
            for salah in ("../../secret_key", "", "a b", "x" * 100):
                self.assertIsNone(cetak.jalur_pdf(salah, 1))
            folder = cetak.akar() / token
            lama = time.time() - cetak.UMUR_DETIK - 10
            os.utime(folder, (lama, lama))
            cetak.sapu()
            self.assertFalse(folder.exists())                                 # > 1 jam dihapus
        self.assertEqual(self.klien.get("/cetak/tokenyangtidakadasamasekali").status_code, 404)

    def test_saklar_di_pengaturan(self):
        html = self.klien.get("/pengaturan/tampilan").get_data(as_text=True)
        self.assertIn("data-saklar-ctrl-p", html)
        self.assertRegex(html, r"Ctrl\+P")


if __name__ == "__main__":
    unittest.main()
