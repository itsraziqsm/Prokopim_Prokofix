"""PDF GABUNGAN paket presensi (murni, pypdf + Pillow): nota dinas, surat pengantar, surat keterangan, lalu lembar foto,
dijaga di bawah 1 MB.

Foto disimpan sebagai JPEG 2000 (didukung PDF): pada belasan KB per foto, tulisan timestamp & wajah jauh lebih bersih
daripada JPEG biasa. Semua foto memakai SATU tingkat mutu (dB), jadi foto yang ramai otomatis mendapat jatah lebih besar
daripada yang polos; mutunya dicari setinggi mungkin yang masih muat setelah ukuran surat dihitung.
"""
import io
import math
import os
from concurrent.futures import ThreadPoolExecutor

from PIL import Image
from pypdf import PdfWriter

from . import foto_pdf

BATAS = 980_000                     # byte; sedikit di bawah 1 MB (1.000.000)
SISI = (1000, 800, 640)             # sisi terpanjang foto (px); turun hanya bila mutu terendah pun belum muat
MUTU_MIN, MUTU_MAKS = 28.0, 46.0    # dB (PSNR); 46 = tidak terlihat bedanya dengan aslinya
DB_PER_E = 6.0                      # ukuran berkas naik ±2,7 kali setiap mutu naik 6 dB (diukur dari foto timestamp asli)
CUKUP = 0.94                        # jatah terpakai >= 94% -> berhenti mencari
PERCOBAAN = 7
PERKIRAAN_SURAT = 150_000           # byte ketiga surat, untuk pratinjau lembar foto yang dibuat tanpa suratnya
RUANG_FOTO = 600                    # perkiraan byte per foto di luar gambarnya (kamus objek, perintah halaman, nama)


def _kecilkan(jalur, sisi):
    with Image.open(jalur) as g:
        g.draft("RGB", (sisi, sisi))                    # JPEG besar: dibaca langsung dalam ukuran lebih kecil
        g = foto_pdf.ke_rgb(g)
    g.thumbnail((sisi, sisi), Image.Resampling.LANCZOS)
    return g


def _kode(g, mutu):
    b = io.BytesIO()
    g.save(b, "JPEG2000", quality_mode="dB", quality_layers=[mutu], irreversible=True, mct=1)
    return b.getvalue()


def _surat(daftar_pdf):
    penulis = PdfWriter()
    for jalur in daftar_pdf:
        penulis.append(jalur, import_outline=False)
    for hal in penulis.pages:
        hal.compress_content_streams()
    penulis.compress_identical_objects()                # logo & huruf yang sama di beberapa surat disimpan sekali
    b = io.BytesIO()
    penulis.write(b)
    return b


def _pilih_mutu(jalur, sisa, kerja):
    """[(byte JPEG 2000, lebar, tinggi)] dengan mutu tertinggi yang jumlahnya <= sisa; bila tetap tidak muat: yang terkecil."""
    for sisi in SISI:
        gambar = list(kerja.map(lambda j: _kecilkan(j, sisi), jalur))

        # Tebak mutu dari jatah per foto, lalu koreksi dengan selisih ukuran sebenarnya; biasanya 2-3 kali sudah pas
        bawah, atas, terbaik = MUTU_MIN, MUTU_MAKS, None
        mutu = 33.5 + DB_PER_E * math.log(max(sisa, 1) / len(jalur) / 16_400)
        for _ in range(PERCOBAAN):
            mutu = min(max(mutu, bawah), atas)
            kode = list(kerja.map(lambda g: _kode(g, mutu), gambar))
            ukuran = sum(map(len, kode))
            if ukuran <= sisa:
                terbaik, bawah = kode, mutu
                if ukuran >= CUKUP * sisa or mutu >= MUTU_MAKS:
                    break
            else:
                atas = mutu
                if mutu <= MUTU_MIN:                    # mutu terendah pun belum muat -> kecilkan sisi foto
                    break
            mutu += DB_PER_E * math.log(max(sisa, 1) * 0.975 / ukuran)
            if not bawah < mutu < atas and (terbaik or mutu > MUTU_MIN):
                mutu = (bawah + atas) / 2
        if terbaik:
            kode = terbaik
            break
    return [(k, g.width, g.height) for k, g in zip(kode, gambar)]


def buat(surat, daftar_foto, judul, per_halaman=foto_pdf.PER_HALAMAN, batas=BATAS):
    """surat: [jalur PDF] berurutan; daftar_foto: [(jalur, nama)]. Mengembalikan byte PDF; ukurannya bisa melebihi `batas` hanya bila
    suratnya sendiri terlalu besar atau fotonya terlalu banyak untuk mutu terendah."""
    dasar = _surat(surat)
    penulis = PdfWriter()
    if surat:
        penulis.append(dasar, import_outline=False)
    if daftar_foto:
        with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as kerja:
            hasil = _pilih_mutu([j for j, _ in daftar_foto], batas - dasar.tell() - RUANG_FOTO * len(daftar_foto), kerja)
        lembar = io.BytesIO()
        foto_pdf.buat_pdf([(h, nama) for h, (_, nama) in zip(hasil, daftar_foto)], lembar, judul, per_halaman,
                          objek=lambda h: foto_pdf.objek_gambar(*h, "/JPXDecode"))
        penulis.append(lembar, import_outline=False)
    penulis.add_metadata({"/Title": judul})
    hasil_pdf = io.BytesIO()
    penulis.write(hasil_pdf)
    return hasil_pdf.getvalue()
