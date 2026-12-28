"""Mengisi templat Jadwal Kegiatan (app/templat_docx/jadwal_kegiatan.docx). Logika murni tanpa Flask.

SATU BARIS TABEL PER KEGIATAN, supaya nomor, waktu, acara, dst. selalu sejajar sepanjang apa pun isinya. Tampilannya
tetap seperti contoh kantor: kegiatan di tanggal yang sama tanpa garis pemisah, sel tanggalnya digabung tegak (vMerge).
Nomor mulai lagi dari 1 di tiap tanggal. Satu kegiatan tidak terpecah ke dua halaman (cantSplit) dan kegiatan satu
tanggal ditahan bersama selama muat di satu halaman (keepNext). Tanggal yang isinya melebihi satu halaman dibagi per
halaman (bagi_halaman, perkiraan tinggi): bagian berikutnya = tabel baru di halaman baru dengan judul kolom dan tanggal
yang sama + "(lanjutan)", sehingga garis tabel selalu tertutup dan tanggalnya selalu terbaca.
Tiap baris ketikan = satu paragraf. "Titik Kumpul" di kolom Tempat ditebalkan & digarisbawahi.
Warna teks (Pasti/Tentatif) belum ada; bila nanti ditambahkan, tempatnya di _isi_sel (w:color run).
"""
import copy
import re
import textwrap
import zipfile
from pathlib import Path

from lxml import etree

from ...buat_spt.dokumen import W, XML_SPACE, GalatTemplat, ganti_penanda, teks_paragraf, w
from .teks import KOLOM, hari_tanggal

__all__ = ["GalatTemplat", "buat_word", "teks_dokumen"]
POLA_TITIK_KUMPUL = re.compile(r"(titik\s+kumpul)", re.I)

# Perkiraan tinggi (twip), sengaja sedikit berlebih agar satu bagian pasti muat juga dengan font selebar Arial
TINGGI_BARIS = 260          # satu baris teks 9 pt, spasi 1,15
JARAK_SEL = 200             # margin atas + bawah sel
LEBAR_HURUF = 92            # rata-rata satu huruf 9 pt
TINGGI_HALAMAN = 9200       # ruang isi tabel di satu halaman F4 mendatar, setelah judul dan judul kolom


