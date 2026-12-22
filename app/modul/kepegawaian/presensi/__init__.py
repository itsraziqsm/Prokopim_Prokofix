"""Fitur "Laporan Presensi Mandiri" (kelompok Kepegawaian): paket bulanan pegawai PPPK Paruh Waktu yang tidak melakukan
presensi. Satu paket (satu bulan) menghasilkan 4 berkas: nota dinas, surat pengantar, surat keterangan (tabel), dan
foto timestamp.

Struktur:
- templat.py       membuat 3 templat berpenanda dari contoh kantor (sekali, lewat terminal)
- dokumen.py       logika murni: mengisi templat + tabel surat keterangan
- foto_pdf.py      logika murni: PDF foto + nama pegawai di bawahnya, 2x2 / 2x3 / 3x3 per halaman A4 tegak (pypdf)
- gabungan.py      logika murni: satu PDF berisi keempat dokumen, dijaga di bawah 1 MB (foto JPEG 2000)
- teks.py          tanggal, periode, nama berkas, tebakan tanggal dari nama berkas foto
- layanan.py       DB (presensi_*) & berkas instance/data/presensi/<id>/{foto,hasil}
- routes.py        blueprint "presensi_mandiri" di /kepegawaian/presensi
- penyedia_cari.py Cari global
"""
from .routes import bp

__all__ = ["bp"]
