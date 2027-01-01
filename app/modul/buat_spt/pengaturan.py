"""Pengaturan Buat SPT: daftar petugas (spt_petugas) dan penandatangan (spt_penandatangan).

Diubah di halaman Pengaturan (program inti Go: inti/daftar_nama.go); di sini hanya dibaca, dan diisi lewat Impor Excel. Formulir SPT tidak menambah, mengubah, atau menyinkronkan petugas.
Pencocokan nama memakai BENTUK NORMAL yang sama dengan Tokoh terdaftar (arsip_liputan/tokoh.py: normal()),
jadi "M. Taufiq Rizal" == "m taufiq rizal".
"""
from ...db import ambil_db
from ..arsip_liputan.tokoh import normal
from .teks import nama_rapi, rapikan

NAMA_MAKS = 120
NIP_MAKS = 40
JABATAN_MAKS = 200
URAIAN_MAKS = 300
PANGKAT_MAKS = 80
TUGAS_MAKS = 10           # uraian tugas per petugas (satu per baris di kolom uraian)


# ---------- Petugas ----------
def daftar_tugas(uraian):
    """Kolom uraian (satu tugas per baris) -> daftar tugas. Tugas pertama = uraian bawaan di SPT."""
    return [b for b in str(uraian or "").split("\n") if b.strip()]


def rapikan_tugas(teks):
    """Daftar tugas (satu per baris) -> kolom uraian: tiap baris dirapikan, baris kosong & kembar dibuang, maks. TUGAS_MAKS."""
    hasil = []
    for baris in str(teks or "").replace("\r", "").split("\n"):
        baris = rapikan(baris, URAIAN_MAKS)
        if baris and baris.casefold() not in {h.casefold() for h in hasil}:
            hasil.append(baris)
    return "\n".join(hasil[:TUGAS_MAKS])


def tugas_bawaan(baris):
    tugas = daftar_tugas(baris["uraian"])
    return tugas[0] if tugas else ""



def daftar_petugas(hanya_aktif=False):
    sql = "SELECT * FROM spt_petugas" + (" WHERE aktif = 1" if hanya_aktif else "")
    return ambil_db().execute(sql + " ORDER BY urutan, nama COLLATE NOCASE").fetchall()


def ambil_petugas(petugas_id):
    return ambil_db().execute("SELECT * FROM spt_petugas WHERE id = ?", (petugas_id,)).fetchone()


def cari_petugas(nama, hanya_aktif=True):
    """Petugas yang cocok dengan `nama` (bentuk normal), atau None."""
    n = normal(nama)
    if not n:
        return None
    for b in daftar_petugas(hanya_aktif):
        if normal(b["nama"]) == n:
            return b
    return None


def data_untuk_formulir():
    """Petugas aktif untuk saran isian Nama di formulir SPT (JSON di atribut data-).

    uraian = tugas pertama (terisi otomatis); tugas = semua tugas tersimpan (pilihan menu di kolom Uraian)."""
    return [{"id": b["id"], "nama": b["nama"], "nip": b["nip"], "jabatan": b["jabatan"], "uraian": tugas_bawaan(b),
             "tugas": daftar_tugas(b["uraian"]), "jumlah": 0} for b in daftar_petugas(hanya_aktif=True)]


def petugas_selalu_ikut():
    """Baris awal SPT baru: petugas aktif bertanda "selalu ikut", sesuai urutan."""
    return [{"petugas_id": b["id"], "nama": b["nama"], "nip": b["nip"], "jabatan": b["jabatan"],
             "uraian": tugas_bawaan(b)} for b in daftar_petugas(hanya_aktif=True) if b["selalu_ikut"]]


