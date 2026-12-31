"""Uji Laporkan Bug & Sarankan Fitur Baru: formulir, lampiran, log terkait, notifikasi Admin, status, email (SMTP
di-mock), dan mati total di server. Semua data fiktif. Jalankan: python -m unittest -v tests.test_masukan"""
import io
import json
import os
import smtplib
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from PIL import Image

from app import create_app
from app.masukan import isian, layanan, surel
from app.masukan.catatan_galat import PENANGKAP
from tests.test_multi_akun import DasarMultiAkun

SARAN = {"jenis_masukan": "alat_baru", "nama_fitur": "Rekap bulanan", "masalah": "Rekap masih manual.",
         "pengguna": "Staf Dokpim", "frekuensi": "bulanan", "solusi": "Tombol rekap.", "alur_sekarang": "Salin satu per satu.",
         "alur_harapan": "Pilih bulan lalu unduh.", "kegentingan": "tinggi", "alasan": "Laporan akhir tahun."}
EMAIL = {"aksi": "simpan", "tujuan": "tujuan@contoh.id", "pengirim": "pengirim@contoh.id", "sandi": "sandi aplikasi x",
         "server": "smtp.contoh.id", "port": "465"}


def png(ukuran=(60, 40)):
    b = io.BytesIO()
    Image.new("RGB", ukuran, (200, 30, 30)).save(b, "PNG")
    return b.getvalue()


def xlsx():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", "<workbook/>")
    return b.getvalue()


class ThreadSerentak:
    """Pengganti threading.Thread: langsung dijalankan agar hasilnya bisa diperiksa."""
    def __init__(self, target, **_):
        self.target = target

    def start(self):
        self.target()


class DasarMasukan(DasarMultiAkun):
    def setUp(self):
        super().setUp()
        PENANGKAP.kosongkan()
        for sasaran, ganti in (("app.masukan.layanan.threading.Thread", ThreadSerentak), ("app.masukan.layanan.time.sleep", mock.Mock())):
            p = mock.patch(sasaran, ganti)
            p.start()
            self.addCleanup(p.stop)
        self.tambah("citra")
        self.citra = self.klien_baru("citra")

    def kirim(self, klien, url, data, berkas=()):
        return klien.post(url, content_type="multipart/form-data", data={
            "csrf_token": self.token(klien, url), **data, "lampiran": [(io.BytesIO(b), n) for n, b in berkas]})

    def bug(self, klien=None, isi="Tombol Buat Word macet", berkas=(), **lain):
        return self.kirim(klien or self.citra, "/panduan/laporkan-bug", {"isi": isi, **lain}, berkas)

    def saran(self, klien=None, berkas=(), **ubah):
        return self.kirim(klien or self.citra, "/panduan/sarankan-fitur", {**SARAN, **ubah}, berkas)

    def atur_email(self, **ubah):
        return self.klien.post("/pengaturan/email-masukan", data={
            "csrf_token": self.token(self.klien, "/pengaturan/email-masukan"), **EMAIL, **ubah})

    def teks(self, klien, url):
        r = klien.get(url)
        self.assertEqual(r.status_code, 200, url)
        return r.get_data(as_text=True)


class UjiIsian(unittest.TestCase):
    def test_wajib_pilihan_dan_batas(self):
        hasil, galat = isian.periksa("fitur", {"jenis_masukan": "asing", "nama_fitur": "x" * 101, "masalah": "  "})
        self.assertEqual(hasil["jenis_masukan"], "")
        self.assertEqual(set(galat), {k.nama for k in isian.KOLOM_FITUR if k.wajib})
        self.assertIn("Maksimal 100", galat["nama_fitur"])
        self.assertEqual(isian.periksa("fitur", SARAN)[1], {})

    def test_judul_satu_baris(self):
        self.assertEqual(isian.judul("bug", {"isi": "baris satu\nbaris dua"}), "baris satu baris dua")
        self.assertEqual(len(isian.judul("bug", {"isi": "a" * 500})), isian.MAKS_JUDUL)


