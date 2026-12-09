"""Teks SPT dari isian (logika murni tanpa Flask): kalimat tanggal & jam, nilai penanda templat, cuplikan."""
import re
from datetime import date

from ...waktu import BULAN, HARI

POLA_JAM = re.compile(r"^([01]\d|2[0-3])[:.]([0-5]\d)$")


def baca_tanggal(teks):
    """'2026-12-06' -> date, atau None."""
    try:
        return date.fromisoformat(str(teks or "").strip())
    except ValueError:
        return None


def baca_jam(teks):
    """'14:30' / '14.30' -> '14:30' (bentuk simpan), '' bila kosong, None bila tidak valid."""
    teks = str(teks or "").strip()
    if not teks:
        return ""
    m = POLA_JAM.match(teks)
    return f"{m.group(1)}:{m.group(2)}" if m else None


def tanggal_teks(d):
    """date -> '5 Desember 2026'."""
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def hari_tanggal(d):
    """date -> 'Minggu 6 Desember 2026' (dipakai setelah 'pada hari')."""
    return f"{HARI[d.weekday()]} {tanggal_teks(d)}"


def jam_teks(mulai, selesai=""):
    """('14:30', '15:30') -> '14.30 – 15.30 WIB'; tanpa jam selesai -> '14.30 WIB s.d. selesai'."""
    mulai = mulai.replace(":", ".")
    if selesai:
        return f"{mulai} – {selesai.replace(':', '.')} WIB"
    return f"{mulai} WIB s.d. selesai"


def di_tempat(tempat):
    """' di Asrama Haji Medan', atau '' bila tempat kosong (kata 'di' ikut dibuang)."""
    tempat = rapikan(tempat)
    return f" di {tempat}" if tempat else ""


def rapikan(teks, maks=500):
    """Spasi ganda & tepi dirapikan (satu baris)."""
    return re.sub(r"\s+", " ", str(teks or "")).strip()[:maks]


def rapikan_baris(teks, maks_baris=6, maks=500):
    """Teks beberapa baris (mis. jabatan penandatangan): tiap baris dirapikan, baris kosong dibuang."""
    baris = [rapikan(b, 200) for b in str(teks or "").replace("\r", "").split("\n")]
    return "\n".join([b for b in baris if b][:maks_baris])[:maks]


def nilai_penanda(isian, penandatangan):
    """Nilai untuk penanda templat. isian: dict tersimpan (tanggal, jam_mulai, jam_selesai, ...)."""
    tgl = baca_tanggal(isian["tanggal"])
    tetap = baca_tanggal(isian["tanggal_penetapan"])
    return {
        "nomor": isian["nomor"],
        "sebutan": isian["sebutan"],
        "tahun": str(tgl.year),
        "hari_tanggal": hari_tanggal(tgl),
        "jam": jam_teks(isian["jam_mulai"], isian["jam_selesai"]),
        "kegiatan": isian["kegiatan"],
        "di_tempat": di_tempat(isian["tempat"]),
        "tanggal_penetapan": tanggal_teks(tetap),
        "ttd_jabatan": penandatangan.get("jabatan", ""),
        "ttd_nama": nama_rapi(penandatangan.get("nama", "")),
        "ttd_pangkat": penandatangan.get("pangkat", ""),
        "ttd_nip": penandatangan.get("nip", ""),
    }


def kalimat(isian):
    """Kalimat inti untuk cuplikan/daftar: 'Wakil Walikota Medan · Minggu 6 Desember 2026, pukul ... · kegiatan di X'."""
    tgl = baca_tanggal(isian["tanggal"])
    bagian = [isian.get("sebutan") or isian.get("tokoh") or "",
              f"{hari_tanggal(tgl)}, pukul {jam_teks(isian['jam_mulai'], isian['jam_selesai'])}" if tgl else "",
              isian["kegiatan"] + di_tempat(isian.get("tempat", ""))]
    return " · ".join(b for b in bagian if b)


