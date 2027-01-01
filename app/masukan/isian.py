"""Isian formulir masukan — logika murni tanpa Flask.

Satu daftar KOLOM per jenis dipakai bersama oleh formulir, validasi, halaman rincian, dan isi email.
"""
from dataclasses import dataclass, field

JENIS = {"bug": "Laporan bug", "fitur": "Saran fitur"}
# status -> (teks, kelas lencana di ui.html)
STATUS = {"baru": ("Baru", "beta"), "diproses": ("Diproses", "peringatan"),
          "selesai": ("Selesai", "siap"), "ditolak": ("Ditolak", "netral")}

MAKS_JUDUL = 100
MAKS_PENDEK = 150
MAKS_PANJANG = 5000


@dataclass(frozen=True)
class Kolom:
    nama: str
    label: str
    langkah: int = 1
    wajib: bool = True
    maks: int = MAKS_PANJANG
    pilihan: dict = field(default_factory=dict)   # kosong = teks bebas
    pesan: str = ""                               # galat bila kosong


KOLOM_BUG = (
    Kolom("alat", "Alat atau halaman", wajib=False, maks=MAKS_PENDEK),
    Kolom("isi", "Apa yang terjadi?", pesan="Ceritakan apa yang terjadi."),
)

LANGKAH_FITUR = {1: "Masalah", 2: "Solusi", 3: "Pendukung", 4: "Prioritas & kirim"}
KOLOM_FITUR = (
    Kolom("jenis_masukan", "Jenis masukan", 1, pesan="Pilih jenis masukan.", pilihan={
        "alat_baru": "Alat baru", "tambahan": "Tambahan di alat yang ada", "perbaikan": "Perbaikan cara pakai",
        "lainnya": "Lainnya"}),
    Kolom("nama_fitur", "Nama fitur", 1, maks=MAKS_JUDUL, pesan="Beri nama fitur yang diusulkan."),
    Kolom("masalah", "Masalah yang dihadapi", 1, pesan="Jelaskan masalah yang dihadapi."),
    Kolom("pengguna", "Siapa yang memakai?", 1, maks=MAKS_PENDEK, pesan="Isi siapa yang akan memakai fitur ini."),
    Kolom("frekuensi", "Seberapa sering dipakai?", 1, pesan="Pilih frekuensi pemakaian.", pilihan={
        "harian": "Setiap hari", "mingguan": "Setiap minggu", "bulanan": "Setiap bulan", "jarang": "Sesekali"}),
    Kolom("solusi", "Solusi yang diusulkan", 2, pesan="Jelaskan solusi yang diusulkan."),
    Kolom("alur_sekarang", "Cara saat ini", 2, pesan="Tulis cara kerja saat ini."),
    Kolom("alur_harapan", "Cara yang diharapkan", 2, pesan="Tulis cara kerja yang diharapkan."),
    Kolom("manfaat", "Manfaat yang diharapkan", 2, wajib=False),
    Kolom("kebutuhan", "Kebutuhan agar efektif", 3, wajib=False),
    Kolom("referensi", "Referensi", 3, wajib=False),
    Kolom("kegentingan", "Kegentingan", 4, pesan="Pilih tingkat kegentingan.", pilihan={
        "tinggi": "Tinggi", "sedang": "Sedang", "rendah": "Rendah"}),
    Kolom("alasan", "Alasan atau tenggat", 4, pesan="Tulis alasan atau tenggatnya."),
)
KOLOM = {"bug": KOLOM_BUG, "fitur": KOLOM_FITUR}


def rapikan(teks):
    """Baris baru seragam, karakter kontrol (selain baris baru & tab) dibuang, tepi dirapikan."""
    teks = (teks or "").replace("\r\n", "\n").replace("\r", "\n")
    return "".join(c for c in teks if c in "\n\t" or c.isprintable()).strip()


def periksa(jenis, form):
    """(isian, galat) dari formulir. form = objek ber-.get(nama, bawaan)."""
    isian, galat = {}, {}
    for k in KOLOM[jenis]:
        nilai = rapikan(form.get(k.nama, ""))
        isian[k.nama] = nilai
        if k.pilihan and nilai not in k.pilihan:
            isian[k.nama] = nilai = ""
        if not nilai:
            if k.wajib:
                galat[k.nama] = k.pesan
        elif len(nilai) > k.maks:
            galat[k.nama] = f"Maksimal {k.maks} karakter."
    return isian, galat


def satu_baris(teks, maks=MAKS_JUDUL):
    teks = " ".join((teks or "").split())
    return teks if len(teks) <= maks else teks[:maks - 1].rstrip() + "…"


def judul(jenis, isian):
    return satu_baris(isian["nama_fitur"] if jenis == "fitur" else isian["isi"])


def baris_rincian(jenis, isian):
    """[(label, nilai tampil)] kolom yang terisi, untuk halaman rincian & email."""
    hasil = []
    for k in KOLOM[jenis]:
        nilai = isian.get(k.nama, "")
        if nilai:
            hasil.append((k.label, k.pilihan.get(nilai, nilai)))
    return hasil
