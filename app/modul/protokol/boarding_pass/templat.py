"""Membuat templat surat "Penggantian Boarding Pass" (app/templat_docx/boarding_pass.docx). Logika murni tanpa Flask.

Asal: contoh surat kantor "Surat_Pengganti_Boarding_Pass_F4.docx" (versi A4 identik, hanya tinggi halaman yang beda;
ukuran kertas diatur saat surat dibuat, lihat dokumen.UKURAN). Semua isi contoh dipertahankan sebagai templat
(kop, perihal, tujuan, paragraf, penandatangan); hanya bagian yang diisi pengguna yang diganti penanda:

  "Medan, 25 Agustus 2025"  -> "Medan, {tanggal_surat}"
  "Nomor<tab>: 900/1172"     -> "Nomor<tab>: {nomor}"
  baris setelah "Kepada Yth:" -> "{kepada}" (tujuan surat, mis. "General Manager PT. Garuda Indonesia")
  "... menggunakan Maskapai Garuda Indonesia, dengan rincian ..." -> "Maskapai {maskapai}, dengan rincian"
  baris data tabel           -> SATU baris {no} {nama_pejabat} {tanggal_terbang} {rute} {kelas} {tiket}
                                (cantSplit; baris judul diberi tblHeader agar berulang di halaman berikut)
  blok tanda tangan         -> tabel 1 sel tanpa garis, baris cantSplit (tidak terpecah ke dua halaman)

Dijalankan sekali dari terminal (hasilnya di-commit, ikut Cadangan seperti templat lain):

    python -m app.modul.protokol.boarding_pass.templat "Surat_Pengganti_Boarding_Pass_F4.docx"
"""
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PENANDA_BARIS = ("{no}", "{nama_pejabat}", "{tanggal_terbang}", "{rute}", "{kelas}", "{tiket}")


class GalatContoh(Exception):
    """Contoh surat tidak sesuai bentuk yang dikenal."""


def w(tag):
    return f"{{{W}}}{tag}"


def _teks(el):
    return "".join(t.text or "" for t in el.iter(w("t")))


