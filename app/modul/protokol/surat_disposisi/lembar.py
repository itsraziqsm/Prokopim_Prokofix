"""Lembar Disposisi (logika murni tanpa Flask & DB): letak kolom di kertas dan pembagian baris tiap kolom.

Baris dibagi DI SINI (bukan oleh Word) memakai tabel lebar huruf, lalu tiap baris ditulis dengan ganti baris sendiri. Karena
itu jumlah baris di server, pratinjau (app.js bagian 44, aturan yang SAMA), Word, dan PDF selalu sama, dan aplikasi bisa
memberi tahu sebelum dicetak bahwa sebuah kolom tidak muat lagi.
"""
import re

KERTAS = (16.5, 21.0)                       # cm, F5 tegak = halaman Word/PDF
# KALIBRASI dari foto cetakan percobaan di kertas asli (Desember 2026; ketelitian +-0,2 mm). Angka letak di bawah memakai satuan
# gambar pindaian formulir (lebar gambar = 16,5); formulir aslinya SKALA kali lebih kecil. GESER = letak pojok kiri atas gambar itu
# di halaman (cm: ke kanan, ke bawah). Bila cetakan meleset lagi, cukup ubah GESER.
SKALA = 1.0245
GESER = (0.22, 0.92)
FORMULIR = tuple(round(x / SKALA, 3) for x in KERTAS)      # cm, ukuran gambar formulir di pratinjau
# Batas aman 2 mm dari teks ke garis & judul kolom di segala arah: selisih kertas s.d. 2 mm tidak menyentuh apa pun (dijaga uji)
AMAN = 0.2
JARAK = AMAN + 0.03                         # cm, dari tengah garis kolom ke teks (0,03 = setengah tebal garis)
# Tiap baris formulir: (garis atas, garis bawah, awal, akhir area teks yang aman = di bawah judul kolom s.d. di atas garis bawah)
_BARIS1, _PERIHAL, _BARIS2 = (1.64, 3.89, 2.33, 3.66), (3.89, 6.90, 5.0, 6.67), (6.90, 9.62, 7.6, 9.39)
# id: (label, garis kiri, garis kanan, baris, tebal, maks. huruf, boleh beberapa baris). Diukur dari hasil pindai formulir kosong.
# "Diajukan / Diteruskan" dan "Instruksi / Informasi" sengaja tidak ada: ditulis tangan.
KOLOM = {
    "indeks": ("Indeks", 2.06, 4.60, _BARIS1, False, 100, False),
    "kode": ("Kode", 4.60, 7.68, _BARIS1, True, 100, False),
    "nomor_urut": ("Nomor Urut", 7.68, 11.29, _BARIS1, True, 100, False),
    "tgl_penyelesaian": ("Tgl. Penyelesaian", 11.29, 14.93, _BARIS1, False, 100, False),
    "perihal": ("Perihal / Isi Ringkas", 2.06, 14.93, _PERIHAL, False, 1000, True),
    "asal": ("Asal Surat", 2.06, 6.48, _BARIS2, True, 300, True),
    "tanggal": ("Tanggal", 6.48, 9.10, _BARIS2, False, 100, False),
    "nomor": ("Nomor", 9.10, 11.67, _BARIS2, False, 150, False),
    "lampiran": ("Lampiran", 11.67, 14.93, _BARIS2, False, 100, False),
}
# Rata kiri & mulai tepat di bawah judulnya: perihal sejajar huruf "I" pada "Isi Ringkas", asal surat 0,1 mm dari ujung kiri garis.
# Kolom lain di tengah kotaknya (mendatar & tegak).
RATA_KIRI = {"perihal": 2.56, "asal": 2.065}
UKURAN = (8, 9, 10, 11, 12, 13, 14)
BAWAAN = {"huruf": "Arial", "ukuran": 11}
TINGGI_BARIS = 1.12                         # x ukuran huruf
LEBAR_LAIN = 1536                           # huruf di luar tabel (mis. é, –)
_KENDALI = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\u200b\ud800-\udfff]")

