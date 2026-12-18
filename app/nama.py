"""Penjaga penulisan nama orang & tokoh (logika murni): HURUF BESAR SEMUA -> "Kapital Di Awal".

Dipakai Buat SPT (nama petugas & penandatangan) dan Arsip Lembur (Tokoh & "Sebutan di SPT").
"""
import re


def rapikan(teks):
    return re.sub(r"\s+", " ", str(teks or "")).strip()


# Gelar di belakang nama (setelah koma): kunci = huruf besar tanpa titik/spasi -> penulisan baku.
# Gelar yang tidak dikenal dibiarkan seperti diketik (mis. singkatan khusus).
GELAR = {g.replace(".", "").replace(" ", "").upper(): g for g in (
    "A.Md.", "A.Md.Kom", "A.Md.Keb", "A.Md.Kep", "S.Ag", "S.AP", "S.Ds", "S.E.", "S.Farm", "S.H.", "S.H.I", "S.Hum",
    "S.Hut", "S.I.Kom", "S.IP", "S.Kep", "S.Ked", "S.KM", "S.Kom", "S.P.", "S.Pd", "S.Pd.I", "S.Psi", "S.Pt", "S.S.",
    "S.Si", "S.Sn", "S.Sos", "S.STP", "S.T.", "S.Tr", "S.Tr.Kom", "M.A.", "M.Ag", "M.AP", "M.Eng", "M.H.", "M.Hum",
    "M.I.Kom", "M.Kes", "M.Kom", "M.M.", "M.Pd", "M.Psi", "M.Sc.", "M.Si", "M.SP", "M.T.", "MBA", "MPA", "Ph.D.",
    "Dr.", "Drs.", "Dra.", "Ir.", "Prof.", "H.", "Hj.")}
KATA_KECIL = {"bin", "binti", "br", "br.", "boru"}       # kata sambung nama (mis. "Siti br. Sitepu")
# Singkatan instansi/jabatan yang tetap HURUF BESAR (mis. tokoh "KETUA DPRD" -> "Ketua DPRD")
SINGKATAN = {
    "ASN", "BAPPEDA", "BI", "BKD", "BNN", "BNNK", "BPBD", "BPJS", "BPK", "BPKAD", "BPKP", "BPS", "BUMD", "BUMN", "DPD",
    "DPR", "DPRD", "DPRDSU", "DWP", "FKUB", "HUT", "IDI", "KNPI", "KPK", "KPU", "MUI", "OJK", "OPD", "PDAM", "PKK",
    "PLN", "PMI", "POLRI", "PT", "PWI", "RI", "RSUD", "SKPD", "TNI", "TP", "UMKM", "UPT", "UPTD", "USU"}
_SEGMEN_HURUF = re.compile(r"[^\W\d_]+")


def _kapital_kata(kata):
    """'TAUFIQ' -> 'Taufiq', 'M.' -> 'M.', 'SITI-AMINAH' -> 'Siti-Aminah', "NUR'AINI" -> "Nur'aini"."""
    if kata.lower() in KATA_KECIL:
        return kata.lower()
    inti_kata = kata.strip(".,()")
    if inti_kata.upper() in SINGKATAN:
        return kata.replace(inti_kata, inti_kata.upper())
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
    dianggap sengaja dan tidak diubah (mis. 'Budi Santoso, MAP'); yang dinilai hanya bagian sebelum koma pertama."""
    nama = rapikan(nama)
    inti, *gelar = [b.strip() for b in nama.split(",")]
    # Yang menentukan = bagian NAMA (sebelum koma pertama): "SRI HANDAYANI, S.Sos." tetap dibakukan walau gelarnya
    # sudah campuran (format daftar absensi kantor); gelar campuran yang tak dikenal dibiarkan apa adanya.
    huruf = "".join(_SEGMEN_HURUF.findall(inti))
    if not huruf or (not huruf.isupper() and not huruf.islower()):
        return nama
    depan = []
    for kata in inti.split(" "):
        kunci = kata.replace(".", "").upper()
        # gelar depan (Dr., Drs., H., Hj., Ir., Prof.) hanya bila ditulis dengan titik, agar nama "Ir"/"Dr" tidak berubah
        depan.append(GELAR[kunci] if kata.endswith(".") and kunci in GELAR and len(kunci) > 1 else _kapital_kata(kata))
    return ", ".join([" ".join(depan)] + [_gelar_rapi(g) for g in gelar if g])