def _set_teks_paragraf(p, teks):
    """Teks paragraf = `teks` di run pertama; run lain dikosongkan (format run pertama dipakai)."""
    daftar_t = list(p.iter(w("t")))
    daftar_t[0].text = teks
    daftar_t[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    for t in daftar_t[1:]:
        t.text = ""


def _pastikan_trpr(tr, *tag):
    trpr = tr.find(w("trPr"))
    if trpr is None:
        trpr = etree.Element(w("trPr"))
        tblprex = tr.find(w("tblPrEx"))
        (tblprex.addnext if tblprex is not None else lambda e: tr.insert(0, e))(trpr)
    for nama in tag:
        if trpr.find(w(nama)) is None:
            trpr.append(etree.Element(w(nama)))


def _satukan_tanda_tangan(body):
    """Blok tanda tangan ("a.n. ..." s.d. paragraf terakhir) dipindah ke tabel 1 sel tanpa garis dengan baris
    cantSplit, agar tidak terpecah ke dua halaman (mis. NIP sendirian di halaman berikut saat tabel panjang).
    keepNext tidak dipakai: LibreOffice tidak selalu menghormatinya, cantSplit dihormati Word & LibreOffice.
    Sel selebar area tulis dengan margin sel 0, jadi inden paragraf (posisi blok) tetap sama."""
    anak = list(body)
    sect = anak[-1] if anak and anak[-1].tag == w("sectPr") else None
    awal = next((i for i, el in enumerate(anak) if el.tag == w("p") and re.match(r"^\s*a\.n\.", _teks(el))), None)
    if awal is None or sect is None:
        return
    pg, mar = sect.find(w("pgSz")), sect.find(w("pgMar"))
    lebar = int(pg.get(w("w"))) - int(mar.get(w("left"))) - int(mar.get(w("right")))
    tanpa_garis = "".join(f'<w:{s} w:val="nil"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    tbl = etree.fromstring(
        f'<w:tbl xmlns:w="{W}"><w:tblPr><w:tblW w:w="{lebar}" w:type="dxa"/><w:tblBorders>{tanpa_garis}</w:tblBorders>'
        '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="0" w:type="dxa"/>'
        '<w:bottom w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar></w:tblPr>'
        f'<w:tblGrid><w:gridCol w:w="{lebar}"/></w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr>'
        f'<w:tc><w:tcPr><w:tcW w:w="{lebar}" w:type="dxa"/></w:tcPr></w:tc></w:tr></w:tbl>')
    sel = tbl.find(f"{w('tr')}/{w('tc')}")
    anak[awal].addprevious(tbl)
    for el in anak[awal:-1]:
        sel.append(el)
    # Badan dokumen Word harus diakhiri paragraf (bukan tabel): paragraf penutup 1 pt
    tbl.addnext(etree.fromstring(f'<w:p xmlns:w="{W}"><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" '
                                 'w:lineRule="exact"/><w:rPr><w:sz w:val="2"/></w:rPr></w:pPr></w:p>'))


POLA_MASKAPAI = re.compile(r"Maskapai\s+(.+?)(?=,\s*dengan rincian)")


def ganti_maskapai(p):
    """Nama maskapai di kalimat pembuka -> "{maskapai}". Teks bisa terpecah di beberapa run: penanda ditaruh di run
    tempat nama maskapai dimulai, sisa hurufnya dibuang dari run berikutnya (format run pertama dipakai).
    Mengembalikan True bila diganti."""
    daftar_t = list(p.iter(w("t")))
    teks = "".join(t.text or "" for t in daftar_t)
    cocok = POLA_MASKAPAI.search(teks)
    if not cocok or cocok.group(1) == "{maskapai}":
        return False
    awal, akhir = cocok.span(1)
    posisi = 0
    for t in daftar_t:
        isi = t.text or ""
        a, b = posisi, posisi + len(isi)
        posisi = b
        if b <= awal or a >= akhir:
            continue
        kiri = isi[:max(awal - a, 0)]
        kanan = isi[max(akhir - a, 0):] if akhir < b else ""
        t.text = kiri + ("{maskapai}" if a <= awal < b else "") + kanan
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return True


def pasang_maskapai(xml: bytes) -> bytes:
    """Ganti nama maskapai di document.xml templat yang SUDAH ada (dipakai sekali saat {maskapai} ditambahkan)."""
    akar = etree.fromstring(xml)
    if not any(ganti_maskapai(p) for p in akar.iter(w("p"))):
        raise GalatContoh("Kalimat \"Maskapai ..., dengan rincian\" tidak ditemukan.")
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def _isi_document(xml: bytes) -> bytes:
    akar = etree.fromstring(xml)
    body = akar.find(w("body"))
    tanggal = nomor = tabel = kepada = maskapai = False
    sebelumnya = ""
    for el in body:
        if el.tag == w("p"):
            teks = _teks(el)
            if not kepada and re.match(r"^\s*Kepada\s+Yth", sebelumnya) and teks.strip():
                _set_teks_paragraf(el, "{kepada}")
                kepada = True
            elif not tanggal and re.match(r"^\s*Medan,\s*\d", teks):
                _set_teks_paragraf(el, "Medan, {tanggal_surat}")
                tanggal = True
            elif not maskapai and ganti_maskapai(el):
                maskapai = True
            elif not nomor and re.match(r"^\s*Nomor\s*\t", teks):
                runs = [r for r in el.iter(w("r")) if r.find(w("t")) is not None]
                runs[-1].find(w("t")).text = "{nomor}"
                nomor = True
            if teks.strip():
                sebelumnya = teks
        elif el.tag == w("tbl") and "Nama Pejabat" in _teks(el):
            baris = el.findall(w("tr"))
            if len(baris) < 2:
                raise GalatContoh("Tabel penerbangan pada contoh harus punya baris data.")
            _pastikan_trpr(baris[0], "cantSplit", "tblHeader")
            sel = baris[1].findall(w("tc"))
            if len(sel) != len(PENANDA_BARIS):
                raise GalatContoh(f"Tabel penerbangan harus {len(PENANDA_BARIS)} kolom.")
            for tc, penanda in zip(sel, PENANDA_BARIS):
                paragraf = tc.findall(w("p"))
                _set_teks_paragraf(paragraf[0], penanda)
                for p in paragraf[1:]:
                    tc.remove(p)
            _pastikan_trpr(baris[1], "cantSplit")
            for tr in baris[2:]:
                el.remove(tr)
            tabel = True
    _satukan_tanda_tangan(body)
    if not (tanggal and nomor and tabel and kepada and maskapai):
        raise GalatContoh("Contoh surat harus memuat baris \"Medan, <tanggal>\", \"Nomor<tab>: ...\", tujuan di bawah "
                          "\"Kepada Yth:\", kalimat \"Maskapai ..., dengan rincian\", dan tabel \"Nama Pejabat\".")
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def _kosongkan_penulis(xml: bytes) -> bytes:
    """Metadata penulis/waktu contoh dikosongkan."""
    teks = xml.decode("utf-8")
    for tag in ("dc:creator", "cp:lastModifiedBy"):
        teks = re.sub(rf"<{tag}>.*?</{tag}>", f"<{tag}></{tag}>", teks)
    return teks.encode("utf-8")


def buat_templat(contoh, tujuan):
    contoh, tujuan = Path(contoh), Path(tujuan)
    with zipfile.ZipFile(contoh) as zin:
        sementara = tujuan.with_name(tujuan.name + ".sementara")
        with zipfile.ZipFile(sementara, "w") as zout:
            for info in zin.infolist():
                data = zin.read(info.filename)
                if info.filename == "word/document.xml":
                    data = _isi_document(data)
                elif info.filename == "docProps/core.xml":
                    data = _kosongkan_penulis(data)
                zout.writestr(info, data, compress_type=info.compress_type)
    sementara.replace(tujuan)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Pemakaian: python -m app.modul.protokol.boarding_pass.templat <contoh surat .docx>")
    tujuan = Path(__file__).resolve().parents[3] / "templat_docx" / "boarding_pass.docx"
    buat_templat(sys.argv[1], tujuan)
    print(f"Templat dibuat: {tujuan}")
