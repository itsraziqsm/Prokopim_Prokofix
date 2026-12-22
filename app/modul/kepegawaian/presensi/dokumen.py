"""Mengisi templat Word paket presensi (murni, tanpa Flask). Penanda umum: {periode} {nomor} {tanggal} {ttd_jabatan}
{ttd_nama} {ttd_pangkat} {ttd_nip}; tabel surat keterangan: satu baris model {no} {nama} {nip} {pangkat} {jabatan}
{hari_tanggal} {sesi} {alasan}.

TABEL: tiap tanggal = satu baris tabel sendiri, sehingga tanggal, Masuk/Pulang, dan alasan SELALU sejajar. No, nama,
pangkat, dan jabatan digabung tegak (vMerge) sepanjang baris pegawai itu; alasan yang sama berurutan juga digabung.
Baris satu pegawai ditahan bersama (keepNext) agar tidak terpecah di pergantian halaman.
"""
import copy
import zipfile
from itertools import groupby
from pathlib import Path

from lxml import etree

from ...buat_spt.dokumen import (GalatTemplat, buang_id_paragraf, buang_paragraf_kosong_opsional, ganti_penanda,
                                 teks_paragraf, w)
from .teks import ALASAN, ALASAN_FOTO, RESIGN, SESI_SURAT, hari_tanggal

__all__ = ["GalatTemplat", "buat_word"]
TINGGI_PEGAWAI = 1040       # twip: tinggi minimum satu pegawai (nama 2 baris + NIP) agar baris gabungan tidak melar
TINGGI_BARIS = 340
TINGGI_ALASAN = {ALASAN: 620, ALASAN_FOTO: 860, RESIGN: 0}      # 2 / 3 baris teks di kolom alasan, dibagi per baris gabungan


def _gabung_tegak(tc, mulai):
    tcpr = tc.find(w("tcPr"))
    el = etree.Element(w("vMerge"))
    if mulai:
        el.set(w("val"), "restart")
    tcpr.find(w("tcBorders")).addprevious(el)            # urutan skema: tcW, gridSpan, vMerge, tcBorders, ...
    if not mulai:                                        # sel lanjutan wajib tetap punya satu paragraf (kosong)
        for p in tc.findall(w("p"))[1:]:
            tc.remove(p)
        for r in tc.find(w("p")).findall(w("r")):
            tc.find(w("p")).remove(r)


def _tahan(tr):
    for p in tr.iter(w("p")):
        ppr = p.find(w("pPr"))
        if ppr.find(w("keepNext")) is None:
            ppr.insert(0, etree.Element(w("keepNext")))


def _baris_pegawai(model, no, orang):
    """Daftar w:tr untuk satu pegawai. orang: nama, nip, pangkat, jabatan, resign, tanggal [{tanggal, sesi, ada_foto}]."""
    if orang["resign"]:
        isi = [{"hari_tanggal": RESIGN, "sesi": RESIGN, "alasan": RESIGN}]
    else:
        isi = [{"hari_tanggal": hari_tanggal(t["tanggal"]), "sesi": SESI_SURAT[t["sesi"]],
                "alasan": ALASAN_FOTO if t["ada_foto"] else ALASAN} for t in orang["tanggal"]]
    awal_alasan, tinggi = set(), []
    for alasan, kelompok in groupby(isi, key=lambda b: b["alasan"]):
        awal_alasan.add(len(tinggi))
        jumlah = len(list(kelompok))
        tinggi += [max(TINGGI_BARIS, TINGGI_PEGAWAI // len(isi), TINGGI_ALASAN[alasan] // jumlah)] * jumlah
    hasil = []
    for i, b in enumerate(isi):
        tr = copy.deepcopy(model)
        buang_id_paragraf(tr)
        nilai = {"no": str(no), "nama": orang["nama"], "nip": orang["nip"], "pangkat": orang["pangkat"],
                 "jabatan": orang["jabatan"], **b}
        tr.find(f"{w('trPr')}/{w('trHeight')}").set(w("val"), str(tinggi[i]))
        buang_paragraf_kosong_opsional(tr, nilai)
        for p in tr.iter(w("p")):
            ganti_penanda(p, nilai)
        sel = tr.findall(w("tc"))
        if len(isi) > 1:
            for tc in sel[:4]:
                _gabung_tegak(tc, i == 0)
            if i not in awal_alasan or (i + 1 < len(isi) and i + 1 not in awal_alasan):
                _gabung_tegak(sel[6], i in awal_alasan)
            if i < len(isi) - 1:
                _tahan(tr)
        hasil.append(tr)
    return hasil


def _isi_tabel(body, pegawai):
    model = next((tr for tr in body.iter(w("tr")) if any("{hari_tanggal}" in teks_paragraf(p) for p in tr.iter(w("p")))), None)
    if model is None:
        raise GalatTemplat("Templat surat keterangan tidak memuat baris tabel berpenanda {hari_tanggal}.")
    for no, orang in enumerate(pegawai, start=1):
        for tr in _baris_pegawai(model, no, orang):
            model.addprevious(tr)
    model.getparent().remove(model)


def buat_word(templat, tujuan, nilai, pegawai=None):
    """Tulis Word hasil. `pegawai` hanya untuk surat keterangan. Entri ZIP lain disalin apa adanya."""
    templat, tujuan = Path(templat), Path(tujuan)
    if not templat.is_file():
        raise GalatTemplat(f"Templat app/templat_docx/{templat.name} tidak ditemukan.")
    try:
        with zipfile.ZipFile(templat) as zin:
            akar = etree.fromstring(zin.read("word/document.xml"))
            body = akar.find(w("body"))
            if pegawai is not None:
                _isi_tabel(body, pegawai)
            buang_paragraf_kosong_opsional(body, nilai)
            for p in list(body.iter(w("p"))):
                ganti_penanda(p, nilai)
            hasil = etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)
            with zipfile.ZipFile(tujuan, "w") as zout:
                for info in zin.infolist():
                    data = hasil if info.filename == "word/document.xml" else zin.read(info.filename)
                    zout.writestr(info, data, compress_type=info.compress_type)
    except (zipfile.BadZipFile, etree.XMLSyntaxError, KeyError, AttributeError) as e:
        raise GalatTemplat(f"Templat app/templat_docx/{templat.name} tidak dapat dibaca ({e.__class__.__name__}).")
