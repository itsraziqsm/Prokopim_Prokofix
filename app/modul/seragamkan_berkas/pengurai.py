"""Pengurai Word berita LAMA (dibuat manual di Word, sebelum ada aplikasi) — murni Python, tanpa Flask.

Tujuan: mengambil ISI dari dokumen lama apa pun bentuknya, lalu menyerahkannya ke Arsip Lembur agar Word-nya dibuat ulang
dengan format kantor yang seragam. Yang diambil:
    judul     paragraf berisi teks PERTAMA
    isi       paragraf berisi teks berikutnya SAMPAI foto pertama (baris "Medan (   )" kosong dilewati)
    foto      semua gambar di badan dokumen (juga di dalam tabel), urut sesuai letaknya; gambar yang sama dipakai
              dua kali diambil sekali
    keterangan teks SETELAH foto dianggap keterangan foto sebelumnya (disimpan di aplikasi, tidak dicetak)
Tanggal, tokoh, dan nama kegiatan ditebak dari NAMA BERKAS ("18 Oktober Bu Wali - Penutupan MFCF.docx"); tahunnya dari
tanggal di isi berita ("Minggu (18/10/2026)"), lalu dari tanggal pembuatan dokumen. Hasil tebakan selalu ditampilkan
di pratinjau untuk diperiksa pengguna.

Dokumen dibaca dengan zipfile + lxml (tanpa membuka Word). XML dibaca tanpa entitas/DTD/jaringan.
"""
import io
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date

from lxml import etree

from ...waktu import BULAN
from ..arsip_liputan.foto import UKURAN_MAKS

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A_BLIP = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
V_IMAGEDATA = "{urn:schemas-microsoft-com:vml}imagedata"

MAKS_ENTRI = 5000                      # entri di dalam .docx
MAKS_XML = 30 * 1024 * 1024            # word/document.xml setelah dibuka
MAKS_GAMBAR = UKURAN_MAKS               # satu gambar (sama dengan batas foto Arsip Lembur)
MAKS_TOTAL = 300 * 1024 * 1024         # semua gambar satu dokumen
MAKS_FOTO = 30                         # foto per dokumen (sisanya diabaikan + peringatan)
JUDUL_MAKS, KEGIATAN_MAKS, TOKOH_MAKS = 300, 200, 100

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, dtd_validation=False, load_dtd=False,
                          huge_tree=False, remove_comments=True)

# Nama bulan lengkap + singkatan umum -> nomor bulan
_BULAN = {b.lower(): i for i, b in enumerate(BULAN, start=1)}
_BULAN.update({"jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "agu": 8, "agt": 8, "agus": 8,
               "ags": 8, "sep": 9, "sept": 9, "okt": 10, "nov": 11, "nop": 11, "des": 12})
_POLA_BULAN = "|".join(sorted(_BULAN, key=len, reverse=True))
# "18 Oktober Bu Wali - Penutupan MFCF" (boleh diawali teks lain, mis. nomor urut)
_POLA_NAMA = re.compile(rf"(?<!\d)(\d{{1,2}})\s+({_POLA_BULAN})\.?(?:\s+(\d{{4}}))?(?![a-z])\s*(.*)$", re.I)
_POLA_PISAH = re.compile(r"\s+[-–—]\s+|\s*[-–—]\s+|\s+[-–—]\s*")
_POLA_MEDAN = re.compile(r"^medan\s*\(\s*\)\s*\.?$", re.I)
_POLA_TGL_ANGKA = re.compile(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?!\d)")
_POLA_TGL_TEKS = re.compile(rf"(?<!\d)(\d{{1,2}})\s+({_POLA_BULAN})\.?\s+(\d{{4}})(?!\d)", re.I)
_SPASI = re.compile(r"[ \t  -​ 　]+")


class GalatBerkas(Exception):
    """Pesan aman untuk pengguna (berkas rusak/tidak didukung)."""


@dataclass
class Foto:
    data: bytes
    nama: str                 # nama di dalam .docx (mis. image1.png), hanya untuk tampilan
    keterangan: str = ""


@dataclass
class HasilUrai:
    judul: str = ""
    paragraf: list = field(default_factory=list)
    foto: list = field(default_factory=list)
    tanggal: str = ""         # YYYY-MM-DD atau "" bila tidak bisa ditebak
    tokoh: str = ""
    kegiatan: str = ""
    asal_tanggal: str = ""    # "nama berkas" | "isi berita" | "nama berkas + isi berita" | "nama berkas + dokumen" | ""
    peringatan: list = field(default_factory=list)

    @property
    def isi(self):
        return "\n".join(self.paragraf)


# ---------- Nama berkas ----------
def _tanggal_aman(tahun, bulan, hari):
    try:
        return date(int(tahun), int(bulan), int(hari))
    except (TypeError, ValueError):
        return None


