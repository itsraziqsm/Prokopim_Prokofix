"""Pembuatan Word liputan: BERITA lalu LEMBAR FOTO (murni Python + python-docx, tanpa Flask).

Templat: app/templat_docx/berita.docx (dari dokumen kantor "13 Oktober Wali - Zoom Meeting.docx").
Isi templat dihapus kecuali sectPr akhir (ukuran F4 & margin tetap), gambar contohnya dibuang beserta
relasinya, lalu diisi ulang memakai gaya "Title" dan "Normal" milik templat.

FORMAT PENULISAN (acuan: dokumen yang disetujui "29 Oktober Wali - Resepsi Audiensi.docx"; berisi berita asli,
tidak di-commit): judul gaya Title 20 pt, satu paragraf kosong, baris "Medan (<tab><tab><tab>)" (gaya Normal,
diisi manual), lalu isi berita gaya Normal 14 pt. Ukuran huruf ditulis di run agar sama dengan templat apa pun.

LEMBAR FOTO (bagian/section Word sendiri, mulai halaman baru): foto SERAGAM 14,25 x 9,5 cm (rasio 3:2), maks. 3 per
halaman F4, disusun atas-bawah dalam tabel 1 kolom berjarak 0,5 cm; garis POTONG
putus-putus tepat di tepi tiap foto. Tanpa kotak garis lurus dan tanpa
keterangan/sumber (keduanya tetap tersimpan di aplikasi). Margin atas/bawah bagian foto 1 cm (area 31 cm), jarak
antar foto 0,5 cm (JEDA_FOTO_CM), sisa ±1,2 cm. Foto yang proporsinya bukan 3:2 dipotong di tengah agar penuh (seperti object-fit: cover)
lewat a:srcRect — berkas foto tidak diubah, potongan masih bisa digeser di Word (Format Gambar > Pangkas).

FOTO DI WORD DIKECILKAN SEUKURAN CETAK (foto_untuk_word): bagian yang tampil dibuat ±SISI_WORD_PX 1200 px lebar
(±210 dpi pada 14,25 cm), JPEG kualitas KUALITAS_WORD 80, di memori. Foto asli di folder foto/ TIDAK diubah. Hasil
yang tidak lebih kecil, atau foto yang gagal dibaca, -> foto asli dipakai apa adanya. Rasio tetap, jadi a:srcRect
(persentase) tetap tepat.

>>> TEMPLAT SEMENTARA <<<
Bila berkas templat belum ada di repo, templat_sementara() membuat dokumen dengan spesifikasi yang sama
(F4 11907x18711 twip, margin 1440, Title Segoe UI 18 pt tebal rata tengah, Normal Calibri 16 pt warna
0C1014, jarak setelah 8 pt, spasi 1,08). Ganti dengan berkas asli begitu tersedia.
"""
import io
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor, Twips
from PIL import Image, UnidentifiedImageError

from ... import progres
from .foto import _ke_rgb

from .teks import paragraf_berita

JALUR_TEMPLAT = Path(__file__).resolve().parents[2] / "templat_docx" / "berita.docx"

FOTO_PER_LEMBAR_MAKS = 3      # 3 x 9,6 + 2 x 0,5 = 29,8 cm, area bagian foto 33 - 2 x 1 = 31 cm (sisa ±1,2 cm)
FOTO_LEBAR_CM, FOTO_TINGGI_CM = 14.25, 9.5   # ukuran foto seragam di Word (rasio 3:2)
MARGIN_FOTO_CM = 1.0          # margin atas & bawah bagian lembar foto (kiri/kanan sama dengan berita)
JEDA_FOTO_CM = 0.5            # jarak kosong antar foto (tiap foto punya garis potong sendiri)
UKURAN_JUDUL_PT, UKURAN_ISI_PT = 20, 14      # sesuai dokumen berita yang disetujui
BARIS_TEMPAT = "Medan (\t\t\t)"           # baris tempat/sumber berita, diisi manual di Word
LONGGAR_CM = 0.1              # sel 1 mm lebih besar dari foto: tebal garis tepi (1 pt x 2) mengurangi ruang isi;
                              # tanpa kelonggaran ini LibreOffice mengecilkan foto ±3% agar muat
