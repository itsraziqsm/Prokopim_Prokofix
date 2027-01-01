"""Teks & hitungan Absensi OS (murni, tanpa Flask/DB)."""
import calendar
from datetime import date

from ....waktu import BULAN
from ..presensi.teks import POLA_BULAN, minggu_kalender, periode_teks

__all__ = ["POLA_BULAN", "minggu_kalender", "periode_teks"]

AWALAN_NOMOR = "800/"                   # bagian nomor nota dinas yang tetap
SETDA = "Sekretariat Daerah Kota Medan"
JENIS = {"nota": "Nota dinas", "daftar": "Daftar hadir & rekap", "gabungan": "PDF gabungan"}
_NAMA_BERKAS = {"nota": "1. Nota Dinas Absensi OS {p}", "daftar": "2. Daftar Hadir OS Prokopim {p}",
                "gabungan": "Paket Absensi OS {p}"}
ALASAN = {"sakit": "Sakit", "izin": "Izin", "tanpa": "Tanpa ket."}


def nama_berkas(jenis, bulan):
    return _NAMA_BERKAS[jenis].format(p=periode_teks(bulan))


def tanggal_bulan(bulan):
    """Semua tanggal bulan itu, berurutan."""
    tahun, bln = (int(x) for x in bulan.split("-"))
    return [date(tahun, bln, h) for h in range(1, calendar.monthrange(tahun, bln)[1] + 1)]


def libur_sah(daftar, bulan):
    """Hanya tanggal Senin-Jumat di bulan itu (Sabtu & Minggu selalu libur, tidak perlu ditandai), urut."""
    sah = {d.isoformat() for d in tanggal_bulan(bulan) if d.weekday() < 5}
    return sorted(sah & set(daftar))


def hari_kerja(bulan, libur):
    """Jumlah Senin-Jumat dikurangi tanggal libur/cuti bersama yang ditandai."""
    return sum(d.weekday() < 5 and d.isoformat() not in libur for d in tanggal_bulan(bulan))


def tidak_hadir(orang):
    return sum(orang[k] for k in ALASAN)


def tanggal_nota(iso, bulan):
    """'2026-12-31' -> '31 Desember 2026'. Kosong -> ruang kosong + tahun, untuk diisi dengan tangan."""
    try:
        d = date.fromisoformat(iso or "")
        return f"{d.day} {BULAN[d.month - 1]} {d.year}"
    except ValueError:
        return "\u00a0" * 22 + bulan[:4]


def baris_jabatan(jabatan):
    """Jabatan penandatangan -> [jabatan, "Sekretariat Daerah Kota Medan"] seperti contoh, walau di Pengaturan ditulis
    beberapa baris. Jabatan "a.n./Plt./Plh." berbaris-baris dianggap sengaja: baris aslinya dipakai."""
    baris = [b.strip() for b in (jabatan or "").splitlines() if b.strip()]
    if baris and baris[0].lower().startswith("a.n"):
        return baris
    satu = " ".join(baris)
    for akhiran in (SETDA, "Setda Kota Medan"):
        if satu.lower().endswith(akhiran.lower()):
            satu = satu[:-len(akhiran)].rstrip(" ,")
            break
    return [b for b in (satu, SETDA) if b]
