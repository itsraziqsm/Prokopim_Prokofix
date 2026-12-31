"""Daftar pegawai OS (tabel pegawai_os): HANYA diubah Admin di Pengaturan > Daftar Nama > Daftar pegawai OS."""
from ....db import ambil_db
from ...arsip_liputan.tokoh import normal
from ...buat_spt.pengaturan import NAMA_MAKS, GalatIsian
from ...buat_spt.teks import nama_rapi, rapikan

TAMBAH_MAKS = 200       # nama per sekali tambah


def daftar():
    return [dict(b) for b in ambil_db().execute("SELECT id, nama FROM pegawai_os ORDER BY nama COLLATE NOCASE, id")]


def ambil(pegawai_id):
    b = ambil_db().execute("SELECT id, nama FROM pegawai_os WHERE id = ?", (pegawai_id,)).fetchone()
    return dict(b) if b else None


def tambah(teks_nama):
    """Satu nama per baris -> (ditambah, sudah ada). Kosong semua -> GalatIsian."""
    nama_semua = [n for n in (nama_rapi(rapikan(b, NAMA_MAKS)) for b in (teks_nama or "").splitlines()[:TAMBAH_MAKS]) if n]
    if not nama_semua:
        raise GalatIsian({"nama": "Isi minimal satu nama."})
    db = ambil_db()
    ada = {normal(p["nama"]) for p in daftar()}
    masuk, lewat = [], []
    for nama in nama_semua:
        if normal(nama) in ada:
            lewat.append(nama)
            continue
        ada.add(normal(nama))
        db.execute("INSERT INTO pegawai_os (nama) VALUES (?)", (nama,))
        masuk.append(nama)
    db.commit()
    return masuk, lewat


def ubah(pegawai_id, nama):
    nama = nama_rapi(rapikan(nama or "", NAMA_MAKS))
    if not nama:
        raise GalatIsian({"nama": "Isi nama pegawai."})
    if any(p["id"] != pegawai_id and normal(p["nama"]) == normal(nama) for p in daftar()):
        raise GalatIsian({"nama": f"“{nama}” sudah ada di daftar."})
    db = ambil_db()
    db.execute("UPDATE pegawai_os SET nama = ? WHERE id = ?", (nama, pegawai_id))
    db.commit()
    return nama


def hapus(pegawai_id):
    """Absensi yang sudah tersimpan tetap memuat namanya (salinan)."""
    db = ambil_db()
    db.execute("DELETE FROM pegawai_os WHERE id = ?", (pegawai_id,))
    db.commit()
