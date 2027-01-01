"""Membuat folder instance berisi data FIKTIF untuk pembanding (alat PENGEMBANGAN, bukan bagian aplikasi).

Data dimasukkan langsung ke tabel agar cepat; berkas Word/PDF-nya sendiri tidak dibuat (unduhannya sama-sama 404
di kedua sisi). Satu kegiatan Lembur memakai layanan aslinya supaya ada foto dan Word sungguhan."""
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from werkzeug.security import generate_password_hash          # noqa: E402

from app import create_app                                    # noqa: E402
from app.db import ambil_db                                   # noqa: E402
from app.modules_registry import semua_modul                  # noqa: E402

SANDI = "pembanding-prokopim-9"
# (nama pengguna, peran, fitur): None = semua fitur. Satu akun tanpa fitur untuk menguji halaman 403.
AKUN = [("adminuji", "admin", None), ("dokpimuji", "dokpim", None), ("protokoluji", "protokol", ["boarding_pass"]),
        ("kosonguji", "penilai", [])]


def _masukkan(db, tabel, **isi):
    kolom = ", ".join(isi)
    return db.execute(f"INSERT INTO {tabel} ({kolom}) VALUES ({', '.join('?' * len(isi))})", list(isi.values())).lastrowid


def _foto():
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (1200, 800), (37, 99, 175)).save(b, "JPEG")
    return b.getvalue()


def _alat_lain(db, admin, dokpim, protokol, petugas):
    """Bahan untuk Cari, Arsip, dan Direktori: satu-dua rekaman per alat, termasuk teks yang sulit (tanda format, Unicode, kutip)."""
    for n, pemilik in enumerate((dokpim, protokol, admin), 1):
        waktu = {"dibuat": f"2026-10-0{n} 09:00:00", "diubah": f"2026-11-0{n} 09:30:00"}
        _masukkan(db, "kata_sambutan", pengguna_id=pemilik, judul=f"Sambutan Hari Jadi {n}", cuplikan="Yang terhormat para tamu. " * 12
                  + "Mitigasi bencana <b>penting</b> & hemat 50%.", nama_docx=f"Sambutan {n}.docx", nama_pdf=f"Sambutan {n}.pdf", **waktu)
        _masukkan(db, "surat_disposisi", pengguna_id=pemilik, indeks="UM", kode="000", nomor_urut=str(n), perihal=f"Undangan rapat ke-{n}",
                  asal="Dinas Contoh", tanggal="3 November 2026", nomor=f"005/{n}", nama_docx=f"Disposisi {n}.docx", **waktu)
        pk = _masukkan(db, "presensi_paket", pengguna_id=pemilik, bulan=f"2026-0{n + 6}", nota_nomor=f"800/{n}", **waktu)
        for p in petugas[:n]:
            _masukkan(db, "presensi_pegawai", paket_id=pk, petugas_id=p if n > 1 else None, nama="Nama lama, S.Kom", nip="1990")
        for jenis in ("nota", "gabungan"):
            _masukkan(db, "presensi_berkas", paket_id=pk, jenis=jenis, nama_docx=None if jenis == "gabungan" else f"1. Nota {n}.docx",
                      nama_pdf=f"{jenis} {n}.pdf", dibuat=f"2026-10-0{n} 10:00:00")
        ab = _masukkan(db, "absensi_os", pengguna_id=pemilik, bulan=f"2026-{n + 9}", nomor=f"800/OS/{n}", cuplikan="Pegawai OS Contoh, Siti Contoh", **waktu)
        _masukkan(db, "absensi_os_berkas", absensi_id=ab, jenis="daftar", nama_asli=f"Daftar Hadir {n}.xlsx", nama_pdf=f"Daftar Hadir {n}.pdf",
                  dibuat=f"2026-12-0{n} 08:00:00")
        o = _masukkan(db, "opd", nama=f"Dinas Contoh {n} (DC)", nama_normal=f"dinascontoh{n}", pj="Siti" if n % 2 else "", **waktu)
        for k in range(n):
            _masukkan(db, "opd_kontak", opd_id=o, nama=f"Kontak {k}", jabatan="Kepala Dinas", wa="6281200000", email="rahasia@contoh.test")
        _masukkan(db, "opd_pertanyaan", opd_id=o, perihal=f"Data mitigasi {n}", pertanyaan="Berapa jumlah posko?",
                  jawaban="Ada 12 posko" if n > 1 else "", **waktu)
        m = _masukkan(db, "masukan", jenis="bug", pengguna_id=pemilik, judul=f"Laporan {n}", isian="{}", **waktu)
        if n == 1:
            _masukkan(db, "masukan_dibaca", masukan_id=m, pengguna_id=admin)
        for modul in ("buat_spt", "arsip_liputan", "gabung_dokumen"):
            _masukkan(db, "alat_kunjungan", pengguna_id=pemilik, modul_id=modul, terakhir=f"2026-12-1{n} 0{len(modul) % 10}:00:00")
    _masukkan(db, "materi_podcast", pengguna_id=dokpim, tim="dokpim", judul="Étude 𝒜 ＦＵＬＬ İstanbul", keterangan="", dibuat="2025-02-28 08:00:00",
              diubah="2025-02-28 08:00:00", berkas_ekspor="Étude.docx")
    s = _masukkan(db, "materi_instansi", materi_id=1, urutan=9, nama="Instansi Sulit")
    for jawaban in ("***Tebal* sekali** dan *miring*, 2*3*4 = ** 24 **\n\t- butir *satu*\n   lanjutan **dua\n**Judul kecil**", "| a \\| b | **c** |\n| :-- | --: |\n|x\u00a0 y|",
                    "1) satu\n10. sepuluh\n\u2022 poin\u2003lebar\n2.tanpa spasi\n-- bukan poin", "kata " * 60 + "mitigasi " + "kata " * 60):
        _masukkan(db, "materi_pertanyaan", instansi_id=s, urutan=1, teks="Pertanyaan sulit?", jawaban=jawaban)
    _masukkan(db, "log_proses", pengguna_id=dokpim, waktu="2026-12-30 08:00:00", modul="pemecah_spt", aksi="Memecah 3 SPT",
              lokasi="C:\\Arsip\\SPT <2026>/hasil")
    _masukkan(db, "akses_tambahan", pengguna_id=dokpim, modul="arsip_liputan", tim="protokol")
    _masukkan(db, "liputan", pengguna_id=protokol, tim="protokol", tanggal="2025-03-07", tokoh="Wali", kegiatan="Apel", judul="Apel tim protokol",
              isi="Isi", tautan_sumber="https://contoh.test/a_b%20c", berkas_ekspor="7 Maret Apel.docx", dibuat="2026-08-01 08:00:00")


