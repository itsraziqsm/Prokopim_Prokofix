"""Pembuatan Word liputan: BERITA lalu LEMBAR FOTO (murni Python + python-docx, tanpa Flask).

Templat: app/templat_docx/berita.docx (dari dokumen kantor "13 Oktober Wali - Zoom Meeting.docx").
Isi templat dihapus kecuali sectPr akhir (ukuran F4 & margin tetap), gambar contohnya dibuang beserta
relasinya, lalu diisi ulang memakai gaya "Title" dan "Normal" milik templat.

FORMAT PENULISAN (acuan: dokumen yang disetujui "29 Oktober Wali - Resepsi Audiensi.docx"; berisi berita asli,
tidak di-commit): judul gaya Title 20 pt, satu paragraf kosong, baris "Medan (<tab><tab><tab>)" (gaya Normal,
diisi manual), lalu isi berita gaya Normal 14 pt. Ukuran huruf ditulis di run agar sama dengan templat apa pun.

FOTO: SERAGAM 15 x 10 cm (aturan kantor: minimal 10 x 15 cm). Foto yang proporsinya bukan 3:2 dipotong di
tengah agar penuh (seperti object-fit: cover) lewat a:srcRect — berkas foto tidak diubah, potongan masih bisa
digeser di Word (Format Gambar > Pangkas). Karena itu maks. 2 foto per lembar F4.

>>> TEMPLAT SEMENTARA <<<
Bila berkas templat belum ada di repo, templat_sementara() membuat dokumen dengan spesifikasi yang sama
(F4 11907x18711 twip, margin 1440, Title Segoe UI 18 pt tebal rata tengah, Normal Calibri 16 pt warna
0C1014, jarak setelah 8 pt, spasi 1,08). Ganti dengan berkas asli begitu tersedia.
"""
import math
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu, Pt, RGBColor, Twips

from .teks import paragraf_berita

JALUR_TEMPLAT = Path(__file__).resolve().parents[2] / "templat_docx" / "berita.docx"

FOTO_PER_LEMBAR_MAKS = 2      # 2 x foto 10 cm + garis & keterangan = batas halaman F4
FOTO_LEBAR_CM, FOTO_TINGGI_CM = 15.0, 10.0   # ukuran foto seragam di Word (minimal 10 x 15 cm)
UKURAN_JUDUL_PT, UKURAN_ISI_PT = 20, 14      # sesuai dokumen berita yang disetujui
BARIS_TEMPAT = "Medan (\t\t\t)"           # baris tempat/sumber berita, diisi manual di Word
JEDA_CM = 0.6               # baris kosong antar kotak (untuk gunting)
CADANGAN_CM = 1.5           # ruang cadangan per halaman: Word menghitung tinggi tabel sedikit lebih besar
                            # daripada LibreOffice (garis tepi, pembulatan); tanpa cadangan cukup, paragraf
                            # setelah tabel terdorong ke halaman baru dan muncul halaman kosong
MARGIN_SEL_CM = 0.25        # jarak isi kotak luar ke garis putus-putus
JARAK_POTONG_DALAM_CM = 0.4 # garis potong kedua: kotak putus-putus 0,4 cm dari tepi foto (di dalam kotak luar)
UKURAN_KETERANGAN, UKURAN_SUMBER = 11, 10   # pt
GARIS_POTONG = {"val": "dashed", "sz": "8", "space": "0", "color": "7F7F7F"}   # garis gunting: 0,4 cm dari foto
GARIS_KOTAK = {"val": "single", "sz": "4", "space": "0", "color": "7F7F7F"}    # kotak luar: garis lurus tipis,
                                                                               # agar tidak tertukar dengan garis potong


# ---------- Templat ----------
def _set_font(gaya, nama):
    """Atur font gaya secara eksplisit (hapus rujukan font tema yang akan menimpanya)."""
    gaya.font.name = nama
    rfonts = gaya.element.get_or_add_rPr().get_or_add_rFonts()
    for atribut in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        rfonts.attrib.pop(qn(atribut), None)
    rfonts.set(qn("w:cs"), nama)


