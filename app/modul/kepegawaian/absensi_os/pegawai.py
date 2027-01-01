"""Daftar pegawai OS (tabel pegawai_os): HANYA diubah Admin di Pengaturan > Daftar Nama > Daftar pegawai OS
(program inti Go: inti/daftar_nama.go); di sini dibaca, dan diisi lewat Impor Excel.
Absensi memakai namanya; bagian, uraian tugas, dan jabatan baru disimpan sebagai data (belum dicetak)."""
from ....db import ambil_db
from ...arsip_liputan.tokoh import normal
from ...buat_spt.pengaturan import JABATAN_MAKS, NAMA_MAKS, URAIAN_MAKS
from ...buat_spt.teks import nama_rapi, rapikan


KOLOM = ("nama", "bagian", "uraian", "jabatan")
JABATAN_BAWAAN = "Staf"


def daftar():
    return [dict(b) for b in ambil_db().execute("SELECT * FROM pegawai_os ORDER BY nama COLLATE NOCASE, id")]


def _rapikan(d):
    return {"nama": nama_rapi(rapikan(d["nama"], NAMA_MAKS)), "bagian": rapikan(d["bagian"], JABATAN_MAKS),
            "uraian": rapikan(d["uraian"], URAIAN_MAKS), "jabatan": rapikan(d["jabatan"], JABATAN_MAKS)}


def impor(baris, perbarui=False):
    """Baris hasil impor.baris_pegawai() dalam SATU transaksi. Nama terdaftar: dilewati, atau (perbarui) kolom yang TERISI di
    berkas diganti. Jabatan kosong pada pegawai baru = "Staf". -> {"ditambah", "diperbarui": [nama], "dilewati": [(no, alasan)]}"""
    db, terdaftar, dari_berkas = ambil_db(), {normal(p["nama"]): p for p in daftar()}, {}
    hasil = {"ditambah": [], "diperbarui": [], "dilewati": []}
    for b in baris:
        d = _rapikan(b)
        n, lama = normal(d["nama"]), terdaftar.get(normal(d["nama"]))
        if not n:
            hasil["dilewati"].append((b["baris"], "nama kosong"))
        elif n in dari_berkas:
            hasil["dilewati"].append((b["baris"], f"nama sama dengan baris {dari_berkas[n]}"))
        elif lama and not perbarui:
            hasil["dilewati"].append((b["baris"], f"“{lama['nama']}” sudah ada"))
        elif lama:
            db.execute("UPDATE pegawai_os SET bagian = :bagian, uraian = :uraian, jabatan = :jabatan WHERE id = :id",
                       {**{k: d[k] or lama[k] for k in KOLOM[1:]}, "id": lama["id"]})
            hasil["diperbarui"].append(lama["nama"])
        else:
            db.execute("INSERT INTO pegawai_os (nama, bagian, uraian, jabatan) VALUES (:nama, :bagian, :uraian, :jabatan)",
                       {**d, "jabatan": d["jabatan"] or JABATAN_BAWAAN})
            hasil["ditambah"].append(d["nama"])
        dari_berkas.setdefault(n, b["baris"])
    db.commit()
    return hasil
