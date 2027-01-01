"""Menulis Excel Absensi OS langsung dari XML (tanpa paket tambahan): lembar "Daftar Hadir" (pagi/sore per tanggal,
kotak kosong untuk paraf) dan "Rekap". Kertas F4 mendatar. Murni, tanpa Flask.

Excel tidak punya kode kertas F4 baku; dipakai 14 = Folio (21,6 x 33 cm), ukuran terdekat yang dikenal semua printer.
PDF-nya dipotong tepat 21 x 33 cm (layanan.pas_f4).
Tiap lembar mengisi halaman sepenuh mungkin (margin kertas F4 5 mm = batas aman area cetak printer). Excel hanya bisa MENGECILKAN
agar muat, tidak membesarkan; karena itu ukuran aslinya dibuat sedikit lebih besar dari area cetak dengan perbandingan yang sama. Kolom Tidak Hadir & Jumlah Hadir = rumus, jadi tetap benar bila
angkanya diubah di Excel.
"""
import zipfile
from xml.sax.saxutils import escape

from . import teks

KERTAS_FOLIO = 14
MERAH = "FFFF0000"
MARGIN = (0.2, 0.32)            # inci: kiri/kanan, atas/bawah (3 mm atas/bawah terpotong saat Folio dijadikan F4)
AREA = (936 - 144 * MARGIN[0], 612 - 144 * MARGIN[1])           # poin: area cetak Folio mendatar
REKAP_PER_LEMBAR = 24           # lebih dari ini -> "Rekap 2", dst. (huruf tetap terbaca)
PEGAWAI_PER_LEMBAR = 16         # lebih dari ini -> lembar kerja "Daftar Hadir 2", dst.
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
KEPALA = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
JENIS_BERKAS = "application/vnd.openxmlformats-officedocument.spreadsheetml."

# ---------- Gaya: nama -> (huruf, latar, garis, format angka, rata datar, rata tegak, lipat) ----------
_HURUF = {"a10": ("Arial", 10, 0), "a13": ("Arial", 13, 0), "a15": ("Arial", 15, 0), "a17": ("Arial", 17, 0), "a15b": ("Arial", 15, 1),
          "a20b": ("Arial", 20, 1),
          # Rekap: ukuran dikalikan skala halaman (lihat _rekap)
          "c10": ("Calibri", 10, 0), "c10b": ("Calibri", 10, 1), "c11": ("Calibri", 11, 0), "c11b": ("Calibri", 11, 1),
          "c13b": ("Calibri", 13, 1)}
_GAYA = {
    "biasa": ("a10", 0, 0, 0, None, None, 0),
    "judul": ("a20b", 0, 0, 0, "center", "center", 0), "bagian": ("a20b", 0, 0, 0, "left", "center", 0),
    "bulan": ("a17", 0, 0, 0, "right", "center", 0), "sel": ("a13", 0, 1, 0, "center", "center", 1),
    "nama": ("a15", 0, 1, 0, "left", "center", 1), "kotak": ("a10", 0, 1, 0, "center", "center", 0),
    "libur": ("a10", 1, 1, 0, "center", "center", 0), "ket": ("a13", 0, 0, 0, "left", "center", 0),
    "ttd1": ("a15b", 0, 0, 0, "center", "center", 0), "ttd": ("a15b", 0, 0, 0, "center", "center", 0),
    "r_judul": ("c13b", 0, 0, 0, "center", "center", 0), "r_bagian": ("c11b", 0, 0, 0, "left", "center", 0),
    "r_bulan": ("c11", 0, 0, 0, "right", "center", 0), "r_kepala": ("c10b", 0, 1, 0, "center", "center", 1),
    "r_nama": ("c11", 0, 1, 0, "left", "center", 1), "r_sel": ("c11", 0, 1, 164, "center", "center", 0), "r_teks": ("c10", 0, 1, 0, "center", "center", 1),
    "r_ttd": ("c11b", 0, 0, 0, "center", "center", 0),
}
_NOMOR_GAYA = {n: i for i, n in enumerate(_GAYA)}