def isi(app):
    with app.app_context():
        db = ambil_db()
        hash_sandi = generate_password_hash(SANDI)
        fitur = [m["id"] for m in semua_modul()]
        uid = {}
        for nama, peran, boleh in AKUN:
            uid[nama] = _masukkan(db, "pengguna", nama_lengkap=f"Akun {nama.title()}", nama_pengguna=nama,
                                  sandi_hash=hash_sandi, sesi_token=f"token-{nama}", peran=peran)
            if peran != "admin":
                for f in (fitur if boleh is None else boleh):
                    _masukkan(db, "akses_fitur", pengguna_id=uid[nama], modul=f)
        admin, dokpim, protokol = uid["adminuji"], uid["dokpimuji"], uid["protokoluji"]

        petugas = [_masukkan(db, "spt_petugas", nama=f"Petugas Contoh {n}", nip=f"19900101202001100{n}", urutan=n,
                             jabatan="Staf <Contoh> & Uji", uraian="Mendokumentasikan kegiatan\nMenulis berita",
                             selalu_ikut=n % 2, aktif=int(n != 5)) for n in range(1, 7)]
        ttd = _masukkan(db, "spt_penandatangan", jabatan="Kepala Bagian Contoh\nKota Uji", nama="Pejabat Contoh, S.Sos.",
                        pangkat="Pembina (IV/a)", nip="198001012005011001", bawaan=1, urutan=1)
        for n, nama in enumerate(("Wali", "Wakil Wali", "Sekda"), 1):
            db.execute("INSERT OR IGNORE INTO tokoh (nama, jumlah_pakai) VALUES (?, ?)", (nama, n))

        for n in range(1, 41):                  # dua halaman arsip, lima bulan, dua tim
            bulan, hari = 8 + n % 5, 1 + n % 27
            _masukkan(db, "liputan", pengguna_id=dokpim if n % 3 else admin, tim="dokpim" if n % 3 else "kompim",
                      tanggal=f"2026-{bulan:02d}-{hari:02d}", tokoh=("Wali", "Sekda", "")[n % 3],
                      kegiatan=f"Rapat Koordinasi {n}", judul=f"Rapat \"Koordinasi\" ke-{n} <uji> & 100% selesai",
                      isi="Paragraf pertama.\n\nParagraf kedua 29 November 2026.", status="final" if n % 2 else "draf",
                      berkas_ekspor=f"{hari} Rapat Koordinasi {n}.docx" if n % 4 else None,
                      dibuat=f"2026-{bulan:02d}-{hari:02d} 08:00:{n:02d}", diubah=f"2026-{bulan:02d}-{hari:02d} 09:00:{n:02d}")
        for n in range(1, 9):                   # Buat SPT + Daftar Hadir, Pemecah SPT
            pemilik = dokpim if n % 2 else admin
            b = _masukkan(db, "spt_batch", pengguna_id=pemilik, nama_berkas_asli=f"SPT contoh {n}.docx", jumlah=1,
                          format_keluaran="keduanya", jenis="buat" if n <= 5 else "pecah",
                          dibuat=f"2026-11-{n:02d} 10:00:00")
            _masukkan(db, "spt", batch_id=b, urutan=1, nomor=f"000.1.2.3/{n}", nama_docx=f"000.1.2.3-{n}.docx",
                      nama_pdf=f"000.1.2.3-{n}.pdf" if n % 2 else None, cuplikan="Dalam rangka kegiatan contoh")
            if n <= 5:
                orang = [{"petugas_id": p, "nama": f"Petugas Contoh {p}", "nip": "", "jabatan": "Staf", "uraian": "Menulis"}
                         for p in petugas[:3]]
                _masukkan(db, "spt_buat", pengguna_id=pemilik, batch_id=b, nomor=f"000.1.2.3/{n}", tokoh="Wali",
                          sebutan="Wali Kota", tanggal=f"2026-11-{n:02d}", jam_mulai="14:30", kegiatan="Kegiatan contoh",
                          tempat="Ruang Rapat", tanggal_penetapan=f"2026-11-{n:02d}", penandatangan_id=ttd,
                          penandatangan=json.dumps({"jabatan": "Kepala", "nama": "Pejabat Contoh", "pangkat": "", "nip": ""}),
                          petugas=json.dumps(orang), daftar_hadir=n % 2, hadir_docx="Hadir.docx" if n % 2 else None,
                          dibuat=f"2026-11-{n:02d} 10:00:00", diubah=f"2026-11-{n:02d} 10:00:01")
        for n in range(1, 5):
            _masukkan(db, "boarding_pass", pengguna_id=protokol if n % 2 else dokpim, nomor=f"500/{n}", kepada="GM Contoh",
                      tanggal_surat=f"2026-10-{n:02d}", nama_docx=f"500-{n}.docx", nama_pdf=f"500-{n}.pdf",
                      penerbangan=json.dumps([{"nama": "Pejabat Contoh", "tanggal": "2026-10-01", "rute": "KNO-CGK",
                                               "kelas": "Ekonomi", "tiket": "126-1"}]),
                      dibuat=f"2026-10-{n:02d} 11:00:00", diubah=f"2026-10-{n:02d} 11:00:00")
            _masukkan(db, "gabung_hasil", pengguna_id=dokpim, nama_berkas=f"Gabungan {n}.pdf", jumlah_berkas=2,
                      jumlah_halaman=n, ukuran=n * 123456, dibuat=f"2026-12-{n:02d} 12:00:00")
            m = _masukkan(db, "materi_podcast", pengguna_id=dokpim, tim="dokpim" if n % 2 else "kompim",
                          judul=f"Materi Mitigasi {n}", keterangan="Per 11 November", dibuat=f"2026-09-{n:02d} 08:00:00",
                          diubah=f"2026-09-{n:02d} 08:00:00", berkas_ekspor=f"Materi {n}.docx")
            for i in range(1, 4):
                s = _masukkan(db, "materi_instansi", materi_id=m, urutan=i, nama=f"Instansi Contoh {i}")
                _masukkan(db, "materi_pertanyaan", instansi_id=s, urutan=1, teks="Apa langkah <mitigasi>?",
                          jawaban="**Langkah**\n1. Rapat\n  - rinci\n2. Simulasi\n|A|B|\n|---|---|\n|1|2|" if i < 3 else "")
        _masukkan(db, "jadwal_kegiatan", pengguna_id=protokol, judul="KEGIATAN CONTOH 2026", tanggal_awal="2026-12-01",
                  hari=json.dumps([{"tanggal": "2026-12-01", "kegiatan": [{"waktu": "08.00", "acara": "Apel"}]}]),
                  tanggal_akhir="2026-12-01", cuplikan="08.00 Apel", nama_docx="Jadwal.docx",
                  dibuat="2026-12-01 07:00:00", diubah="2026-12-01 07:00:00")
        for n in range(1, 61):                  # Log: lebih dari satu halaman
            _masukkan(db, "log_proses", pengguna_id=dokpim if n % 2 else admin, waktu=f"2026-12-{1 + n % 28:02d} 13:00:{n % 60:02d}",
                      modul=("arsip_liputan", "buat_spt", "akun", "cadangan")[n % 4], aksi=f"Aksi contoh {n}",
                      status="gagal" if n % 7 == 0 else "sukses", detail="Detail <contoh>")
        _alat_lain(db, admin, dokpim, protokol, petugas)
        for nama in ("dokpimuji", "adminuji"):
            for modul in ("arsip_liputan", "buat_spt"):
                _masukkan(db, "alat_sematan", pengguna_id=uid[nama], modul_id=modul)
        db.commit()

        from app.modul.arsip_liputan import layanan as lembur
        lid = lembur.simpan(None, {"tanggal": "2026-12-15", "tokoh": "Wali", "kegiatan": "Zoom Meeting", "judul": "Wali Pimpin Rapat",
                                   "isi": "Isi berita contoh.", "spt_id": None, "foto_per_lembar": 3, "status": "final",
                                   "tautan_sumber": "https://contoh.test/berita"}, dokpim)
        db.execute("UPDATE liputan SET tim = 'dokpim' WHERE id = ?", (lid,))
        db.commit()
        lembur.tambah_foto(lid, _foto(), "foto.jpg")
        lembur.ekspor(lembur.ambil(lid))


if __name__ == "__main__":
    isi(create_app(instance_path=sys.argv[1]))
