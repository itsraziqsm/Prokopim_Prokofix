"""Uji Kontak OPD (kelompok Data) dan aturan fitur BETA: nomor WA & pesan, impor Excel/CSV, setelan kontak, pertanyaan
(kirim, tanda terkirim, terkunci, jawaban, pakai lagi), data BERSAMA pemegang fitur, Cari & Log tanpa nomor, Cadangan,
serta beta yang mati total di mode server. SEMUA nama, OPD, dan nomor di berkas ini fiktif.
Jalankan: python -m unittest -v tests.test_kontak_opd"""
import html
import io
import os
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from app import create_app, modules_registry
from app.cadangan import basisdata
from app.modul.data_podcast.kontak import impor, teks
from tests.test_cari_berita import DasarWeb
from tests.test_multi_akun import SANDI_BARU, DasarMultiAkun

ALAMAT = "/data/kontak"
WA_BUDI, WA_SARI = "6281200001111", "6281200002222"
CSV = ("Daftar kontak,,,,\n"
       "No,OPD,Nama,No. HP/WA,Penanggung Jawab\n"
       "1,Kepala Dinas Contoh Kota Fiktif (DISCON),\"PLT. BUDI CONTOH, S.Kom\",0812-0000-1111,Rina\n"
       ",,SARI MISAL (SEKRETARIS),81200002222,\n"
       "2,Kepala Badan Rekaan,Dr. TONO REKAAN,12345,Dewi\n")


class UjiTeks(unittest.TestCase):
    def test_nomor(self):
        for isi in ("0812-0000-1111", "+62 812 0000 1111", "6281200001111", "81200001111", "(0812) 0000.1111"):
            self.assertEqual(teks.nomor_wa(isi), WA_BUDI, isi)
        self.assertEqual(teks.nomor_wa("+60 12-000 1111"), "60120001111")
        self.assertEqual(teks.nomor_wa(None), "")
        for salah in ("12345", "0812", "0812-0000-1111 / 0813", "lihat grup", "0012345678"):
            self.assertIsNone(teks.nomor_wa(salah), salah)

    def test_tampil_nomor(self):
        for wa, hasil in ((WA_BUDI, "0812-0000-1111"), ("62811000222", "0811-000-222"),
                          ("628120000111", "0812-0000-111"), ("60120001111", "+60120001111"), ("", "")):
            self.assertEqual(teks.tampil_nomor(wa), hasil)
            self.assertEqual(teks.nomor_wa(hasil), wa)                      # tampilan bisa dibaca balik

    def test_sebutan_dan_pesan(self):
        self.assertEqual(teks.sebutan("Plt. Kepala Dinas", "Dinas Contoh (DISCON)"), "Plt. Kepala Dinas Contoh")
        self.assertEqual(teks.sebutan("Sekretaris", "Dinas Contoh"), "Sekretaris Dinas Contoh")
        self.assertEqual(teks.sebutan("", "Dinas Contoh (DISCON)"), "Dinas Contoh")
        self.assertEqual(teks.susun_pesan("Yth. {nama}\n{jabatan}", "1. Apa?", "Terima kasih.", "Budi", "Kadis"),
                         "Yth. Budi\nKadis\n\n1. Apa?\n\nTerima kasih.")
        self.assertEqual(teks.susun_pesan("", "Apa?", "", "Budi", ""), "Apa?")

    def test_tautan_utuh(self):
        """Tanda &, #, +, %, dan baris baru di pertanyaan tidak memotong atau mengubah pesan."""
        pesan = "Berapa % & apa #1?\nA + B = C"
        u = urlsplit(teks.tautan_wa(WA_BUDI, pesan))
        self.assertEqual((u.netloc, u.path, parse_qs(u.query)["text"]), ("wa.me", "/" + WA_BUDI, [pesan]))
        q = parse_qs(urlsplit(teks.tautan_gmail("a@contoh.go.id", "Tanya & jawab", pesan)).query)
        self.assertEqual((q["to"], q["su"], q["body"]), (["a@contoh.go.id"], ["Tanya & jawab"], [pesan]))
        u = urlsplit(teks.tautan_mailto("a@contoh.go.id", "Tanya", pesan))
        self.assertEqual((u.path, parse_qs(u.query)["body"]), ("a@contoh.go.id", [pesan.replace("\n", "\r\n")]))