def urai_nama(nama_berkas):
    """'18 Oktober Bu Wali - Penutupan MFCF.docx' -> (hari, bulan, tahun|None, tokoh, kegiatan).
    Tanpa tanggal -> (None, None, None, "", <nama tanpa ekstensi>)."""
    batang = posixpath.basename(str(nama_berkas or "").replace("\\", "/"))
    batang = re.sub(r"\.docx$", "", batang, flags=re.I)
    batang = _SPASI.sub(" ", batang.replace("_", " ")).strip()
    cocok = _POLA_NAMA.search(batang)
    if not cocok:
        return None, None, None, "", batang[:KEGIATAN_MAKS]
    hari, bulan = int(cocok.group(1)), _BULAN[cocok.group(2).lower()]
    tahun = int(cocok.group(3)) if cocok.group(3) else None
    sisa = cocok.group(4).strip(" -–—")
    bagian = _POLA_PISAH.split(sisa, maxsplit=1)
    if len(bagian) == 2:
        tokoh, kegiatan = bagian[0].strip(), bagian[1].strip()
    else:
        tokoh, kegiatan = "", sisa               # "13 Oktober - Zoom Meeting" atau tanpa tanda hubung
    return hari, bulan, tahun, tokoh[:TOKOH_MAKS], kegiatan[:KEGIATAN_MAKS]


def _tahun_dari_isi(teks, hari, bulan):
    """Tahun dari tanggal di isi berita yang harinya & bulannya sama dengan nama berkas."""
    for m in _POLA_TGL_ANGKA.finditer(teks):
        if int(m.group(1)) == hari and int(m.group(2)) == bulan:
            return int(m.group(3))
    for m in _POLA_TGL_TEKS.finditer(teks):
        if int(m.group(1)) == hari and _BULAN[m.group(2).lower()] == bulan:
            return int(m.group(3))
    return None


def _tanggal_dari_isi(teks):
    """Tanggal pertama di isi berita, mis. "Minggu (18/10/2026)" atau "18 Oktober 2026"."""
    kandidat = []
    for m in _POLA_TGL_ANGKA.finditer(teks):
        d = _tanggal_aman(m.group(3), m.group(2), m.group(1))
        if d:
            kandidat.append((m.start(), d))
    for m in _POLA_TGL_TEKS.finditer(teks):
        d = _tanggal_aman(m.group(3), _BULAN[m.group(2).lower()], m.group(1))
        if d:
            kandidat.append((m.start(), d))
    return min(kandidat)[1] if kandidat else None


# ---------- Isi dokumen ----------
def _xml(zf, nama, wajib=True):
    try:
        info = zf.getinfo(nama)
    except KeyError:
        if wajib:
            raise GalatBerkas("Bukan dokumen Word yang valid (isi dokumen tidak ditemukan).")
        return None
    if info.file_size > MAKS_XML:
        raise GalatBerkas("Dokumen terlalu besar untuk dibaca.")
    try:
        return etree.fromstring(zf.read(info), _PARSER)
    except etree.XMLSyntaxError:
        if wajib:
            raise GalatBerkas("Dokumen Word rusak (isi tidak dapat dibaca).")
        return None


def _relasi(zf):
    """rId -> jalur di dalam zip (hanya target internal)."""
    akar = _xml(zf, "word/_rels/document.xml.rels", wajib=False)
    hasil = {}
    if akar is None:
        return hasil
    for rel in akar:
        if rel.get("TargetMode") == "External":
            continue
        target = (rel.get("Target") or "").replace("\\", "/")
        jalur = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("word", target))
        if not jalur.startswith("..") and rel.get("Id"):
            hasil[rel.get("Id")] = jalur
    return hasil


def _teks(p):
    """Teks satu paragraf (tanpa isi kotak teks di dalamnya). Tab/baris baru jadi spasi."""
    bagian = []

    def jelajah(el):
        for anak in el:
            tag = anak.tag
            if tag == W + "txbxContent":
                continue
            if tag == W + "t":
                bagian.append(anak.text or "")
            elif tag in (W + "tab", W + "br", W + "cr"):
                bagian.append(" ")
            elif tag == W + "delText":
                continue                       # teks yang dihapus (lacak perubahan)
            else:
                jelajah(anak)
    jelajah(p)
    return _SPASI.sub(" ", "".join(bagian)).strip()


def _di_kotak_teks(p):
    induk = p.getparent()
    while induk is not None:
        if induk.tag == W + "txbxContent":
            return True
        induk = induk.getparent()
    return False


def _gambar(p):
    """rId gambar di paragraf (DrawingML a:blip dan VML v:imagedata), urut letaknya."""
    hasil = []
    for el in p.iter(A_BLIP, V_IMAGEDATA):
        rid = el.get(f"{{{R_NS}}}embed") or el.get(f"{{{R_NS}}}id")
        if rid:
            hasil.append(rid)
    return hasil


