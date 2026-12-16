"""Membuat templat Daftar Hadir Lembur (app/templat_docx/daftar_hadir.docx) dari NOL dengan python-docx.

Tata letak mengikuti daftar hadir kantor yang dicetak (contoh pindaian ABSENSI, tidak di-commit):
  - tiga baris judul tebal di tengah, TANPA kop/logo;
  - blok keterangan "HARI/TANGGAL : ...", "PUKUL : ...", "KEGIATAN : ..." (titik dua sejajar, baris lanjutan
    menjorok sejajar teks setelah titik dua);
  - tabel NO | NAMA | JABATAN | PANGKAT/GOL | T. TANGAN (header diulang di halaman berikut; baris tidak terpotong);
    kolom tanda tangan bernomor "1." kiri, "2." tengah, bergantian (app/modul/buat_spt/dokumen.py: {no_ttd});
  - dua blok tanda tangan: kiri "Mengetahui," + jabatan penandatangan SPT, kanan "PEJABAT PELAKSANA TEKNIS KEGIATAN".
Kertas F4 (dokumen Lembur), huruf Cambria 11 pt seperti SPT.

Templat berpenanda (diisi dokumen.buat_word, sama dengan SPT):
  {hari_tanggal} {jam} {kegiatan} {di_tempat} {ttd_jabatan} {ttd_nama} {ttd_pangkat} {ttd_nip}
  {pptk_nama} {pptk_pangkat} {pptk_nip} + baris tabel {no} {nama_nip} {jabatan} {pangkat} {no_ttd}
Berkas hasil boleh disunting di Word (mis. nama tim di judul) selama penandanya tetap ada.

Jalankan:  python -m app.modul.buat_spt.templat_hadir [tujuan.docx]
"""
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, Twips

HURUF = "Cambria"
UKURAN_HURUF = 11
UKURAN_F4 = (11907, 18711)          # twip, sama dengan SPT & Berita Lembur
MARGIN_CM = {"top": 2.0, "bottom": 2.0, "left": 1.5, "right": 1.5}
JUDUL = ("DAFTAR HADIR LEMBUR",
         "TIM KERJA KOMUNIKASI PIMPINAN, STAF AHLI DAN KEPEGAWAIAN",
         "BAGIAN PROTOKOL DAN KOMUNIKASI PIMPINAN SETDA KOTA MEDAN")
# (judul kolom, lebar cm) — total 18 cm = lebar area cetak F4 dengan margin di atas
KOLOM = (("NO", 0.9), ("NAMA", 5.8), ("JABATAN", 4.9), ("PANGKAT/GOL", 3.3), ("T. TANGAN", 3.1))
TINGGI_BARIS_CM = 1.15              # baris petugas cukup tinggi untuk tanda tangan
TAB_TITIK_DUA_CM, TAB_ISI_CM = 2.65, 2.95
RUANG_TTD_CM = 1.7                  # jarak kosong untuk tanda tangan di atas nama


def _set(el, tag, **atribut):
    """Anak `tag` dari el (dibuat bila belum ada) dengan atribut w:*."""
    anak = el.find(qn(tag))
    if anak is None:
        anak = OxmlElement(tag)
        el.append(anak)
    for k, v in atribut.items():
        anak.set(qn(f"w:{k}"), str(v))
    return anak


def _paragraf(wadah, teks="", tebal=False, kapital=False, rata=None, setelah=0, sebelum=0):
    p = wadah.add_paragraph()
    fmt = p.paragraph_format
    fmt.space_after, fmt.space_before, fmt.line_spacing = Pt(setelah), Pt(sebelum), 1.0
    if rata is not None:
        p.alignment = rata
    if teks:
        r = p.add_run(teks)
        r.bold, r.font.all_caps = tebal, kapital
    return p


def _isi_sel(sel, teks, tebal=False, kapital=False, rata=None, sebelum=0):
    """Sel tabel: paragraf pertama dipakai ulang (python-docx selalu membuat satu)."""
    p = sel.paragraphs[0]
    fmt = p.paragraph_format
    fmt.space_after, fmt.space_before, fmt.line_spacing = Pt(0), Pt(sebelum), 1.0
    if rata is not None:
        p.alignment = rata
    r = p.add_run(teks)
    r.bold, r.font.all_caps = tebal, kapital
    return p


def _garis_tabel(tabel, ada):
    tblpr = tabel._tbl.tblPr
    batas = _set(tblpr, "w:tblBorders")
    for sisi in ("top", "left", "bottom", "right", "insideH", "insideV"):
        if ada:
            _set(batas, f"w:{sisi}", val="single", sz=4, space=0, color="000000")
        else:
            _set(batas, f"w:{sisi}", val="nil")


def _lebar_kolom(tabel, lebar_cm):
    tabel.autofit = False
    _set(tabel._tbl.tblPr, "w:tblLayout", type="fixed")
    for i, cm in enumerate(lebar_cm):
        tabel.columns[i].width = Cm(cm)
        for sel in tabel.columns[i].cells:
            sel.width = Cm(cm)


def _jangan_potong(baris, header=False):
    trpr = baris._tr.get_or_add_trPr()
    if header:
        _set(trpr, "w:tblHeader")
    _set(trpr, "w:cantSplit")


