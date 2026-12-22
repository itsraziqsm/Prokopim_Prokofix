"""Teks Laporan Presensi Mandiri (murni, tanpa Flask/DB)."""
import calendar
import re
from datetime import date

from ....waktu import BULAN

# Penulisan hari mengikuti surat kantor ("Jum’at", bukan "Jumat")
HARI_SURAT = ("Senin", "Selasa", "Rabu", "Kamis", "Jum’at", "Sabtu", "Minggu")
SESI = {"masuk": "Masuk", "pulang": "Pulang"}
SESI_SURAT = {"masuk": "Masuk (Pagi)", "pulang": "Pulang (Sore)"}
ALASAN = "Tidak melakukan presensi"
ALASAN_FOTO = ALASAN + " (Timestamp)"
RESIGN = "RESIGN"

# Bagian nomor surat yang tetap; pengguna hanya mengisi sambungannya
# Surat keterangan adalah LAMPIRAN surat pengantar: nomornya selalu nomor surat pengantar, tanpa isian sendiri
AWALAN_NOMOR = {"nota": "800.1.13.2/", "pengantar": "800.1.11.1/"}
JENIS = {"nota": "Nota dinas", "pengantar": "Surat pengantar", "keterangan": "Surat keterangan", "foto": "Foto timestamp",
         "gabungan": "PDF gabungan"}
_NAMA_BERKAS = {
    "nota": "1. Nota Dinas Gaji PPPK Paruh Waktu {p}",
    "pengantar": "2. Surat Pengantar Tidak Melakukan Presensi PPPK PW {p}",
    "keterangan": "3. Surat Keterangan Tidak Melakukan Presensi Bagian Prokopim {p}",
    "foto": "4. PPPK PW - Foto Timestamp {p}",
    "gabungan": "Paket Presensi PPPK PW {p}",
}
POLA_BULAN = re.compile(r"^(20\d\d)-(0[1-9]|1[0-2])$")


def periode_teks(bulan):
    """'2026-09' -> 'September 2026'."""
    tahun, bln = bulan.split("-")
    return f"{BULAN[int(bln) - 1]} {tahun}"


def nama_berkas(jenis, bulan):
    return _NAMA_BERKAS[jenis].format(p=periode_teks(bulan))


def tanggal_surat(teks, bulan):
    """'2026-10-12' -> '12 Oktober 2026'. Kosong -> ruang kosong + tahun, untuk diisi dengan tangan seperti contoh
    ("Medan,                2026"). Surat Desember biasanya ditandatangani tahun berikutnya, jadi tahunnya mengikuti
    bulan setelah periode."""
    try:
        d = date.fromisoformat(teks or "")
        return f"{d.day} {BULAN[d.month - 1]} {d.year}"
    except ValueError:
        tahun, bln = (int(x) for x in bulan.split("-"))
        return "\u00a0" * 22 + str(tahun + (bln == 12))


def hari_tanggal(iso):
    """'2026-09-04' -> 'Jum’at / 04 September 2026'."""
    d = date.fromisoformat(iso)
    return f"{HARI_SURAT[d.weekday()]} / {d.day:02d} {BULAN[d.month - 1]} {d.year}"


def tanggal_pendek(iso, sesi):
    """'Jum’at 4 Sep · Pulang' (pendek agar tidak terpotong di ponsel) untuk tombol tanggal foto."""
    d = date.fromisoformat(iso)
    return f"{HARI_SURAT[d.weekday()]} {d.day} {BULAN[d.month - 1][:3]} · {SESI[sesi]}"


def minggu_kalender(bulan):
    """[[date | None x 7], ...] Senin dulu, untuk grid kalender."""
    tahun, bln = (int(x) for x in bulan.split("-"))
    return [[date(tahun, bln, h) if h else None for h in minggu]
            for minggu in calendar.Calendar(firstweekday=0).monthdayscalendar(tahun, bln)]


_POLA_TANGGAL_NAMA = re.compile(
    r"(?<!\d)(20\d\d)[-_. ]?(0[1-9]|1[0-2])[-_. ]?(0[1-9]|[12]\d|3[01])(?!\d)"
    r"(?:(?:\s*(?:at|pukul|jam)\s*|[-_ T]+)([01]\d|2[0-3])[-_.: ]?([0-5]\d)(?=\D|[0-5]\d(?:\D|$)|$))?", re.I)


def tebak_waktu(nama):
    """(tanggal ISO, sesi | None) dari nama berkas kamera/WhatsApp, atau None. Mis. "WhatsApp Image 2026-09-28 at
    08.00.37.jpeg" -> ("2026-09-28", "masuk"); "IMG_20260918_171322.jpg" -> ("2026-09-18", "pulang");
    "IMG-20260904-WA0012.jpg" -> ("2026-09-04", None)."""
    m = _POLA_TANGGAL_NAMA.search(nama or "")
    if not m:
        return None
    try:
        iso = date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    except ValueError:
        return None
    return iso, (None if m[4] is None else ("masuk" if int(m[4]) < 12 else "pulang"))