class UjiImpor(unittest.TestCase):
    def test_baris(self):
        hasil = impor.baris_kontak(impor.baca_tabel(CSV.encode(), "k.csv"))
        self.assertEqual([(h["opd"], h["nama"], h["jabatan"], h["wa"], h["pj"]) for h in hasil], [
            ("Dinas Contoh Kota Fiktif (DISCON)", "Budi Contoh, S.Kom", "Plt. Kepala Dinas", WA_BUDI, "Rina"),
            ("Dinas Contoh Kota Fiktif (DISCON)", "Sari Misal", "Sekretaris", WA_SARI, ""),          # sel OPD digabung
            ("Badan Rekaan", "Dr. Tono Rekaan", "Kepala Badan", None, "Dewi")])

    def test_kolom_jabatan_didahulukan(self):
        hasil = impor.baris_kontak([["Nama", "Instansi", "Jabatan", "Surel"], ["Budi", "Dinas Contoh", "Kabid Fiksi", "b@contoh.id"]])
        self.assertEqual((hasil[0]["jabatan"], hasil[0]["email"]), ("Kabid Fiksi", "b@contoh.id"))

    def test_ditolak(self):
        for tabel in ([["Nama", "Alamat"], ["Budi", "X"]], [["OPD", "Nama"]], []):
            with self.assertRaises(impor.GalatImpor):
                impor.baris_kontak(tabel)

    def test_templat_terbaca(self):
        tabel = impor.baca_tabel(impor.templat(), "t.xlsx")
        self.assertEqual(tuple(tabel[0]), impor.JUDUL)
        self.assertEqual(set(impor._petakan(tabel)[1]), {"opd", "nama", "jabatan", "wa", "email", "pj", "catatan"})


class DasarKontak(DasarWeb):
    def token(self, url=f"{ALAMAT}/baru"):
        return super().token(url)

    def html(self, url, kode=200):
        r = self.klien.get(url)
        self.assertEqual(r.status_code, kode, url)
        return html.unescape(r.get_data(as_text=True))

    def impor(self, isi=CSV, nama="kontak.csv", **lain):
        return self.klien.post(f"{ALAMAT}/impor", data={"csrf_token": self.token(), "berkas": (io.BytesIO(isi.encode()), nama), **lain},
                               follow_redirects=True).get_data(as_text=True)

    def siapkan(self):
        """OPD 1 dengan Budi (WA + email) dan Sari (WA). Mengembalikan (id Budi, id Sari)."""
        self.impor()
        self.sql("UPDATE opd_kontak SET email = 'budi@contoh.go.id' WHERE wa = ?", WA_BUDI)
        return tuple(self.sql("SELECT id FROM opd_kontak WHERE wa = ?", w)[0][0] for w in (WA_BUDI, WA_SARI))

    def tanya(self, *kirim, url=f"{ALAMAT}/1/pertanyaan/baru", **lain):
        return self.post(url, **{"perihal": "Program 2027", "pembuka": "Yth. {nama}, {jabatan}", "pertanyaan": "1. Apa programnya?",
                                 "penutup": "Terima kasih.", "kirim": list(kirim), **lain})

    def tandai(self, rid, nilai=1, pid=1):
        return self.post(f"{ALAMAT}/pertanyaan/{pid}/tandai", penerima=rid, nilai=nilai)


