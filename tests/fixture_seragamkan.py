"""Pembuat Word berita LAMA (gaya manual, berantakan) untuk uji Seragamkan Berkas."""
import io
import re
import zipfile

from docx import Document
from docx.shared import Cm, Pt

from tests.fixture_liputan import foto


def word_lama(judul="Wali Kota Hadiri Penutupan Festival", paragraf=None, jumlah_foto=3, keterangan=None,
              foto_di_tabel=False, baris_medan=True, dibuat=None):
    """Bytes .docx bergaya lama: judul Title, paragraf 17 pt, baris kosong, foto inline (opsional di tabel),
    teks keterangan setelah foto."""
    paragraf = paragraf if paragraf is not None else [
        "Festival ditutup meriah di Medan, Minggu (18/10/2026).",
        "Wali Kota memberi apresiasi kepada para peserta.",
    ]
    doc = Document()
    doc.add_paragraph(judul, style="Title")
    if baris_medan:
        doc.add_paragraph("Medan (\t\t\t)")
    for teks in paragraf:
        doc.add_paragraph().add_run(teks).font.size = Pt(17)
    doc.add_paragraph("")
    doc.add_paragraph("")
    for i in range(jumlah_foto):
        data = io.BytesIO(foto(900 + i * 100, 600, "PNG" if i % 2 else "JPEG", warna=(20 * i, 80, 160)))
        if foto_di_tabel and i == jumlah_foto - 1:
            tabel = doc.add_table(rows=1, cols=1)
            tabel.cell(0, 0).paragraphs[0].add_run().add_picture(data, width=Cm(8))
        else:
            doc.add_paragraph().add_run().add_picture(data, width=Cm(10))
        if keterangan and i == 0:
            doc.add_paragraph(keterangan)
    keluar = io.BytesIO()
    doc.save(keluar)
    data = keluar.getvalue()
    if dibuat:
        data = _ganti_dibuat(data, dibuat)
    return data


def _ganti_dibuat(data, tahun):
    """Ganti tahun dcterms:created di docProps/core.xml."""
    asal = zipfile.ZipFile(io.BytesIO(data))
    keluar = io.BytesIO()
    with zipfile.ZipFile(keluar, "w", zipfile.ZIP_DEFLATED) as zf:
        for info in asal.infolist():
            isi = asal.read(info)
            if info.filename == "docProps/core.xml":
                isi = re.sub(rb"(<dcterms:created[^>]*>)\d{4}", rb"\g<1>" + str(tahun).encode(), isi)
            zf.writestr(info, isi)
    return keluar.getvalue()
