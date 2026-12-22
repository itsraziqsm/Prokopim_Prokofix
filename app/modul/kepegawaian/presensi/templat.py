"""Membuat 3 templat berpenanda dari contoh paket presensi kantor (sekali saja, atau bila formatnya berganti):

    python -m app.modul.kepegawaian.presensi.templat "1. NOTA DINAS.docx" "2. Surat Pengantar.docx" "3. Surat Keterangan.docx"

Hasil di app/templat_docx/: presensi_nota.docx, presensi_pengantar.docx, presensi_keterangan.docx. Kop, kalimat, dan
gaya tetap dari contoh; periode, nomor, tanggal, dan penandatangan menjadi penanda. Tabel surat keterangan tinggal
judul kolom + SATU baris model (lebar kolom diatur ulang agar NIP dan tanggal muat satu baris). Contoh asli berisi
nama/NIP pegawai: JANGAN di-commit.
"""
import copy
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

from ...buat_spt.dokumen import W, XML_SPACE, run_milik, teks_paragraf, w
from ...buat_spt.templat import _kosongkan_penulis
from .teks import AWALAN_NOMOR

FOLDER = Path(__file__).resolve().parents[3] / "templat_docx"
NAMA_TEMPLAT = {"nota": "presensi_nota.docx", "pengantar": "presensi_pengantar.docx",
                "keterangan": "presensi_keterangan.docx"}
PERIODE = re.compile(r"(?<=Bulan )(?:Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|"
                     r"Desember)\s+20\d\d")
# SK Wali Kota tentang pengangkatan PPPK Paruh Waktu yang disebut di isi nota dinas (aturan terbaru; di contoh masih yang lama)
SK_PPPK = "800.1.13.2/1545.K tanggal 1 Oktober 2026"
POLA_SK = re.compile(r"(?<=nomor: )\S+\s+tanggal\s+\d{1,2}\s+[A-Z][a-z]+\s+20\d\d")
# Lebar kolom (twip; total = area tulis A4 margin 1,27 cm) & model baris: (penanda per paragraf, rata)
# Cukup juga untuk font pengganti selebar Arial bila Calibri/Carlito tidak ada di server (diuji)
KOLOM = ((480, ("{no}",), "center"), (2020, ("{nama}", "{nip}"), "left"), (1140, ("{pangkat}",), "center"),
         (1510, ("{jabatan}",), "center"), (2580, ("{hari_tanggal}",), "center"), (1300, ("{sesi}",), "center"),
         (1436, ("{alasan}",), "center"))
UKURAN_ISI = "19"        # setengah poin = 9,5 pt
MARGIN_SEL = 50


class GalatContoh(Exception):
    """Contoh tidak sesuai bentuk yang dikenal."""


def set_teks(p, teks):
    """Seluruh teks paragraf diganti `teks`; format diambil dari run pertama yang berteks."""
    runs = [r for r in run_milik(p) if r.find(w("t")) is not None]
    if runs:
        rpr = runs[0].find(w("rPr"))
    else:                                               # paragraf kosong: format dari tanda paragraf
        rpr = p.find(f"{w('pPr')}/{w('rPr')}")
    baru = etree.Element(w("r"))
    if rpr is not None:
        baru.append(etree.fromstring(etree.tostring(rpr)))
    t = etree.SubElement(baru, w("t"))
    t.text = teks
    t.set(XML_SPACE, "preserve")
    for anak in list(p):
        if anak.tag != w("pPr"):
            p.remove(anak)
    p.append(baru)


def ganti_rentang(p, awal, akhir, teks):
    """Karakter [awal, akhir) teks paragraf -> `teks`, walau terpecah di beberapa run (tab & format lain tetap)."""
    posisi, sudah = 0, False
    for r in run_milik(p):
        for t in r.findall(w("t")):
            isi = t.text or ""
            a, b = posisi, posisi + len(isi)
            posisi = b
            if b <= awal or a >= akhir:
                continue
            t.text = isi[:max(awal - a, 0)] + ("" if sudah else teks) + isi[max(akhir - a, 0):]
            t.set(XML_SPACE, "preserve")
            sudah = True


def _periode(body):
    n = 0
    for p in body.iter(w("p")):
        m = PERIODE.search(teks_paragraf(p))
        if m:
            ganti_rentang(p, *m.span(), "{periode}")
            n += 1
    return n


