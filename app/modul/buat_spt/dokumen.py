"""Mengisi templat SPT (app/templat_docx/spt.docx) menjadi dokumen Word. Logika murni tanpa Flask.

Templat memakai PENANDA berbentuk {nama} di teks biasa:
  {nomor} {sebutan} {tahun} {hari_tanggal} {jam} {kegiatan} {di_tempat} {tanggal_penetapan}
  {ttd_jabatan} {ttd_nama} {ttd_pangkat} {ttd_nip}
dan SATU baris tabel contoh berisi {no} {nama} {nip} {jabatan} {uraian} yang digandakan per petugas.
Templat Daftar Hadir Lembur (daftar_hadir.docx, templat_hadir.py) memakai pengisi yang SAMA, ditambah {pptk_nama}
{pptk_pangkat} {pptk_nip} dan di baris tabel {pangkat} {no_ttd} ("1.", "2.", ...; nomor genap rata tengah agar
tanda tangan bergantian kiri-tengah seperti daftar hadir kantor).

Penanda boleh terpecah ke beberapa "run" (Word sering memecah teks saat diedit); pengganti tetap bekerja.
Nilai berisi baris baru ("\\n") menjadi pindah baris (w:br) di paragraf yang sama.
Paragraf yang berisi {ttd_nip}, {ttd_pangkat} atau {nip} DIBUANG bila nilainya kosong
(mis. petugas tanpa NIP: baris kedua "NIP ..." di sel Nama tidak dicetak).

Berkas .docx = ZIP berisi XML. Kita hanya mengubah word/document.xml; entri lain disalin apa adanya
sehingga kop (logo, kotak teks, garis), ukuran halaman & margin tetap mengikuti templat.
"""
import copy
import re
import zipfile
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
POLA_PENANDA = re.compile(r"\{([a-z_]+)\}")

# Paragraf yang dibuang bila nilai penandanya kosong
PENANDA_OPSIONAL = ("ttd_nip", "ttd_pangkat", "nip", "pptk_nip", "pptk_pangkat")


class GalatTemplat(Exception):
    """Pesan aman untuk pengguna bila templat tidak dapat dipakai."""


def w(tag):
    """'p' -> '{namespace w}p' (nama tag lengkap untuk lxml)."""
    return f"{{{W}}}{tag}"


# ---------- Pembantu XML ----------
def run_milik(p):
    """Run (w:r) yang teksnya milik paragraf p sendiri — bukan run di dalam kotak teks/gambar."""
    hasil = []
    for r in p.iter(w("r")):
        induk = r.getparent()
        while induk is not None and induk.tag != w("p"):
            induk = induk.getparent()
        if induk is p:
            hasil.append(r)
    return hasil


def teks_paragraf(p):
    return "".join(t.text or "" for r in run_milik(p) for t in r.findall(w("t")))


def _semua_t(p):
    return [t for r in run_milik(p) for t in r.findall(w("t"))]


def _pasang_teks(t, teks):
    """Isi w:t; baris baru menjadi w:br + w:t baru di run yang sama."""
    bagian = teks.split("\n")
    t.text = bagian[0]
    t.set(XML_SPACE, "preserve")
    sebelum = t
    for isi in bagian[1:]:
        br = etree.Element(w("br"))
        sebelum.addnext(br)
        t_baru = etree.Element(w("t"))
        t_baru.text = isi
        t_baru.set(XML_SPACE, "preserve")
        br.addnext(t_baru)
        sebelum = t_baru