class UjiDaftar(DasarKontak):
    def test_impor_ulang_dan_perbarui(self):
        teks_hasil = self.impor()
        self.assertIn("2 OPD baru · 3 kontak ditambah", teks_hasil)
        self.assertIn("baris 5: nomor WA tidak bisa dipakai", teks_hasil)
        self.assertIn("3 dilewati", self.impor())                         # berkas yang sama: tidak kembar
        baru = CSV.replace("0812-0000-1111", "0812-0000-3333").replace(",Rina", ",")
        self.impor(baru)
        self.assertEqual(self.sql("SELECT wa FROM opd_kontak WHERE id = 1"), [(WA_BUDI,)])
        self.assertIn("1 diperbarui", self.impor(baru, bila_ada="perbarui"))
        self.assertEqual(self.sql("SELECT wa FROM opd_kontak WHERE id = 1"), [("6281200003333",)])
        self.assertEqual(self.sql("SELECT pj FROM opd WHERE id = 1"), [("Rina",)])   # kolom kosong tidak mengosongkan
        self.assertEqual(self.sql("SELECT COUNT(*) FROM opd_kontak"), [(3,)])

    def test_berkas_ditolak(self):
        self.assertIn("tidak ditemukan", self.impor("a,b\n1,2\n"))
        self.impor("bukan excel", "k.xlsx")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM opd"), [(0,)])
        self.assertEqual(self.klien.get(f"{ALAMAT}/templat.xlsx").status_code, 200)

    def test_tambah_ubah_hapus(self):
        r = self.post(f"{ALAMAT}/baru", nama_opd="Dinas Contoh", pj="Rina", nama_baru="Budi", wa_baru="0812-0000-1111")
        self.assertEqual(r.location, f"{ALAMAT}/1")
        dasbor = self.html(f"{ALAMAT}/1")
        for isi in ("Dinas Contoh", "Rina", "Budi", "0812-0000-1111", "Pertanyaan baru", "Riwayat pertanyaan", "Setelan kontak"):
            self.assertIn(isi, dasbor)
        r = self.post(f"{ALAMAT}/baru", nama_opd=" dinas  CONTOH")
        self.assertEqual(r.status_code, 400)
        self.assertIn("sudah terdaftar", r.get_data(as_text=True))
        r = self.post(f"{ALAMAT}/1/setelan", nama_opd="Dinas Contoh", nama_1="Budi", wa_1="123", email_1="salah")
        self.assertEqual(r.status_code, 400)
        for isi in ("Nomor tidak dikenali", "email tidak sah", 'value="123"'):
            self.assertIn(isi, r.get_data(as_text=True))
        self.post(f"{ALAMAT}/1/setelan", nama_opd="Dinas Contoh Baru", nama_1="Budi", wa_1="0812-0000-1111", aksi="hapus:1")
        self.assertEqual(self.sql("SELECT nama FROM opd"), [("Dinas Contoh Baru",)])     # isian lain ikut tersimpan
        self.assertEqual(self.sql("SELECT * FROM opd_kontak"), [])
        self.post(f"{ALAMAT}/1/hapus")
        self.html(f"{ALAMAT}/1", 404)

    def test_kontak_opd_lain_tidak_tersentuh(self):
        self.siapkan()
        self.post(f"{ALAMAT}/2/setelan", nama_opd="Badan Rekaan", nama_1="Disusupi", aksi="hapus:1")
        self.assertEqual(self.sql("SELECT nama FROM opd_kontak WHERE id = 1"), [("Budi Contoh, S.Kom",)])


