"""Membuat templat berpenanda app/templat_docx/spt.docx dari contoh SPT asli (dijalankan sekali, lewat terminal):

    python -m app.modul.buat_spt.templat "contoh SPT.docx"

Yang DIPERTAHANKAN dari contoh: paragraf pertama utuh (kop = logo + kotak teks + garis yang melayang di
dalamnya; header Word memang kosong), ukuran halaman 21 x 35 cm & margin (sectPr), judul, kalimat pembuka,
header tabel, "Untuk : 1. 2. 3.", "Ditetapkan : di Medan", garis di bawah "Pada Tanggal", dan ruang tanda tangan.
Yang DIGANTI penanda: nomor, kalimat kegiatan, tanggal penetapan, isi tabel (menjadi SATU baris contoh),
jabatan/nama/pangkat/NIP penandatangan.
Tata letak tabel panjang: baris header diulang di tiap halaman (w:tblHeader), baris tidak terpotong
(w:cantSplit), dan blok "Untuk ... NIP" tidak terpisah halaman (keepNext + keepLines).
"""
import copy
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

from .dokumen import (XML_SPACE, buang_id_paragraf, run_milik, teks_paragraf, w)

TUJUAN_BAWAAN = Path(__file__).resolve().parents[2] / "templat_docx" / "spt.docx"

KALIMAT = ("Sehubungan dengan Jadwal Kegiatan {sebutan} Tahun {tahun}, pada hari {hari_tanggal}, pukul {jam} "
           "dengan kegiatan {kegiatan}{di_tempat}, maka ditugaskan kepada nama-nama sebagai berikut :")


def _satu_run(p, teks, simpan_run=0):
    """Pertahankan `simpan_run` run pertama paragraf, ganti sisanya dengan SATU run berisi `teks`
    (format huruf mengikuti run pertama yang diganti)."""
    runs = run_milik(p)
    if not runs:
        raise ValueError("Paragraf tanpa teks: " + repr(teks))
    contoh = runs[min(simpan_run, len(runs) - 1)]
    rpr = contoh.find(w("rPr"))
    for r in runs[simpan_run:]:
        r.getparent().remove(r)
    r = etree.SubElement(p, w("r"))
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    t = etree.SubElement(r, w("t"))
    t.text = teks
    t.set(XML_SPACE, "preserve")


def _ppr(p):
    ppr = p.find(w("pPr"))
    if ppr is None:
        ppr = etree.Element(w("pPr"))
        p.insert(0, ppr)
    return ppr


def _tahan_bersama(p, dengan_berikut=True):
    """keepNext (menempel ke paragraf berikutnya) + keepLines (tidak dipecah). Diletakkan setelah pStyle."""
    ppr = _ppr(p)
    for tag in ("keepLines", "keepNext"):
        lama = ppr.find(w(tag))
        if lama is not None:
            ppr.remove(lama)
    posisi = 1 if ppr.find(w("pStyle")) is not None else 0
    ppr.insert(posisi, etree.Element(w("keepLines")))
    if dengan_berikut:
        ppr.insert(posisi, etree.Element(w("keepNext")))


def _trpr(tr, *tag_tag):
    trpr = tr.find(w("trPr"))
    if trpr is None:
        trpr = etree.Element(w("trPr"))
        posisi = 1 if tr.find(w("tblPrEx")) is not None else 0
        tr.insert(posisi, trpr)
    for anak in list(trpr):
        if etree.QName(anak).localname in ("trHeight",):
            trpr.remove(anak)
    for tag in tag_tag:
        if trpr.find(w(tag)) is None:
            trpr.append(etree.Element(w(tag)))


def _isi_sel(tc, daftar_teks, jc=None, after="100"):
    """Isi sel dengan paragraf-paragraf baru berformat paragraf pertama sel (spasi seragam)."""
    paragraf = tc.findall(w("p"))
    model = paragraf[0]
    rpr_teks = None
    for p in paragraf:
        for r in run_milik(p):
            if r.find(w("rPr")) is not None:
                rpr_teks = r.find(w("rPr"))
                break
        if rpr_teks is not None:
            break
    if rpr_teks is None:                      # sel kosong di contoh: pakai format tanda paragraf
        rpr_teks = model.find(f"{w('pPr')}/{w('rPr')}")
    for p in paragraf:
        tc.remove(p)
    for i, teks in enumerate(daftar_teks):
        p = etree.SubElement(tc, w("p"))
        ppr_model = model.find(w("pPr"))
        if ppr_model is not None:
            ppr = copy.deepcopy(ppr_model)
            p.append(ppr)
            spasi = ppr.find(w("spacing"))
            if spasi is not None:
                spasi.set(w("after"), "0" if i < len(daftar_teks) - 1 else after)
            if jc:
                lama = ppr.find(w("jc"))
                if lama is not None:
                    lama.set(w("val"), jc)
        r = etree.SubElement(p, w("r"))
        if rpr_teks is not None:
            r.append(copy.deepcopy(rpr_teks))
        t = etree.SubElement(r, w("t"))
        t.text = teks
        t.set(XML_SPACE, "preserve")