def ganti_penanda(p, nilai):
    """Ganti setiap {nama} yang ada di `nilai` (dict) pada paragraf p. Penanda lain dibiarkan.
    Mengembalikan jumlah penggantian."""
    jumlah, mulai_cari = 0, 0
    while True:
        daftar_t = _semua_t(p)
        teks = "".join(t.text or "" for t in daftar_t)
        cocok = None
        for m in POLA_PENANDA.finditer(teks, mulai_cari):
            if m.group(1) in nilai:
                cocok = m
                break
        if cocok is None:
            return jumlah
        isi = str(nilai[cocok.group(1)] or "")
        awal, akhir = cocok.start(), cocok.end()
        # Petakan posisi karakter ke elemen w:t
        posisi, t_awal = 0, None
        for t in daftar_t:
            panjang = len(t.text or "")
            ujung = posisi + panjang
            if t_awal is None and awal < ujung:
                t_awal, off_awal = t, awal - posisi
            if t_awal is not None and akhir <= ujung:
                t_akhir, off_akhir = t, akhir - posisi
                break
            posisi = ujung
        if t_awal is t_akhir:
            asli = t_awal.text or ""
            _pasang_teks(t_awal, asli[:off_awal] + isi + asli[off_akhir:])
        else:
            sisa = (t_akhir.text or "")[off_akhir:]
            lewat = False
            for t in daftar_t:
                if t is t_awal:
                    lewat = True
                    continue
                if not lewat:
                    continue
                if t is t_akhir:
                    t.text = sisa
                    t.set(XML_SPACE, "preserve")
                    break
                t.text = ""
            _pasang_teks(t_awal, (t_awal.text or "")[:off_awal] + isi)
        jumlah += 1
        mulai_cari = awal + len(isi.replace("\n", ""))


def buang_id_paragraf(el):
    """Salinan elemen tidak boleh membawa w14:paraId/textId yang sama (Word menganggapnya kembar)."""
    for e in el.iter():
        for atribut in (f"{{{W14}}}paraId", f"{{{W14}}}textId"):
            if atribut in e.attrib:
                del e.attrib[atribut]


def _atur_spasi_setelah(p, nilai):
    ppr = p.find(w("pPr"))
    if ppr is None:
        ppr = etree.SubElement(p, w("pPr"))
        p.insert(0, ppr)
    spasi = ppr.find(w("spacing"))
    if spasi is None:
        spasi = etree.Element(w("spacing"))
        # w:spacing berada setelah pStyle/keepNext/keepLines/... ; cukup sebelum ind/jc/rPr
        ppr.insert(_posisi_spacing(ppr), spasi)
    if nilai is None:
        spasi.attrib.pop(w("after"), None)
    else:
        spasi.set(w("after"), nilai)


_SEBELUM_SPACING = {"pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl",
                    "numPr", "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku",
                    "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi",
                    "adjustRightInd", "snapToGrid"}


def _posisi_spacing(ppr):
    i = 0
    for i_anak, anak in enumerate(ppr):
        if etree.QName(anak).localname in _SEBELUM_SPACING:
            i = i_anak + 1
    return i


def _spasi_setelah(p):
    spasi = p.find(f"{w('pPr')}/{w('spacing')}")
    return None if spasi is None else spasi.get(w("after"))


def buang_paragraf_kosong_opsional(wadah, nilai):
    """Buang paragraf yang memuat penanda opsional bernilai kosong. Spasi-setelah paragraf yang dibuang
    dipindah ke paragraf sebelumnya di sel/badan yang sama agar jarak tetap rapi."""
    for p in list(wadah.iter(w("p"))):
        teks = teks_paragraf(p)
        for nama in PENANDA_OPSIONAL:
            if "{" + nama + "}" in teks and not str(nilai.get(nama) or "").strip():
                sebelum = p.getprevious()
                if sebelum is not None and sebelum.tag == w("p"):
                    _atur_spasi_setelah(sebelum, _spasi_setelah(p))
                p.getparent().remove(p)
                break


def _rata(p, nilai):
    """Perataan paragraf (w:jc) — w:jc berada setelah w:spacing/w:ind di w:pPr."""
    ppr = p.find(w("pPr"))
    if ppr is None:
        ppr = etree.Element(w("pPr"))
        p.insert(0, ppr)
    jc = ppr.find(w("jc"))
    if jc is None:
        jc = etree.Element(w("jc"))
        sesudah = [a for a in ppr if etree.QName(a).localname in ("rPr", "sectPr", "pPrChange")]
        if sesudah:
            sesudah[0].addprevious(jc)
        else:
            ppr.append(jc)
    jc.set(w("val"), nilai)