class UjiFormulir(DasarMasukan):
    def test_formulir_tampil_dan_langkah(self):
        html = self.teks(self.citra, "/panduan/sarankan-fitur")
        for n in range(1, 5):
            self.assertIn(f'data-langkah="{n}"', html)
        self.assertIn("Laporkan Bug", self.teks(self.citra, "/panduan/laporkan-bug"))
        self.assertIn('href="/panduan/laporkan-bug"', self.teks(self.citra, "/panduan"))

    def test_laporan_bug_membawa_log_dan_gambar(self):
        self.db("INSERT INTO log_proses (pengguna_id, modul, aksi, status, detail, lokasi) VALUES (?, 'arsip_liputan', "
                "'Buat Word', 'gagal', 'berkas terkunci', '/rumah/rahasia')", self.uid("citra"))
        self.db("INSERT INTO log_proses (pengguna_id, modul, aksi, detail) VALUES (?, 'buat_spt', 'Aksi Budi', '')", self.uid("budi"))
        r = self.bug(alat="arsip_liputan", berkas=[("layar.png", png())], dari="/liputan")
        self.assertEqual(r.status_code, 302)
        jenis, judul, catatan, status, email = self.db("SELECT jenis, judul, catatan, status, surel FROM masukan")[0]
        self.assertEqual((jenis, judul, status, email), ("bug", "Tombol Buat Word macet", "baru", "mati"))
        self.assertIn("AKTIVITAS Arsip Lembur", catatan)
        self.assertIn("berkas terkunci", catatan)
        self.assertIn("Halaman asal: /liputan", catatan)
        self.assertNotIn("/rumah/rahasia", catatan)               # lokasi berkas tidak ikut
        self.assertNotIn("Aksi Budi", catatan)                    # log akun lain tidak ikut
        mid, lid, nama = self.db("SELECT masukan_id, id, berkas FROM masukan_lampiran")[0]
        self.assertTrue((Path(self.folder) / "data/masukan" / str(mid) / nama).is_file())
        r = self.citra.get(f"/panduan/kiriman/{mid}/lampiran/{lid}")
        self.assertEqual(r.mimetype, "image/png")
        r.close()

    def test_galat_server_ikut_ke_laporan_pelapor_saja(self):
        self.app.config["PROPAGATE_EXCEPTIONS"] = False
        with mock.patch("app.routes.fitur.kelompok_boleh", side_effect=RuntimeError("meledak-uji")):
            r = self.citra.get("/panduan?q=pribadi")
        self.assertEqual(r.status_code, 500)
        self.assertIn("/panduan/laporkan-bug?dari=/panduan", r.get_data(as_text=True))
        self.bug()
        self.bug(self.klien, isi="Dari Budi")
        citra, budi = (b[0] for b in self.db("SELECT catatan FROM masukan ORDER BY id"))
        self.assertIn("meledak-uji", citra)
        self.assertNotIn("q=pribadi", citra)
        self.assertNotIn("meledak-uji", budi)

    def test_isian_kosong_dan_lampiran_salah_ditolak(self):
        r = self.bug(isi="   ")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Ceritakan apa yang terjadi", r.get_data(as_text=True))
        for nama, data in (("a.exe", b"MZ"), ("a.png", b"bukan gambar"), ("a.pdf", b"%PDF-1.4")):
            self.assertEqual(self.bug(berkas=[(nama, data)]).status_code, 400, nama)      # bug: gambar saja
        for nama, data in (("a.xlsx", b"PK rusak"), ("a.svg", b"<svg/>"), ("a.docx", xlsx())):
            self.assertEqual(self.saran(berkas=[(nama, data)]).status_code, 400, nama)
        self.assertEqual(self.bug(berkas=[(f"{i}.png", png()) for i in range(6)]).status_code, 400)
        self.assertEqual(self.db("SELECT COUNT(*) FROM masukan"), [(0,)])

    def test_saran_lengkap_dan_isian_bertahan_saat_ditolak(self):
        r = self.saran(alasan="")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Rekap bulanan", r.get_data(as_text=True))
        r = self.saran(berkas=[("contoh.xlsx", xlsx())], manfaat="<b>hemat</b>")
        self.assertEqual(r.status_code, 302)
        simpan = json.loads(self.db("SELECT isian FROM masukan")[0][0])
        self.assertEqual(simpan["frekuensi"], "bulanan")
        html = self.teks(self.citra, r.location)
        self.assertIn("Setiap bulan", html)
        self.assertIn("&lt;b&gt;hemat&lt;/b&gt;", html)
        self.assertIn("wa.me/628176056476?text=", html)
        unduh = self.citra.get("/panduan/kiriman/1/lampiran/1")
        self.assertIn("attachment", unduh.headers["Content-Disposition"])
        unduh.close()

    def test_batas_per_jam_dan_csrf(self):
        for _ in range(layanan.MAKS_PER_JAM):
            self.assertEqual(self.bug().status_code, 302)
        self.assertEqual(self.bug().status_code, 429)
        self.assertEqual(self.bug(self.klien).status_code, 302)       # akun lain tidak ikut tertahan
        self.assertEqual(self.citra.post("/panduan/laporkan-bug", data={"isi": "x"}).status_code, 400)