def templat_sementara():
    """TEMPLAT SEMENTARA — dibuat terprogram karena app/templat_docx/berita.docx belum ada."""
    doc = Document()
    seksi = doc.sections[0]
    seksi.page_width, seksi.page_height = Twips(11907), Twips(18711)
    for sisi in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(seksi, sisi, Twips(1440))
    seksi.header_distance = seksi.footer_distance = Twips(708)

    normal = doc.styles["Normal"]
    _set_font(normal, "Calibri")
    normal.font.size = Pt(16)
    normal.font.color.rgb = RGBColor(0x0C, 0x10, 0x14)
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.08

    judul = doc.styles["Title"]
    _set_font(judul, "Segoe UI")
    judul.font.size = Pt(18)
    judul.font.bold = True
    judul.font.color.rgb = RGBColor(0x0C, 0x10, 0x14)
    judul.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    judul.paragraph_format.space_after = Pt(8)
    ppr = judul.element.find(qn("w:pPr"))
    if ppr is not None and ppr.find(qn("w:pBdr")) is not None:   # templat bawaan python-docx bergaris bawah
        ppr.remove(ppr.find(qn("w:pBdr")))
    return doc


def buka_templat():
    """(dokumen kosong siap diisi, apakah_templat_sementara)."""
    if JALUR_TEMPLAT.is_file():
        doc, sementara = Document(str(JALUR_TEMPLAT)), False
    else:
        doc, sementara = templat_sementara(), True
    body = doc.element.body
    for el in list(body.iterchildren()):
        if el.tag != qn("w:sectPr"):
            body.remove(el)
    # Gambar contoh di templat (±770 KB) dibuang beserta relasinya agar tidak ikut ke hasil
    for rid, rel in list(doc.part.rels.items()):
        if rel.reltype == RT.IMAGE:
            doc.part.drop_rel(rid)
    return doc, sementara


# ---------- Ukuran kotak ----------
AREA_TINGGI_CM = (18711 - 2 * 1440) / 567     # F4 33 cm - margin atas & bawah = 27,92 cm
_CM_PER_PT = 0.0353


def _baris_teks(teks, lebar_cm, ukuran_pt):
    """Perkiraan jumlah baris teks (rata-rata lebar huruf ~0,5 x ukuran font)."""
    huruf_per_cm = 1 / (ukuran_pt * 0.5 * _CM_PER_PT)
    return max(1, math.ceil(len(teks) / max(1, lebar_cm * huruf_per_cm)))


def lebar_kotak_cm():
    """Lebar kotak luar: foto + garis potong 0,4 cm + margin sel. Sedikit melebihi area teks F4 (15,92 cm),
    tabel dirata-tengahkan sehingga menjorok ±0,3 cm ke margin kiri & kanan (masih jauh dari tepi kertas)."""
    return FOTO_LEBAR_CM + 2 * JARAK_POTONG_DALAM_CM + 0.05 + 2 * MARGIN_SEL_CM + 0.2


def ruang_teks_cm(keterangan, sumber):
    """Tinggi perkiraan keterangan + sumber di bawah foto."""
    lebar = lebar_kotak_cm() - 2 * MARGIN_SEL_CM - 0.2
    ruang = 0.0
    if keterangan:
        ruang += _baris_teks(keterangan, lebar, UKURAN_KETERANGAN) * UKURAN_KETERANGAN * _CM_PER_PT * 1.25 + 0.15
    if sumber:
        ruang += _baris_teks(f"Sumber: {sumber}", lebar, UKURAN_SUMBER) * UKURAN_SUMBER * _CM_PER_PT * 1.25
    return ruang


def tinggi_perlu_cm(foto):
    """Tinggi minimum kotak luar untuk satu foto 10 cm beserta garis potong, keterangan, dan sumber."""
    return (FOTO_TINGGI_CM + 2 * JARAK_POTONG_DALAM_CM + 0.15 + 2 * MARGIN_SEL_CM + 0.3
            + ruang_teks_cm((foto.get("keterangan") or "").strip(), (foto.get("sumber") or "").strip()))


