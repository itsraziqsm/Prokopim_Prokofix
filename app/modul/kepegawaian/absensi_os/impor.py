"""Impor daftar pegawai OS dari Excel (.xlsx)/CSV — logika murni. Pembaca berkas dipakai bersama Daftar petugas.

Kolom yang dikenali: Nama (wajib), Bagian, Uraian Tugas (boleh beberapa kolom), Jabatan. Excel daftar hadir OS dari kantor juga
terbaca: hanya kolom Nama yang diambil, dan teks di bawah tabel (keterangan, tanda tangan) dikenali dari kolom No yang kosong.
"""
from ...buat_spt.impor_excel import BARIS_JUDUL_MAKS, BARIS_MAKS, GalatImpor, _norm, baca_tabel, templat_xlsx

JUDUL = ("No", "Nama Lengkap", "Bagian", "Uraian Tugas", "Jabatan")

__all__ = ["GalatImpor", "baca_tabel", "baris_pegawai", "templat"]


def templat():
    return templat_xlsx(JUDUL, (5, 38, 40, 34, 20), kolom_teks=0, lembar="Pegawai OS")


def _peran(judul):
    n = _norm(judul)
    if n in ("no", "nomor", "nourut"):
        return "no"
    if "tugas" in n or n.startswith("uraian"):
        return "uraian"
    return next((k for k in ("nama", "bagian", "jabatan") if n.startswith(k)), None)


def _petakan(tabel):
    """(indeks baris judul, {peran: [indeks kolom]})."""
    for i, baris in enumerate(tabel[:BARIS_JUDUL_MAKS]):
        peta = {}
        for j, judul in enumerate(baris):
            peran = _peran(judul)
            if peran and (peran == "uraian" or peran not in peta):
                peta.setdefault(peran, []).append(j)
        # Judul surat seperti "BAGIAN : ..." bukan baris judul kolom karena tidak punya kolom Nama
        if "nama" in peta:
            return i, peta
    raise GalatImpor(f"Kolom “Nama” tidak ditemukan. Pastikan baris judul kolom ada di {BARIS_JUDUL_MAKS} baris pertama.")


def baris_pegawai(tabel):
    """Tabel -> ([{"baris", "nama", "bagian", "uraian", "jabatan"}], [(no baris, alasan dilewati)]). Baris kosong diabaikan."""
    awal, peta = _petakan(tabel)

    def sel(baris, peran):
        return ", ".join(t for j in peta.get(peran, []) if j < len(baris) and (t := " ".join(baris[j].split())))

    isi = [(no, {k: sel(b, k) for k in ("no", "nama", "bagian", "uraian", "jabatan")}) for no, b in enumerate(tabel[awal + 1:], start=awal + 2)]
    bernomor = any(d["no"] and d["nama"] for _no, d in isi)
    hasil, dilewati = [], []
    for no, d in isi:
        if not any(d[k] for k in ("nama", "bagian", "uraian", "jabatan")):
            continue
        if bernomor and not d["no"] and not (d["bagian"] or d["uraian"] or d["jabatan"]):
            dilewati.append((no, "tanpa nomor urut"))
        elif not d["nama"]:
            dilewati.append((no, "nama kosong"))
        else:
            hasil.append({"baris": no, **{k: d[k] for k in ("nama", "bagian", "uraian", "jabatan")}})
        if len(hasil) > BARIS_MAKS:
            raise GalatImpor(f"Berkas berisi lebih dari {BARIS_MAKS} baris. Bagi menjadi beberapa berkas.")
    if not hasil:
        raise GalatImpor("Tidak ada nama pegawai di bawah judul kolom.")
    return hasil, dilewati
