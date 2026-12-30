"""Impor Daftar petugas dari Excel (.xlsx) atau CSV — logika murni tanpa Flask.

TANPA paket tambahan: .xlsx = ZIP berisi XML, dibaca dengan zipfile + lxml (parser tanpa entitas/DTD/jaringan, sama
seperti Seragamkan Berkas). Hanya LEMBAR PERTAMA yang dibaca. Format .xls lama (biner) ditolak dengan saran Simpan
Sebagai .xlsx.

Baris judul kolom dicari di BARIS_JUDUL_MAKS baris pertama: baris pertama yang punya kolom Nama (atau "Nama/NIP")
DAN Jabatan. Judul dikenali longgar (huruf kecil, tanpa spasi/tanda baca): "Nama", "NIP", "Nama/NIP" (satu sel
"NAMA, GELAR / 1990...": NIP = deretan angka setelah "/" TERAKHIR; tanpa angka = nama saja), "Pangkat"/"Golongan"/
"Pangkat/ Gol. Ruang", "Jabatan", dan setiap kolom berisi "tugas" atau diawali "uraian" (urut kiri ke kanan). Di
dalam sel tugas, "/" MEMISAHKAN tugas ("Persiapan Lokasi Acara/Master Of Ceremony (MC)" = tugas 1 dan 2). Kolom
lain (mis. "No") diabaikan; baris tanpa nama DAN tanpa jabatan (judul bagian seperti "PROTOKOL", baris kosong)
dilewati tanpa catatan. Format acuan = daftar absensi Bagian Prokopim (berkas asli berisi nama/NIP, TIDAK di-commit).

NIP 18 digit yang diketik sebagai ANGKA di Excel sudah kehilangan digit terakhir di berkasnya (Excel hanya menyimpan
15 digit), jadi tidak bisa dipulihkan: NIP seperti itu DIKOSONGKAN + catatan per baris. templat_xlsx() membuat templat
yang kolom NIP-nya sudah berformat Teks.
"""
import csv
import io
import re
import zipfile
from decimal import Decimal, InvalidOperation
from xml.sax.saxutils import escape

from lxml import etree

BARIS_JUDUL_MAKS = 10           # baris judul kolom dicari di sini
BARIS_MAKS = 1000               # baris data per impor
MAKS_XML = 30 * 1024 * 1024     # satu bagian XML setelah dibuka (cegah bom ZIP)
MAKS_ENTRI = 2000               # entri di dalam .xlsx
EKSTENSI = (".xlsx", ".csv")
JUDUL_TEMPLAT = ("No", "Nama", "NIP", "Pangkat", "Jabatan", "Uraian Tugas 1", "Uraian Tugas 2")

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_NS_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, dtd_validation=False, load_dtd=False,
                          huge_tree=False, remove_comments=True)
_KOLOM = re.compile(r"^([A-Z]{1,3})")
_ANGKA_TAK_PRESISI = re.compile(r"^\d+(\.\d+)?E\+?\d+$", re.I)


class GalatImpor(ValueError):
    """Pesan aman untuk pengguna (berkas rusak, format tidak didukung, kolom tidak ditemukan)."""