def tinggi_kotak_cm(n, area_tinggi_cm=AREA_TINGGI_CM):
    """Tinggi tiap kotak bila satu lembar berisi n foto (kotak dibagi rata, sisa cadangan & jeda)."""
    return (area_tinggi_cm - CADANGAN_CM - (n - 1) * JEDA_CM) / n


# ---------- Pembagian lembar ----------
def bagi_lembar(foto, per_lembar, area_tinggi_cm=AREA_TINGGI_CM):
    """Bagi foto (urut) per lembar: maks. `per_lembar` (1-2) foto; foto bertanda lembar_baru memulai lembar baru;
    foto yang keterangannya terlalu panjang untuk berbagi halaman (ukuran foto tetap 15 x 10 cm) pindah ke
    lembar berikutnya."""
    try:
        per_lembar = int(per_lembar or 2)
    except (TypeError, ValueError):
        per_lembar = 2
    per_lembar = min(max(per_lembar, 1), FOTO_PER_LEMBAR_MAKS)
    lembar, kini = [], []
    for f in foto:
        if kini:
            calon = kini + [f]
            muat = max(tinggi_perlu_cm(x) for x in calon) <= tinggi_kotak_cm(len(calon), area_tinggi_cm)
            if len(kini) >= per_lembar or f["lembar_baru"] or not muat:
                lembar.append(kini)
                kini = []
        kini.append(f)
    if kini:
        lembar.append(kini)
    return lembar


# ---------- Bantuan XML ----------
_URUTAN_TCPR = ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap",
                "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark"]


def _sisipkan_tcpr(tcpr, anak):
    """Sisipkan anak tcPr pada urutan yang benar menurut skema Word (urutan salah = berkas 'rusak')."""
    posisi = _URUTAN_TCPR.index(anak.tag.split("}")[1])
    for i, el in enumerate(tcpr):
        nama = el.tag.split("}")[1]
        if nama in _URUTAN_TCPR and _URUTAN_TCPR.index(nama) > posisi:
            tcpr.insert(i, anak)
            return
    tcpr.append(anak)


def _batas_sel(sel, gaya):
    batas = OxmlElement("w:tcBorders")
    for sisi in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{sisi}")
        for k, v in (gaya or {"val": "nil"}).items():
            el.set(qn(f"w:{k}"), v)
        batas.append(el)
    _sisipkan_tcpr(sel._tc.get_or_add_tcPr(), batas)


def _margin_sel(sel, cm):
    mar = OxmlElement("w:tcMar")
    for sisi in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{sisi}")
        el.set(qn("w:w"), str(int(Cm(cm).twips)))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    _sisipkan_tcpr(sel._tc.get_or_add_tcPr(), mar)


def _baris_tetap(baris, tinggi_cm):
    """Tinggi baris PASTI dan baris tidak boleh terbelah ke halaman berikutnya."""
    baris.height = Cm(tinggi_cm)
    baris.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
    trpr = baris._tr.get_or_add_trPr()
    trpr.insert(0, OxmlElement("w:cantSplit"))


def _rapat(paragraf, ukuran_pt=None, rata=WD_ALIGN_PARAGRAPH.CENTER):
    """Paragraf tanpa jarak & spasi tunggal (di dalam kotak, gaya Normal 16 pt/1,08 tidak cocok)."""
    pf = paragraf.paragraph_format
    pf.space_before = pf.space_after = Pt(0)
    pf.line_spacing = 1.0
    pf.alignment = rata
    if ukuran_pt:   # ukuran tanda paragraf ikut menentukan tinggi baris di Word
        ppr = paragraf._p.get_or_add_pPr()
        rpr = OxmlElement("w:rPr")
        for tag in ("w:sz", "w:szCs"):
            el = OxmlElement(tag)
            el.set(qn("w:val"), str(int(ukuran_pt * 2)))
            rpr.append(el)
        ppr.append(rpr)
    return paragraf


