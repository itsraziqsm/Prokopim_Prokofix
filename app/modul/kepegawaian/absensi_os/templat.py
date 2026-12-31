"""Membuat templat nota dinas berpenanda dari contoh kantor (sekali saja, atau bila formatnya berganti):

    python -m app.modul.kepegawaian.absensi_os.templat "NOTDIN GAJI.docx"

Hasil: app/templat_docx/absensi_os_nota.docx (A4). Kop & kalimat tetap dari contoh, salah ketik di kop dibetulkan;
{periode} {tanggal} {nomor} {ttd_jabatan} {ttd_nama} {ttd_pangkat} {ttd_nip} menjadi penanda. Contoh asli berisi
nama/NIP: JANGAN di-commit.
"""
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

from ...buat_spt.dokumen import teks_paragraf, w
from ...buat_spt.templat import _kosongkan_penulis
from ..presensi.templat import GalatContoh, _periode, ganti_rentang, set_teks
from .teks import AWALAN_NOMOR

TUJUAN = Path(__file__).resolve().parents[3] / "templat_docx" / "absensi_os_nota.docx"
BETULKAN = (r"(?<=Sumatera)(?=Utara)", r"(?<=\d,)(?=Faksimile)", r"(?<=Pos-el)(?=\w)")      # kurang spasi


def _sisip_spasi(p, posisi):
    """Spasi sebelum karakter ke-`posisi` (huruf sebelumnya ditulis ulang + spasi, format run-nya tetap)."""
    ganti_rentang(p, posisi - 1, posisi, teks_paragraf(p)[posisi - 1] + " ")


def _isi(xml):
    akar = etree.fromstring(xml)
    body = akar.find(w("body"))
    for p in body.iter(w("p")):
        for pola in BETULKAN:
            m = re.search(pola, teks_paragraf(p))
            if m:
                _sisip_spasi(p, m.start())
    if _periode(body) != 2:
        raise GalatContoh("Teks \"Bulan <bulan> <tahun>\" tidak ditemukan sebanyak 2 kali di contoh.")
    for tr in body.iter(w("tr")):
        sel = tr.findall(w("tc"))
        judul = "".join(teks_paragraf(p) for p in sel[0].iter(w("p"))).strip()
        if judul == "Tanggal":
            set_teks(sel[2].find(w("p")), "{tanggal}")
        elif judul == "Nomor":
            set_teks(sel[2].find(w("p")), AWALAN_NOMOR + "{nomor}")
    # Blok tanda tangan: sel terakhir dokumen (jabatan 2 baris, ruang kosong, nama, pangkat, NIP)
    sel = body.findall(w("tbl"))[-1].findall(w("tr"))[-1].findall(w("tc"))[-1]
    daftar = [p for p in sel.findall(w("p")) if teks_paragraf(p).strip()]
    if len(daftar) != 5 or not teks_paragraf(daftar[4]).strip().startswith("NIP"):
        raise GalatContoh("Blok tanda tangan harus berisi jabatan 2 baris, nama, pangkat, dan NIP.")
    set_teks(daftar[0], "{ttd_jabatan}")
    sel.remove(daftar[1])
    for p, teks in zip(daftar[2:], ("{ttd_nama}", "{ttd_pangkat}", "NIP. {ttd_nip}")):
        set_teks(p, teks)
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def buat_templat(contoh, tujuan=TUJUAN):
    tujuan = Path(tujuan)
    sementara = tujuan.with_name(tujuan.name + ".sementara")
    with zipfile.ZipFile(contoh) as zin, zipfile.ZipFile(sementara, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "word/document.xml":
                data = _isi(data)
            elif info.filename == "docProps/core.xml":
                data = _kosongkan_penulis(data)
            zout.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    sementara.replace(tujuan)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Pemakaian: python -m app.modul.kepegawaian.absensi_os.templat <contoh.docx>")
    buat_templat(sys.argv[1])
    print(f"Templat dibuat: {TUJUAN}")
