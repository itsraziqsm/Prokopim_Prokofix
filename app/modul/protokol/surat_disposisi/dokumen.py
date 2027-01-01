"""Menulis Word Lembar Disposisi (logika murni). Kertas F5 dan HANYA isi kolom: garis & judul kolom sudah tercetak di kertas.

Tiap kolom = satu paragraf berbingkai (w:framePr) yang letaknya dikunci terhadap tepi kertas, jadi kolom kosong atau pendek
tidak menggeser kolom lain. Baris sudah dibagi lembar.bagi_baris(); lebar bingkai dilonggarkan sedikit agar Word tidak
membaginya lagi.
"""
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from . import lembar

_LONGGAR = 0.12     # cm; masih di dalam jarak ke garis kanan kolom


def _twip(cm):
    return str(round(cm / 2.54 * 1440))


def buat_word(tujuan, isian):
    dok = Document()
    dok.core_properties.title, dok.core_properties.author, dok.core_properties.comments = lembar.nama(isian), "", ""
    normal = dok.styles["Normal"]
    normal.font.name, normal.font.size = isian["huruf"], Pt(isian["ukuran"])
    for k in ("w:eastAsia", "w:cs"):
        normal.element.rPr.rFonts.set(qn(k), isian["huruf"])
    f = normal.paragraph_format
    f.space_before = f.space_after = Pt(0)
    f.line_spacing_rule, f.line_spacing = WD_LINE_SPACING.EXACTLY, Pt(isian["ukuran"] * lembar.TINGGI_BARIS)
    f.widow_control = False

    s = dok.sections[0]
    s.page_width, s.page_height = (Cm(x) for x in lembar.KERTAS)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(1)
    s.header_distance = s.footer_distance = Cm(0.5)

    for k, v in lembar.KOLOM.items():
        baris = lembar.bagi_baris(isian[k], k, isian["huruf"], isian["ukuran"])
        if not baris:
            continue
        par = dok.add_paragraph()
        kiri, atas, lebar, _t = lembar.area(k)
        atas += lembar.jarak_atas(k, len(baris), isian["ukuran"])
        tinggi = len(baris) * isian["ukuran"] * lembar.TINGGI_BARIS / 72 * 2.54
        if k not in lembar.RATA_KIRI:
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            kiri -= _LONGGAR / 2            # bingkai melebar ke dua sisi agar tengahnya tetap
        bingkai = OxmlElement("w:framePr")
        for nama, nilai in (("w", _twip(lebar + _LONGGAR)), ("h", _twip(tinggi + 0.02)), ("hRule", "exact"), ("hSpace", "0"), ("wrap", "around"),
                            ("vAnchor", "page"), ("hAnchor", "page"), ("x", _twip(kiri + lembar.GESER[0])), ("y", _twip(atas + lembar.GESER[1]))):
            bingkai.set(qn(f"w:{nama}"), nilai)
        par._p.get_or_add_pPr().insert_element_before(bingkai, "w:widowControl", "w:spacing", "w:ind", "w:jc", "w:rPr")
        for i, teks in enumerate(baris):
            run = par.add_run(teks)
            run.bold = True if v[4] else None
            if i < len(baris) - 1:
                run.add_break(WD_BREAK.LINE)
    dok.add_paragraph()                     # Word selalu perlu satu paragraf biasa setelah bingkai
    dok.save(str(tujuan))