# Lebar huruf dari spasi (32) sampai ~ (126), satuan 1/2048 ukuran huruf: (biasa, tebal). Liberation = selebar aslinya.
LEBAR_HURUF = {
    "Arial": (
              (569, 569, 727, 1139, 1139, 1821, 1366, 391, 682, 682, 797, 1196, 569, 682, 569, 569, 1139, 1139, 1139, 1139, 1139, 1139, 1139, 1139,
               1139, 1139, 569, 569, 1196, 1196, 1196, 1139, 2079, 1366, 1366, 1479, 1479, 1366, 1251, 1593, 1479, 569, 1024, 1366, 1139, 1706, 1479, 1593,
               1366, 1593, 1479, 1366, 1251, 1479, 1366, 1933, 1366, 1366, 1251, 569, 569, 569, 961, 1139, 682, 1139, 1139, 1024, 1139, 1139, 569, 1139,
               1139, 455, 455, 1024, 455, 1706, 1139, 1139, 1139, 1139, 682, 1024, 569, 1139, 1024, 1479, 1024, 1024, 1024, 684, 532, 684, 1196),
              (569, 682, 971, 1139, 1139, 1821, 1479, 487, 682, 682, 797, 1196, 569, 682, 569, 569, 1139, 1139, 1139, 1139, 1139, 1139, 1139, 1139,
               1139, 1139, 682, 682, 1196, 1196, 1196, 1251, 1997, 1479, 1479, 1479, 1479, 1366, 1251, 1593, 1479, 569, 1139, 1479, 1251, 1706, 1479, 1593,
               1366, 1593, 1479, 1366, 1251, 1479, 1366, 1933, 1366, 1366, 1251, 682, 569, 682, 1196, 1139, 682, 1139, 1251, 1139, 1251, 1139, 682, 1251,
               1251, 569, 569, 1139, 569, 1821, 1251, 1251, 1251, 1251, 797, 1139, 682, 1251, 1139, 1593, 1139, 1139, 1024, 797, 573, 797, 1196)),
    "Times New Roman": (
              (512, 682, 836, 1024, 1024, 1706, 1593, 369, 682, 682, 1024, 1155, 512, 682, 512, 569, 1024, 1024, 1024, 1024, 1024, 1024, 1024, 1024,
               1024, 1024, 569, 569, 1155, 1155, 1155, 909, 1886, 1479, 1366, 1366, 1479, 1251, 1139, 1479, 1479, 682, 797, 1479, 1251, 1821, 1479, 1479,
               1139, 1479, 1366, 1139, 1251, 1479, 1479, 1933, 1479, 1479, 1251, 682, 569, 682, 961, 1024, 682, 909, 1024, 909, 1024, 909, 682, 1024,
               1024, 569, 569, 1024, 569, 1593, 1024, 1024, 1024, 1024, 682, 797, 569, 1024, 1024, 1479, 1024, 1024, 909, 983, 410, 983, 1108),
              (512, 682, 1137, 1024, 1024, 2048, 1706, 569, 682, 682, 1024, 1167, 512, 682, 512, 569, 1024, 1024, 1024, 1024, 1024, 1024, 1024, 1024,
               1024, 1024, 682, 682, 1167, 1167, 1167, 1024, 1905, 1479, 1366, 1479, 1479, 1366, 1251, 1593, 1593, 797, 1024, 1593, 1366, 1933, 1479, 1593,
               1251, 1593, 1479, 1139, 1366, 1479, 1479, 2048, 1479, 1479, 1366, 682, 569, 682, 1190, 1024, 682, 1024, 1139, 909, 1139, 909, 682, 1024,
               1139, 569, 682, 1139, 569, 1706, 1139, 1024, 1139, 1139, 909, 797, 682, 1139, 1024, 1479, 1024, 1024, 909, 807, 451, 807, 1065)),
}


def rapikan(teks, kolom):
    """Spasi berlebih dibuang; ganti baris hanya dipertahankan di kolom yang boleh beberapa baris."""
    _l, _ki, _ka, _t, _b, maks, banyak = KOLOM[kolom]
    teks = _KENDALI.sub("", str(teks or "")).replace("\r\n", "\n").replace("\r", "\n")
    if not banyak:
        teks = teks.replace("\n", " ")
    return "\n".join(" ".join(b.split()) for b in teks.split("\n")).strip()[:maks].strip()


def area(kolom):
    """(kiri, atas, lebar, tinggi) area teks yang aman, cm dari pojok gambar formulir."""
    _l, kiri, kanan, (_ga, _gb, atas, bawah), *_ = KOLOM[kolom]
    x = RATA_KIRI[kolom] / SKALA if kolom in RATA_KIRI else kiri / SKALA + JARAK
    return round(x, 3), round(atas / SKALA, 3), round(kanan / SKALA - JARAK - x, 3), round((bawah - atas) / SKALA, 3)


