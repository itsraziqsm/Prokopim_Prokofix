"""PDF foto timestamp (murni, pypdf + Pillow), urut seperti tabel; nama pegawai kecil tepat di bawah tiap fotonya.

Tata letak (TATA_LETAK): 9 foto (3 x 3) atau 4 foto (2 x 2) di A4 tegak, atau 2/3 berdampingan di A4 mendatar; margin 0,8 cm.

Foto ditaruh UTUH di tengah kotaknya dengan proporsi asli (tidak dipotong, tidak digepengkan) agar tulisan tanggal/jam di
tepi foto tetap terbaca. PDF dibuat langsung tanpa Word/LibreOffice, jadi selalu tersedia. JPEG yang sudah kecil
disimpan apa adanya; yang besar diperkecil seukuran cetak.
"""
import io
from pathlib import Path

from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject, StreamObject

A4 = (595.28, 841.89)               # poin
MARGIN = 0.8 / 2.54 * 72            # 0,8 cm
JEDA = 14                           # jarak antarkotak foto
TATA_LETAK = {2: (True, 2, 1), 3: (True, 3, 1), 4: (False, 2, 2), 9: (False, 3, 3)}       # foto per halaman: (mendatar?, kolom, baris)
PER_HALAMAN = 9
HURUF, HURUF_MIN = 9, 6             # ukuran nama (poin); nama panjang diperkecil dulu, baru dipotong
RUANG_NAMA = 14                     # tinggi yang disisihkan di bawah foto untuk nama
# Lebar huruf Helvetica (per 1000) untuk kode 32-126; huruf beraksen dianggap selebar huruf biasa (556)
LEBAR_HURUF = (278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, *[556] * 10, 278, 278, 584, 584,
               584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667,
               611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222,
               222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584)
SISI_CETAK = 1600                   # ±220 dpi pada tinggi kotak
BATAS_LANGSUNG = 350 * 1024


def ke_rgb(g):
    """Gambar Pillow -> RGB; bagian transparan menjadi putih."""
    if g.mode in ("RGBA", "LA", "P"):
        asal = g.convert("RGBA")
        rgb = Image.new("RGB", g.size, (255, 255, 255))
        rgb.paste(asal, mask=asal.getchannel("A"))
        return rgb
    return g.convert("RGB")


def _jpeg(jalur):
    """(byte JPEG, lebar, tinggi, abu-abu?)."""
    data = Path(jalur).read_bytes()
    with Image.open(io.BytesIO(data)) as g:
        if g.format == "JPEG" and g.mode in ("RGB", "L") and len(data) <= BATAS_LANGSUNG:
            return data, g.width, g.height, g.mode == "L"
        rgb = ke_rgb(g)
    rgb.thumbnail((SISI_CETAK, SISI_CETAK), Image.Resampling.LANCZOS)
    keluar = io.BytesIO()
    rgb.save(keluar, "JPEG", quality=85, optimize=True)
    return keluar.getvalue(), rgb.width, rgb.height, False


def _objek_jpeg(jalur):
    data, lebar, tinggi, abu = _jpeg(jalur)
    return objek_gambar(data, lebar, tinggi, "/DCTDecode", abu)


def objek_gambar(data, lebar, tinggi, saringan, abu=False):
    """(objek gambar PDF, lebar, tinggi) dari byte JPEG ("/DCTDecode") atau JPEG 2000 ("/JPXDecode")."""
    x = StreamObject()
    x._data = data
    x.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
              NameObject("/Width"): NumberObject(lebar), NameObject("/Height"): NumberObject(tinggi),
              NameObject("/ColorSpace"): NameObject("/DeviceGray" if abu else "/DeviceRGB"),
              NameObject("/BitsPerComponent"): NumberObject(8), NameObject("/Filter"): NameObject(saringan)})
    return x, lebar, tinggi


def ukuran_halaman(per_halaman):
    return A4[::-1] if TATA_LETAK[per_halaman][0] else A4