# ---------- Membaca berkas -> daftar baris (daftar teks) ----------
def baca_tabel(data, nama_berkas):
    """Isi berkas (bytes) -> [[teks sel, ...], ...] dari lembar pertama. GalatImpor bila tidak bisa dibaca."""
    nama = (nama_berkas or "").lower()
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" or nama.endswith(".xls"):
        raise GalatImpor("Format Excel lama (.xls) belum didukung. Buka di Excel, lalu Simpan Sebagai .xlsx.")
    if nama.endswith(".csv"):
        return _baca_csv(data)
    if not nama.endswith(".xlsx"):
        raise GalatImpor("Pilih berkas Excel (.xlsx) atau CSV.")
    if data[:4] != b"PK\x03\x04":
        raise GalatImpor("Berkas bukan Excel .xlsx yang sah.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return _baca_xlsx(z)
    except GalatImpor:
        raise
    except (zipfile.BadZipFile, etree.XMLSyntaxError, KeyError, ValueError, OSError):
        raise GalatImpor("Berkas Excel rusak atau tidak bisa dibaca.") from None


def _xml(z, nama):
    info = z.getinfo(nama)
    if info.file_size > MAKS_XML:
        raise GalatImpor("Lembar Excel terlalu besar.")
    return etree.fromstring(z.read(info), _PARSER)


def _teks(el):
    """Semua <t> di dalam el (rich text), KECUALI teks fonetik <rPh>."""
    return "".join(t.text or "" for t in el.iter(_NS + "t") if t.getparent().tag != _NS + "rPh")


def _lembar_pertama(z):
    buku = _xml(z, "xl/workbook.xml")
    lembar = buku.find(f"{_NS}sheets/{_NS}sheet")
    if lembar is None:
        raise GalatImpor("Berkas Excel tidak berisi lembar kerja.")
    rid = lembar.get(_NS_R + "id")
    try:
        rels = _xml(z, "xl/_rels/workbook.xml.rels")
    except KeyError:
        return "xl/worksheets/sheet1.xml"
    for r in rels.iter(_NS_REL + "Relationship"):
        if r.get("Id") == rid:
            target = r.get("Target", "")
            return target.lstrip("/") if target.startswith("/") else "xl/" + target
    return "xl/worksheets/sheet1.xml"


def _indeks_kolom(ref):
    m = _KOLOM.match(ref or "")
    if not m:
        return None
    n = 0
    for huruf in m.group(1):
        n = n * 26 + ord(huruf) - 64
    return n - 1


def _angka(v):
    """Nilai sel angka -> teks. Bilangan bulat <= 15 digit ditulis utuh ("199001012015"); angka yang sudah tidak
    presisi (notasi E / > 15 digit) dikembalikan apa adanya agar bisa dikenali sebagai NIP rusak."""
    v = (v or "").strip()
    try:
        d = Decimal(v)
    except InvalidOperation:
        return v
    if d != d.to_integral_value():
        return format(d.normalize(), "f")
    bulat = str(int(d))
    if "e" in v.lower() and len(bulat.lstrip("-")) > 15:
        return v                                     # mis. 1.97508172005011E+17 (digit terakhir sudah hilang)
    return bulat


def _baca_xlsx(z):
    if len(z.infolist()) > MAKS_ENTRI:
        raise GalatImpor("Berkas Excel berisi terlalu banyak bagian.")
    bersama = []
    if "xl/sharedStrings.xml" in z.namelist():
        bersama = [_teks(si) for si in _xml(z, "xl/sharedStrings.xml").iter(_NS + "si")]
    lembar = _xml(z, _lembar_pertama(z))
    tabel = []
    for row in lembar.iter(_NS + "row"):
        baris, berikut = [], 0
        for c in row.iter(_NS + "c"):
            i = _indeks_kolom(c.get("r"))
            i = berikut if i is None else i
            berikut = i + 1
            if i >= 200:                             # kolom sejauh itu bukan data petugas
                continue
            jenis, v = c.get("t", "n"), c.find(_NS + "v")
            nilai = v.text if v is not None else ""
            if jenis == "s":
                nilai = bersama[int(nilai)] if nilai and int(nilai) < len(bersama) else ""
            elif jenis == "inlineStr":
                is_ = c.find(_NS + "is")
                nilai = _teks(is_) if is_ is not None else ""
            elif jenis == "b":
                nilai = "TRUE" if nilai == "1" else "FALSE"
            elif jenis == "e":
                nilai = ""
            elif jenis == "n":
                nilai = _angka(nilai)
            baris.extend([""] * (i + 1 - len(baris)))
            baris[i] = nilai or ""
        tabel.append(baris)
        if len(tabel) > BARIS_MAKS + BARIS_JUDUL_MAKS + 50:
            break
    return tabel


def _baca_csv(data):
    for kode in ("utf-8-sig", "cp1252"):
        try:
            teks = data.decode(kode)
            break
        except UnicodeDecodeError:
            continue
    contoh = teks[:4096]
    try:
        dialek = csv.Sniffer().sniff(contoh, delimiters=",;\t")
    except csv.Error:
        dialek = csv.excel
    return [list(b) for b in csv.reader(io.StringIO(teks), dialek)]


# ---------- Baris -> data petugas ----------
def _norm(judul):
    return re.sub(r"[^a-z0-9]", "", str(judul or "").lower())


def _peran(judul):
    n = _norm(judul)
    if not n:
        return None
    if "tugas" in n or n.startswith("uraian"):
        return "tugas"
    if n.startswith("nama"):
        return "nama_nip" if "nip" in n else "nama"
    if n.startswith("nip"):
        return "nip"
    if n.startswith(("pangkat", "golongan", "gol")):
        return "pangkat"
    if n.startswith("jabatan"):
        return "jabatan"
    return None


def petakan_kolom(tabel):
    """(indeks baris judul, {peran: indeks kolom | [indeks...] untuk tugas}). GalatImpor bila tidak ditemukan."""
    for i, baris in enumerate(tabel[:BARIS_JUDUL_MAKS]):
        peta = {"tugas": []}
        for j, judul in enumerate(baris):
            peran = _peran(judul)
            if peran == "tugas":
                peta["tugas"].append(j)
            elif peran and peran not in peta:
                peta[peran] = j
        if ("nama" in peta or "nama_nip" in peta) and "jabatan" in peta:
            return i, peta
    raise GalatImpor("Kolom “Nama” dan “Jabatan” tidak ditemukan. Pastikan baris judul kolom ada di "
                     f"{BARIS_JUDUL_MAKS} baris pertama.")


_POLA_NAMA_NIP = re.compile(r"^(.*?)\s*/\s*([\d][\d .]*)$")


def pisah_nama_nip(teks):
    """"NAMA, S.E. / 199001012015011001" -> ("NAMA, S.E.", "199001012015011001"). Tanpa NIP -> (teks, "")."""
    teks = str(teks or "").strip()
    m = _POLA_NAMA_NIP.match(teks)
    if not m:
        return teks.rstrip(" /"), ""
    return m.group(1).strip(), re.sub(r"\s+", "", m.group(2))


def pisah_tugas(teks):
    """Satu sel tugas -> daftar tugas ("/" = pemisah tugas)."""
    return [t.strip() for t in str(teks or "").split("/") if t.strip()]


def nip_rusak(nip):
    """True bila NIP berasal dari sel angka Excel yang sudah kehilangan digit (notasi E)."""
    return bool(_ANGKA_TAK_PRESISI.match(nip or ""))


def baris_petugas(tabel):
    """Tabel -> [{"baris": no baris di berkas, "nama", "nip", "pangkat", "jabatan", "tugas": [..]}]. Baris kosong
    dilewati. Nilai BELUM dirapikan/divalidasi (itu tugas pengaturan.impor_petugas)."""
    awal, peta = petakan_kolom(tabel)
    sel = lambda baris, j: (baris[j] if j is not None and j < len(baris) else "").strip()
    hasil = []
    for no, baris in enumerate(tabel[awal + 1:], start=awal + 2):
        if "nama" in peta:
            nama, nip = sel(baris, peta["nama"]), sel(baris, peta.get("nip"))
        else:
            nama, nip = pisah_nama_nip(sel(baris, peta["nama_nip"]))
            nip = sel(baris, peta["nip"]) if "nip" in peta and not nip else nip
        jabatan = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", sel(baris, peta["jabatan"])))   # "( BKO )" -> "(BKO)"
        if not nama and not jabatan:
            continue                         # baris kosong / judul bagian ("PROTOKOL", "DOKUMENTASI PIMPINAN")
        hasil.append({"baris": no, "nama": nama, "nip": nip, "pangkat": sel(baris, peta.get("pangkat")),
                      "jabatan": jabatan,
                      "tugas": [t for j in peta["tugas"] for t in pisah_tugas(sel(baris, j))]})
        if len(hasil) > BARIS_MAKS:
            raise GalatImpor(f"Berkas berisi lebih dari {BARIS_MAKS} baris petugas. Bagi menjadi beberapa berkas.")
    if not hasil:
        raise GalatImpor("Tidak ada baris petugas di bawah judul kolom.")
    return hasil


# ---------- Templat .xlsx (kolom NIP berformat Teks) ----------
def templat_xlsx(judul=JUDUL_TEMPLAT, lebar=(5, 38, 22, 24, 34, 34, 34), kolom_teks=3, lembar="Petugas"):
    """Berkas .xlsx kecil berisi baris judul JUDUL_TEMPLAT, tampilannya sama dengan "Daftar Petugas" yang dikirim ke
    pengguna: judul tebal putih di atas biru tua, garis tipis abu-abu, teks turun baris, kolom No & Nama + baris judul
    dibekukan (sel C2), saringan di baris judul. Kolom NIP (C) berformat Teks ("@") agar NIP 18 digit tidak berubah jadi
    angka. Tugas ketiga dst. = tambah kolom "Uraian Tugas 3" sendiri. Dibangun langsung dari XML (tanpa paket tambahan).
    Parameter lain dipakai Kontak OPD (kolom_teks = nomor kolom berformat Teks)."""
    akhir = chr(64 + len(judul))                         # huruf kolom terakhir (G)
    sel = "".join(f'<c r="{chr(65 + i)}1" t="inlineStr" s="1"><is><t>{escape(j)}</t></is></c>'
                  for i, j in enumerate(judul))
    gaya_teks = ' style="2"'                         # kolom nomor/NIP berformat Teks
    kolom = "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"{gaya_teks if i == kolom_teks else ""}/>'
                    for i, w in enumerate(lebar, start=1))
    berkas = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.styles+xml"/></Types>'),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'officeDocument" Target="xl/workbook.xml"/></Relationships>'),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{escape(lembar)}" sheetId="1" r:id="rId1"/></sheets></workbook>'),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'styles" Target="styles.xml"/></Relationships>'),
        "xl/styles.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
            '<fills count="3"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill>'
            '<fill><patternFill patternType="solid"><fgColor rgb="FF1F3A5F"/><bgColor indexed="64"/></patternFill>'
            '</fill></fills>'
            '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
            + '<border>' + ''.join(f'<{s} style="thin"><color rgb="FFBFBFBF"/></{s}>'
                                   for s in ("left", "right", "top", "bottom")) + '<diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" '
            'applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
            '<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
            '</styleSheet>'),
        "xl/worksheets/sheet1.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane xSplit="2" ySplit="1" topLeftCell="C2" '
            'activePane="bottomRight" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{kolom}</cols><sheetData><row r="1">{sel}</row></sheetData>'
            f'<autoFilter ref="A1:{akhir}1"/></worksheet>'),
    }
    keluaran = io.BytesIO()
    with zipfile.ZipFile(keluaran, "w", zipfile.ZIP_DEFLATED) as z:
        for nama, isi in berkas.items():
            z.writestr(nama, isi)
    return keluaran.getvalue()