def _tambah_di_akhir(p, teks):
    """Sambung `teks` ke w:t terakhir paragraf (tab sebelum ":" tetap)."""
    t = [t for r in run_milik(p) for t in r.findall(w("t"))][-1]
    t.text = (t.text or "").rstrip() + teks
    t.set(XML_SPACE, "preserve")


def _tanda_tangan(body, sel_mulai):
    """Blok di sel terakhir dokumen: jabatan (dari paragraf berawalan "Kepala Bagian"), nama, pangkat, NIP -> penanda.
    Baris tabelnya cantSplit agar tidak terpecah dua halaman."""
    tbl = body.findall(w("tbl"))[-1]
    tr = tbl.findall(w("tr"))[-1]
    trpr = tr.find(w("trPr"))
    if trpr is None:
        trpr = etree.Element(w("trPr"))
        tr.insert(1 if tr.find(w("tblPrEx")) is not None else 0, trpr)
    if trpr.find(w("cantSplit")) is None:
        trpr.insert(0, etree.Element(w("cantSplit")))
    sel = tr.findall(w("tc"))[-1]
    daftar = sel.findall(w("p"))
    teks = [teks_paragraf(p).strip() for p in daftar]
    i_jab = next(i for i, t in enumerate(teks) if t.startswith("Kepala Bagian"))
    i_nip = next(i for i, t in enumerate(teks) if t.startswith("NIP"))
    i = i_jab + 1
    while teks[i]:                                       # sisa baris jabatan
        sel.remove(daftar[i])
        i += 1
    set_teks(daftar[i_jab], "{ttd_jabatan}")
    # Jabatan sejajar dengan nama (contoh memakai spasi & indentasi menjorok), rata kiri agar baris tidak meregang
    ppr_nama = daftar[i_nip - 2].find(w("pPr"))
    if ppr_nama is not None:
        jc = ppr_nama.find(w("jc"))
        if jc is not None:
            jc.set(w("val"), "left")
        lama = daftar[i_jab].find(w("pPr"))
        if lama is not None:
            daftar[i_jab].remove(lama)
        daftar[i_jab].insert(0, copy.deepcopy(ppr_nama))
    set_teks(daftar[i_nip - 2], "{ttd_nama}")
    set_teks(daftar[i_nip - 1], "{ttd_pangkat}")
    set_teks(daftar[i_nip], re.match(r"NIP\.?", teks[i_nip]).group() + " {ttd_nip}")
    if sel_mulai:
        set_teks(daftar[0], "Medan, {tanggal}")


def _nota(body):
    for tr in body.iter(w("tr")):
        sel = tr.findall(w("tc"))
        judul = "".join(teks_paragraf(p) for p in sel[0].findall(w("p"))).strip()
        if judul == "Tanggal":
            set_teks(sel[2].find(w("p")), "{tanggal}")
        elif judul == "Nomor":
            _tambah_di_akhir(sel[2].find(w("p")), "{nomor}")
    cocok = [(p, m) for p in body.iter(w("p")) if (m := POLA_SK.search(teks_paragraf(p)))]
    if len(cocok) != 1:
        raise GalatContoh("Nomor SK pengangkatan PPPK Paruh Waktu tidak ditemukan di isi nota dinas.")
    ganti_rentang(cocok[0][0], *cocok[0][1].span(), SK_PPPK)
    _tanda_tangan(body, False)


def _pengantar(body):
    for p in body.findall(w("p")):
        teks = teks_paragraf(p)
        if teks.startswith("Medan,"):
            set_teks(p, "Medan, {tanggal}")
        elif teks.startswith("Nomor"):
            _tambah_di_akhir(p, ("" if AWALAN_NOMOR["pengantar"] in teks else " " + AWALAN_NOMOR["pengantar"]) + "{nomor}")
    _tanda_tangan(body, False)