def buat_templat(tujuan):
    tujuan = Path(tujuan)
    doc = Document()
    gaya = doc.styles["Normal"]
    gaya.font.name, gaya.font.size = HURUF, Pt(UKURAN_HURUF)
    rfonts = _set(gaya.element.get_or_add_rPr(), "w:rFonts")
    for a in ("ascii", "hAnsi", "eastAsia", "cs"):
        rfonts.set(qn(f"w:{a}"), HURUF)
    gaya.paragraph_format.space_after = Pt(0)

    sec = doc.sections[0]
    sec.page_width, sec.page_height = Twips(UKURAN_F4[0]), Twips(UKURAN_F4[1])
    sec.top_margin, sec.bottom_margin = Cm(MARGIN_CM["top"]), Cm(MARGIN_CM["bottom"])
    sec.left_margin, sec.right_margin = Cm(MARGIN_CM["left"]), Cm(MARGIN_CM["right"])

    body = doc._body._body
    for p in list(body.iterchildren(qn("w:p"))):      # dokumen baru kadang membawa paragraf kosong
        body.remove(p)

    for i, judul in enumerate(JUDUL):
        _paragraf(doc, judul, tebal=True, rata=WD_ALIGN_PARAGRAPH.CENTER, setelah=14 if i == len(JUDUL) - 1 else 9)

    # Keterangan: label <tab> : <tab> isi; baris lanjutan menjorok sejajar isi
    for label, isi in (("HARI/TANGGAL", "{hari_tanggal}"), ("PUKUL", "{jam}"),
                       ("KEGIATAN", "{kegiatan}{di_tempat}, maka ditugaskan kepada nama-nama sebagai berikut :")):
        p = _paragraf(doc)
        fmt = p.paragraph_format
        fmt.left_indent, fmt.first_line_indent = Cm(TAB_ISI_CM), Cm(-TAB_ISI_CM)
        fmt.tab_stops.add_tab_stop(Cm(TAB_TITIK_DUA_CM))
        fmt.tab_stops.add_tab_stop(Cm(TAB_ISI_CM))
        p.add_run(f"{label}\t:\t{isi}")
    _paragraf(doc, setelah=10)

    # Tabel petugas: header + SATU baris contoh (digandakan per petugas saat diisi)
    tabel = doc.add_table(rows=2, cols=len(KOLOM))
    tabel.alignment = WD_TABLE_ALIGNMENT.CENTER
    _garis_tabel(tabel, True)
    _lebar_kolom(tabel, [k[1] for k in KOLOM])
    kepala, contoh = tabel.rows
    _jangan_potong(kepala, header=True)
    _jangan_potong(contoh)
    kepala.height = Cm(0.6)
    for sel, (judul, _) in zip(kepala.cells, KOLOM):
        _isi_sel(sel, judul, rata=WD_ALIGN_PARAGRAPH.CENTER)
        sel.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    contoh.height = Cm(TINGGI_BARIS_CM)
    for sel, (teks, rata, tegak) in zip(contoh.cells, (
            ("{no}", WD_ALIGN_PARAGRAPH.CENTER, WD_CELL_VERTICAL_ALIGNMENT.CENTER),
            ("{nama_nip}", None, WD_CELL_VERTICAL_ALIGNMENT.CENTER),
            ("{jabatan}", None, WD_CELL_VERTICAL_ALIGNMENT.CENTER),
            ("{pangkat}", None, WD_CELL_VERTICAL_ALIGNMENT.CENTER),
            ("{no_ttd}", None, WD_CELL_VERTICAL_ALIGNMENT.TOP))):
        _isi_sel(sel, teks, rata=rata)
        sel.vertical_alignment = tegak

    _paragraf(doc, setelah=10)

    # Tanda tangan: tabel 2 kolom tanpa garis; baris nama terpisah agar kedua nama sejajar
    ttd = doc.add_table(rows=2, cols=2)
    _garis_tabel(ttd, False)
    _lebar_kolom(ttd, (9.0, 9.0))
    atas, bawah = ttd.rows
    for baris in (atas, bawah):
        _jangan_potong(baris)
    kiri, kanan = atas.cells
    _isi_sel(kiri, "Mengetahui,", tebal=True)
    _paragraf(kiri, "{ttd_jabatan}", tebal=True, kapital=True)
    _isi_sel(kanan, "PEJABAT PELAKSANA TEKNIS KEGIATAN", tebal=True)
    for sel, awalan in zip(bawah.cells, ("ttd", "pptk")):
        _isi_sel(sel, "{" + awalan + "_nama}", tebal=True, kapital=True, sebelum=RUANG_TTD_CM * 28.35)
        _paragraf(sel, "{" + awalan + "_pangkat}", tebal=True)
        _paragraf(sel, "NIP. {" + awalan + "_nip}", tebal=True)
    # Baris tanda tangan tetap bersama baris judulnya (tidak terpisah halaman)
    for p in atas.cells[0].paragraphs + atas.cells[1].paragraphs:
        p.paragraph_format.keep_with_next = True

    for prop in ("author", "last_modified_by", "title", "comments"):
        setattr(doc.core_properties, prop, "")
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    doc.save(tujuan)
    return tujuan


if __name__ == "__main__":
    bawaan = Path(__file__).resolve().parents[2] / "templat_docx" / "daftar_hadir.docx"
    print(buat_templat(sys.argv[1] if len(sys.argv) > 1 else bawaan))
