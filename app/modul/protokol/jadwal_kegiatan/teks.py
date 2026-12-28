"""Teks Jadwal Kegiatan (logika murni tanpa Flask & DB)."""
import re
from datetime import date

from ....waktu import BULAN, tanggal_indonesia

JUDUL_AWAL = "KEGIATAN WALIKOTA"
# Kolom yang diketik pengguna, urut seperti di tabel Word (kunci -> judul). Kolom 1 (HARI / TANGGAL) dan 2 (NO) otomatis.
KOLOM = {
    "waktu": "Waktu", "hadir": "Rencana hadir", "asal": "Asal undangan", "acara": "Acara", "tempat": "Tempat",
    "disposisi": "Disposisi Walikota", "keterangan": "Keterangan", "pendamping": "Pendamping",
}
MAKS_TEKS = 2000        # karakter per isian
_KENDALI = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")     # tidak sah di XML Word


def tanggal_sah(teks):
    try:
        return date.fromisoformat(str(teks or "")).isoformat() == teks
    except ValueError:
        return False


def rapikan(teks, maks=MAKS_TEKS):
    """Rapikan spasi TANPA membuang baris: baris kosong di tepi dibuang, baris kosong beruntun jadi satu."""
    baris = [re.sub(r"[ \t\u00a0]+", " ", b).strip()
             for b in _KENDALI.sub("", str(teks or "")).replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(baris)).strip()[:maks].strip()


def satu_baris(teks, maks):
    return re.sub(r"\s+", " ", rapikan(teks)).strip()[:maks].strip()


def hari_tanggal(iso):
    """'2026-12-24' -> 'Kamis, 24 Desember 2026'."""
    return tanggal_indonesia(date.fromisoformat(iso))


def judul_bawaan(daftar_tanggal=()):
    """'KEGIATAN WALIKOTA 2026'; tahun dari tanggal jadwal ('2026-2027' bila melewati tahun baru), kosong = tahun ini."""
    tahun = sorted({t[:4] for t in daftar_tanggal}) or [str(date.today().year)]
    return f"{JUDUL_AWAL} {tahun[0] if len(tahun) == 1 else tahun[0] + '-' + tahun[-1]}"


def rentang(daftar_tanggal):
    """'24 Desember 2026' | '24 - 26 Desember 2026' | '30 November - 2 Desember 2026' | '31 Desember 2026 - 1 Januari 2027'."""
    if not daftar_tanggal:
        return ""
    a, b = date.fromisoformat(min(daftar_tanggal)), date.fromisoformat(max(daftar_tanggal))
    akhir = f"{b.day} {BULAN[b.month - 1]} {b.year}"
    if a == b:
        return akhir
    awal = str(a.day)
    if (a.year, a.month) != (b.year, b.month):
        awal += f" {BULAN[a.month - 1]}"
    if a.year != b.year:
        awal += f" {a.year}"
    return f"{awal} - {akhir}"


def nama_dasar(judul, daftar_tanggal):
    """Nama berkas sebelum dibersihkan: 'KEGIATAN WALIKOTA - 24 - 26 Desember 2026' tanpa tahun ganda dari judul."""
    pokok = re.sub(r"\s*\d{4}(\s*-\s*\d{4})?$", "", judul).strip() or judul
    return f"{pokok} {rentang(daftar_tanggal)}"


def cuplikan(judul, hari):
    """Teks polos untuk dicari (kunci JSON tidak ikut): judul, tanggal (teks + ISO), lalu semua isian."""
    bagian = [judul]
    for h in hari:
        bagian += [hari_tanggal(h["tanggal"]), h["tanggal"]]
        bagian += [k[kolom] for k in h["kegiatan"] for kolom in KOLOM if k.get(kolom)]
    return re.sub(r"\s+", " ", " · ".join(bagian))