SISI_WORD_PX = 1200           # lebar bagian foto yang TAMPIL di Word (14,25 cm -> ±210 dpi, tajam saat dicetak)
KUALITAS_WORD = 80            # kualitas JPEG foto di dalam Word
GARIS_POTONG = {"val": "dashed", "sz": "8", "space": "0", "color": "7F7F7F"}   # garis gunting di tepi foto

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


# ---------- Pembagian lembar ----------
def bagi_lembar(foto, per_lembar):
    """Bagi foto (urut) per lembar: maks. `per_lembar` (1-3) foto; foto bertanda lembar_baru memulai lembar baru."""
    try:
        per_lembar = int(per_lembar or FOTO_PER_LEMBAR_MAKS)
    except (TypeError, ValueError):
        per_lembar = FOTO_PER_LEMBAR_MAKS
    per_lembar = min(max(per_lembar, 1), FOTO_PER_LEMBAR_MAKS)
    lembar, kini = [], []
    for f in foto:
        if kini and (len(kini) >= per_lembar or f["lembar_baru"]):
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


def foto_untuk_word(jalur, rasio=FOTO_LEBAR_CM / FOTO_TINGGI_CM):
    """Foto yang dimasukkan ke Word: salinan JPEG seukuran cetak (BytesIO) bila lebih kecil dari aslinya,
    selain itu jalur asli (str). Skala dihitung dari bagian yang TAMPIL setelah dipotong ke rasio 3:2, agar foto
    panjang/tinggi tetap tajam. Berkas asli tidak pernah diubah."""
    jalur = Path(jalur)
    try:
        ukuran_asli = jalur.stat().st_size
        with Image.open(jalur) as gambar:
            gambar.seek(0)                            # GIF/WebP animasi: bingkai pertama
            lebar, tinggi = gambar.size
            tampil = min(lebar, tinggi * rasio)       # lebar bagian yang tampil di bingkai 3:2
            skala = min(1.0, SISI_WORD_PX / tampil) if tampil else 1.0
            kecil = _ke_rgb(gambar)
            if skala < 1.0:
                kecil = kecil.resize((max(1, round(lebar * skala)), max(1, round(tinggi * skala))),
                                     Image.Resampling.LANCZOS)
            hasil = io.BytesIO()
            kecil.save(hasil, "JPEG", quality=KUALITAS_WORD, optimize=True, progressive=False)
    except (OSError, UnidentifiedImageError, ValueError, Image.DecompressionBombError):
        return str(jalur)
    if hasil.tell() >= ukuran_asli:
        return str(jalur)
    hasil.seek(0)
    return hasil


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


def _tabel_tanpa_jarak(tabel, lebar):
    """Lebar tabel pasti + jarak sel bawaan (0,19 cm kiri/kanan dari gaya tabel) dinolkan di tingkat tabel,
    agar foto menempel tepat di garis potong."""
    tblpr = tabel._tbl.tblPr
    tblw = tblpr.find(qn("w:tblW"))
    tblw.set(qn("w:w"), str(int(lebar.twips)))
    tblw.set(qn("w:type"), "dxa")
    mar = OxmlElement("w:tblCellMar")
    for sisi in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{sisi}")
        el.set(qn("w:w"), "0")
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    # urutan skema tblPr: ... tblLayout, tblCellMar, tblLook
    tblpr.find(qn("w:tblLayout")).addnext(mar)


