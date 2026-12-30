"""Impor daftar kontak OPD dari Excel (.xlsx)/CSV — logika murni. Pembaca berkas dipakai bersama Daftar petugas.

Kolom yang dikenali: OPD, Nama, Jabatan, No. HP/WA, Email, PJ, Catatan (urutan bebas, kolom lain diabaikan). Daftar kantor
menulis JABATAN di kolom OPD ("Kepala Dinas Contoh …") dan keterangan di kolom Nama ("PLT. …", "… (SEKRETARIS)"); di sini
dipisah agar satu OPD dengan beberapa kontak tetap satu OPD. Sel OPD kosong (sel digabung) = OPD baris di atasnya.
"""
import re

from ....nama import nama_rapi
from ...buat_spt.impor_excel import BARIS_JUDUL_MAKS, BARIS_MAKS, GalatImpor, _norm, baca_tabel, templat_xlsx
from . import teks

JUDUL = ("No", "OPD", "Nama", "Jabatan", "No. HP/WA", "Email", "PJ", "Catatan")
UNIT = ("dinas", "badan", "bagian", "satuan", "kantor", "bidang")
JABATAN_SINGKAT = {"sekretaris": "Sekretaris", "sekdis": "Sekretaris", "sekban": "Sekretaris", "kadis": "Kepala Dinas",
                   "kaban": "Kepala Badan", "kabag": "Kepala Bagian", "kabid": "Kepala Bidang", "dirut": "Dirut"}

__all__ = ["GalatImpor", "baca_tabel", "baris_kontak", "templat"]


def templat():
    return templat_xlsx(JUDUL, (5, 48, 36, 24, 20, 30, 18, 34), kolom_teks=5, lembar="Kontak OPD")


def _peran(judul):
    n = _norm(judul)
    if n == "pj" or n.startswith("penanggungjawab"):
        return "pj"
    if n.startswith(("catatan", "keterangan")):
        return "catatan"
    if "email" in n or n.startswith("surel"):
        return "email"
    if n.startswith("jabatan"):
        return "jabatan"
    if "opd" in n or n.startswith(("instansi", "perangkatdaerah")):
        return "opd"
    if n.startswith("nama"):
        return "nama"
    if n in ("kontak", "nomor") or any(k in n for k in ("hp", "wa", "telp", "telepon")):
        return "wa"
    return None


def _petakan(tabel):
    for i, baris in enumerate(tabel[:BARIS_JUDUL_MAKS]):
        peta = {}
        for j, judul in enumerate(baris):
            peran = _peran(judul)
            if peran:
                peta.setdefault(peran, j)
        if "opd" in peta and "nama" in peta:
            return i, peta
    raise GalatImpor("Kolom “OPD” dan “Nama” tidak ditemukan. Pastikan baris judul kolom ada di "
                     f"{BARIS_JUDUL_MAKS} baris pertama.")


def pisah_opd(isi):
    """"Kepala Dinas Contoh (DISCON)" -> ("Dinas Contoh (DISCON)", "Kepala Dinas"); tanpa jabatan -> (isi, "")."""
    isi = teks.satu_baris(isi)
    m = re.match(r"^(Kepala|Dirut|Direktur Utama|Direktur)\s+(\S+)(.*)$", isi, re.I)
    if not m:
        return isi, ""
    jabatan = m.group(1).capitalize() if m.group(1).lower() in ("kepala", "dirut", "direktur") else "Direktur Utama"
    if jabatan == "Kepala" and m.group(2).lower() in UNIT:
        jabatan += " " + m.group(2).capitalize()
    return m.group(2) + m.group(3), jabatan


def _rapikan_nama(nama):
    """nama_rapi() menganggap "Dr. BUDI CONTOH" sengaja campuran; gelar depannya dipisah dulu."""
    m = re.match(r"^((?:(?:Dr|Dra|Drs|Ir|Prof|H|Hj)\.\s*)+)(.+)$", nama)
    return " ".join(m.group(1).split()) + " " + nama_rapi(m.group(2)) if m else nama_rapi(nama)


def pisah_nama(isi, jabatan):
    """("PLT. BUDI CONTOH", "Dirut") -> ("Budi Contoh", "Plt. Dirut"); ("SARI (SEKRETARIS)", …) -> ("Sari", "Sekretaris")."""
    nama, plt = teks.satu_baris(isi), False
    m = re.match(r"^plt\b\.?\s*(.+)$", nama, re.I)
    if m:
        nama, plt = m.group(1), True
    m = re.match(r"^(.+?)\s*\(([^()]+)\)$", nama)
    if m:
        nama, ket = m.group(1), m.group(2).strip()
        n = _norm(ket)
        if n == "plt":
            plt = True
        else:
            jabatan = JABATAN_SINGKAT.get(n) or nama_rapi(ket)
    return _rapikan_nama(nama), ("Plt. " + jabatan).strip() if plt else jabatan


def baris_kontak(tabel):
    """Tabel -> [{"baris", "opd", "nama", "jabatan", "wa" (None = tidak bisa dipakai), "email", "pj", "catatan"}]."""
    awal, peta = _petakan(tabel)
    hasil, opd_atas = [], ""
    for no, baris in enumerate(tabel[awal + 1:], start=awal + 2):
        sel = {k: teks.satu_baris(baris[j]) if j < len(baris) else "" for k, j in peta.items()}
        if not sel["nama"] and not sel.get("wa") and not sel.get("email"):
            opd_atas = sel["opd"] or opd_atas
            if not sel["opd"]:
                continue                                          # baris kosong
        opd_atas = sel["opd"] or opd_atas
        opd, jabatan = pisah_opd(opd_atas)
        nama, jabatan = pisah_nama(sel["nama"], jabatan)
        hasil.append({"baris": no, "opd": opd, "nama": nama, "jabatan": sel.get("jabatan") or jabatan,
                      "wa": teks.nomor_wa(sel.get("wa")), "email": sel.get("email", ""), "pj": sel.get("pj", ""),
                      "catatan": sel.get("catatan", "")})
        if len(hasil) > BARIS_MAKS:
            raise GalatImpor(f"Berkas berisi lebih dari {BARIS_MAKS} baris. Bagi menjadi beberapa berkas.")
    if not hasil:
        raise GalatImpor("Tidak ada baris kontak di bawah judul kolom.")
    return hasil