def _ukuran_kotak(per_halaman):
    _, kolom, baris = TATA_LETAK[per_halaman]
    lebar_hal, tinggi_hal = ukuran_halaman(per_halaman)
    return (lebar_hal - 2 * MARGIN - (kolom - 1) * JEDA) / kolom, (tinggi_hal - 2 * MARGIN - (baris - 1) * JEDA) / baris


def kotak_foto(posisi, lebar, tinggi, per_halaman=PER_HALAMAN):
    """(x, y, lebar, tinggi) poin untuk foto ke-`posisi` (kiri ke kanan, lalu ke bawah); foto + namanya di tengah kotak."""
    kolom, tinggi_hal = TATA_LETAK[per_halaman][1], ukuran_halaman(per_halaman)[1]
    lebar_kotak, tinggi_kotak = _ukuran_kotak(per_halaman)
    skala = min(lebar_kotak / lebar, (tinggi_kotak - RUANG_NAMA) / tinggi)
    lb, tg = lebar * skala, tinggi * skala
    x = MARGIN + posisi % kolom * (lebar_kotak + JEDA) + (lebar_kotak - lb) / 2
    dasar = tinggi_hal - MARGIN - posisi // kolom * (tinggi_kotak + JEDA) - tinggi_kotak
    return x, dasar + (tinggi_kotak - RUANG_NAMA - tg) / 2 + RUANG_NAMA, lb, tg


def lebar_teks(isi, ukuran):
    return sum(LEBAR_HURUF[b - 32] if 32 <= b <= 126 else 556 for b in isi) * ukuran / 1000


def _nama(nama, tengah, y, lebar):
    """Perintah PDF: nama rata tengah tepat di bawah foto; boleh lebih lebar dari foto sempit, tidak pernah melewati kotaknya."""
    isi = " ".join(nama.split()).encode("cp1252", "replace")
    ukuran = max(HURUF_MIN, min(HURUF, HURUF * lebar / max(lebar_teks(isi, HURUF), 1)))
    if lebar_teks(isi, ukuran) > lebar + 0.01:
        while isi and lebar_teks(isi + b"...", ukuran) > lebar:
            isi = isi[:-1]
        isi = isi.rstrip() + b"..."
    return (f"BT /H {ukuran:.2f} Tf {tengah - lebar_teks(isi, ukuran) / 2:.2f} {y - ukuran - 1.5:.2f} Td "
            f"<{isi.hex()}> Tj ET")


def buat_pdf(daftar_foto, tujuan, judul, per_halaman=PER_HALAMAN, objek=_objek_jpeg):
    """daftar_foto: [(sumber, nama pegawai)]; `objek` mengubah sumber (bawaan: jalur berkas) menjadi objek gambar PDF."""
    penulis = PdfWriter()
    huruf = penulis._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/Encoding"): NameObject("/WinAnsiEncoding")}))
    for i in range(0, len(daftar_foto), per_halaman):
        hal = penulis.add_blank_page(*ukuran_halaman(per_halaman))
        gambar, perintah = DictionaryObject(), []
        for posisi, (sumber, nama) in enumerate(daftar_foto[i:i + per_halaman]):
            foto, lebar, tinggi = objek(sumber)
            gambar[NameObject(f"/F{posisi}")] = penulis._add_object(foto)
            x, y, lb, tg = kotak_foto(posisi, lebar, tinggi, per_halaman)
            perintah += [f"q {lb:.2f} 0 0 {tg:.2f} {x:.2f} {y:.2f} cm /F{posisi} Do Q",
                         _nama(nama, x + lb / 2, y, _ukuran_kotak(per_halaman)[0])]
        isi = DecodedStreamObject()
        isi.set_data("\n".join(perintah).encode("ascii"))
        hal[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): gambar, NameObject("/Font"): DictionaryObject({NameObject("/H"): huruf})})
        hal[NameObject("/Contents")] = penulis._add_object(isi)
    penulis.add_metadata({"/Title": judul})
    penulis.write(tujuan)