def _tabel_lembar(doc, isi_lembar, halaman_baru):
    """Satu lembar = tabel 1 kolom selebar foto; tiap foto = satu baris 14,25 x 9,5 cm (tinggi PASTI, tanpa
    margin sel, bergaris putus-putus); di antara dua foto ada baris jeda 0,5 cm tanpa garis."""
    lebar = Cm(FOTO_LEBAR_CM + LONGGAR_CM)
    tabel = doc.add_table(rows=0, cols=1)
    tabel.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabel.autofit = False
    tabel.columns[0].width = lebar
    _tabel_tanpa_jarak(tabel, lebar)
    for k, foto in enumerate(isi_lembar):
        if k:   # baris jeda tanpa garis di antara dua foto
            jeda = tabel.add_row()
            _baris_tetap(jeda, JEDA_FOTO_CM)
            sel_jeda = jeda.cells[0]
            sel_jeda.width = lebar
            _batas_sel(sel_jeda, None)
            _rapat(sel_jeda.paragraphs[0], 1).paragraph_format.line_spacing = Pt(1)
        baris = tabel.add_row()
        _baris_tetap(baris, FOTO_TINGGI_CM + LONGGAR_CM)
        sel = baris.cells[0]
        sel.width = lebar
        sel.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        _batas_sel(sel, GARIS_POTONG)
        _margin_sel(sel, 0)
        p = _rapat(sel.paragraphs[0], 1)
        # Lembar berikutnya mulai di halaman baru lewat "Page break before" di baris pertama tabel, BUKAN page
        # break manual di paragraf terpisah (di Word, paragraf itu bisa terdorong -> halaman kosong).
        if k == 0 and halaman_baru:
            p.paragraph_format.page_break_before = True
        run = p.add_run()
        run.font.size = Pt(1)   # tinggi baris = tinggi gambar (huruf 1 pt -> nyaris tanpa ruang di bawah gambar)
        run.add_picture(foto_untuk_word(foto["jalur"]), width=Cm(FOTO_LEBAR_CM), height=Cm(FOTO_TINGGI_CM))
        _pasang_potongan(run, potongan_isi(foto["lebar"], foto["tinggi"]))
        # Jarak teks di sekitar gambar = 0 (tanpa atribut ini LibreOffice memberi ±0,3 cm & menggeser foto)
        inline = run._r.findall(".//" + qn("wp:inline"))[-1]
        for sisi in ("distT", "distB", "distL", "distR"):
            inline.set(sisi, "0")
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
    (jalur, lebar, tinggi, lembar_baru) urut. Mengembalikan info ringkas."""
    doc, sementara = buka_templat()

    _paragraf_berukuran(doc, liputan["judul"], "Title", UKURAN_JUDUL_PT)
    doc.add_paragraph("", style="Normal")   # satu baris kosong ("enter") antara judul dan isi
    p_tempat = doc.add_paragraph(style="Normal")   # "Medan (\t\t\t)" seperti dokumen yang disetujui
    p_tempat.add_run(BARIS_TEMPAT)
    for teks in paragraf_berita(liputan.get("isi", "")):
        _paragraf_berukuran(doc, teks, "Normal", UKURAN_ISI_PT)

    progres.tahap("Memasang foto…" if foto else "Menyusun Word…", 88, len(foto))
    lembar = bagi_lembar(foto, liputan.get("foto_per_lembar", FOTO_PER_LEMBAR_MAKS))
    if lembar:
        # Bagian (section) baru di halaman baru dengan margin atas/bawah tipis khusus lembar foto
        seksi = doc.add_section(WD_SECTION.NEW_PAGE)
        seksi.top_margin = seksi.bottom_margin = Cm(MARGIN_FOTO_CM)
        seksi.header_distance = seksi.footer_distance = Cm(0.5)
    for ke, isi_lembar in enumerate(lembar):
        if ke:
            _paragraf_kecil(doc)   # pemisah 1 pt agar dua tabel tidak menyatu (tanpa page break)
        _tabel_lembar(doc, isi_lembar, halaman_baru=ke > 0)
        progres.maju(sum(len(isi) for isi in lembar[:ke + 1]))
    if lembar:
        _paragraf_kecil(doc)   # Word mewajibkan paragraf setelah tabel terakhir

    progres.tahap("Menyimpan…", 98)
    Path(tujuan).parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(tujuan))
    return {"lembar": len(lembar), "templat_sementara": sementara}
