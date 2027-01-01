"""Menulis Word Kata Sambutan dengan python-docx (logika murni tanpa Flask & DB).

- Kertas F5; margin = area teks di naskah.py, jadi teks tidak mungkin keluar dari batas. TANPA kop: sudah ada di kertas.
- Halaman 2 dst. di kertas polos mulai lebih atas: margin atas dokumen memakai ukuran kertas polos, lalu HEADER KHUSUS
  HALAMAN PERTAMA berisi satu baris kosong setinggi kop yang mendorong teks halaman 1 ke bawah garis kop.
- Tiap paragraf keepLines: yang tidak muat di sisa halaman pindah utuh. Hanya paragraf yang lebih panjang dari satu
  halaman penuh yang terbagi. Tinggi baris "atLeast" agar jumlah baris per halaman sama dengan pratinjau di layar.
"""
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, Twips

from . import naskah

_RATA = {"kiri": WD_ALIGN_PARAGRAPH.LEFT, "tengah": WD_ALIGN_PARAGRAPH.CENTER, "kanan": WD_ALIGN_PARAGRAPH.RIGHT,
         "penuh": WD_ALIGN_PARAGRAPH.JUSTIFY}
_JARAK_HEADER = 0.5     # cm


def _baris_header(header, tinggi):
    header.is_linked_to_previous = False
    f = header.paragraphs[0].paragraph_format
    f.space_before = f.space_after = Pt(0)
    f.line_spacing_rule, f.line_spacing = WD_LINE_SPACING.EXACTLY, tinggi


def buat_word(tujuan, judul, isi, huruf, ukuran, spasi, lanjutan):
    dok = Document()
    dok.core_properties.title, dok.core_properties.author, dok.core_properties.comments = judul, "", ""

    normal = dok.styles["Normal"]
    normal.font.name, normal.font.size = huruf, Pt(int(ukuran))
    fonts = normal.element.rPr.rFonts
    for k in ("w:eastAsia", "w:cs"):
        fonts.set(qn(k), huruf)
    f = normal.paragraph_format
    f.space_before = f.space_after = Pt(0)
    f.line_spacing_rule, f.line_spacing = WD_LINE_SPACING.AT_LEAST, Twips(naskah.tinggi_baris(ukuran, spasi))
    f.keep_together, f.widow_control = True, False

    s = dok.sections[0]
    s.page_width, s.page_height = (Cm(x) for x in naskah.KERTAS)
    s.left_margin = s.right_margin = Cm(naskah.MARGIN_SAMPING)
    s.bottom_margin, s.gutter = Cm(naskah.MARGIN_BAWAH), Cm(0)
    s.header_distance = s.footer_distance = Cm(_JARAK_HEADER)
    s.top_margin = Cm(naskah.ATAS_BERKOP if lanjutan == "berkop" else naskah.ATAS_POLOS)
    if lanjutan != "berkop":
        s.different_first_page_header_footer = True
        _baris_header(s.first_page_header, Cm(naskah.ATAS_BERKOP - _JARAK_HEADER))

    for p in isi:
        par = dok.add_paragraph()
        par.alignment = _RATA[p["rata"]]
        for x in p["potongan"]:
            run = par.add_run(x["t"])           # "\t" otomatis menjadi tab Word
            for kunci, sifat in (("b", "bold"), ("i", "italic"), ("u", "underline")):
                if x.get(kunci):
                    setattr(run, sifat, True)
    dok.save(str(tujuan))
