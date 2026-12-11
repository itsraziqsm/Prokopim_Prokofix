"""Mengisi templat surat Penggantian Boarding Pass (app/templat_docx/boarding_pass.docx). Logika murni tanpa Flask.

Penanda: {tanggal_surat} {nomor} + baris tabel {no} {nama_pejabat} {tanggal_terbang} {rute} {kelas} {tiket}.
Memakai pembantu XML Buat SPT (penanda boleh terpecah run, "\\n" -> pindah baris). Baris tabel berpenanda
{nama_pejabat} digandakan per penerbangan. Ukuran kertas (A4/F4) diatur lewat w:pgSz. Hanya word/document.xml yang
diubah; entri ZIP lain (kop, gambar, gaya) disalin apa adanya.
"""
import copy
import zipfile
from pathlib import Path

from lxml import etree

from ...buat_spt.dokumen import GalatTemplat, buang_id_paragraf, ganti_penanda, teks_paragraf, w

__all__ = ["GalatTemplat", "UKURAN", "buat_word", "teks_dokumen"]
PENANDA_BARIS = "{nama_pejabat}"
# Ukuran kertas (twip, potret): templat A4 & F4 kantor identik kecuali tinggi halaman; margin tetap dari templat
UKURAN = {"f4": ("F4", 11906, 18709), "a4": ("A4", 11906, 16838)}


def _isi_tabel(body, baris_penerbangan):
    model = next((tr for tbl in body.iter(w("tbl")) for tr in tbl.findall(w("tr"))
                  if any(PENANDA_BARIS in teks_paragraf(p) for p in tr.iter(w("p")))), None)
    if model is None:
        raise GalatTemplat("Templat surat tidak memuat baris tabel berpenanda {nama_pejabat}.")
    for no, b in enumerate(baris_penerbangan, start=1):
        tr = copy.deepcopy(model)
        buang_id_paragraf(tr)
        nilai = {"no": f"{no}.", "nama_pejabat": b["nama"], "tanggal_terbang": b["tanggal_teks"],
                 "rute": b["rute"], "kelas": b["kelas"], "tiket": b["tiket"]}
        for p in tr.iter(w("p")):
            ganti_penanda(p, nilai)
        model.addprevious(tr)
    model.getparent().remove(model)


def _atur_ukuran(body, ukuran):
    _label, lebar, tinggi = UKURAN[ukuran]
    for pg in body.iter(w("pgSz")):
        pg.set(w("w"), str(lebar))
        pg.set(w("h"), str(tinggi))


def isi_dokumen(document_xml: bytes, nilai: dict, baris_penerbangan: list, ukuran="f4") -> bytes:
    akar = etree.fromstring(document_xml)
    body = akar.find(w("body"))
    if body is None:
        raise GalatTemplat("Templat surat rusak (tidak ada isi dokumen).")
    _atur_ukuran(body, ukuran)
    _isi_tabel(body, baris_penerbangan)
    for p in list(body.iter(w("p"))):
        ganti_penanda(p, nilai)
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def buat_word(templat, tujuan, nilai: dict, baris_penerbangan: list, ukuran="f4"):
    templat, tujuan = Path(templat), Path(tujuan)
    if not templat.is_file():
        raise GalatTemplat("Templat surat (app/templat_docx/boarding_pass.docx) tidak ditemukan.")
    try:
        with zipfile.ZipFile(templat) as zin:
            if "word/document.xml" not in zin.namelist():
                raise GalatTemplat("Templat surat rusak (word/document.xml tidak ada).")
            hasil = isi_dokumen(zin.read("word/document.xml"), nilai, baris_penerbangan, ukuran)
            sementara = tujuan.with_name(tujuan.name + ".sementara")
            with zipfile.ZipFile(sementara, "w") as zout:
                for info in zin.infolist():
                    data = hasil if info.filename == "word/document.xml" else zin.read(info.filename)
                    zout.writestr(info, data, compress_type=info.compress_type)
    except (zipfile.BadZipFile, etree.XMLSyntaxError) as e:
        raise GalatTemplat(f"Templat surat tidak dapat dibaca ({e.__class__.__name__}).")
    sementara.replace(tujuan)


def teks_dokumen(jalur):
    """Seluruh teks paragraf (termasuk tabel) — untuk uji."""
    with zipfile.ZipFile(jalur) as z:
        akar = etree.fromstring(z.read("word/document.xml"))
    return [teks_paragraf(p) for p in akar.iter(w("p"))]
