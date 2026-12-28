"""Membuat templat "Jadwal Kegiatan" (app/templat_docx/jadwal_kegiatan.docx). Logika murni tanpa Flask.

Asal: contoh jadwal kantor (F4 mendatar, judul biru, dua baris judul kolom berwarna). Yang dipertahankan: ukuran
halaman, margin, gaya, dan dua baris judul kolom. Yang diubah:

  judul "KEGIATAN WALIKOTA 2026"  -> "{judul}"
  tabel judul + tabel isi         -> SATU tabel: judul kolom tblHeader (berulang di tiap halaman) + SATU baris model
                                     {hari_tanggal} {no} {waktu} {hadir} {asal} {acara} {tempat} {disposisi} {keterangan} {pendamping}
  font tertanam (~8 MB), customXml, nama penulis -> dibuang

Dijalankan sekali dari terminal (hasilnya di-commit; contoh asli TIDAK, karena berisi agenda nyata):

    python -m app.modul.protokol.jadwal_kegiatan.templat "Contoh Jadwal.docx"
"""
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

from ...buat_spt.dokumen import W, buang_id_paragraf, w
from .teks import KOLOM

PENANDA_SEL = ("hari_tanggal", "no", *KOLOM)
CORE = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Jadwal Kegiatan</dc:title><dc:creator></dc:creator>'
        '</cp:coreProperties>')


class GalatContoh(Exception):
    """Contoh tidak sesuai bentuk yang dikenal."""


def _teks(el):
    return "".join(t.text or "" for t in el.iter(w("t")))


def _sel_model(nama, lebar):
    """Satu sel baris model: 9 pt gaya No Spacing; tanggal tebal, nomor rata tengah. Jarak antarkegiatan = margin sel."""
    tebal = "<w:b/><w:bCs/>" if nama == "hari_tanggal" else ""
    rpr = f'<w:rPr>{tebal}<w:color w:val="000000"/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>'
    spasi = "" if nama == "hari_tanggal" else '<w:spacing w:line="276" w:lineRule="auto"/>'
    tengah = '<w:jc w:val="center"/>' if nama == "no" else ""
    garis = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="000000"/>' for s in ("top", "left", "bottom", "right"))
    return (f'<w:tc><w:tcPr><w:tcW w:w="{lebar}" w:type="dxa"/><w:tcBorders>{garis}</w:tcBorders>'
            '<w:tcMar><w:top w:w="40" w:type="dxa"/><w:bottom w:w="160" w:type="dxa"/></w:tcMar></w:tcPr>'
            f'<w:p><w:pPr><w:pStyle w:val="NoSpacing"/>{spasi}{tengah}{rpr}</w:pPr>'
            f'<w:r>{rpr}<w:t>{{{nama}}}</w:t></w:r></w:p></w:tc>')


def _rapatkan_judul(tr):
    """Margin kiri/kanan sel judul dipersempit & tanpa inden, agar "TANGGAL", "NO", "KETERANGAN" tidak terpotong walau
    Calibri diganti font yang lebih lebar (server tanpa Carlito)."""
    for tc in tr.findall(w("tc")):
        margin = etree.fromstring(f'<w:tcMar xmlns:w="{W}"><w:left w:w="30" w:type="dxa"/><w:right w:w="30" w:type="dxa"/></w:tcMar>')
        tcpr = tc.find(w("tcPr"))
        valign = tcpr.find(w("vAlign"))         # urutan skema: tcMar sebelum vAlign
        valign.addprevious(margin) if valign is not None else tcpr.append(margin)
        for ind in list(tc.iter(w("ind"))):
            ind.getparent().remove(ind)


def isi_document(xml: bytes) -> bytes:
    akar = etree.fromstring(xml)
    body = akar.find(w("body"))
    judul = next((p for p in body.findall(w("p")) if _teks(p).strip()), None)
    tabel = body.findall(w("tbl"))
    if judul is None or not tabel or "PENDAMPING" not in _teks(tabel[0]).upper():
        raise GalatContoh("Judul atau baris judul kolom tidak ditemukan di contoh.")
    t = list(judul.iter(w("t")))
    t[0].text = "{judul}"
    for sisa in t[1:]:
        sisa.text = ""
    utama = tabel[0]
    lebar = [g.get(w("w")) for g in utama.findall(f"{w('tblGrid')}/{w('gridCol')}")]
    baris = utama.findall(w("tr"))
    if len(lebar) != len(PENANDA_SEL) or len(baris) < 2:
        raise GalatContoh("Tabel contoh harus punya 10 kolom dan dua baris judul.")
    for tr in baris[2:]:
        utama.remove(tr)
    for tr in baris[:2]:
        trpr = tr.find(w("trPr"))
        trpr.insert(0, etree.Element(w("cantSplit")))
        trpr.append(etree.Element(w("tblHeader")))
        _rapatkan_judul(tr)
    utama.append(etree.fromstring(f'<w:tr xmlns:w="{W}"><w:trPr><w:cantSplit/></w:trPr>'
                                  + "".join(_sel_model(n, b) for n, b in zip(PENANDA_SEL, lebar)) + "</w:tr>"))
    sect = body.find(w("sectPr"))
    for el in list(body):               # sisanya (tabel isi, paragraf kosong) dibuang
        if el not in (judul, utama, sect):
            body.remove(el)
    # Badan dokumen Word wajib diakhiri paragraf; 1 pt agar tidak memicu halaman kosong
    utama.addnext(etree.fromstring(f'<w:p xmlns:w="{W}"><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" '
                                   'w:lineRule="exact"/><w:rPr><w:sz w:val="2"/></w:rPr></w:pPr></w:p>'))
    buang_id_paragraf(akar)
    for el in akar.iter():
        for a in [a for a in el.attrib if etree.QName(a).localname.startswith("rsid")]:
            del el.attrib[a]
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def _dibuang(nama):
    return nama.startswith(("word/fonts/", "customXml/")) or nama == "word/_rels/fontTable.xml.rels"


def buat_templat(contoh, tujuan):
    contoh, tujuan = Path(contoh), Path(tujuan)
    with zipfile.ZipFile(contoh) as zin, zipfile.ZipFile(tujuan, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            nama, data = info.filename, zin.read(info.filename)
            if _dibuang(nama):
                continue
            if nama == "word/document.xml":
                data = isi_document(data)
            elif nama == "docProps/core.xml":
                data = CORE.encode()
            elif nama == "word/fontTable.xml":
                data = re.sub(rb"<w:embed\w+ [^>]*/>", b"", data)
            elif nama == "word/settings.xml":
                data = re.sub(rb"<w:embedTrueTypeFonts/>|<w:saveSubsetFonts/>|<w:rsids>.*?</w:rsids>", b"", data, flags=re.S)
            elif nama == "word/_rels/document.xml.rels":
                data = re.sub(rb'<Relationship [^>]*customXml[^>]*/>', b"", data)
            elif nama == "[Content_Types].xml":
                data = re.sub(rb'<Override PartName="/customXml/[^>]*/>', b"", data)
            zout.writestr(nama, data)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Pemakaian: python -m app.modul.protokol.jadwal_kegiatan.templat <contoh.docx>")
    hasil = Path(__file__).resolve().parents[3] / "templat_docx" / "jadwal_kegiatan.docx"
    buat_templat(sys.argv[1], hasil)
    print(f"Templat dibuat: {hasil}")
