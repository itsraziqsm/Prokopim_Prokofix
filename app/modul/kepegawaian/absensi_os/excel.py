"""Menulis Excel Absensi OS langsung dari XML (tanpa paket tambahan): lembar "Daftar Hadir" (pagi/sore per tanggal,
kotak kosong untuk paraf) dan "Rekap". Kertas F4 mendatar. Murni, tanpa Flask.

Excel tidak punya kode kertas F4 baku; dipakai 14 = Folio (21,6 x 33 cm), ukuran terdekat yang dikenal semua printer.
PDF-nya dipotong tepat 21 x 33 cm (layanan.pas_f4). Kolom Tidak Hadir & Jumlah Hadir = rumus, jadi tetap benar bila
angkanya diubah di Excel.
"""
import zipfile
from xml.sax.saxutils import escape

from . import teks

KERTAS_FOLIO = 14
MERAH = "FFFF0000"
PEGAWAI_PER_LEMBAR = 16         # lebih dari ini -> lembar kerja "Daftar Hadir 2", dst.
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
KEPALA = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
JENIS_BERKAS = "application/vnd.openxmlformats-officedocument.spreadsheetml."

# ---------- Gaya: nama -> (huruf, latar, garis, format angka, rata datar, rata tegak, lipat) ----------
_HURUF = {"a8": ("Arial", 8, 0), "a10": ("Arial", 10, 0), "a11b": ("Arial", 11, 1), "a12": ("Arial", 12, 0),
          "a12b": ("Arial", 12, 1), "a14b": ("Arial", 14, 1), "c9": ("Calibri", 9, 0), "c9b": ("Calibri", 9, 1),
          "c11": ("Calibri", 11, 0), "c11b": ("Calibri", 11, 1), "c12b": ("Calibri", 12, 1)}
_GAYA = {
    "biasa": ("a10", 0, 0, 0, None, None, 0),
    "judul": ("a14b", 0, 0, 0, "center", "center", 0), "bagian": ("a14b", 0, 0, 0, "left", "center", 0),
    "bulan": ("a12", 0, 0, 0, "right", "center", 0), "sel8": ("a8", 0, 1, 0, "center", "center", 1),
    "nama": ("a10", 0, 1, 0, "left", "center", 1), "kotak": ("a10", 0, 1, 0, "center", "center", 0),
    "libur": ("a10", 1, 1, 0, "center", "center", 0), "ket": ("a10", 0, 0, 0, "left", "center", 0),
    "ttd1": ("a12b", 0, 0, 0, "center", "center", 0), "ttd": ("a11b", 0, 0, 0, "center", "center", 0),
    "r_judul": ("c12b", 0, 0, 0, "center", "center", 0), "r_bagian": ("c11b", 0, 0, 0, "left", "center", 0),
    "r_bulan": ("c11", 0, 0, 0, "right", "center", 0), "r_kepala": ("c9b", 0, 1, 0, "center", "center", 1),
    "r_sel": ("c9", 0, 1, 164, "center", "center", 0), "r_teks": ("c9", 0, 1, 0, "center", "center", 1),
    "r_ttd": ("c11b", 0, 0, 0, "center", "center", 0),
}
_NOMOR_GAYA = {n: i for i, n in enumerate(_GAYA)}