def _gaya_xml(skala):
    """skala = pembesar huruf lembar Rekap (Calibri)."""
    huruf = "".join(f'<font>{"<b/>" if tebal else ""}<sz val="{round(ukuran * skala * 2) / 2 if nama == "Calibri" else ukuran}"/><name val="{nama}"/></font>'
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


def lebar_poin(lebar):
    """Lebar kolom -> poin. Excel memakai 5,25 poin per satuan (Arial 10), LibreOffice sekitar 5,5: diambil tengahnya."""
    return 5.35 * lebar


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

    def xml(self, aktif=False):
        cols = "".join(f'<col min="{i}" max="{i}" width="{l}" customWidth="1"/>' for i, l in enumerate(self.lebar, 1))
        baris = "".join(
            f'<row r="{r}"' + (f' ht="{t}" customHeight="1"' if t else "") + ">" + "".join(s for _k, s in sorted(sel.items())) + "</row>"
            for r, (t, sel) in sorted(self.baris.items()))
        return (f'{KEPALA}<worksheet xmlns="{NS}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
                f'<sheetViews><sheetView tabSelected="{int(aktif)}" showGridLines="0" workbookViewId="0"/></sheetViews>'
                f'<cols>{cols}</cols><sheetData>{baris}</sheetData>'
                f'<mergeCells count="{len(self.gabung)}">' + "".join(f'<mergeCell ref="{g}"/>' for g in self.gabung) + "</mergeCells>"
                '<printOptions horizontalCentered="1"/>'
                f'<pageMargins left="{MARGIN[0]}" right="{MARGIN[0]}" top="{MARGIN[1]}" bottom="{MARGIN[1]}" header="0.1" footer="0.1"/>'
                f'<pageSetup paperSize="{KERTAS_FOLIO}" orientation="landscape" fitToWidth="1" fitToHeight="1"/></worksheet>')


# ---------- Lembar 1: daftar hadir ----------
def _daftar_hadir(data, pegawai, mulai, terakhir):
    """Satu lembar kerja = satu halaman F4; tanda tangan hanya di lembar terakhir."""
    hari = teks.tanggal_bulan(data["bulan"])
    akhir = 3 + len(hari)
    # Lebar total tetap (bulan 28 hari = kotak lebih lebar); tinggi baris pegawai = sisa tinggi halaman pada skala lebar itu
    lebar = [6, 34, 9, *[round(236 / len(hari), 2)] * len(hari)]
    lbr = _Lembar(lebar)
    tinggi_halaman = AREA[1] * sum(map(lebar_poin, lebar)) / AREA[0]
    ttd = data["penandatangan"]
    jabatan, identitas = [b.upper() for b in _jabatan_pendek(ttd["jabatan"])], _identitas(ttd)
    baris_ttd = max(len(jabatan) + 4 + len(identitas), 6) if terakhir else 0
    tinggi_baris = (tinggi_halaman - 3 * 27 - 10 - 22 - 22 * baris_ttd) / (2 * max(len(pegawai), 1))
    tinggi_baris = round(min(max(tinggi_baris, 20), 60), 2)
    lbr.lebur(1, 1, 1, akhir, "REKAP HADIR TENAGA ALIH DAYA / OUTSOURCING BAGIAN UMUM", "judul")
    lbr.lebur(2, 1, 2, akhir, "SETDA KOTA MEDAN", "judul")
    lbr.lebur(4, 1, 4, 20, "BAGIAN : BAGIAN PROTOKOL DAN KOMUNIKASI PIMPINAN", "bagian")
    lbr.lebur(4, 21, 4, akhir, f"BULAN : {teks.periode_teks(data['bulan'])}", "bulan")
    for r in (1, 2, 4):
        lbr.tinggi(r, 27)
    lbr.tinggi(3, 10)
    for k, judul in enumerate(("NO", "NAMA", "", *(d.day for d in hari)), 1):
        lbr.sel(5, k, judul or None, "sel")
    lbr.tinggi(5, 22)
    r = 6
    for no, o in enumerate(pegawai, mulai):
        lbr.lebur(r, 1, r + 1, 1, no, "sel")
        lbr.lebur(r, 2, r + 1, 2, o["nama"], "nama")
        for i, sesi in enumerate(("Pagi", "Sore")):
            lbr.sel(r + i, 3, sesi, "sel")
            lbr.tinggi(r + i, tinggi_baris)
            for k, d in enumerate(hari, 4):
                libur = d.weekday() > 4 or d.isoformat() in data["libur"]
                lbr.sel(r + i, k, None, "libur" if libur else "kotak")
        r += 2
    if not terakhir:
        return lbr
    for i, ket in enumerate(("Keterangan:", "T   : Terlambat", "TL  : Tugas Lapangan", "TK : Tanpa Keterangan", "I    : Izin", "S   : Sakit")):
        lbr.sel(r + i, 2, ket, "ket")
    kiri = akhir - 10
    lbr.lebur(r, kiri, r, akhir, "Mengetahui,", "ttd1")
    for i, baris in enumerate(jabatan, 1):
        lbr.lebur(r + i, kiri, r + i, akhir, baris, "ttd")
    nama = r + len(jabatan) + 4
    for i, isi in enumerate(identitas):
        lbr.lebur(nama + i, kiri, nama + i, akhir, isi, "ttd")
    for i in range(r, r + baris_ttd):
        lbr.tinggi(i, 22)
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
LEBAR_REKAP = (6.5, 48, 11.5, 12.5, 11.5, 12.5, 12.5, 12.5, 50)
SKALA_REKAP = (1.45, 0.4)       # pembesar huruf paling besar & paling kecil
RUANG_TTD = 62                  # poin kosong untuk tanda tangan & cap


def _tetap(skala):
    return {"judul": 18 * skala, "jarak": 8 * skala, "bagian": 18 * skala, "kepala1": 18 * skala, "kepala2": 29 * skala, "ttd": 15.5 * skala}


def _tinggi_rekap(data, pegawai, terakhir, skala):
    """([tinggi baris tiap pegawai], sisa tinggi halaman; negatif = tidak muat)."""
    tetap = _tetap(skala)
    # Nama & keterangan panjang dilipat: perkiraan huruf per baris dari lebar kolom (huruf rata-rata 0,55 x ukuran)
    muat = [max(int((lebar_poin(LEBAR_REKAP[k]) - 6) / (0.55 * ukuran * skala)), 1) for k, ukuran in ((1, 11), (8, 10))]
    baris = [(max(-(-len(o["nama"]) // muat[0]), -(-len(o["keterangan"]) // muat[1]), 1) * 14.5 + 3.5) * skala for o in pegawai]
    ttd = data["penandatangan"]
    blok = RUANG_TTD + tetap["jarak"] + (1 + len(teks.baris_jabatan(ttd["jabatan"])) + len(_identitas(ttd))) * tetap["ttd"] if terakhir else 0
    penuh = AREA[1] * sum(map(lebar_poin, LEBAR_REKAP)) / AREA[0]
    return baris, penuh - blok - 2 * tetap["judul"] - sum(tetap[k] for k in ("jarak", "bagian", "kepala1", "kepala2")) - sum(baris)


def _semua_rekap(data):
    """([lembar], skala): huruf terbesar yang masih muat di semua lembar."""
    n, semua = REKAP_PER_LEMBAR, data["pegawai"]
    bagian = [(semua[i:i + n], i, i + n >= len(semua)) for i in range(0, len(semua) or 1, n)]
    skala, kecil = SKALA_REKAP
    while skala > kecil and any(_tinggi_rekap(data, p, akhir, skala)[1] < 0 for p, _i, akhir in bagian):
        skala -= 0.02
    return [_rekap(data, p, i, akhir, skala) for p, i, akhir in bagian], skala


def _rekap(data, pegawai, mulai, terakhir, skala):
    """Satu lembar kerja; sisa tinggi halaman dibagi ke baris pegawai. Tanda tangan hanya di lembar terakhir."""
    tetap = _tetap(skala)
    tinggi_pegawai, sisa = _tinggi_rekap(data, pegawai, terakhir, skala)
    tambah = min(max(sisa, 0) / max(len(pegawai), 1), 14 * skala)
    lbr = _Lembar(LEBAR_REKAP)
    lbr.lebur(1, 1, 1, 9, "REKAP HADIR TENAGA ALIH DAYA / OUTSOURCING", "r_judul")
    lbr.lebur(2, 1, 2, 9, "SETDA KOTA MEDAN", "r_judul")
    lbr.lebur(4, 1, 4, 6, "BAGIAN : BAGIAN PROTOKOL DAN KOMUNIKASI PIMPINAN", "r_bagian")
    lbr.lebur(4, 7, 4, 9, f"Bulan : {teks.periode_teks(data['bulan'])}", "r_bulan")
    for k, judul in ((1, "NO"), (2, "NAMA"), (3, "HARI KERJA"), (4, "JUMLAH HADIR"), (5, "TIDAK HADIR"), (9, "KETERANGAN")):
        lbr.lebur(5, k, 6, k, judul, "r_kepala")
    lbr.lebur(5, 6, 5, 8, "KETERANGAN TIDAK HADIR", "r_kepala")
    for k, judul in ((6, "SAKIT"), (7, "IZIN"), (8, "TANPA KET")):
        lbr.sel(6, k, judul, "r_kepala")
    for r, t in enumerate(("judul", "judul", "jarak", "bagian", "kepala1", "kepala2"), 1):
        lbr.tinggi(r, round(tetap[t], 2))
    kerja = teks.hari_kerja(data["bulan"], data["libur"])
    r = 7
    for i, o in enumerate(pegawai):
        absen = teks.tidak_hadir(o)
        lbr.sel(r, 1, mulai + i + 1, "r_sel")
        lbr.sel(r, 2, o["nama"], "r_nama")
        lbr.sel(r, 3, kerja, "r_sel")
        lbr.sel(r, 4, kerja - absen, "r_sel", rumus=f"C{r}-E{r}")
        lbr.sel(r, 5, absen, "r_sel", rumus=f"SUM(F{r}:H{r})")
        for k, alasan in enumerate(teks.ALASAN, 6):
            lbr.sel(r, k, o[alasan], "r_sel")
        lbr.sel(r, 9, o["keterangan"] or "-", "r_teks")
        lbr.tinggi(r, round(tinggi_pegawai[i] + tambah, 2))
        r += 1
    if not terakhir:
        return lbr
    lbr.tinggi(r, round(tetap["jarak"], 2))
    jabatan = [b.upper() for b in teks.baris_jabatan(data["penandatangan"]["jabatan"])]
    for isi in ("MENGETAHUI", *jabatan, None, *_identitas(data["penandatangan"])):
        r += 1
        lbr.lebur(r, 1, r, 9, isi, "r_ttd")
        lbr.tinggi(r, round(tetap["ttd"], 2) if isi else RUANG_TTD)
    return lbr


def buat_excel(tujuan, data):
    """data: bulan "YYYY-MM", libur [ISO], pegawai [{nama, sakit, izin, tanpa, keterangan}], penandatangan {...}."""
    pegawai, n = data["pegawai"], PEGAWAI_PER_LEMBAR
    awal = range(0, len(pegawai) or 1, n)
    lembar = [("Daftar Hadir" + (f" {i // n + 1}" if i else ""),
               _daftar_hadir(data, pegawai[i:i + n], i + 1, i == awal[-1]).xml(aktif=i == 0)) for i in awal]
    rekap, skala = _semua_rekap(data)
    lembar += [("Rekap" + (f" {i}" if i > 1 else ""), lbr.xml()) for i, lbr in enumerate(rekap, 1)]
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
        "xl/styles.xml": _gaya_xml(skala),
        **{f"xl/worksheets/sheet{i}.xml": xml for i, (_n, xml) in zip(nomor, lembar)},
    }
    with zipfile.ZipFile(tujuan, "w", zipfile.ZIP_DEFLATED) as z:
        for nama, isi in berkas.items():
            z.writestr(nama, isi)