def _keterangan(body):
    for p in body.findall(w("p")):
        if teks_paragraf(p).startswith("Lampiran"):
            _tambah_di_akhir(p, "{nomor}")
        elif "Demikian" in teks_paragraf(p):             # kalimat penutup ikut blok tanda tangan
            p.find(w("pPr")).insert(0, etree.Element(w("keepNext")))
            berikut = p.getnext()
            while berikut is not None and berikut.tag == w("p"):
                ppr = berikut.find(w("pPr"))
                if ppr is not None:
                    ppr.insert(0, etree.Element(w("keepNext")))
                berikut = berikut.getnext()
    tbl = body.find(w("tbl"))
    baris = tbl.findall(w("tr"))
    if len(baris) < 2 or len(baris[0].findall(w("tc"))) != len(KOLOM):
        raise GalatContoh(f"Tabel surat keterangan harus {len(KOLOM)} kolom dengan baris data.")
    for tr in baris[2:]:
        tbl.remove(tr)
    # Lebar tetap, tanpa indentasi, margin sel tipis: NIP 18 digit dan "Rabu / 09 September 2026" muat satu baris
    tblpr = tbl.find(w("tblPr"))
    tblpr.find(w("tblW")).set(w("w"), str(sum(k[0] for k in KOLOM)))
    for tag in ("tblInd", "tblLayout", "tblCellMar"):
        for el in tblpr.findall(w(tag)):
            tblpr.remove(el)
    look = tblpr.find(w("tblLook"))
    for x in ('<w:tblInd w:w="0" w:type="dxa"/>', '<w:tblLayout w:type="fixed"/>',
              f'<w:tblCellMar><w:left w:w="{MARGIN_SEL}" w:type="dxa"/><w:right w:w="{MARGIN_SEL}" w:type="dxa"/></w:tblCellMar>'):
        look.addprevious(etree.fromstring(f'<x xmlns:w="{W}">{x}</x>')[0])
    grid = tbl.find(w("tblGrid"))
    for g, (lebar, _t, _r) in zip(grid.findall(w("gridCol")), KOLOM):
        g.set(w("w"), str(lebar))
    # Judul kolom: berulang di tiap halaman
    trpr = baris[0].find(w("trPr"))
    trpr.insert(0, etree.Element(w("cantSplit")))
    trpr.find(w("trHeight")).set(w("val"), "860")
    trpr.append(etree.Element(w("tblHeader")))
    for tc, (lebar, _t, _r) in zip(baris[0].findall(w("tc")), KOLOM):
        tc.find(f"{w('tcPr')}/{w('tcW')}").set(w("w"), str(lebar))
        for el in (*tc.iter(w("sz")), *tc.iter(w("szCs"))):        # sama dengan isi, agar "PANGKAT/" tidak patah
            el.set(w("val"), UKURAN_ISI)
    # Baris model ditulis ulang: satu paragraf per penanda, satu tanggal = satu baris
    garis = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="auto"/>' for s in ("top", "left", "bottom", "right"))
    sel = "".join(
        f'<w:tc><w:tcPr><w:tcW w:w="{lebar}" w:type="dxa"/><w:tcBorders>{garis}</w:tcBorders><w:vAlign w:val="center"/></w:tcPr>'
        + "".join(f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="{rata}"/>'
                  f'</w:pPr><w:r><w:rPr><w:color w:val="000000"/><w:sz w:val="{UKURAN_ISI}"/><w:szCs w:val="{UKURAN_ISI}"/>'
                  f'</w:rPr><w:t>{t}</w:t></w:r></w:p>' for t in penanda) + "</w:tc>"
        for lebar, penanda, rata in KOLOM)
    model = etree.fromstring(f'<w:tr xmlns:w="{W}"><w:trPr><w:cantSplit/><w:trHeight w:val="340"/></w:trPr>{sel}</w:tr>')
    tbl.replace(baris[1], model)
    _tanda_tangan(body, True)


_UBAH = {"nota": (_nota, 2), "pengantar": (_pengantar, 1), "keterangan": (_keterangan, 1)}


def isi_document(xml, jenis):
    akar = etree.fromstring(xml)
    body = akar.find(w("body"))
    fungsi, jumlah_periode = _UBAH[jenis]
    if _periode(body) != jumlah_periode:
        raise GalatContoh(f"Teks \"Bulan <bulan> <tahun>\" di contoh {jenis} tidak ditemukan sebanyak {jumlah_periode} kali.")
    fungsi(body)
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def buat_templat(contoh, jenis, tujuan):
    contoh, tujuan = Path(contoh), Path(tujuan)
    sementara = tujuan.with_name(tujuan.name + ".sementara")
    with zipfile.ZipFile(contoh) as zin, zipfile.ZipFile(sementara, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "word/document.xml":
                data = isi_document(data, jenis)
            elif info.filename == "docProps/core.xml":
                data = _kosongkan_penulis(data)
            zout.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    sementara.replace(tujuan)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Pemakaian: python -m app.modul.kepegawaian.presensi.templat <nota.docx> <pengantar.docx> <keterangan.docx>")
    for (jenis, nama), contoh in zip(NAMA_TEMPLAT.items(), sys.argv[1:]):
        buat_templat(contoh, jenis, FOLDER / nama)
        print(f"Templat dibuat: {FOLDER / nama}")