def ubah_dokumen(akar):
    body = akar.find(w("body"))
    anak = [e for e in body if e.tag in (w("p"), w("tbl"))]

    def cari(awalan):
        for e in anak:
            if e.tag == w("p") and teks_paragraf(e).strip().startswith(awalan):
                return e
        raise ValueError(f"Paragraf '{awalan}' tidak ditemukan di contoh SPT")

    # Nomor
    _satu_run(cari("NOMOR"), "NOMOR : {nomor}", simpan_run=0)
    # Kalimat pembuka
    _satu_run(cari("Sehubungan"), KALIMAT)
    # Tanggal penetapan: "Pada Tanggal" [tab] ":      " lalu tanggal
    _satu_run(cari("Pada Tanggal"), "{tanggal_penetapan}", simpan_run=2)

    # Penandatangan: jabatan (boleh beberapa baris -> pindah baris), nama, pangkat, NIP
    jabatan = cari("Kepala Bagian")
    _satu_run(jabatan, "{ttd_jabatan}")
    ind = _ppr(jabatan).find(w("ind"))
    if ind is not None:                       # semula left 4950 + firstLine 720: samakan menjadi 5670
        for atribut in list(ind.attrib):
            del ind.attrib[atribut]
        ind.set(w("left"), "5670")
    jc = _ppr(jabatan).find(w("jc"))
    if jc is not None:                        # rata kiri: rata kanan-kiri meregangkan baris yang dipisah w:br
        jc.set(w("val"), "left")
    hapus = []
    berikut = jabatan.getnext()
    while berikut is not None and berikut.tag == w("p") and teks_paragraf(berikut).strip():
        hapus.append(berikut)                 # baris jabatan ke-2 dan ke-3 di contoh
        berikut = berikut.getnext()
    for p in hapus:
        body.remove(p)
    nip = cari("NIP")
    pangkat = nip.getprevious()
    nama = pangkat.getprevious()
    _satu_run(nama, "{ttd_nama}")
    _satu_run(pangkat, "{ttd_pangkat}")
    _satu_run(nip, "NIP {ttd_nip}")

    # Blok "Untuk" s.d. NIP tidak boleh terpisah halaman
    untuk = cari("Untuk")
    p = untuk
    while p is not None and p is not nip:
        if p.tag == w("p"):
            _tahan_bersama(p)
        p = p.getnext()
    _tahan_bersama(nip, dengan_berikut=False)

    # Tabel petugas: header + satu baris contoh berpenanda
    tbl = next(e for e in anak if e.tag == w("tbl"))
    baris = tbl.findall(w("tr"))
    header, model = baris[0], baris[1]
    for tr in baris[2:]:
        tbl.remove(tr)
    _trpr(header, "cantSplit", "tblHeader")
    _trpr(model, "cantSplit")
    sel = model.findall(w("tc"))
    _isi_sel(sel[0], ["{no}"], jc="center")
    _isi_sel(sel[1], ["{nama}", "NIP {nip}"])
    _isi_sel(sel[2], ["{jabatan}"])
    _isi_sel(sel[3], ["{uraian}"])
    buang_id_paragraf(model)


def _kosongkan_penulis(xml):
    """Nama penulis/pengubah & tanggal cetak dokumen contoh tidak ikut ke setiap SPT."""
    for tag in (b"dc:creator", b"cp:lastModifiedBy", b"cp:lastPrinted"):
        xml = re.sub(rb"<" + tag + rb"(\s[^>]*)?>[^<]*</" + tag + rb">", b"", xml)
    return re.sub(rb"<cp:revision>\d+</cp:revision>", b"<cp:revision>1</cp:revision>", xml)


def buat_templat(contoh, tujuan=TUJUAN_BAWAAN):
    contoh, tujuan = Path(contoh), Path(tujuan)
    with zipfile.ZipFile(contoh) as zin:
        akar = etree.fromstring(zin.read("word/document.xml"))
        ubah_dokumen(akar)
        data_baru = etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)
        tujuan.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(tujuan, "w") as zout:
            for info in zin.infolist():
                data = data_baru if info.filename == "word/document.xml" else zin.read(info.filename)
                if info.filename == "docProps/core.xml":
                    data = _kosongkan_penulis(data)
                zout.writestr(info, data, compress_type=info.compress_type)
    return tujuan


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Pakai: python -m app.modul.buat_spt.templat <contoh SPT.docx> [tujuan.docx]")
        sys.exit(1)
    print("Templat ditulis ke", buat_templat(*sys.argv[1:3]))
