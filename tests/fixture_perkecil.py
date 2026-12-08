"""Berkas contoh untuk uji Perkecil Berkas, dibuat di kode (tanpa berkas biner di repo).

    foto_rgb(lebar, tinggi)   gambar "foto" (gradasi + derau, deterministik) — susah dikompres seperti foto asli
    jpg(), png(), png_transparan(), webp()
    pdf_scan()                scan tiruan: foto disimpan sebagai PDF lewat Image.save (JPEG q95, 2 halaman)
    pdf_teks()                PDF berisi teks saja (tanpa gambar) + bookmark & metadata
    pdf_terenkripsi(sandi)    PDF dengan kata sandi (RC4, tanpa paket tambahan)
    pdf_bertanda_tangan()     PDF dengan signature field /FT /Sig yang terisi (/V)
    docx_bergambar()          Word dengan foto di badan dokumen DAN di header, plus PNG transparan
"""
import io
import random

from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject,
                           TextStringObject)


def foto_rgb(lebar=1600, tinggi=1200, benih=1):
    """Gradasi warna + derau acak (deterministik). Derau membuat JPEG berkualitas tinggi berukuran besar."""
    acak = random.Random(benih)
    dasar = Image.linear_gradient("L").resize((lebar, tinggi))
    derau = Image.frombytes("L", (lebar, tinggi), acak.randbytes(lebar * tinggi)).point(lambda v: v // 6)
    r = Image.eval(dasar, lambda v: v)
    g = Image.blend(dasar.rotate(90, expand=False), derau, 0.25)
    b = Image.blend(dasar.transpose(Image.Transpose.FLIP_LEFT_RIGHT), derau, 0.35)
    gambar = Image.merge("RGB", (Image.blend(r, derau, 0.3), g, b))
    tulis = ImageDraw.Draw(gambar)
    for y in range(40, tinggi, 60):
        tulis.text((40, y), "Kegiatan Wali Kota - dokumentasi Prokopim", fill=(20, 20, 20))
    return gambar


def _ke_bytes(gambar, fmt, **opsi):
    keluar = io.BytesIO()
    gambar.save(keluar, fmt, **opsi)
    return keluar.getvalue()


def jpg(lebar=2400, tinggi=1800, kualitas=95, exif_orientasi=None):
    gambar = foto_rgb(lebar, tinggi)
    opsi = {"quality": kualitas}
    if exif_orientasi:
        exif = Image.Exif()
        exif[0x0112] = exif_orientasi
        opsi["exif"] = exif.tobytes()
    return _ke_bytes(gambar, "JPEG", **opsi)


def png(lebar=1600, tinggi=1200):
    return _ke_bytes(foto_rgb(lebar, tinggi), "PNG")


def png_transparan(lebar=1600, tinggi=1200):
    gambar = foto_rgb(lebar, tinggi).convert("RGBA")
    topeng = Image.new("L", gambar.size, 255)
    ImageDraw.Draw(topeng).ellipse((0, 0, lebar // 2, tinggi // 2), fill=0)     # bagian transparan
    gambar.putalpha(topeng)
    return _ke_bytes(gambar, "PNG")


def webp(lebar=2400, tinggi=1800):
    return _ke_bytes(foto_rgb(lebar, tinggi), "WEBP", quality=95)


def pdf_scan(halaman=2, lebar=1654, tinggi=2339):
    """Scan tiruan A4 200 dpi: tiap halaman satu gambar JPEG q95 (persis seperti hasil aplikasi pemindai)."""
    gambar = [foto_rgb(lebar, tinggi, benih=i + 1) for i in range(halaman)]
    pdf = _ke_bytes(gambar[0], "PDF", resolution=200, quality=95, save_all=True, append_images=gambar[1:])
    # Tambah bookmark + metadata agar bisa diperiksa tetap ada setelah diperkecil
    penulis = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    penulis.add_outline_item("Halaman satu", 0)
    penulis.add_metadata({"/Title": "Scan SPT", "/Author": "Prokopim"})
    keluar = io.BytesIO()
    penulis.write(keluar)
    return keluar.getvalue()


def _halaman_teks(penulis, teks):
    halaman = penulis.add_blank_page(width=595, height=842)
    huruf = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                              NameObject("/BaseFont"): NameObject("/Helvetica")})
    halaman[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): penulis._add_object(huruf)})})
    isi = DecodedStreamObject()
    baris = "".join(f"BT /F1 11 Tf 50 {800 - i * 14} Td ({teks} {i}) Tj ET\n" for i in range(50))
    isi.set_data(baris.encode("latin-1"))
    halaman[NameObject("/Contents")] = penulis._add_object(isi)
    return halaman


def pdf_teks(halaman=3):
    """PDF teks tanpa gambar; content stream TIDAK dikompres (pengecil boleh mengompresnya)."""
    penulis = PdfWriter()
    for i in range(halaman):
        _halaman_teks(penulis, f"Laporan kegiatan halaman {i + 1} baris")
    penulis.add_outline_item("Bab 1", 0)
    penulis.add_metadata({"/Title": "Laporan teks"})
    keluar = io.BytesIO()
    penulis.write(keluar)
    return keluar.getvalue()


def pdf_terenkripsi(sandi="rahasia"):
    penulis = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf_teks(1))))
    penulis.encrypt(sandi, algorithm="RC4-128")
    keluar = io.BytesIO()
    penulis.write(keluar)
    return keluar.getvalue()


def pdf_bertanda_tangan():
    """Scan tiruan + signature field terisi (/FT /Sig dengan /V), seperti PDF yang sudah ditandatangani."""
    penulis = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf_scan(1))))
    nilai = penulis._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Sig"), NameObject("/Filter"): NameObject("/Adobe.PPKLite"),
        NameObject("/SubFilter"): NameObject("/adbe.pkcs7.detached"),
        NameObject("/Contents"): TextStringObject("0" * 64),
        NameObject("/ByteRange"): ArrayObject([NumberObject(0), NumberObject(0), NumberObject(0), NumberObject(0)])}))
    field = penulis._add_object(DictionaryObject({
        NameObject("/FT"): NameObject("/Sig"), NameObject("/T"): TextStringObject("TTE"),
        NameObject("/V"): nilai, NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
        NameObject("/Rect"): ArrayObject([NumberObject(0)] * 4)}))
    penulis.pages[0][NameObject("/Annots")] = ArrayObject([field])
    penulis._root_object[NameObject("/AcroForm")] = DictionaryObject({
        NameObject("/Fields"): ArrayObject([field]), NameObject("/SigFlags"): NumberObject(3)})
    keluar = io.BytesIO()
    penulis.write(keluar)
    return keluar.getvalue()


def docx_bergambar():
    """Word: foto JPG besar di badan + foto PNG (tanpa transparansi) di header + PNG transparan di badan."""
    from docx import Document
    from docx.shared import Cm

    dokumen = Document()
    dokumen.add_paragraph("Laporan kegiatan dengan foto.")
    dokumen.add_picture(io.BytesIO(jpg(2400, 1800)), width=Cm(12))
    dokumen.add_picture(io.BytesIO(png_transparan(800, 600)), width=Cm(6))
    kepala = dokumen.sections[0].header.paragraphs[0]
    kepala.add_run().add_picture(io.BytesIO(png(1600, 1200)), width=Cm(3))
    keluar = io.BytesIO()
    dokumen.save(keluar)
    return keluar.getvalue()