class UjiPertanyaan(DasarKontak):
    def test_kirim_sampai_dijawab(self):
        budi, sari = self.siapkan()
        self.assertEqual(self.tanya(f"wa:{budi}", f"email:{budi}", f"wa:{sari}", f"email:{sari}", "wa:999", "sms:1").status_code, 302)
        self.assertEqual(self.sql("SELECT saluran, tujuan FROM opd_penerima ORDER BY id"),      # Sari tanpa email: tidak ikut
                         [("wa", WA_BUDI), ("email", "budi@contoh.go.id"), ("wa", WA_SARI)])
        hal = self.html(f"{ALAMAT}/pertanyaan/1")
        pesan = "Yth. Budi Contoh, S.Kom, Plt. Kepala Dinas Contoh Kota Fiktif\n\n1. Apa programnya?\n\nTerima kasih."
        self.assertIn(teks.tautan_wa(WA_BUDI, pesan), hal)
        self.assertIn(teks.tautan_gmail("budi@contoh.go.id", "Program 2027", pesan), hal)
        self.assertIn(teks.tautan_mailto("budi@contoh.go.id", "Program 2027", pesan), hal)
        self.assertIn("Belum dikirim", hal)
        self.tandai(1)
        self.assertIn("Terkirim", self.html(f"{ALAMAT}/1"))
        self.post(f"{ALAMAT}/pertanyaan/1/jawaban", jawaban="Program contoh.")
        self.assertEqual(self.sql("SELECT jawaban, dijawab FROM opd_pertanyaan"), [("Program contoh.", 1)])
        self.assertIn("Sudah dijawab", self.html(f"{ALAMAT}/1"))
        self.post(f"{ALAMAT}/pertanyaan/1/jawaban", jawaban="")
        self.assertEqual(self.sql("SELECT dijawab FROM opd_pertanyaan"), [(0,)])

    def test_validasi(self):
        budi, _ = self.siapkan()
        r = self.tanya(f"wa:{budi}", pertanyaan=" ")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Tulis pertanyaannya", r.get_data(as_text=True))
        r = self.tanya()
        self.assertEqual(r.status_code, 400)
        self.assertIn("Pilih minimal satu kontak", r.get_data(as_text=True))
        self.assertIn("1. Apa programnya?", r.get_data(as_text=True))            # ketikan tidak hilang
        self.assertEqual(self.tanya(f"wa:{budi}", pertanyaan="x" * (teks.MAKS_PERTANYAAN + 1)).status_code, 400)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM opd_pertanyaan"), [(0,)])

    def test_terkunci_setelah_terkirim(self):
        budi, sari = self.siapkan()
        self.tanya(f"wa:{budi}")
        ubah = f"{ALAMAT}/pertanyaan/1/ubah"
        self.tanya(f"wa:{budi}", url=ubah, pertanyaan="Versi 2")
        self.assertEqual(self.sql("SELECT pertanyaan FROM opd_pertanyaan"), [("Versi 2",)])
        self.tandai(1)
        self.tanya(f"wa:{sari}", url=ubah, pertanyaan="Versi 3")                 # isi tetap, penerima terkirim tidak lepas
        self.assertEqual(self.sql("SELECT pertanyaan FROM opd_pertanyaan"), [("Versi 2",)])
        self.assertEqual(self.sql("SELECT kontak_id FROM opd_penerima ORDER BY id"), [(budi,), (sari,)])
        self.tandai(1, 0)
        self.assertEqual(self.sql("SELECT dikirim FROM opd_penerima WHERE id = 1"), [(None,)])
        self.assertEqual(self.tandai(999).status_code, 404)

    def test_kontak_berubah(self):
        """Yang belum terkirim mengikuti kontak; yang sudah terkirim tetap seperti saat dikirim, juga bila kontak dihapus."""
        budi, _ = self.siapkan()
        self.tanya(f"wa:{budi}", f"email:{budi}")
        self.tandai(1)
        self.post(f"{ALAMAT}/1/setelan", nama_opd="Dinas Contoh", **{f"nama_{budi}": "Budi Baru", f"wa_{budi}": "0812-0000-9999",
                                                                    f"email_{budi}": "baru@contoh.go.id"})
        self.assertEqual(self.sql("SELECT nama, tujuan FROM opd_penerima ORDER BY id"),
                         [("Budi Contoh, S.Kom", WA_BUDI), ("Budi Baru", "baru@contoh.go.id")])
        self.post(f"{ALAMAT}/1/setelan", nama_opd="Dinas Contoh", aksi=f"hapus:{budi}")
        self.assertEqual(self.sql("SELECT nama, kontak_id FROM opd_penerima"), [("Budi Contoh, S.Kom", None)])
        self.assertIn("Budi Contoh", self.html(f"{ALAMAT}/pertanyaan/1"))

    def test_pakai_lagi_kalimat_terakhir_hapus(self):
        budi, _ = self.siapkan()
        self.tanya(f"wa:{budi}", pembuka="Halo {nama}")
        self.assertIn("1. Apa programnya?", self.html(f"{ALAMAT}/1/pertanyaan/baru?salin=1"))
        baru = self.html(f"{ALAMAT}/1/pertanyaan/baru")
        self.assertIn("Halo {nama}", baru)
        self.assertNotIn("1. Apa programnya?</textarea>", baru)
        self.post(f"{ALAMAT}/pertanyaan/1/hapus")
        self.html(f"{ALAMAT}/pertanyaan/1", 404)
        self.assertEqual(self.sql("SELECT * FROM opd_penerima"), [])

    def test_teks_aman(self):
        budi, _ = self.siapkan()
        self.tanya(f"wa:{budi}", pertanyaan="<script>alert(1)</script>", perihal="<b>x</b>")
        for url in (f"{ALAMAT}/pertanyaan/1", f"{ALAMAT}/1"):
            mentah = self.klien.get(url).get_data(as_text=True)
            self.assertNotIn("<script>alert(1)", mentah)
            self.assertNotIn("<b>x</b>", mentah)

    def test_nomor_tidak_masuk_log_dan_cari(self):
        budi, _ = self.siapkan()
        self.tanya(f"wa:{budi}", f"email:{budi}")
        self.tandai(1)
        log = str(self.sql("SELECT aksi, detail FROM log_proses"))
        self.assertIn("Tandai terkirim", log)
        for rahasia in (WA_BUDI, "0812-0000-1111", "budi@contoh.go.id"):
            self.assertNotIn(rahasia, log)
        hasil = lambda q: str(self.klien.get("/cari/saran", query_string={"q": q}).get_json())  # noqa: E731
        self.assertIn(f"{ALAMAT}/1?", hasil("sari misal"))
        self.assertIn(f"{ALAMAT}/pertanyaan/1?", hasil("apa programnya"))
        for q in (WA_BUDI, "budi@contoh.go.id"):
            self.assertNotIn(f"{ALAMAT}/1", hasil(q))