def impor_petugas(baris, perbarui=False):
    """Masukkan baris hasil impor_excel.baris_petugas() ke daftar petugas dalam SATU transaksi.

    Nama dicocokkan dengan bentuk normal (sama dengan isian manual). Nama yang sudah terdaftar: dilewati, atau bila
    `perbarui` NIP/pangkat/jabatan/tugas diganti dengan nilai berkas YANG TERISI (nama, "selalu ikut", dan status
    aktif tidak diubah). Petugas baru: aktif, tidak "selalu ikut", di urutan paling bawah.
    -> {"ditambah": [nama], "diperbarui": [nama], "dilewati": [(no baris, alasan)], "catatan": [(no baris, teks)]}"""
    from .impor_excel import nip_rusak
    db = ambil_db()
    terdaftar = {normal(b["nama"]): b for b in daftar_petugas()}
    dari_berkas = {}                  # normal -> no baris pertama di berkas
    urutan = db.execute("SELECT COALESCE(MAX(urutan), 0) FROM spt_petugas").fetchone()[0]
    hasil = {"ditambah": [], "diperbarui": [], "dilewati": [], "catatan": []}
    for b in baris:
        no = b["baris"]
        nama = nama_rapi(rapikan(b["nama"], NAMA_MAKS))
        jabatan = rapikan(b["jabatan"], JABATAN_MAKS)
        nip = rapikan(b["nip"], NIP_MAKS)
        if nip_rusak(nip):
            hasil["catatan"].append((no, "NIP tersimpan sebagai angka di Excel sehingga digit terakhirnya hilang; "
                                         "NIP dikosongkan. Ubah format kolom NIP menjadi Teks lalu ketik ulang."))
            nip = ""
        data = {"nama": nama, "nip": nip, "pangkat": rapikan(b["pangkat"], PANGKAT_MAKS), "jabatan": jabatan,
                "uraian": rapikan_tugas("\n".join(b["tugas"]))}
        n = normal(nama)
        if not n:
            hasil["dilewati"].append((no, "nama kosong"))
            continue
        if n in dari_berkas:
            hasil["dilewati"].append((no, f"nama sama dengan baris {dari_berkas[n]}"))
            continue
        dari_berkas[n] = no
        lama = terdaftar.get(n)
        if lama is not None:
            if not perbarui:
                hasil["dilewati"].append((no, f"“{lama['nama']}” sudah ada"))
                continue
            baru = {k: (data[k] or lama[k]) for k in ("nip", "pangkat", "jabatan", "uraian")}
            db.execute("UPDATE spt_petugas SET nip = ?, pangkat = ?, jabatan = ?, uraian = ? WHERE id = ?",
                       (baru["nip"], baru["pangkat"], baru["jabatan"], baru["uraian"], lama["id"]))
            hasil["diperbarui"].append(lama["nama"])
            continue
        if not jabatan:
            hasil["dilewati"].append((no, "jabatan kosong"))
            continue
        urutan += 1
        db.execute("INSERT INTO spt_petugas (nama, nip, pangkat, jabatan, uraian, selalu_ikut, aktif, urutan) "
                   "VALUES (?, ?, ?, ?, ?, 0, 1, ?)",
                   (nama, data["nip"], data["pangkat"], jabatan, data["uraian"], urutan))
        hasil["ditambah"].append(nama)
    db.commit()
    return hasil


# ---------- Penandatangan ----------
def daftar_penandatangan():
    return ambil_db().execute("SELECT * FROM spt_penandatangan ORDER BY bawaan DESC, urutan, id").fetchall()


def ambil_penandatangan(ttd_id):
    return ambil_db().execute("SELECT * FROM spt_penandatangan WHERE id = ?", (ttd_id,)).fetchone()


def penandatangan_bawaan():
    return ambil_db().execute(
        "SELECT * FROM spt_penandatangan ORDER BY bawaan DESC, urutan, id LIMIT 1").fetchone()


def salinan_penandatangan(baris):
    """Salinan yang disimpan bersama SPT (perubahan Pengaturan tidak mengubah SPT lama)."""
    return {"jabatan": baris["jabatan"], "nama": baris["nama"], "pangkat": baris["pangkat"], "nip": baris["nip"]}