def pusat(kolom):
    """Jarak (cm) dari atas area teks ke tengah kotak di antara dua garis; None untuk kolom rata kiri."""
    garis_atas, garis_bawah, atas, _b = KOLOM[kolom][3]
    return None if kolom in RATA_KIRI else round(((garis_atas + garis_bawah) / 2 - atas) / SKALA, 3)


def jarak_atas(kolom, jumlah, ukuran):
    """Jarak (cm) dari atas area ke baris pertama supaya teks di tengah kotak, tanpa keluar dari area aman. SAMA dengan app.js."""
    if pusat(kolom) is None:
        return 0
    tinggi = jumlah * ukuran * TINGGI_BARIS / 72 * 2.54
    return max(0, min(pusat(kolom) - tinggi / 2, area(kolom)[3] - tinggi))


def muat(kolom, ukuran):
    """Jumlah baris yang muat di kolom."""
    return int(area(kolom)[3] / 2.54 * 72 / (ukuran * TINGGI_BARIS))


def lebar_teks(teks, huruf, ukuran, tebal):
    """Lebar teks dalam poin."""
    t = LEBAR_HURUF[huruf][int(tebal)]
    return sum(t[ord(c) - 32] if 32 <= ord(c) < 127 else LEBAR_LAIN for c in teks) * ukuran / 2048


def bagi_baris(teks, kolom, huruf, ukuran):
    """Baris-baris teks di kolom. Kata yang lebih lebar dari kolom (nomor surat) diputus setelah "/" atau "-" terakhir yang
    muat; bila tidak ada, di huruf terakhir yang muat. SAMA dengan bagiBaris() di app.js (dijaga uji)."""
    if not teks:
        return []
    tebal, lebar = KOLOM[kolom][4], area(kolom)[2] / 2.54 * 72
    cukup = lambda t: lebar_teks(t, huruf, ukuran, tebal) <= lebar  # noqa: E731
    hasil = []
    for paragraf in teks.split("\n"):
        baris = ""
        for kata in paragraf.split():
            coba = f"{baris} {kata}" if baris else kata
            if cukup(coba):
                baris = coba
                continue
            if baris:
                hasil.append(baris)
            while not cukup(kata):
                n = len(kata) - 1
                while n > 1 and not cukup(kata[:n]):
                    n -= 1
                n = max(kata.rfind("/", 0, n), kata.rfind("-", 0, n)) + 1 or max(n, 1)
                hasil.append(kata[:n])
                kata = kata[n:]
                if not kata:
                    break
            baris = kata
        hasil.append(baris)
    return hasil


def tidak_muat(isian):
    """{kolom: pesan} untuk kolom yang isinya melebihi tempatnya."""
    galat = {}
    for k in KOLOM:
        perlu = len(bagi_baris(isian[k], k, isian["huruf"], isian["ukuran"]))
        if perlu > muat(k, isian["ukuran"]):
            cocok = [u for u in UKURAN if u < isian["ukuran"] and len(bagi_baris(isian[k], k, isian["huruf"], u)) <= muat(k, u)]
            galat[k] = (f"Tidak muat: perlu {perlu} baris, tersedia {muat(k, isian['ukuran'])}. "
                        + (f"Ringkas isinya atau pakai ukuran huruf {cocok[-1]}." if cocok else "Ringkas isinya."))
    return galat


def data_js():
    """Bahan hitungan yang sama untuk app.js (atribut data-lembar di formulir)."""
    return {"kolom": {k: {"lebar": area(k)[2] / 2.54 * 72, "tinggi": area(k)[3] / 2.54 * 72, "tebal": int(v[4]),
                          "pusat": None if pusat(k) is None else pusat(k) / 2.54 * 72} for k, v in KOLOM.items()},
            "huruf": LEBAR_HURUF, "lain": LEBAR_LAIN, "baris": TINGGI_BARIS, "ukuran": UKURAN}


def nama(isian):
    """Nama untuk daftar, Arsip, dan nama berkas."""
    return " ".join(("Disposisi", isian["nomor_urut"], "-", (isian["asal"] or isian["perihal"]).replace("\n", " ")[:80].strip())
                    if isian["nomor_urut"] else ("Disposisi", (isian["asal"] or isian["perihal"]).replace("\n", " ")[:80].strip()))