def _gaya_xml():
    huruf = "".join(f'<font>{"<b/>" if tebal else ""}<sz val="{ukuran}"/><name val="{nama}"/></font>'
                    for nama, ukuran, tebal in _HURUF.values())
    urut = list(_HURUF)
    garis = "".join(f'<{s} style="thin"><color auto="1"/></{s}>' for s in ("left", "right", "top", "bottom"))
    xf = "".join(
        f'<xf numFmtId="{angka}" fontId="{urut.index(h)}" fillId="{2 if latar else 0}" borderId="{tepi}" xfId="0" applyNumberFormat="1" '
        'applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment'
        + (f' horizontal="{datar}"' if datar else "") + (f' vertical="{tegak}"' if tegak else "")
        + (' wrapText="1"' if lipat else "") + "/></xf>"
        for h, latar, tepi, angka, datar, tegak, lipat in _GAYA.values())
    # Font pertama = font bawaan buku kerja (menentukan satuan lebar kolom)
    return (f'{KEPALA}<styleSheet xmlns="{NS}"><numFmts count="1"><numFmt numFmtId="164" formatCode="0;-0;&quot;-&quot;"/></numFmts>'
            f'<fonts count="{len(_HURUF)}">{huruf}</fonts>'
            '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
            f'<fill><patternFill patternType="solid"><fgColor rgb="{MERAH}"/><bgColor indexed="64"/></patternFill></fill></fills>'
            '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
            f'<border>{garis}<diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            f'<cellXfs count="{len(_GAYA)}">{xf}</cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def kolom(n):
    """1 -> A, 27 -> AA."""
    s = ""
    while n:
        n, sisa = divmod(n - 1, 26)
        s = chr(65 + sisa) + s
    return s


class _Lembar:
    def __init__(self, lebar):
        self.lebar, self.baris, self.gabung = lebar, {}, []

    def sel(self, r, k, nilai=None, gaya="biasa", rumus=None):
        """nilai: teks (inlineStr) | angka | None. rumus: ditulis bersama nilai hitungannya."""
        alamat, s = f"{kolom(k)}{r}", _NOMOR_GAYA[gaya]
        if rumus:
            isi = f'<c r="{alamat}" s="{s}"><f>{rumus}</f><v>{nilai}</v></c>'
        elif nilai is None:
            isi = f'<c r="{alamat}" s="{s}"/>'
        elif isinstance(nilai, int):
            isi = f'<c r="{alamat}" s="{s}"><v>{nilai}</v></c>'
        else:
            isi = f'<c r="{alamat}" s="{s}" t="inlineStr"><is><t xml:space="preserve">{escape(nilai)}</t></is></c>'
        self.baris.setdefault(r, [None, {}])[1][k] = isi

    def lebur(self, r1, k1, r2, k2, nilai, gaya):
        """Sel gabungan; semua sel di dalamnya bergaya sama agar garisnya utuh."""
        for r in range(r1, r2 + 1):
            for k in range(k1, k2 + 1):
                self.sel(r, k, nilai if (r, k) == (r1, k1) else None, gaya)
        self.gabung.append(f"{kolom(k1)}{r1}:{kolom(k2)}{r2}")

    def tinggi(self, r, pt):
        self.baris.setdefault(r, [None, {}])[0] = pt

    def xml(self, margin, aktif=False):
        cols = "".join(f'<col min="{i}" max="{i}" width="{l}" customWidth="1"/>' for i, l in enumerate(self.lebar, 1))
        baris = "".join(
            f'<row r="{r}"' + (f' ht="{t}" customHeight="1"' if t else "") + ">" + "".join(s for _k, s in sorted(sel.items())) + "</row>"
            for r, (t, sel) in sorted(self.baris.items()))
        return (f'{KEPALA}<worksheet xmlns="{NS}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
                f'<sheetViews><sheetView tabSelected="{int(aktif)}" showGridLines="0" workbookViewId="0"/></sheetViews>'
                f'<cols>{cols}</cols><sheetData>{baris}</sheetData>'
                f'<mergeCells count="{len(self.gabung)}">' + "".join(f'<mergeCell ref="{g}"/>' for g in self.gabung) + "</mergeCells>"
                '<printOptions horizontalCentered="1"/>'
                f'<pageMargins left="{margin}" right="{margin}" top="{margin}" bottom="{margin}" header="0.2" footer="0.2"/>'
                f'<pageSetup paperSize="{KERTAS_FOLIO}" orientation="landscape" fitToWidth="1" fitToHeight="1"/></worksheet>')


# ---------- Lembar 1: daftar hadir ----------
def _daftar_hadir(data, pegawai, mulai, terakhir):
    """Satu lembar kerja = satu halaman F4; tanda tangan hanya di lembar terakhir."""
    hari = teks.tanggal_bulan(data["bulan"])
    akhir = 3 + len(hari)
    lbr = _Lembar([5.5, 26, 9, *[7.6] * len(hari)])
    lbr.lebur(1, 1, 1, akhir, "REKAP HADIR TENAGA ALIH DAYA / OUTSOURCING BAGIAN UMUM", "judul")
    lbr.lebur(2, 1, 2, akhir, "SETDA KOTA MEDAN", "judul")
    lbr.lebur(4, 1, 4, 20, "BAGIAN : BAGIAN PROTOKOL DAN KOMUNIKASI PIMPINAN", "bagian")
    lbr.lebur(4, 21, 4, akhir, f"BULAN : {teks.periode_teks(data['bulan'])}", "bulan")
    for r in (1, 2, 4):
        lbr.tinggi(r, 21)
    for k, judul in enumerate(("NO", "NAMA", "", *(d.day for d in hari)), 1):
        lbr.sel(5, k, judul or None, "sel8")
    lbr.tinggi(5, 18.75)
    r = 6
    for no, o in enumerate(pegawai, mulai):
        lbr.lebur(r, 1, r + 1, 1, no, "sel8")
        lbr.lebur(r, 2, r + 1, 2, o["nama"], "nama")
        for i, sesi in enumerate(("Pagi", "Sore")):
            lbr.sel(r + i, 3, sesi, "sel8")
            lbr.tinggi(r + i, 24.75)
            for k, d in enumerate(hari, 4):
                libur = d.weekday() > 4 or d.isoformat() in data["libur"]
                lbr.sel(r + i, k, None, "libur" if libur else "kotak")
        r += 2
    if not terakhir:
        return lbr
    for i, ket in enumerate(("Keterangan:", "T   : Terlambat", "TL  : Tugas Lapangan", "TK : Tanpa Keterangan", "I    : Izin", "S   : Sakit")):
        lbr.sel(r + i, 2, ket, "ket")
    ttd = data["penandatangan"]
    kiri = akhir - 10
    lbr.lebur(r, kiri, r, akhir, "Mengetahui,", "ttd1")
    jabatan = [b.upper() for b in _jabatan_pendek(ttd["jabatan"])]
    for i, baris in enumerate(jabatan, 1):
        lbr.lebur(r + i, kiri, r + i, akhir, baris, "ttd")
    nama = r + len(jabatan) + 4
    for i, isi in enumerate(_identitas(ttd)):
        lbr.lebur(nama + i, kiri, nama + i, akhir, isi, "ttd")
    for i in range(r, max(nama + 3, r + 6)):
        lbr.tinggi(i, 20)
    return lbr


def _jabatan_pendek(jabatan):
    """Jabatan panjang dipatah di "dan" terakhir agar muat di blok tanda tangan daftar hadir, seperti contoh."""
    hasil = []
    for b in teks.baris_jabatan(jabatan):
        if len(b) > 44 and " dan " in b:
            i = b.rindex(" dan ") + 4
            hasil += [b[:i], b[i + 1:]]
        else:
            hasil.append(b)
    return hasil


def _identitas(ttd):
    return [b for b in (ttd["nama"], ttd["pangkat"], f"NIP. {ttd['nip']}" if ttd["nip"] else "") if b]


# ---------- Lembar 2: rekap ----------
def _rekap(data):
    lbr = _Lembar([6.7, 38, 9.2, 9.2, 10.2, 8.2, 8.2, 8.2, 26])
    lbr.lebur(1, 1, 1, 9, "REKAP HADIR TENAGA ALIH DAYA / OUTSOURCING", "r_judul")
    lbr.lebur(2, 1, 2, 9, "SETDA KOTA MEDAN", "r_judul")
    lbr.lebur(4, 1, 4, 6, "BAGIAN : BAGIAN PROTOKOL DAN KOMUNIKASI PIMPINAN", "r_bagian")
    lbr.lebur(4, 7, 4, 9, f"Bulan : {teks.periode_teks(data['bulan'])}", "r_bulan")
    for k, judul in ((1, "NO"), (2, "NAMA"), (3, "HARI KERJA"), (4, "JUMLAH HADIR"), (5, "TIDAK HADIR"), (9, "KETERANGAN")):
        lbr.lebur(5, k, 6, k, judul, "r_kepala")
    lbr.lebur(5, 6, 5, 8, "KETERANGAN TIDAK HADIR", "r_kepala")
    for k, judul in ((6, "SAKIT"), (7, "IZIN"), (8, "TANPA KET")):
        lbr.sel(6, k, judul, "r_kepala")
    for r, t in ((1, 16), (2, 16), (4, 18), (5, 22), (6, 26)):
        lbr.tinggi(r, t)
    kerja = teks.hari_kerja(data["bulan"], data["libur"])
    r = 7
    for no, o in enumerate(data["pegawai"], 1):
        absen = teks.tidak_hadir(o)
        lbr.sel(r, 1, no, "r_sel")
        lbr.sel(r, 2, o["nama"], "nama")
        lbr.sel(r, 3, kerja, "r_sel")
        lbr.sel(r, 4, kerja - absen, "r_sel", rumus=f"C{r}-E{r}")
        lbr.sel(r, 5, absen, "r_sel", rumus=f"SUM(F{r}:H{r})")
        for k, alasan in enumerate(teks.ALASAN, 6):
            lbr.sel(r, k, o[alasan], "r_sel")
        lbr.sel(r, 9, o["keterangan"] or "-", "r_teks")
        # Tinggi baris eksplisit: nama & keterangan panjang dilipat (kira-kira 34 dan 24 huruf per baris)
        lipatan = max(-(-len(o["nama"]) // 34), -(-len(o["keterangan"]) // 24))
        lbr.tinggi(r, 18 if lipatan < 2 else 13 * lipatan + 2)
        r += 1
    r += 1
    lbr.lebur(r, 1, r, 9, "MENGETAHUI", "r_ttd")
    jabatan = teks.baris_jabatan(data["penandatangan"]["jabatan"])
    for i, baris in enumerate(jabatan, 1):
        lbr.lebur(r + i, 1, r + i, 9, baris.upper(), "r_ttd")
    nama = r + len(jabatan) + 5
    identitas = _identitas(data["penandatangan"])
    for i, isi in enumerate(identitas):
        lbr.lebur(nama + i, 1, nama + i, 9, isi, "r_ttd")
    for i in range(r, nama + len(identitas)):
        lbr.tinggi(i, 15)
    return lbr


def buat_excel(tujuan, data):
    """data: bulan "YYYY-MM", libur [ISO], pegawai [{nama, sakit, izin, tanpa, keterangan}], penandatangan {...}."""
    pegawai, n = data["pegawai"], PEGAWAI_PER_LEMBAR
    awal = range(0, len(pegawai) or 1, n)
    lembar = [("Daftar Hadir" + (f" {i // n + 1}" if i else ""),
               _daftar_hadir(data, pegawai[i:i + n], i + 1, i == awal[-1]).xml(0.4, aktif=i == 0)) for i in awal]
    lembar.append(("Rekap", _rekap(data).xml(0.6)))
    nomor = range(1, len(lembar) + 1)
    berkas = {
        "[Content_Types].xml": (
            f'{KEPALA}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{JENIS_BERKAS}sheet.main+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{JENIS_BERKAS}worksheet+xml"/>' for i in nomor)
            + f'<Override PartName="/xl/styles.xml" ContentType="{JENIS_BERKAS}styles+xml"/></Types>'),
        "_rels/.rels": (
            f'{KEPALA}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{NS_R}/officeDocument" Target="xl/workbook.xml"/></Relationships>'),
        "xl/workbook.xml": (
            f'{KEPALA}<workbook xmlns="{NS}" xmlns:r="{NS_R}"><sheets>'
            + "".join(f'<sheet name="{nama}" sheetId="{i}" r:id="rId{i}"/>' for i, (nama, _x) in zip(nomor, lembar))
            + "</sheets></workbook>"),
        "xl/_rels/workbook.xml.rels": (
            f'{KEPALA}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="rId{i}" Type="{NS_R}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in nomor)
            + f'<Relationship Id="rId{len(lembar) + 1}" Type="{NS_R}/styles" Target="styles.xml"/></Relationships>'),
        "xl/styles.xml": _gaya_xml(),
        **{f"xl/worksheets/sheet{i}.xml": xml for i, (_n, xml) in zip(nomor, lembar)},
    }
    with zipfile.ZipFile(tujuan, "w", zipfile.ZIP_DEFLATED) as z:
        for nama, isi in berkas.items():
            z.writestr(nama, isi)
