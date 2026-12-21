"""Uji "Buka Word" Arsip Lembur (salinan sementara read-only + pembersihan). Jalankan: python -m unittest -v

Pembuka berkas (os.startfile / open / xdg-open) dan timer pembersihan selalu di-mock pada uji web, sehingga uji
tidak pernah membuka aplikasi apa pun. Berkas "terkunci" (terbuka di Word) ditiru dengan os.rename yang melempar
PermissionError — persis cara Windows menolak mengganti nama folder yang berisi berkas terbuka.
"""
import hashlib
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from app import create_app
from app.modul.arsip_liputan import buka_word as bw
from tests import fixture_liputan as fl
from tests import test_arsip_liputan as tal
from tests.test_aplikasi import jadikan_pengguna_biasa


def sidik(jalur):
    return hashlib.sha256(Path(jalur).read_bytes()).hexdigest()


def baca_saja(jalur):
    """True bila tidak ada bit tulis (root di Linux tetap bisa menulis, jadi periksa bit-nya, bukan os.access)."""
    return stat.S_IMODE(Path(jalur).stat().st_mode) & 0o222 == 0


def tuakan(folder, detik=bw.UMUR_HAPUS + 60):
    lalu = time.time() - detik
    os.utime(folder, (lalu, lalu))


class DasarBerkas(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.akar = self.folder / "instance" / "tmp" / "buka_word"
        self.asli = self.folder / "ekspor" / "13 Oktober Wali - Rapat.docx"
        self.asli.parent.mkdir(parents=True)
        self.asli.write_bytes(b"PK\x03\x04isi word contoh")
        self.addCleanup(self.bersihkan)

    def bersihkan(self):
        for akar, folder, berkas in os.walk(self.folder):
            for nama in folder + berkas:
                try:
                    os.chmod(os.path.join(akar, nama), 0o700)
                except OSError:
                    pass
        shutil.rmtree(self.folder, ignore_errors=True)


class UjiSalinan(DasarBerkas):
    def test_salinan_read_only_isi_sama_dan_asli_tidak_berubah(self):
        sebelum = (sidik(self.asli), self.asli.stat().st_mtime, stat.S_IMODE(self.asli.stat().st_mode))
        salinan, ulang = bw.siapkan_salinan(self.akar, 7, self.asli)
        self.assertFalse(ulang)
        self.assertEqual(salinan.name, self.asli.name)
        self.assertEqual(salinan.parent.parent, self.akar)
        self.assertRegex(salinan.parent.name, r"^7-[0-9a-f]{6}$")      # token pendek (batas jalur Windows)
        self.assertEqual(sidik(salinan), sebelum[0])
        self.assertTrue(baca_saja(salinan))
        self.assertEqual((sidik(self.asli), self.asli.stat().st_mtime, stat.S_IMODE(self.asli.stat().st_mode)), sebelum)

    def test_pakai_ulang_selama_tidak_lebih_lama_dari_asli(self):
        s1, _ = bw.siapkan_salinan(self.akar, 7, self.asli)
        tuakan(s1.parent, 100)
        s2, ulang = bw.siapkan_salinan(self.akar, 7, self.asli)
        self.assertTrue(ulang)
        self.assertEqual(s1, s2)
        self.assertLess(time.time() - s1.parent.stat().st_mtime, 5, "umur salinan dihitung ulang saat dipakai ulang")
        # Kegiatan lain tidak memakai salinan kegiatan ini
        s3, ulang = bw.siapkan_salinan(self.akar, 8, self.asli)
        self.assertFalse(ulang)
        # Word diekspor ulang (lebih baru dari salinan) -> salinan baru
        baru = time.time() + 10
        os.utime(self.asli, (baru, baru))
        s4, ulang = bw.siapkan_salinan(self.akar, 7, self.asli)
        self.assertFalse(ulang)
        self.assertNotEqual(s4, s1)

    def test_maks_salinan_per_kegiatan_hapus_yang_tertua(self):
        dibuat = []
        for n in range(bw.MAKS_SALINAN + 2):
            waktu = time.time() + n * 10       # tiap putaran Word "lebih baru" -> selalu salinan baru
            os.utime(self.asli, (waktu, waktu))
            salinan, _ = bw.siapkan_salinan(self.akar, 7, self.asli)
            tuakan(salinan.parent, 1000 - n)   # urutan umur tegas
            dibuat.append(salinan.parent)
        ada = sorted(p for p in self.akar.iterdir())
        self.assertEqual(len(ada), bw.MAKS_SALINAN)
        self.assertFalse(dibuat[0].exists())
        self.assertFalse(dibuat[1].exists())
        self.assertTrue(dibuat[-1].exists())


class UjiPembersihan(DasarBerkas):
    def salinan_tua(self, liputan_id=7):
        salinan, _ = bw.siapkan_salinan(self.akar, liputan_id, self.asli)
        (salinan.parent / f"~${salinan.name}").write_bytes(b"kunci word")      # sisa berkas kunci Word
        os.chmod(salinan.parent / f"~${salinan.name}", stat.S_IREAD)
        tuakan(salinan.parent)
        return salinan.parent

    def test_sapu_hapus_yang_tua_lewati_yang_muda_dan_terkunci(self):
        tua = self.salinan_tua(1)
        terkunci = self.salinan_tua(2)
        muda, _ = bw.siapkan_salinan(self.akar, 3, self.asli)
        asli_rename = os.rename

        def rename(a, b):
            if Path(a) == terkunci:
                raise PermissionError(32, "Berkas sedang dipakai proses lain")
            return asli_rename(a, b)

        with mock.patch.object(bw.os, "rename", side_effect=rename):
            sisa = bw.sapu(self.akar)
        self.assertFalse(tua.exists(), "salinan tua (termasuk ~$ read-only) terhapus")
        self.assertTrue(terkunci.exists() and (terkunci / self.asli.name).exists(), "yang terkunci dibiarkan utuh")
        self.assertTrue(baca_saja(terkunci / self.asli.name), "read-only tidak dilepas pada yang terkunci")
        self.assertTrue(muda.exists())
        self.assertEqual(sorted(sisa), sorted([terkunci, muda.parent]))
        # 5 menit kemudian sudah ditutup -> terhapus
        self.assertEqual(bw.sapu(self.akar), [muda.parent])
        self.assertFalse(terkunci.exists())

    def test_hapus_mengabaikan_yang_sudah_hilang(self):
        folder = self.salinan_tua()
        shutil.rmtree(folder, onerror=lambda f, p, _: (os.chmod(p, 0o700), f(p)))
        self.assertTrue(bw.hapus_salinan(folder, self.akar))
        with mock.patch.object(bw.os, "rename", side_effect=FileNotFoundError):   # proses lain lebih dulu
            self.assertTrue(bw.hapus_salinan(self.salinan_tua(), self.akar))
        self.assertEqual(bw.sapu(self.folder / "tidak-ada"), [])

    def test_sisa_folder_hapus_dibersihkan(self):
        sisa = self.akar / (bw.AWALAN_HAPUS + "7-abcdef")
        sisa.mkdir(parents=True)
        (sisa / "a.docx").write_bytes(b"x")
        os.chmod(sisa / "a.docx", stat.S_IREAD)
        self.assertEqual(bw.sapu(self.akar), [])
        self.assertFalse(sisa.exists())

    def test_validasi_jalur_hapus(self):
        self.akar.mkdir(parents=True)
        luar = self.folder / "instance" / "tmp" / "lain"
        luar.mkdir()
        (luar / "penting.txt").write_text("jangan dihapus")
        dalam = self.akar / "7-abcdef" / "bersarang"
        dalam.mkdir(parents=True)
        tautan = self.akar / "7-tautan"
        try:
            tautan.symlink_to(luar, target_is_directory=True)
        except (OSError, NotImplementedError):
            tautan = None
        for jalur in (luar, self.akar, self.akar / ".." / "lain", dalam, self.folder, tautan):
            if jalur is None:
                continue
            self.assertFalse(bw.di_dalam_akar(jalur, self.akar), jalur)
            self.assertFalse(bw.hapus_salinan(jalur, self.akar), jalur)
        self.assertTrue((luar / "penting.txt").exists())
        self.assertTrue(self.akar.is_dir() and dalam.is_dir())
        tuakan(self.akar / "7-abcdef")
        bw.sapu(self.akar)                                   # sapuan tidak mengikuti symlink keluar
        self.assertTrue((luar / "penting.txt").exists())
        self.assertTrue(bw.di_dalam_akar(self.akar / "7-abcdef", self.akar))

    def test_timer_mengulang_sampai_terhapus(self):
        folder = self.salinan_tua()
        percobaan = []
        asli_rename = os.rename

        def rename(a, b):
            percobaan.append(a)
            if len(percobaan) < 3:
                raise PermissionError(32, "masih terbuka")
            return asli_rename(a, b)

        with mock.patch.object(bw.os, "rename", side_effect=rename):
            bw.jadwalkan_hapus(folder, self.akar, jeda=0.05)
            for _ in range(200):
                if not folder.exists():
                    break
                time.sleep(0.02)
        self.assertFalse(folder.exists())
        self.assertEqual(len(percobaan), 3)

    def test_timer_menunggu_umur_dan_berhenti_di_batas(self):
        salinan, _ = bw.siapkan_salinan(self.akar, 7, self.asli)         # masih muda
        t = bw.jadwalkan_hapus(salinan.parent, self.akar, jeda=0.01, batas_waktu=time.time() + 0.05)
        t.join(1)
        time.sleep(0.2)
        self.assertTrue(salinan.exists(), "salinan berumur < 5 menit tidak dihapus timer")


class UjiPembuka(unittest.TestCase):
    def test_linux(self):
        with mock.patch.object(bw.sys, "platform", "linux"), mock.patch.object(bw.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b"", b"")
            bw.buka_berkas("/x/a.docx")
            self.assertEqual(run.call_args.args[0], ["xdg-open", "/x/a.docx"])
            self.assertFalse(run.call_args.kwargs.get("shell"))
            run.return_value = subprocess.CompletedProcess([], 3, b"", b"")
            self.assertRaises(bw.TidakAdaAplikasi, bw.buka_berkas, "/x/a.docx")
            run.return_value = subprocess.CompletedProcess([], 2, b"", b"galat")
            self.assertRaises(bw.GagalMembuka, bw.buka_berkas, "/x/a.docx")
            run.side_effect = FileNotFoundError
            self.assertRaises(bw.TidakAdaAplikasi, bw.buka_berkas, "/x/a.docx")

    def test_macos(self):
        with mock.patch.object(bw.sys, "platform", "darwin"), mock.patch.object(bw.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b"", b"")
            bw.buka_berkas("/x/a.docx")
            self.assertEqual(run.call_args.args[0], ["open", "/x/a.docx"])

    def test_windows(self):
        tanpa_asosiasi = OSError("Tidak ada aplikasi")
        tanpa_asosiasi.winerror = 1155
        with mock.patch.object(bw.sys, "platform", "win32"), \
                mock.patch.object(bw.os, "startfile", create=True) as mulai:
            bw.buka_berkas(r"C:\x\a.docx")
            mulai.assert_called_once_with(r"C:\x\a.docx")
            mulai.side_effect = tanpa_asosiasi
            self.assertRaises(bw.TidakAdaAplikasi, bw.buka_berkas, r"C:\x\a.docx")
            mulai.side_effect = OSError("lain")
            self.assertRaises(bw.GagalMembuka, bw.buka_berkas, r"C:\x\a.docx")


class UjiRuteBukaWord(unittest.TestCase):
    # Pembantu dipinjam dari uji Arsip Lembur (tanpa mewarisi kelasnya agar ujinya tidak berjalan dua kali)
    token = tal.UjiWeb.token
    db = tal.UjiWeb.db
    buat = tal.UjiWeb.buat
    unggah = tal.UjiWeb.unggah
    ekspor = tal.UjiWeb.ekspor
    potong_panel = staticmethod(tal.UjiWeb.potong_panel)

    def setUp(self, **config):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(DasarBerkas.bersihkan, self)
        self.app = create_app({"TESTING": True, **config}, instance_path=str(self.folder / "instance"))
        self.klien = self.app.test_client()
        self.klien.post("/siapkan", data={"csrf_token": self.token("/siapkan"), "nama_lengkap": "Budi Santoso",
                                          "nama_pengguna": "budi", "sandi": "rahasia123", "konfirmasi": "rahasia123"})
        self.akar = self.folder / "instance" / "tmp" / "buka_word"
        self.pembuka = mock.patch.object(bw, "buka_berkas").start()
        self.timer = mock.patch.object(bw, "jadwalkan_hapus").start()
        self.addCleanup(mock.patch.stopall)

    def buka(self, lid):
        return self.klien.post(f"/liputan/{lid}/buka-word", data={"csrf_token": self.token(f"/liputan/{lid}")})

    def jalur_asli(self, lid):
        return next((self.folder / "instance" / "data" / "liputan").rglob(f"{lid}/ekspor/*.docx"))

    def test_buka_salinan_bukan_asli(self):
        _, lid = self.buat()
        self.ekspor(lid)
        asli = self.jalur_asli(lid)
        sebelum = (sidik(asli), asli.stat().st_mtime)
        lokasi_lama = self.db().execute("SELECT lokasi FROM log_proses WHERE lokasi IS NOT NULL ORDER BY id DESC").fetchone()[0]
        r = self.buka(lid)
        self.assertTrue(r.location.endswith(f"/liputan/{lid}#panel-laporan"))
        dibuka = Path(self.pembuka.call_args.args[0])
        self.assertTrue(dibuka.is_relative_to(self.akar))
        self.assertNotEqual(dibuka.resolve(), asli.resolve())
        self.assertEqual(dibuka.name, asli.name)
        self.assertEqual(sidik(dibuka), sebelum[0])
        self.assertTrue(baca_saja(dibuka))
        self.assertEqual((sidik(asli), asli.stat().st_mtime), sebelum)
        self.timer.assert_called_once_with(dibuka.parent, self.akar)
        html = self.klien.get(f"/liputan/{lid}").get_data(as_text=True)
        self.assertIn("Salinan dibuka. Ini salinan sementara; simpan hasil edit lewat Simpan Sebagai.", html)
        # Log tanpa lokasi -> "lokasi terakhir" tetap folder ekspor
        baris = self.db().execute("SELECT status, lokasi FROM log_proses WHERE aksi='Buka Word'").fetchone()
        self.assertEqual(baris, ("sukses", None))
        terakhir = self.db().execute("SELECT lokasi FROM log_proses WHERE lokasi IS NOT NULL ORDER BY id DESC").fetchone()[0]
        self.assertEqual(terakhir, lokasi_lama)
        # Klik kedua memakai ulang salinan yang sama, tanpa timer baru
        self.buka(lid)
        self.assertEqual(Path(self.pembuka.call_args.args[0]), dibuka)
        self.assertEqual(self.timer.call_count, 1)
        self.assertEqual(len(list(self.akar.iterdir())), 1)

    def test_404_belum_ada_ekspor_dan_csrf(self):
        _, lid = self.buat()
        self.assertEqual(self.buka(lid).status_code, 404)
        self.assertEqual(self.klien.post("/liputan/999/buka-word", data={"csrf_token": self.token(f"/liputan/{lid}")}).status_code, 404)
        self.ekspor(lid)
        self.assertNotEqual(self.klien.post(f"/liputan/{lid}/buka-word").status_code, 302)   # tanpa token CSRF
        self.assertEqual(self.klien.get(f"/liputan/{lid}/buka-word").status_code, 405)
        self.pembuka.assert_not_called()

    def test_galat_ramah(self):
        _, lid = self.buat()
        self.ekspor(lid)
        self.pembuka.side_effect = bw.TidakAdaAplikasi()
        self.buka(lid)
        self.assertIn("Tidak ada aplikasi untuk membuka berkas Word di komputer ini.", self.klien.get(f"/liputan/{lid}").get_data(as_text=True))
        self.pembuka.side_effect = bw.GagalMembuka("x")
        self.buka(lid)
        self.assertIn("Word gagal dibuka.", self.klien.get(f"/liputan/{lid}").get_data(as_text=True))
        self.pembuka.side_effect = None
        self.pembuka.reset_mock()
        os.remove(self.jalur_asli(lid))
        self.buka(lid)
        self.pembuka.assert_not_called()
        self.assertIn("Berkas Word tidak ditemukan.", self.klien.get(f"/liputan/{lid}").get_data(as_text=True))
        status = [b[0] for b in self.db().execute("SELECT status FROM log_proses WHERE aksi='Buka Word' ORDER BY id")]
        self.assertEqual(status, ["gagal", "gagal", "gagal"])

    def test_sapuan_saat_rute_dipanggil(self):
        _, lid = self.buat()
        self.ekspor(lid)
        lama = self.akar / "99-abcdef"
        lama.mkdir(parents=True)
        (lama / "a.docx").write_bytes(b"x")
        os.chmod(lama / "a.docx", stat.S_IREAD)
        tuakan(lama)
        self.buka(lid)
        self.assertFalse(lama.exists())

    def test_tata_letak_tombol(self):
        _, lid = self.buat()
        self.assertNotIn("Buka Word", self.potong_panel(self.klien.get(f"/liputan/{lid}").get_data(as_text=True)))
        self.ekspor(lid)
        panel = self.potong_panel(self.klien.get(f"/liputan/{lid}").get_data(as_text=True))
        self.assertRegex(panel, r'(?s)class="tombol w-full tombol-primer">.*?<span>Buka Word</span>')
        self.assertRegex(panel, r'(?s)tombol-sekunder w-full">.*?<span>Unduh Word</span>')
        self.assertNotIn("Unduh paket ZIP", panel, "Buka Word menggantikan tombol paket ZIP")
        self.assertIn(f'action="/liputan/{lid}/buka-word"', panel)
        # Perlu ekspor ulang: Buat ulang Word primer, Buka Word sekunder
        db = self.db()
        db.execute("UPDATE liputan SET diubah = datetime(diekspor, '+1 minute')")
        db.commit()
        panel = self.potong_panel(self.klien.get(f"/liputan/{lid}").get_data(as_text=True))
        self.assertRegex(panel, r'(?s)tombol-primer">.*?<span>Buat ulang Word</span>')
        self.assertRegex(panel, r'(?s)class="tombol w-full tombol-sekunder">.*?<span>Buka Word</span>')


class UjiBenderaMati(UjiRuteBukaWord):
    """Mode server (branch Deploy): IZINKAN_BUKA_FOLDER = False -> tombol tersembunyi dan rute 404."""
    def setUp(self):
        super().setUp(IZINKAN_BUKA_FOLDER=False)

    def test_buka_salinan_bukan_asli(self):
        _, lid = self.buat()
        self.ekspor(lid)
        self.assertEqual(self.buka(lid).status_code, 404)
        self.pembuka.assert_not_called()
        self.assertFalse(self.akar.exists())

    def test_tata_letak_tombol(self):
        _, lid = self.buat()
        self.ekspor(lid)
        panel = self.potong_panel(self.klien.get(f"/liputan/{lid}").get_data(as_text=True))
        self.assertNotIn("Buka Word", panel)
        self.assertNotIn("buka-word", panel)
        self.assertIn("Unduh paket ZIP", panel)
        self.assertRegex(panel, r'(?s)tombol-primer">.*?<span>Unduh Word</span>')

    test_galat_ramah = None
    test_sapuan_saat_rute_dipanggil = None



class UjiBukaWordSpt(unittest.TestCase):
    """Buka Word di halaman hasil Pemecah SPT: salinan "spt<id>-..." di akar yang sama, asli tidak disentuh."""
    from tests import test_pemecah_spt as _tps
    token = _tps.UjiAlurWeb.token
    unggah = _tps.UjiAlurWeb.unggah
    proses = _tps.UjiAlurWeb.proses
    tunggu_selesai = _tps.UjiAlurWeb.tunggu_selesai
    db = _tps.UjiAlurWeb.db

    def setUp(self, **config):
        from tests import fixture_spt as fx
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(DasarBerkas.bersihkan, self)
        self.app = create_app({"TESTING": True, **config}, instance_path=str(self.folder / "instance"))
        self.klien = self.app.test_client()
        self.klien.post("/siapkan", data={"csrf_token": self.token("/siapkan"), "nama_lengkap": "Budi Santoso",
                                          "nama_pengguna": "budi", "sandi": "rahasia123", "konfirmasi": "rahasia123"})
        self.sumber = fx.batch_contoh(self.folder / "batch.docx")
        self.akar = self.folder / "instance" / "tmp" / "buka_word"
        self.pembuka = mock.patch.object(bw, "buka_berkas").start()
        self.timer = mock.patch.object(bw, "jadwalkan_hapus").start()
        self.addCleanup(mock.patch.stopall)
        r = self.proses(self.unggah().location, [1, 2])
        self.batch_url = r.location
        self.spt_id = self.db().execute("SELECT id FROM spt ORDER BY urutan LIMIT 1").fetchone()[0]

    def buka(self, spt_id):
        return self.klien.post(f"/spt/buka-word/{spt_id}", data={"csrf_token": self.token(self.batch_url)})

    def test_buka_salinan_bukan_asli(self):
        html = self.klien.get(self.batch_url).get_data(as_text=True)
        self.assertIn(f'action="/spt/buka-word/{self.spt_id}"', html)
        folder, nama = self.db().execute("SELECT b.folder, s.nama_docx FROM spt s JOIN spt_batch b ON b.id = s.batch_id "
                                         "WHERE s.id = ?", (self.spt_id,)).fetchone()
        asli = Path(folder) / nama
        sebelum = sidik(asli)
        r = self.buka(self.spt_id)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.location.endswith(f"#spt-{self.spt_id}"))
        dibuka = Path(self.pembuka.call_args.args[0])
        self.assertEqual(dibuka.parent.parent, self.akar)
        self.assertTrue(dibuka.parent.name.startswith(f"spt{self.spt_id}-"))
        self.assertEqual(dibuka.name, nama)
        self.assertTrue(baca_saja(dibuka))
        self.assertEqual(sidik(dibuka), sebelum)
        self.assertEqual(sidik(asli), sebelum)
        self.assertEqual(self.db().execute("SELECT status, lokasi FROM log_proses WHERE aksi='Buka Word'").fetchone(),
                         ("sukses", None))
        self.buka(self.spt_id)                     # dipakai ulang
        self.assertEqual(self.timer.call_count, 1)
        self.assertEqual(len(list(self.akar.iterdir())), 1)

    def test_salinan_spt_dan_kegiatan_tidak_tercampur(self):
        asli = self.folder / "a.docx"
        asli.write_bytes(b"PK isi")
        s1, _ = bw.siapkan_salinan(self.akar, 1, asli)
        s2, ulang = bw.siapkan_salinan(self.akar, 1, asli, jenis="spt")
        self.assertFalse(ulang)
        self.assertNotEqual(s1.parent, s2.parent)
        self.assertEqual(bw.siapkan_salinan(self.akar, 1, asli)[0], s1)
        with self.assertRaises(ValueError):
            bw.siapkan_salinan(self.akar, 1, asli, jenis="../x")

    def test_milik_pengguna_lain_csrf_dan_tidak_ada(self):
        jadikan_pengguna_biasa(self.app)     # Admin melihat milik semua
        self.assertEqual(self.klien.post("/spt/buka-word/999", data={"csrf_token": self.token(self.batch_url)}).status_code, 404)
        self.assertNotEqual(self.klien.post(f"/spt/buka-word/{self.spt_id}").status_code, 302)
        self.assertEqual(self.klien.get(f"/spt/buka-word/{self.spt_id}").status_code, 405)
        db = self.db()
        db.execute("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token) VALUES ('Lain', 'lain', 'x', 'y')")
        db.execute("UPDATE spt_batch SET pengguna_id = (SELECT id FROM pengguna WHERE nama_pengguna = 'lain')")
        db.commit()
        self.assertEqual(self.klien.post(f"/spt/buka-word/{self.spt_id}", data={"csrf_token": self.token("/spt")}).status_code, 404)
        self.pembuka.assert_not_called()

    def test_berkas_hilang_dan_galat_ramah(self):
        self.pembuka.side_effect = bw.TidakAdaAplikasi()
        self.buka(self.spt_id)
        self.assertIn("Tidak ada aplikasi untuk membuka berkas Word", self.klien.get(self.batch_url).get_data(as_text=True))
        self.pembuka.side_effect = None
        self.pembuka.reset_mock()
        folder, nama = self.db().execute("SELECT b.folder, s.nama_docx FROM spt s JOIN spt_batch b ON b.id = s.batch_id "
                                         "WHERE s.id = ?", (self.spt_id,)).fetchone()
        os.remove(Path(folder) / nama)
        self.buka(self.spt_id)
        self.pembuka.assert_not_called()
        self.assertIn("Berkas Word tidak ditemukan.", self.klien.get(self.batch_url).get_data(as_text=True))


class UjiBukaWordSptMati(UjiBukaWordSpt):
    def setUp(self):
        super().setUp(IZINKAN_BUKA_FOLDER=False)

    def test_buka_salinan_bukan_asli(self):
        self.assertNotIn("buka-word", self.klien.get(self.batch_url).get_data(as_text=True))
        self.assertEqual(self.buka(self.spt_id).status_code, 404)
        self.pembuka.assert_not_called()

    test_berkas_hilang_dan_galat_ramah = None
    test_milik_pengguna_lain_csrf_dan_tidak_ada = None


if __name__ == "__main__":
    unittest.main()