def _tahun_dokumen(zf):
    akar = _xml(zf, "docProps/core.xml", wajib=False)
    if akar is None:
        return None
    for el in akar:
        if el.tag.endswith("}created") and el.text and re.match(r"\d{4}", el.text):
            return int(el.text[:4])
    return None


def urai(data: bytes, nama_berkas: str, tahun_bawaan: int) -> HasilUrai:
    """Baca satu dokumen lama. Melempar GalatBerkas bila tidak dapat dibaca."""
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise GalatBerkas("Format Word lama (.doc) belum didukung. Buka di Word lalu Simpan Sebagai .docx.")
    if data[:2] != b"PK":
        raise GalatBerkas("Bukan berkas Word (.docx).")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise GalatBerkas("Berkas Word rusak.")
    with zf:
        if len(zf.infolist()) > MAKS_ENTRI:
            raise GalatBerkas("Isi berkas Word terlalu banyak.")
        dokumen = _xml(zf, "word/document.xml")
        badan = dokumen.find(W + "body")
        if badan is None:
            raise GalatBerkas("Bukan dokumen Word yang valid (badan dokumen tidak ditemukan).")
        relasi = _relasi(zf)
        hasil = HasilUrai()
        sudah, total, terlewat, tak_terbaca, setelah_foto = set(), 0, 0, 0, 0

        for p in badan.iter(W + "p"):
            if _di_kotak_teks(p):
                continue
            for rid in _gambar(p):
                jalur = relasi.get(rid)
                if not jalur or jalur in sudah:
                    continue
                sudah.add(jalur)
                try:
                    info = zf.getinfo(jalur)
                except KeyError:
                    tak_terbaca += 1
                    continue
                if len(hasil.foto) >= MAKS_FOTO:
                    terlewat += 1
                    continue
                if info.file_size > MAKS_GAMBAR or total + info.file_size > MAKS_TOTAL:
                    tak_terbaca += 1
                    continue
                total += info.file_size
                hasil.foto.append(Foto(zf.read(info), posixpath.basename(jalur)))
            teks = _teks(p)
            if not teks:
                continue
            if not hasil.judul:
                hasil.judul = teks[:JUDUL_MAKS]
            elif _POLA_MEDAN.match(teks):
                continue                             # baris "Medan (   )" diisi manual; dibuat ulang oleh ekspor
            elif not hasil.foto:
                hasil.paragraf.append(teks)
            else:
                f = hasil.foto[-1]
                f.keterangan = (f.keterangan + " " + teks).strip()[:500]
                setelah_foto += 1

        if not hasil.judul:
            raise GalatBerkas("Dokumen kosong (tidak ada judul atau isi).")
        tahun_dok = _tahun_dokumen(zf)

    # Tanggal, tokoh, kegiatan
    hari, bulan, tahun, hasil.tokoh, hasil.kegiatan = urai_nama(nama_berkas)
    isi = hasil.isi
    if hari:
        if tahun:
            hasil.asal_tanggal = "nama berkas"
        elif (tahun := _tahun_dari_isi(isi, hari, bulan)):
            hasil.asal_tanggal = "nama berkas + isi berita"
        elif tahun_dok:
            tahun, hasil.asal_tanggal = tahun_dok, "nama berkas + dokumen"
            hasil.peringatan.append(f"Tahun {tahun_dok} ditebak dari tanggal pembuatan dokumen.")
        else:
            tahun, hasil.asal_tanggal = tahun_bawaan, "nama berkas"
            hasil.peringatan.append(f"Tahun tidak ditemukan; dipakai {tahun_bawaan}.")
        d = _tanggal_aman(tahun, bulan, hari)
        hasil.tanggal = d.isoformat() if d else ""
    if not hasil.tanggal and (d := _tanggal_dari_isi(isi)):
        hasil.tanggal, hasil.asal_tanggal = d.isoformat(), "isi berita"
    if not hasil.tanggal:
        hasil.peringatan.append("Tanggal tidak dapat ditebak; isi tanggal kegiatan.")
    if not hasil.kegiatan:
        hasil.kegiatan = hasil.judul[:KEGIATAN_MAKS]

    if not hasil.paragraf:
        hasil.peringatan.append("Isi berita tidak ditemukan sebelum foto.")
    if not hasil.foto:
        hasil.peringatan.append("Tidak ada foto di dokumen.")
    if setelah_foto:
        hasil.peringatan.append(f"{setelah_foto} baris teks setelah foto disimpan sebagai keterangan foto.")
    if terlewat:
        hasil.peringatan.append(f"{terlewat} foto diabaikan (maks. {MAKS_FOTO} foto).")
    if tak_terbaca:
        hasil.peringatan.append(f"{tak_terbaca} gambar tidak dapat dibaca.")
    return hasil