class UjiNotifikasi(DasarMasukan):
    def test_admin_melihat_angka_lalu_dibaca(self):
        self.saran()
        self.assertIn('angka-lonceng', self.teks(self.klien, "/"))
        html = self.teks(self.klien, "/notifikasi")
        self.assertIn("Rekap bulanan", html)
        self.assertIn("Kegentingan tinggi", html)
        self.assertIn("(belum dibaca)", html)
        self.teks(self.klien, "/panduan/kiriman/1")
        self.assertNotIn('angka-lonceng', self.teks(self.klien, "/"))
        self.bug()
        self.klien.post("/notifikasi/baca-semua", data={"csrf_token": self.token(self.klien, "/akun")})
        self.assertNotIn("(belum dibaca)", self.teks(self.klien, "/notifikasi"))

    def test_kiriman_admin_sendiri_tetap_jadi_notifikasi(self):
        r = self.bug(self.klien)
        self.assertIn("angka-lonceng", self.teks(self.klien, r.location))

    def test_bukan_admin_ditolak(self):
        self.bug(self.klien)
        self.assertNotIn("/notifikasi", self.teks(self.citra, "/"))
        for url in ("/notifikasi", "/pengaturan/email-masukan"):
            self.assertEqual(self.citra.get(url).status_code, 403, url)
        self.assertEqual(self.citra.get("/panduan/kiriman/1").status_code, 404)      # milik orang lain
        self.assertEqual(self.citra.get("/panduan/kiriman/1/lampiran/1").status_code, 404)
        token = self.token(self.citra, "/akun")
        for url in ("/notifikasi/1", "/notifikasi/1/kirim-ulang", "/notifikasi/baca-semua", "/pengaturan/email-masukan"):
            self.assertEqual(self.citra.post(url, data={"csrf_token": token, "status": "selesai", "aksi": "matikan"}).status_code, 403, url)
        self.assertEqual(self.db("SELECT status FROM masukan"), [("baru",)])

    def test_status_dan_balasan_terlihat_pengirim_log_teknis_tidak(self):
        self.bug()
        token = self.token(self.klien, "/akun")
        self.assertEqual(self.klien.post("/notifikasi/1", data={"csrf_token": token, "status": "asing"}).status_code, 400)
        self.klien.post("/notifikasi/1", data={"csrf_token": token, "status": "selesai", "balasan": "Sudah diperbaiki."})
        for url in ("/panduan/kiriman", "/panduan/kiriman/1"):
            html = self.teks(self.citra, url)
            self.assertIn("Selesai", html)
            self.assertIn("Sudah diperbaiki.", html)
            self.assertNotIn("Log teknis", html)
        self.assertIn("Log teknis", self.teks(self.klien, "/panduan/kiriman/1"))
        self.assertIn("Tidak ada yang cocok", self.teks(self.klien, "/notifikasi?status=baru"))