def _paragraf_kecil(wadah):
    """Paragraf setinggi 1 pt (pemisah/penutup tabel) agar tidak memakan tempat dan memicu halaman kosong."""
    p = wadah.add_paragraph()
    _rapat(p, 1)
    p.paragraph_format.line_spacing = Pt(1)
    return p


# ---------- Lembar foto ----------
def potongan_isi(lebar_px, tinggi_px, rasio=FOTO_LEBAR_CM / FOTO_TINGGI_CM):
    """Potongan tengah (kiri, atas, kanan, bawah) dalam 1/1000 persen (satuan a:srcRect) agar foto berproporsi
    `rasio` (lebar/tinggi) memenuhi bingkai tanpa gepeng. Proporsi sudah pas -> (0, 0, 0, 0)."""
    if not lebar_px or not tinggi_px:
        return 0, 0, 0, 0
    r = lebar_px / tinggi_px
    if r > rasio * 1.001:          # terlalu lebar: potong kiri & kanan
        sisi = round((1 - rasio / r) / 2 * 100000)
        return sisi, 0, sisi, 0
    if r < rasio / 1.001:          # terlalu tinggi (mis. foto tegak): potong atas & bawah
        sisi = round((1 - r / rasio) / 2 * 100000)
        return 0, sisi, 0, sisi
    return 0, 0, 0, 0


def _pasang_potongan(run, potongan):
    """Tambahkan <a:srcRect> ke gambar terakhir di run (urutan skema: a:blip, a:srcRect, a:stretch)."""
    if not any(potongan):
        return
    blip_fill = run._r.findall(".//" + qn("pic:blipFill"))[-1]
    rect = OxmlElement("a:srcRect")
    for nama, nilai in zip(("l", "t", "r", "b"), potongan):
        if nilai:
            rect.set(nama, str(nilai))
    blip_fill.find(qn("a:blip")).addnext(rect)


def _tabel_lembar(doc, isi_lembar, area_tinggi_cm):
    n = len(isi_lembar)
    # Kotak dibagi rata, tetapi tidak pernah lebih pendek dari kebutuhan foto 10 cm (foto sendirian selalu muat)
    kotak_cm = max(tinggi_kotak_cm(n, area_tinggi_cm), max(tinggi_perlu_cm(f) for f in isi_lembar))
    lebar_tabel = Cm(lebar_kotak_cm())

    tabel = doc.add_table(rows=0, cols=1)
    tabel.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabel.autofit = False
    tabel.columns[0].width = lebar_tabel
    for k, foto in enumerate(isi_lembar):
        if k:   # jeda antar kotak, tanpa garis
            jeda = tabel.add_row()
            _baris_tetap(jeda, JEDA_CM)
            sel = jeda.cells[0]
            sel.width = lebar_tabel
            _batas_sel(sel, None)
            _rapat(sel.paragraphs[0], 1).paragraph_format.line_spacing = Pt(1)

        baris = tabel.add_row()
        _baris_tetap(baris, kotak_cm)
        sel = baris.cells[0]
        sel.width = lebar_tabel
        sel.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        _batas_sel(sel, GARIS_KOTAK)
        _margin_sel(sel, MARGIN_SEL_CM)

        keterangan, sumber = (foto.get("keterangan") or "").strip(), (foto.get("sumber") or "").strip()
        lebar, tinggi = FOTO_LEBAR_CM, FOTO_TINGGI_CM
        # Paragraf pertama sel (1 pt): tempat "Page break before" untuk kotak pertama di lembar.
        # Lembar selalu mulai di halaman baru lewat opsi ini, BUKAN page break manual di paragraf
        # terpisah (di Word, paragraf itu bisa terdorong ke halaman berikutnya → halaman kosong).
        p_awal = _rapat(sel.paragraphs[0], 1)
        p_awal.paragraph_format.line_spacing = Pt(1)
        if k == 0:
            p_awal.paragraph_format.page_break_before = True

        # Garis potong kedua: tabel 1x1 bergaris putus-putus di sekeliling foto, berjarak 0,4 cm dari tepinya
        lebar_dalam = Cm(lebar + 2 * JARAK_POTONG_DALAM_CM + 0.05)
        dalam = sel.add_table(rows=1, cols=1)          # python-docx menambah paragraf kosong setelahnya
        dalam.alignment = WD_TABLE_ALIGNMENT.CENTER
        dalam.autofit = False
        dalam.columns[0].width = lebar_dalam
        dalam.rows[0]._tr.get_or_add_trPr().insert(0, OxmlElement("w:cantSplit"))
        sel_dalam = dalam.cell(0, 0)
        sel_dalam.width = lebar_dalam
        _batas_sel(sel_dalam, GARIS_POTONG)
        _margin_sel(sel_dalam, JARAK_POTONG_DALAM_CM)
        p_foto = _rapat(sel_dalam.paragraphs[0])
        run = p_foto.add_run()
        run.add_picture(str(foto["jalur"]), width=Cm(lebar), height=Cm(tinggi))
        _pasang_potongan(run, potongan_isi(foto["lebar"], foto["tinggi"]))

        p_sesudah = sel.paragraphs[-1]                 # paragraf setelah tabel dalam (wajib ada di Word)
        if keterangan:
            p = _rapat(p_sesudah, UKURAN_KETERANGAN)
            p.paragraph_format.space_before = Pt(4)
            p.add_run(keterangan).font.size = Pt(UKURAN_KETERANGAN)
        else:
            _rapat(p_sesudah, 1).paragraph_format.line_spacing = Pt(1)
        if sumber:
            p = _rapat(sel.add_paragraph(), UKURAN_SUMBER)
            p.add_run(f"Sumber: {sumber}").font.size = Pt(UKURAN_SUMBER)
    return tabel