# ---------- Penjaga penulisan nama (SPT wajib "Huruf Kapital Di Awal") ----------
# Gelar di belakang nama (setelah koma): kunci = huruf besar tanpa titik/spasi -> penulisan baku.
# Gelar yang tidak dikenal dibiarkan seperti diketik (mis. singkatan khusus).
GELAR = {g.replace(".", "").replace(" ", "").upper(): g for g in (
    "A.Md.", "A.Md.Kom", "A.Md.Keb", "A.Md.Kep", "S.Ag", "S.AP", "S.Ds", "S.E.", "S.Farm", "S.H.", "S.H.I", "S.Hum",
    "S.Hut", "S.I.Kom", "S.IP", "S.Kep", "S.Ked", "S.KM", "S.Kom", "S.P.", "S.Pd", "S.Pd.I", "S.Psi", "S.Pt", "S.S.",
    "S.Si", "S.Sn", "S.Sos", "S.STP", "S.T.", "S.Tr", "S.Tr.Kom", "M.A.", "M.Ag", "M.AP", "M.Eng", "M.H.", "M.Hum",
    "M.I.Kom", "M.Kes", "M.Kom", "M.M.", "M.Pd", "M.Psi", "M.Sc.", "M.Si", "M.SP", "M.T.", "MBA", "MPA", "Ph.D.",
    "Dr.", "Drs.", "Dra.", "Ir.", "Prof.", "H.", "Hj.")}
KATA_KECIL = {"bin", "binti", "br", "br.", "boru"}       # kata sambung nama (mis. "Siti br. Sitepu")
_SEGMEN_HURUF = re.compile(r"[^\W\d_]+")


def _kapital_kata(kata):
    """'TAUFIQ' -> 'Taufiq', 'M.' -> 'M.', 'SITI-AMINAH' -> 'Siti-Aminah', "NUR'AINI" -> "Nur'aini"."""
    if kata.lower() in KATA_KECIL:
        return kata.lower()
    hasil, awal_segmen = [], True
    for ch in kata.lower():
        if ch.isalpha():
            hasil.append(ch.upper() if awal_segmen else ch)
            awal_segmen = False
        else:
            awal_segmen = ch in ".-"          # setelah titik/tanda hubung huruf besar lagi; apostrof tidak
            hasil.append(ch)
    return "".join(hasil)


def _gelar_rapi(gelar):
    kunci = gelar.replace(".", "").replace(" ", "").upper()
    if kunci in GELAR:
        return GELAR[kunci]
    return gelar if any(c.isupper() for c in gelar) else gelar.upper()


def nama_rapi(nama):
    """Nama orang untuk SPT. Hanya bila diketik SELURUHNYA huruf besar (atau seluruhnya huruf kecil) penulisannya
    dibakukan: 'M. TAUFIQ RIZAL, S.KOM, M.SI' -> 'M. Taufiq Rizal, S.Kom, M.Si'. Nama yang sudah campuran besar-kecil
    dianggap sengaja dan tidak diubah (mis. 'Budi Santoso, MAP')."""
    nama = rapikan(nama)
    huruf = "".join(_SEGMEN_HURUF.findall(nama))
    if not huruf or (not huruf.isupper() and not huruf.islower()):
        return nama
    inti, *gelar = [b.strip() for b in nama.split(",")]
    depan = []
    for kata in inti.split(" "):
        kunci = kata.replace(".", "").upper()
        # gelar depan (Dr., Drs., H., Hj., Ir., Prof.) hanya bila ditulis dengan titik, agar nama "Ir"/"Dr" tidak berubah
        depan.append(GELAR[kunci] if kata.endswith(".") and kunci in GELAR and len(kunci) > 1 else _kapital_kata(kata))
    return ", ".join([" ".join(depan)] + [_gelar_rapi(g) for g in gelar if g])