class UjiEmail(DasarMasukan):
    def pasang_smtp(self, **efek):
        """SMTP_SSL tiruan; mengembalikan objek sambungannya."""
        smtp = mock.MagicMock()
        smtp.__enter__.return_value = smtp
        for nama, galat in efek.items():
            getattr(smtp, nama).side_effect = galat
        p = mock.patch("app.masukan.surel.smtplib.SMTP_SSL", return_value=smtp)
        self.kelas_smtp = p.start()
        self.addCleanup(p.stop)
        return smtp

    def test_pengaturan_sandi_tidak_bocor(self):
        self.assertEqual(self.atur_email().status_code, 302)
        berkas = Path(self.folder) / surel.NAMA_BERKAS
        if os.name != "nt":
            self.assertEqual(berkas.stat().st_mode & 0o077, 0)
        self.assertNotIn("sandi aplikasi x", self.teks(self.klien, "/pengaturan/email-masukan"))
        self.assertNotIn(b"sandi aplikasi x", (Path(self.folder) / "superapp.db").read_bytes())
        self.atur_email(sandi="", tujuan="baru@contoh.id")                 # sandi lama dipakai
        self.assertEqual(surel.baca(self.folder)["sandi"], "sandi aplikasi x")
        self.assertEqual(surel.baca(self.folder)["tujuan"], "baru@contoh.id")
        for ubah in ({"server": "jahat.contoh.net"}, {"pengirim": "lain@contoh.id"}):
            self.assertEqual(self.atur_email(sandi="", **ubah).status_code, 400)       # sandi lama tak ke server lain
        for ubah in ({"tujuan": "a@b.id\nBcc: x@y.id"}, {"server": "http://x/"}, {"port": "25"}):
            self.assertEqual(self.atur_email(**ubah).status_code, 400, ubah)
        self.atur_email(aksi="matikan")
        self.assertFalse(berkas.exists())

    def test_sandi_google_tanpa_spasi(self):
        self.atur_email(server="", sandi="abcd efgh ijkl mnop")
        self.assertEqual(surel.baca(self.folder)["sandi"], "abcdefghijklmnop")

    def test_laporan_dikirim_dengan_log_dan_gambar(self):
        smtp = self.pasang_smtp()
        self.atur_email()
        self.bug(isi="Judul\nBcc: jahat@contoh.id", berkas=[("layar.webp.png", png())])
        pesan = smtp.send_message.call_args.args[0]
        self.assertEqual(pesan["To"], "tujuan@contoh.id")
        self.assertIsNone(pesan["Bcc"])
        self.assertIn("Laporan bug #1", pesan["Subject"])
        self.assertEqual([a.get_filename() for a in pesan.iter_attachments()], ["layar.webp.png", "log-1.txt"])
        self.assertIn("Citra", pesan.get_body().get_content())
        self.assertEqual(self.db("SELECT surel FROM masukan"), [("terkirim",)])
        self.assertIsNotNone(self.kelas_smtp.call_args.kwargs["context"])               # sertifikat diperiksa
        self.saran()
        pesan = smtp.send_message.call_args.args[0]
        self.assertIn("[Tinggi] Saran fitur #2: Rekap bulanan", pesan["Subject"])
        self.assertEqual(list(pesan.iter_attachments()), [])

    def test_gagal_masuk_tercatat_lalu_kirim_ulang(self):
        smtp = self.pasang_smtp(login=smtplib.SMTPAuthenticationError(535, b"rahasia"))
        self.atur_email()
        self.assertEqual(self.bug().status_code, 302)                      # laporan tetap tersimpan
        self.assertEqual(self.kelas_smtp.call_count, 1)                    # sandi salah tidak diulang-ulang
        self.assertIn("Email gagal", self.teks(self.klien, "/notifikasi"))
        self.assertIn("sandi aplikasi ditolak", self.teks(self.klien, "/panduan/kiriman/1"))
        smtp.login.side_effect = None
        self.klien.post("/notifikasi/1/kirim-ulang", data={"csrf_token": self.token(self.klien, "/akun")})
        self.assertEqual(self.db("SELECT surel, surel_galat FROM masukan"), [("terkirim", None)])

    def test_gangguan_jaringan_dicoba_ulang(self):
        self.pasang_smtp()
        self.kelas_smtp.side_effect = [OSError("putus"), OSError("putus"), self.kelas_smtp.return_value]
        self.atur_email()
        self.bug()
        self.assertEqual(self.db("SELECT surel FROM masukan"), [("terkirim",)])
        self.kelas_smtp.side_effect = OSError("putus")
        self.bug()
        self.assertEqual(self.db("SELECT surel FROM masukan WHERE id = 2"), [("gagal",)])

    def test_antrean_tertinggal_saat_dinyalakan(self):
        self.bug()
        self.db("UPDATE masukan SET surel = 'antre'")
        create_app({"TESTING": True}, instance_path=self.folder)
        self.assertEqual(self.db("SELECT surel FROM masukan"), [("gagal",)])

    def test_email_uji(self):
        smtp = self.pasang_smtp()
        self.atur_email()
        self.atur_email(aksi="uji")
        self.assertIn("Uji email", smtp.send_message.call_args.args[0]["Subject"])


class UjiServerDanCadangan(DasarMasukan):
    def test_mati_total_di_server(self):
        with mock.patch.dict(os.environ, {"SUPERAPP_SERVER": "1"}):
            app = create_app({"TESTING": True}, instance_path=self.folder)
        k = app.test_client()
        self.masuk(k)
        for url in ("/panduan/laporkan-bug", "/panduan/sarankan-fitur", "/panduan/kiriman", "/notifikasi", "/pengaturan/email-masukan"):
            self.assertEqual(k.get(url).status_code, 404, url)
        for url in ("/", "/panduan", "/pengaturan?tab=sistem", "/cari?q=laporkan"):
            html = k.get(url).get_data(as_text=True)
            for teks in ("laporkan-bug", "/notifikasi", "email-masukan", "/panduan/kiriman"):
                self.assertNotIn(teks, html, url)

    def test_cari_menemukan_halaman(self):
        self.assertIn("/panduan/laporkan-bug", self.teks(self.citra, "/cari?q=laporkan"))
        self.assertNotIn("/notifikasi", self.teks(self.citra, "/cari?q=notifikasi"))
        self.assertIn("/notifikasi", self.teks(self.klien, "/cari?q=notifikasi"))

    def test_sandi_email_tidak_ikut_cadangan(self):
        from app.cadangan import arsip
        self.atur_email()
        self.saran(berkas=[("contoh.xlsx", xlsx())])
        self.assertTrue(arsip.jalur_entri_aman("data/masukan/1/0123456789abcdef.xlsx"))
        self.assertFalse(arsip.jalur_entri_aman("data/masukan/1/x.exe"))
        self.assertFalse(arsip.jalur_entri_aman(surel.NAMA_BERKAS))


if __name__ == "__main__":
    unittest.main()