def tinggi_kegiatan(k, lebar_kolom):
    """Perkiraan tinggi satu baris kegiatan; lebar_kolom = lebar 8 kolom isian (twip)."""
    terbanyak = 1
    for kolom, lebar in zip(KOLOM, lebar_kolom):
        muat = max((lebar - 230) // LEBAR_HURUF, 1)
        terbanyak = max(terbanyak, sum(len(textwrap.wrap(b, muat)) or 1 for b in k.get(kolom, "").split("\n")))
    return terbanyak * TINGGI_BARIS + JARAK_SEL


def bagi_halaman(kegiatan, lebar_kolom):
    """[[(no, kegiatan), ...], ...]: satu bagian bila muat di satu halaman; nomor tetap berlanjut antarbagian."""
    bagian, isi = [[]], 0
    for no, k in enumerate(kegiatan, start=1):
        tinggi = tinggi_kegiatan(k, lebar_kolom)
        if bagian[-1] and isi + tinggi > TINGGI_HALAMAN:
            bagian.append([])
            isi = 0
        bagian[-1].append((no, k))
        isi += tinggi
    return bagian


def _isi_run(r, teks):
    t = r.find(w("t"))
    t.text = teks
    t.set(XML_SPACE, "preserve")


def _tebal_garis(r):
    """Sisipkan tebal & garis bawah di w:rPr sesuai urutan skema (b, bCs di depan; u setelah ukuran huruf)."""
    rpr = r.find(w("rPr"))
    rpr.insert(0, etree.Element(w("bCs")))
    rpr.insert(0, etree.Element(w("b")))
    u = etree.Element(w("u"))
    u.set(w("val"), "single")
    rpr.append(u)


def _isi_sel(tc, teks, tandai=False):
    """Satu paragraf per baris teks, semuanya memakai format paragraf model di sel itu."""
    model = tc.find(w("p"))
    for isi in teks.split("\n"):
        p = copy.deepcopy(model)
        r = p.find(w("r"))
        bagian = [b for b in (POLA_TITIK_KUMPUL.split(isi) if tandai else [isi]) if b]
        for b in bagian:
            baru = copy.deepcopy(r)
            _isi_run(baru, b)
            if tandai and POLA_TITIK_KUMPUL.fullmatch(b):
                _tebal_garis(baru)
            r.addprevious(baru)
        p.remove(r)
        model.addprevious(p)
    tc.remove(model)


def _gabung_tegak(tc, awal):
    """w:vMerge pada sel tanggal (urutan skema: setelah tcW, sebelum tcBorders)."""
    v = etree.Element(w("vMerge"))
    if awal:
        v.set(w("val"), "restart")
    tc.find(f"{w('tcPr')}/{w('tcW')}").addnext(v)


def _tanpa_garis(tr, sisi):
    for garis in tr.iter(w(sisi)):
        if garis.getparent().tag == w("tcBorders"):
            garis.attrib.clear()
            garis.set(w("val"), "nil")


def _tahan(tr):
    for ppr in tr.iter(w("pPr")):
        gaya = ppr.find(w("pStyle"))
        el = etree.Element(w("keepNext"))
        gaya.addnext(el) if gaya is not None else ppr.insert(0, el)


def _baris(model, label_tanggal, no, kegiatan, awal, akhir):
    """Satu baris tabel. awal/akhir = kegiatan pertama/terakhir di bagian tanggal ini."""
    tr = copy.deepcopy(model)
    sel = tr.findall(w("tc"))
    _isi_sel(sel[0], label_tanggal if awal else "")
    _isi_sel(sel[1], f"{no}.")
    for tc, kolom in zip(sel[2:], KOLOM):
        _isi_sel(tc, kegiatan.get(kolom, ""), tandai=kolom == "tempat")
    if not (awal and akhir):
        _gabung_tegak(sel[0], awal)
    if not awal:
        _tanpa_garis(tr, "top")
    if not akhir:
        _tanpa_garis(tr, "bottom")
        _tahan(tr)
    return tr


def _tabel_halaman_baru(tabel, kosong):
    """Tabel kosong (judul kolom saja) setelah `tabel`, dimulai di halaman baru lewat paragraf 1 pt "Page break before"."""
    pemisah = etree.fromstring(
        f'<w:p xmlns:w="{W}"><w:pPr><w:pageBreakBefore/><w:spacing w:before="0" w:after="0" w:line="20" '
        'w:lineRule="exact"/><w:rPr><w:sz w:val="2"/></w:rPr></w:pPr></w:p>')
    baru = copy.deepcopy(kosong)
    tabel.addnext(pemisah)
    pemisah.addnext(baru)
    return baru


def isi_dokumen(document_xml: bytes, judul: str, hari: list) -> bytes:
    akar = etree.fromstring(document_xml)
    body = akar.find(w("body"))
    model = next((tr for tr in akar.iter(w("tr")) if any("{hari_tanggal}" in teks_paragraf(p) for p in tr.iter(w("p")))), None)
    if body is None or model is None or len(model.findall(w("tc"))) != len(KOLOM) + 2:
        raise GalatTemplat("Templat jadwal tidak memuat baris tabel berpenanda {hari_tanggal} dengan 10 kolom.")
    tabel = model.getparent()
    tabel.remove(model)
    kosong = copy.deepcopy(tabel)
    lebar_kolom = [int(g.get(w("w"))) for g in tabel.findall(f"{w('tblGrid')}/{w('gridCol')}")][2:]
    for h in hari:
        for urutan, bagian in enumerate(bagi_halaman(h["kegiatan"], lebar_kolom)):
            label = hari_tanggal(h["tanggal"])
            if urutan:
                tabel = _tabel_halaman_baru(tabel, kosong)
                label += "\n(lanjutan)"
            for no, k in bagian:
                tabel.append(_baris(model, label, no, k, no == bagian[0][0], no == bagian[-1][0]))
    for p in body.findall(w("p")):
        ganti_penanda(p, {"judul": judul})
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def buat_word(templat, tujuan, judul: str, hari: list):
    templat, tujuan = Path(templat), Path(tujuan)
    if not templat.is_file():
        raise GalatTemplat("Templat jadwal (app/templat_docx/jadwal_kegiatan.docx) tidak ditemukan.")
    try:
        with zipfile.ZipFile(templat) as zin:
            if "word/document.xml" not in zin.namelist():
                raise GalatTemplat("Templat jadwal rusak (word/document.xml tidak ada).")
            hasil = isi_dokumen(zin.read("word/document.xml"), judul, hari)
            with zipfile.ZipFile(tujuan, "w") as zout:
                for info in zin.infolist():
                    data = hasil if info.filename == "word/document.xml" else zin.read(info.filename)
                    zout.writestr(info, data, compress_type=info.compress_type)
    except (zipfile.BadZipFile, etree.XMLSyntaxError) as e:
        raise GalatTemplat(f"Templat jadwal tidak dapat dibaca ({e.__class__.__name__}).")


def teks_dokumen(jalur):
    """[[teks tiap sel] per baris tabel]; paragraf di satu sel dipisah "\\n" — untuk uji."""
    with zipfile.ZipFile(jalur) as z:
        akar = etree.fromstring(z.read("word/document.xml"))
    return [["\n".join(teks_paragraf(p) for p in tc.findall(w("p"))) for tc in tr.findall(w("tc"))]
            for tr in akar.iter(w("tr"))]
