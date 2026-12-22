"""PDF foto timestamp (murni, pypdf + Pillow): 2 foto berdampingan per halaman A4 mendatar, urut seperti tabel.

Foto ditaruh UTUH di tengah kotaknya dengan proporsi asli (tidak dipotong, tidak digepengkan) agar tulisan tanggal/jam di
tepi foto tetap terbaca. PDF dibuat langsung tanpa Word/LibreOffice, jadi selalu tersedia. JPEG yang sudah kecil
disimpan apa adanya; yang besar diperkecil seukuran cetak.
"""
import io
from pathlib import Path

from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject, StreamObject

LEBAR, TINGGI = 841.89, 595.28      # A4 mendatar (poin)
MARGIN, JEDA = 36, 30
LEBAR_KOTAK = (LEBAR - 2 * MARGIN - JEDA) / 2
TINGGI_KOTAK = TINGGI - 2 * MARGIN
SISI_CETAK = 1600                   # ±220 dpi pada tinggi kotak
BATAS_LANGSUNG = 350 * 1024


def _jpeg(jalur):
    """(byte JPEG, lebar, tinggi, abu-abu?)."""
    data = Path(jalur).read_bytes()
    with Image.open(io.BytesIO(data)) as g:
        if g.format == "JPEG" and g.mode in ("RGB", "L") and len(data) <= BATAS_LANGSUNG:
            return data, g.width, g.height, g.mode == "L"
        if g.mode in ("RGBA", "LA", "P"):
            asal = g.convert("RGBA")
            rgb = Image.new("RGB", g.size, (255, 255, 255))
            rgb.paste(asal, mask=asal.getchannel("A"))
        else:
            rgb = g.convert("RGB")
    rgb.thumbnail((SISI_CETAK, SISI_CETAK), Image.Resampling.LANCZOS)
    keluar = io.BytesIO()
    rgb.save(keluar, "JPEG", quality=85, optimize=True)
    return keluar.getvalue(), rgb.width, rgb.height, False


def _objek_gambar(jalur):
    data, lebar, tinggi, abu = _jpeg(jalur)
    x = StreamObject()
    x._data = data
    x.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
              NameObject("/Width"): NumberObject(lebar), NameObject("/Height"): NumberObject(tinggi),
              NameObject("/ColorSpace"): NameObject("/DeviceGray" if abu else "/DeviceRGB"),
              NameObject("/BitsPerComponent"): NumberObject(8), NameObject("/Filter"): NameObject("/DCTDecode")})
    return x, lebar, tinggi


def kotak_foto(posisi, lebar, tinggi):
    """(x, y, lebar, tinggi) poin untuk foto ke-`posisi` (0 kiri, 1 kanan) di halaman."""
    skala = min(LEBAR_KOTAK / lebar, TINGGI_KOTAK / tinggi)
    lb, tg = lebar * skala, tinggi * skala
    return MARGIN + posisi * (LEBAR_KOTAK + JEDA) + (LEBAR_KOTAK - lb) / 2, (TINGGI - tg) / 2, lb, tg


def buat_pdf(daftar_jalur, tujuan, judul):
    penulis = PdfWriter()
    for i in range(0, len(daftar_jalur), 2):
        hal = penulis.add_blank_page(LEBAR, TINGGI)
        gambar, perintah = DictionaryObject(), []
        for posisi, jalur in enumerate(daftar_jalur[i:i + 2]):
            objek, lebar, tinggi = _objek_gambar(jalur)
            gambar[NameObject(f"/F{posisi}")] = penulis._add_object(objek)
            x, y, lb, tg = kotak_foto(posisi, lebar, tinggi)
            perintah.append(f"q {lb:.2f} 0 0 {tg:.2f} {x:.2f} {y:.2f} cm /F{posisi} Do Q")
        isi = DecodedStreamObject()
        isi.set_data("\n".join(perintah).encode("ascii"))
        hal[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): gambar})
        hal[NameObject("/Contents")] = penulis._add_object(isi)
    penulis.add_metadata({"/Title": judul})
    with open(tujuan, "wb") as f:
        penulis.write(f)
