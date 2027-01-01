"""Daftar pegawai OS (tabel pegawai_os): HANYA diubah Admin di Pengaturan > Daftar Nama > Daftar pegawai OS.
Absensi memakai namanya; bagian, uraian tugas, dan jabatan baru disimpan sebagai data (belum dicetak)."""
from ....db import ambil_db
from ...arsip_liputan.tokoh import normal
from ...buat_spt.pengaturan import JABATAN_MAKS, NAMA_MAKS, URAIAN_MAKS, GalatIsian
from ...buat_spt.teks import nama_rapi, rapikan


KOLOM = ("nama", "bagian", "uraian", "jabatan")
JABATAN_BAWAAN = "Staf"


def daftar():
    return [dict(b) for b in ambil_db().execute("SELECT * FROM pegawai_os ORDER BY nama COLLATE NOCASE, id")]


def data_tabel():
    """Isi halaman Pengaturan: baris + pilihan saringan Bagian & Jabatan."""
    baris = daftar()
    pilihan = {k: [(n, n) for n in sorted({p[k] for p in baris if p[k]}, key=lambda n: (n.casefold(), n))] for k in ("bagian", "jabatan")}
    return {"pegawai_os": baris, "pilihan_bagian": pilihan["bagian"], "pilihan_jabatan": pilihan["jabatan"]}


def ambil(pegawai_id):
    b = ambil_db().execute("SELECT * FROM pegawai_os WHERE id = ?", (pegawai_id,)).fetchone()
    return dict(b) if b else None


def _rapikan(d):
    return {"nama": nama_rapi(rapikan(d["nama"], NAMA_MAKS)), "bagian": rapikan(d["bagian"], JABATAN_MAKS),
            "uraian": rapikan(d["uraian"], URAIAN_MAKS), "jabatan": rapikan(d["jabatan"], JABATAN_MAKS)}


def baca(form, akhiran):
    return _rapikan({k: form.get(k + akhiran, "") for k in KOLOM})


def simpan(data, pegawai_id=None):
    """Tambah (pegawai_id None) atau ubah. Isian tidak valid -> GalatIsian, tidak ada yang disimpan."""
    galat = {}
    if not data["nama"]:
        galat["nama"] = "Isi nama lengkap."
    elif any(p["id"] != pegawai_id and normal(p["nama"]) == normal(data["nama"]) for p in daftar()):
        galat["nama"] = f"“{data['nama']}” sudah ada di daftar."
    if not data["jabatan"]:
        galat["jabatan"] = "Isi jabatan."
    if galat:
        raise GalatIsian(galat)
    db = ambil_db()
    if pegawai_id is None:
        db.execute("INSERT INTO pegawai_os (nama, bagian, uraian, jabatan) VALUES (:nama, :bagian, :uraian, :jabatan)", data)
    else:
        db.execute("UPDATE pegawai_os SET nama = :nama, bagian = :bagian, uraian = :uraian, jabatan = :jabatan WHERE id = :id",
                   {**data, "id": pegawai_id})
    db.commit()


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


def hapus(*pegawai_id):
    """Nama yang terhapus. Absensi yang sudah tersimpan tetap memuat namanya (salinan)."""
    db, nama = ambil_db(), []
    for i in pegawai_id:
        entri = ambil(i)
        if entri:
            nama.append(entri["nama"])
            db.execute("DELETE FROM pegawai_os WHERE id = ?", (i,))
    db.commit()
    return nama