# ---------- Dokumen ----------
def _paragraf_berukuran(doc, teks, gaya, ukuran_pt):
    """Paragraf bergaya `gaya` dengan ukuran huruf di run DAN tanda paragraf (seperti dokumen yang disetujui)."""
    p = doc.add_paragraph(style=gaya)
    p.add_run(teks).font.size = Pt(ukuran_pt)
    rpr = OxmlElement("w:rPr")
    for tag in ("w:sz", "w:szCs"):
        el = OxmlElement(tag)
        el.set(qn("w:val"), str(int(ukuran_pt * 2)))
        rpr.append(el)
    p._p.get_or_add_pPr().append(rpr)
    return p


def buat_dokumen(liputan, foto, tujuan):
    """Tulis Word ke `tujuan`. liputan: dict (judul, isi, foto_per_lembar); foto: list dict
    (jalur, lebar, tinggi, keterangan, sumber, lembar_baru) urut. Mengembalikan info ringkas."""
    doc, sementara = buka_templat()
    seksi = doc.sections[0]
    area_tinggi_cm = Emu(seksi.page_height - seksi.top_margin - seksi.bottom_margin).cm

    _paragraf_berukuran(doc, liputan["judul"], "Title", UKURAN_JUDUL_PT)
    doc.add_paragraph("", style="Normal")   # satu baris kosong ("enter") antara judul dan isi
    p_tempat = doc.add_paragraph(style="Normal")   # "Medan (\t\t\t)" seperti dokumen yang disetujui
    p_tempat.add_run(BARIS_TEMPAT)
    for teks in paragraf_berita(liputan.get("isi", "")):
        _paragraf_berukuran(doc, teks, "Normal", UKURAN_ISI_PT)

    lembar = bagi_lembar(foto, liputan.get("foto_per_lembar", 2), area_tinggi_cm)
    for ke, isi_lembar in enumerate(lembar):
        if ke:
            _paragraf_kecil(doc)   # pemisah 1 pt agar dua tabel tidak menyatu (tanpa page break)
        _tabel_lembar(doc, isi_lembar, area_tinggi_cm)
    if lembar:
        _paragraf_kecil(doc)   # Word mewajibkan paragraf setelah tabel terakhir

    Path(tujuan).parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(tujuan))
    return {"lembar": len(lembar), "templat_sementara": sementara}