# ---------- Tabel petugas ----------
def cari_baris_model(body):
    """(tabel, baris) yang memuat {nama}; None bila templat tidak punya baris petugas."""
    for tbl in body.iter(w("tbl")):
        for tr in tbl.findall(w("tr")):
            if any("{nama" in teks_paragraf(p) for p in tr.iter(w("p"))):
                return tbl, tr
    return None


def isi_tabel(body, daftar_petugas):
    ketemu = cari_baris_model(body)
    if ketemu is None:
        raise GalatTemplat(f"Templat tidak memuat baris petugas berpenanda {{nama_nip}}.")
    _tbl, model = ketemu
    for no, orang in enumerate(daftar_petugas, start=1):
        baris = copy.deepcopy(model)
        buang_id_paragraf(baris)
        nama, nip = orang.get("nama", ""), str(orang.get("nip") or "").strip()
        nilai = {"no": str(no), "nama": nama, "nip": nip,
                 # Satu sel "Nama / NIP" seperti SPT kantor; tanpa NIP = nama saja
                 "nama_nip": f"{nama} / {nip}" if nip else nama,
                 "jabatan": orang.get("jabatan", ""), "uraian": orang.get("uraian", ""),
                 "pangkat": orang.get("pangkat", "") or "", "no_ttd": f"{no}."}
        buang_paragraf_kosong_opsional(baris, nilai)
        for p in baris.iter(w("p")):
            if no % 2 == 0 and "{no_ttd}" in teks_paragraf(p):
                _rata(p, "center")
            ganti_penanda(p, nilai)
        model.addprevious(baris)
    model.getparent().remove(model)


# ---------- Utama ----------
def isi_dokumen(document_xml: bytes, nilai: dict, daftar_petugas: list) -> bytes:
    akar = etree.fromstring(document_xml)
    body = akar.find(w("body"))
    if body is None:
        raise GalatTemplat("Templat SPT rusak (tidak ada isi dokumen).")
    isi_tabel(body, daftar_petugas)
    # Paragraf badan (di luar tabel petugas yang sudah diisi)
    buang_paragraf_kosong_opsional(body, nilai)
    for p in list(body.iter(w("p"))):
        ganti_penanda(p, nilai)
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def buat_word(templat, tujuan, nilai: dict, daftar_petugas: list):
    """Tulis Word hasil ke `tujuan`. Entri ZIP lain disalin apa adanya (urutan & kompresi sama)."""
    templat, tujuan = Path(templat), Path(tujuan)
    if not templat.is_file():
        raise GalatTemplat(f"Templat app/templat_docx/{templat.name} tidak ditemukan.")
    try:
        with zipfile.ZipFile(templat) as zin:
            if "word/document.xml" not in zin.namelist():
                raise GalatTemplat("Templat SPT rusak (word/document.xml tidak ada).")
            hasil = isi_dokumen(zin.read("word/document.xml"), nilai, daftar_petugas)
            sementara = tujuan.with_name(tujuan.name + ".sementara")
            with zipfile.ZipFile(sementara, "w") as zout:
                for info in zin.infolist():
                    data = hasil if info.filename == "word/document.xml" else zin.read(info.filename)
                    zout.writestr(info, data, compress_type=info.compress_type)
    except (zipfile.BadZipFile, etree.XMLSyntaxError) as e:
        raise GalatTemplat(f"Templat SPT tidak dapat dibaca ({e.__class__.__name__}).")
    sementara.replace(tujuan)


def teks_dokumen(jalur):
    """Seluruh teks paragraf (termasuk di tabel) — untuk uji & cuplikan."""
    with zipfile.ZipFile(jalur) as z:
        akar = etree.fromstring(z.read("word/document.xml"))
    return [teks_paragraf(p) for p in akar.iter(w("p"))]