class UjiBersama(DasarMultiAkun):
    def test_pemegang_fitur_saja(self):
        """Bukan data tim: Admin + akun yang diberi fitur. PJ tidak membatasi siapa pun."""
        self.tambah("citra", "dokpim", fitur=["kontak_opd"])
        self.tambah("eka", "kompim", fitur=["materi_podcast"])
        citra, eka = self.klien_baru("citra"), self.klien_baru("eka")
        self.klien.post(f"{ALAMAT}/baru", data={"csrf_token": self.token(self.klien, f"{ALAMAT}/baru"),
                                                "nama_opd": "Dinas Contoh", "pj": "Eka"})
        self.assertIn("Dinas Contoh", citra.get(ALAMAT).get_data(as_text=True))
        r = citra.post(f"{ALAMAT}/1/setelan", data={"csrf_token": self.token(citra, f"{ALAMAT}/1/setelan"), "nama_opd": "Dinas Baru"})
        self.assertEqual(r.status_code, 302)
        for url in (ALAMAT, f"{ALAMAT}/1", f"{ALAMAT}/1/setelan", f"{ALAMAT}/1/pertanyaan/baru"):
            self.assertEqual(eka.get(url).status_code, 403, url)
        self.assertEqual(eka.post(f"{ALAMAT}/1/hapus", data={"csrf_token": self.token(eka, "/akun")}).status_code, 403)
        for url in ("/alat", "/cari?q=dinas+baru"):
            self.assertNotIn(ALAMAT, eka.get(url).get_data(as_text=True), url)

    def test_tabel_ikut_cadangan(self):
        for tabel in ("opd", "opd_kontak", "opd_pertanyaan", "opd_penerima"):
            self.assertIn(tabel, basisdata.TABEL_UTAMA)
            self.assertIn(tabel, basisdata.LABEL_TABEL)


class UjiBeta(DasarMultiAkun):
    """Fitur beta dipakai penuh di pengembangan, tetapi mati total di server (SUPERAPP_SERVER) sampai betanya dicabut."""

    def app_server(self, nilai="1"):
        with mock.patch.dict(os.environ, {"SUPERAPP_SERVER": nilai}):
            return create_app({"TESTING": True}, instance_path=self.folder)

    def test_pengembangan_aktif_berlencana(self):
        teks_alat = self.klien.get("/alat").get_data(as_text=True)
        self.assertIn(ALAMAT, teks_alat)
        self.assertIn("lencana-beta", teks_alat)

    def test_kartu_beta_panduan(self):
        """Kartu "Sarankan Fitur Baru" & "Laporkan Bug" (Beta) tampil di main, hilang di server; Hubungi tetap ada."""
        kartu = ("Sarankan Fitur Baru", "Laporkan Bug")
        html = self.klien.get("/panduan").get_data(as_text=True)
        for k in kartu:
            self.assertIn(k, html)
        server = self.app_server().test_client()
        self.masuk(server)
        html = server.get("/panduan").get_data(as_text=True)
        for k in kartu + ("Segera hadir",):
            self.assertNotIn(k, html)
        self.assertIn("Buka WhatsApp", html)

    def test_server_mati_total(self):
        self.tambah("citra", fitur=["kontak_opd", "materi_podcast"])
        self.klien_baru("citra")                                             # sandi sementara sudah diganti
        beta = [m for m in modules_registry.MODUL if m["status"] == "beta"]
        app = self.app_server()
        self.assertFalse(app.config["BETA_AKTIF"])
        self.assertFalse(self.app_server("true").config["BETA_AKTIF"])
        for nama, sandi in (("budi", None), ("citra", SANDI_BARU)):           # Admin pun tidak
            k = app.test_client()
            self.masuk(k, nama=nama, **({"sandi": sandi} if sandi else {}))
            self.assertEqual(k.get("/data/materi").status_code, 200, nama)
            for m in beta:
                self.assertNotIn(m["id"], app.blueprints)
                self.assertEqual(k.get(m["url"]).status_code, 404)
                self.assertEqual(k.get(f"/modul/{m['id']}").status_code, 404)
                for url in ("/", "/alat", "/arsip", "/cari?q=" + m["nama"].replace(" ", "+")):
                    self.assertNotIn(m["url"], k.get(url).get_data(as_text=True), url)
            if nama == "budi":
                hal = k.get("/pengaturan/pengguna").get_data(as_text=True)
                self.assertIn('value="materi_podcast"', hal)
                for m in beta:
                    self.assertNotIn(f'value="{m["id"]}"', hal)


if __name__ == "__main__":
    unittest.main()
