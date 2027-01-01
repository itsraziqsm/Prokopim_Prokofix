"""Pemahaman kueri pencarian global (modul MURNI: tanpa Flask & tanpa database, mudah diuji).

urai("rapat wali 29/11/2026") -> Kueri dengan tiga token:
  - kata biasa  : "rapat", "wali" (huruf kecil, tanda baca dibuang)
  - token tanggal: kelompok OR dari semua penulisan tanggal itu ("29/11/2026", "29-11-2026", "29.11.2026",
                   "29 november 2026", "29 nov 2026", ...) + tanggal ISO "2026-11-29" untuk kolom tanggal.
Antar-token berlaku AND (semua harus cocok), di dalam satu token berlaku OR (salah satu varian cocok).

Untuk SQL, modul ini hanya membuat potongan WHERE dengan tanda tanya (?) + daftar nilai yang di-binding: teks dari
pengguna TIDAK PERNAH disusun ke dalam string SQL. "%" dan "_" dari pengguna di-escape (LIKE ... ESCAPE '\\').
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

MIN_KARAKTER = 2     # kueri lebih pendek dianggap kosong
MAKS_KATA = 8        # token setelahnya diabaikan (Kueri.terpotong = True)
MAKS_KARAKTER = 100  # sisa teks dipotong

BULAN = ["januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus", "september", "oktober",
         "november", "desember"]
# Singkatan yang dikenali di kueri (huruf kecil) -> nomor bulan; agustus punya dua kebiasaan (Agu & Agt)
SINGKATAN = {"jan": 1, "feb": 2, "peb": 2, "mar": 3, "apr": 4, "mei": 5, "jun": 6, "jul": 7, "agu": 8, "agt": 8,
             "ags": 8, "agus": 8, "sep": 9, "sept": 9, "okt": 10, "nov": 11, "nop": 11, "des": 12}
# Singkatan yang DICARI di data untuk tiap bulan (varian teks)
SINGKATAN_DATA = {1: ["jan"], 2: ["feb"], 3: ["mar"], 4: ["apr"], 5: ["mei"], 6: ["jun"], 7: ["jul"],
                  8: ["agu", "agt", "ags"], 9: ["sep", "sept"], 10: ["okt"], 11: ["nov"], 12: ["des"]}

_NAMA_BULAN = sorted([*BULAN, *SINGKATAN], key=len, reverse=True)   # yang panjang dulu: "agustus" sebelum "agu"
_POLA_NAMA = "|".join(_NAMA_BULAN)
_TANGGAL_ANGKA = re.compile(r"(?<!\d)(\d{1,2})([/.-])(\d{1,2})\2(\d{4})(?!\d)")
_TANGGAL_HURUF = re.compile(rf"(?<![^\W_])(\d{{1,2}})\s+({_POLA_NAMA})\.?\s+(\d{{4}})(?!\d)")
_BULAN_TAHUN = re.compile(rf"(?<![^\W_])({_POLA_NAMA})\.?\s+(\d{{4}})(?!\d)")
_KATA = re.compile(r"[\w%]+")   # kata = huruf/angka; "%" dan "_" ikut (dicari LITERAL, bukan wildcard)
_PENANDA = "\x00"


@dataclass
class Token:
    varian: list            # teks huruf kecil yang dicari di kolom teks (OR)
    iso: str = ""           # "2026-11-29" (tanggal) atau "2026-11" (bulan) untuk kolom tanggal; "" = kata biasa
    asli: str = ""          # tulisan pengguna (untuk tampilan)


@dataclass
class Kueri:
    asli: str = ""                              # teks pengguna setelah dirapikan (dipakai di ?cari= & tautan)
    token: list = field(default_factory=list)
    terpotong: bool = False                     # lebih dari MAKS_KATA token

    @property
    def kosong(self):
        return not self.token


def _rendah(teks):
    """Huruf kecil dengan panjang tetap (posisi karakter tidak bergeser; penting untuk sorotan)."""
    return "".join(c.lower() if len(c.lower()) == 1 else c for c in teks)


def rapikan(teks):
    teks = unicodedata.normalize("NFKC", str(teks or "")).replace(_PENANDA, "")     # penanda tidak boleh datang dari pengguna
    return re.sub(r"\s+", " ", teks).strip()[:MAKS_KARAKTER].strip()


def _nomor_bulan(nama):
    nama = nama.lower()
    return BULAN.index(nama) + 1 if nama in BULAN else SINGKATAN[nama]


def varian_tanggal(d):
    """Semua penulisan tanggal `d` yang dicari di teks (huruf kecil)."""
    hari, bln, thn = d.day, d.month, d.year
    hasil = []
    pasangan = [(f"{hari:02d}", f"{bln:02d}")]
    if hari < 10 or bln < 10:
        pasangan.append((str(hari), str(bln)))
    for h, b in pasangan:
        for pisah in "/-.":
            hasil.append(f"{h}{pisah}{b}{pisah}{thn}")
    for h in ([str(hari), f"{hari:02d}"] if hari < 10 else [str(hari)]):
        hasil.append(f"{h} {BULAN[bln - 1]} {thn}")
        for s in SINGKATAN_DATA[bln]:
            hasil += [f"{h} {s} {thn}", f"{h} {s}. {thn}"]
    return list(dict.fromkeys(hasil))


def varian_bulan(bln, thn):
    hasil = [f"{BULAN[bln - 1]} {thn}"]
    for s in SINGKATAN_DATA[bln]:
        hasil += [f"{s} {thn}", f"{s}. {thn}"]
    hasil += [f"{pisah}{bln:02d}{pisah}{thn}" for pisah in "/-."]
    return list(dict.fromkeys(hasil))


def urai(teks):
    """Teks kueri -> Kueri. Tidak pernah melempar galat; kueri tak bermakna -> Kueri.kosong."""
    asli = rapikan(teks)
    rendah = _rendah(asli)
    tanggal = []   # token tanggal, ditandai di teks dengan penanda \x00<n>\x00

    def simpan(token):
        tanggal.append(token)
        return f" {_PENANDA}{len(tanggal) - 1}{_PENANDA} "

    def angka(c):
        try:
            d = date(int(c.group(4)), int(c.group(3)), int(c.group(1)))
        except ValueError:
            return c.group(0)
        return simpan(Token(varian_tanggal(d), d.isoformat(), c.group(0)))

    def huruf(c):
        try:
            d = date(int(c.group(3)), _nomor_bulan(c.group(2)), int(c.group(1)))
        except ValueError:
            return c.group(0)
        return simpan(Token(varian_tanggal(d), d.isoformat(), c.group(0)))

    def bulan_tahun(c):
        bln, thn = _nomor_bulan(c.group(1)), int(c.group(2))
        return simpan(Token(varian_bulan(bln, thn), f"{thn:04d}-{bln:02d}", c.group(0)))

    sisa = _TANGGAL_ANGKA.sub(angka, rendah)
    sisa = _TANGGAL_HURUF.sub(huruf, sisa)
    sisa = _BULAN_TAHUN.sub(bulan_tahun, sisa)

    token, sudah = [], set()
    # re.split dengan grup: posisi genap = teks biasa, posisi ganjil = indeks token tanggal
    for i, bagian in enumerate(re.split(rf"{_PENANDA}(\d+){_PENANDA}", sisa)):
        calon = [tanggal[int(bagian)]] if i % 2 else [Token([k], "", k) for k in _KATA.findall(bagian)]
        for t in calon:
            kunci = t.iso or t.varian[0]
            if kunci not in sudah:
                sudah.add(kunci)
                token.append(t)
    terpotong = len(token) > MAKS_KATA
    token = token[:MAKS_KATA]
    if sum(len(t.varian[0]) for t in token) < MIN_KARAKTER:
        token = []
    return Kueri(asli=asli, token=token, terpotong=terpotong)


# ---------- SQL (ber-binding) ----------
def escape_like(teks):
    return teks.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def syarat_sql(kueri, kolom_teks, kolom_tanggal=()):
    """(potongan WHERE, param). kolom_teks/kolom_tanggal = ekspresi SQL TEPERCAYA dari kode (bukan dari pengguna).
    Kata: kolom_teks LIKE %kata%. Tanggal: salah satu varian di kolom_teks ATAU kolom_tanggal diawali ISO."""
    bagian, param = [], []
    for tok in kueri.token:
        atau = []
        for v in tok.varian:
            atau.append(f"{kolom_teks} LIKE ? ESCAPE '\\'")
            param.append(f"%{escape_like(v)}%")
        if tok.iso:
            for kolom in kolom_tanggal:
                atau.append(f"{kolom} LIKE ? ESCAPE '\\'")
                param.append(f"{escape_like(tok.iso)}%")
        bagian.append("(" + " OR ".join(atau) + ")")
    return (" AND ".join(bagian) or "0"), param


def skor_sql(kueri, kolom_judul):
    """(ekspresi, param): jumlah token yang muncul di judul (untuk ORDER BY: judul lebih tinggi)."""
    bagian, param = [], []
    for tok in kueri.token:
        bagian.append("(CASE WHEN " + " OR ".join([f"{kolom_judul} LIKE ? ESCAPE '\\'"] * len(tok.varian))
                      + " THEN 1 ELSE 0 END)")
        param += [f"%{escape_like(v)}%" for v in tok.varian]
    return ("(" + " + ".join(bagian) + ")") if bagian else "0", param


# ---------- Pencocokan di Python (penentuan "ditemukan di" & cuplikan) ----------
def cocok_token(teks, tok):
    rendah = _rendah(str(teks or ""))
    return any(v in rendah for v in tok.varian) or bool(tok.iso and tok.iso in rendah)


def jumlah_cocok(teks, kueri):
    return sum(1 for tok in kueri.token if cocok_token(teks, tok))


def cocok_semua(teks, kueri):
    return not kueri.kosong and jumlah_cocok(teks, kueri) == len(kueri.token)


def _rentang(teks, kueri):
    """Rentang (awal, akhir) semua kemunculan varian token di teks, digabung bila bertumpuk."""
    rendah = _rendah(teks)
    rentang = []
    for tok in kueri.token:
        for v in tok.varian + ([tok.iso] if tok.iso else []):
            i = rendah.find(v)
            while i >= 0 and v:
                rentang.append((i, i + len(v)))
                i = rendah.find(v, i + 1)
    rentang.sort()
    gabung = []
    for a, b in rentang:
        if gabung and a <= gabung[-1][1]:
            gabung[-1] = (gabung[-1][0], max(b, gabung[-1][1]))
        else:
            gabung.append((a, b))
    return gabung


def segmen(teks, kueri, panjang=None):
    """Teks -> [{"t": teks, "m": cocok?}]. panjang=None: seluruh teks (judul). panjang=n: satu potongan sekitar
    kemunculan pertama, maks. n karakter, diberi "…" di ujung yang terpotong. Spasi/baris baru dirapikan."""
    teks = re.sub(r"\s+", " ", str(teks or "")).strip()
    rentang = _rentang(teks, kueri)
    awal, akhir = 0, len(teks)
    if panjang and len(teks) > panjang:
        pusat = rentang[0][0] if rentang else 0
        awal = max(0, min(pusat - panjang // 4, len(teks) - panjang))
        if awal > 0:                                   # mulai di awal kata
            spasi = teks.rfind(" ", 0, awal + 1)
            awal = spasi + 1 if spasi >= 0 and awal - spasi < 15 else awal
        akhir = min(len(teks), awal + panjang)
    hasil = []
    posisi = awal
    for a, b in rentang:
        a, b = max(a, awal), min(b, akhir)
        if a >= b:
            continue
        if a > posisi:
            hasil.append({"t": teks[posisi:a], "m": False})
        hasil.append({"t": teks[a:b], "m": True})
        posisi = b
    if posisi < akhir:
        hasil.append({"t": teks[posisi:akhir], "m": False})
    if awal > 0:
        hasil.insert(0, {"t": "…", "m": False})
    if akhir < len(teks):
        hasil.append({"t": "…", "m": False})
    return hasil
