"""Pengaturan Buat SPT: daftar petugas (spt_petugas) dan penandatangan (spt_penandatangan).

Petugas HANYA diatur di halaman Pengaturan; formulir SPT tidak menambah, mengubah, atau menyinkronkan petugas.
Pencocokan nama memakai BENTUK NORMAL yang sama dengan Tokoh terdaftar (arsip_liputan/tokoh.py: normal()),
jadi "M. Taufiq Rizal" == "m taufiq rizal".
"""
from ...db import ambil_db
from ..arsip_liputan.tokoh import normal
from .teks import nama_rapi, rapikan, rapikan_baris

NAMA_MAKS = 120
NIP_MAKS = 40
JABATAN_MAKS = 200
URAIAN_MAKS = 300
PANGKAT_MAKS = 80
TUGAS_MAKS = 10           # uraian tugas per petugas (satu per baris di kolom uraian)


class GalatIsian(ValueError):
    """Isian tidak valid. .galat = {nama_kolom: pesan}."""

    def __init__(self, galat):
        super().__init__("; ".join(galat.values()))
        self.galat = galat


def angka_id(teks):
    """Id dari isian formulir; 0 (tidak pernah dipakai) bila bukan angka biasa."""
    return int(teks) if teks.isascii() and teks.isdigit() and len(teks) <= 18 else 0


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


def baca_petugas(form, akhiran=""):
    """dict isian petugas dari formulir Pengaturan (akhiran "_<id>" untuk formulir ubah)."""
    return {
        "nama": nama_rapi(rapikan(form.get("nama" + akhiran, ""), NAMA_MAKS)),
        "nip": rapikan(form.get("nip" + akhiran, ""), NIP_MAKS),
        "pangkat": rapikan(form.get("pangkat" + akhiran, ""), PANGKAT_MAKS),
        "jabatan": rapikan(form.get("jabatan" + akhiran, ""), JABATAN_MAKS),
        # Satu isian per tugas (tugas<akhiran>, boleh berulang); "uraian" = bentuk lama satu textarea
        "uraian": rapikan_tugas("\n".join(form.getlist("tugas" + akhiran)) if ("tugas" + akhiran) in form
                                else form.get("uraian" + akhiran, "")),
        "selalu_ikut": 1 if form.get("selalu_ikut" + akhiran) == "1" else 0,
        "aktif": 0 if form.get("nonaktif" + akhiran) == "1" else 1,
    }


def _periksa_petugas(data, kecuali_id=None):
    galat = {}
    if not data["nama"]:
        galat["nama"] = "Isi nama petugas."
    else:
        for b in daftar_petugas():
            if b["id"] != kecuali_id and normal(b["nama"]) == normal(data["nama"]):
                galat["nama"] = f"“{b['nama']}” sudah ada di daftar petugas."
                break
    if not data["jabatan"]:
        galat["jabatan"] = "Isi jabatan."
    if galat:
        raise GalatIsian(galat)


def tambah_petugas(data):
    _periksa_petugas(data)
    db = ambil_db()
    urutan = db.execute("SELECT COALESCE(MAX(urutan), 0) + 1 FROM spt_petugas").fetchone()[0]
    cur = db.execute(
        "INSERT INTO spt_petugas (nama, nip, pangkat, jabatan, uraian, selalu_ikut, aktif, urutan) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (data["nama"], data["nip"], data["pangkat"], data["jabatan"], data["uraian"], data["selalu_ikut"],
         data["aktif"], urutan))
    db.commit()
    return cur.lastrowid


def ubah_petugas(petugas_id, data):
    _periksa_petugas(data, kecuali_id=petugas_id)
    db = ambil_db()
    db.execute("UPDATE spt_petugas SET nama = ?, nip = ?, pangkat = ?, jabatan = ?, uraian = ?, selalu_ikut = ?, "
               "aktif = ? WHERE id = ?", (data["nama"], data["nip"], data["pangkat"], data["jabatan"], data["uraian"],
                                          data["selalu_ikut"], data["aktif"], petugas_id))
    db.commit()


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


def _geser(tabel, baris_id, arah):
    """Tukar urutan dengan tetangga (arah -1 naik, +1 turun). Urutan dinomori ulang dulu agar selalu rapat."""
    db = ambil_db()
    ids = [b[0] for b in db.execute(f"SELECT id FROM {tabel} ORDER BY urutan, id")]
    if baris_id not in ids:
        return False
    i = ids.index(baris_id)
    j = i + arah
    if not 0 <= j < len(ids):
        return False
    ids[i], ids[j] = ids[j], ids[i]
    db.executemany(f"UPDATE {tabel} SET urutan = ? WHERE id = ?", [(n, x) for n, x in enumerate(ids, start=1)])
    db.commit()
    return True


def geser_petugas(petugas_id, arah):
    return _geser("spt_petugas", petugas_id, arah)


def hapus_petugas(*petugas_id):
    """Hapus satu/beberapa dari daftar. SPT yang sudah dibuat tidak berubah (petugasnya tersimpan sebagai salinan).
    Mengembalikan nama yang terhapus."""
    db = ambil_db()
    nama = []
    for pid in petugas_id:
        baris = db.execute("SELECT nama FROM spt_petugas WHERE id = ?", (pid,)).fetchone()
        if baris:
            nama.append(baris["nama"])
            db.execute("DELETE FROM spt_petugas WHERE id = ?", (pid,))
    db.commit()
    return nama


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


def pilihan_petugas_ttd():
    """Petugas (semua, urut nama) untuk "Ambil dari daftar petugas" di formulir penandatangan."""
    return sorted(daftar_petugas(), key=lambda b: b["nama"].casefold())


def baca_penandatangan(form, akhiran=""):
    """Isian penandatangan. dari_petugas<akhiran> = id petugas: kolom yang KOSONG diisi dari petugas itu (tanpa JS;
    dengan JS app.js bagian 35 sudah mengisinya di browser, dan isian yang diketik tetap menang)."""
    data = {
        "jabatan": rapikan_baris(form.get("jabatan" + akhiran, "")),
        "nama": nama_rapi(rapikan(form.get("nama" + akhiran, ""), NAMA_MAKS)),
        "pangkat": rapikan(form.get("pangkat" + akhiran, ""), NAMA_MAKS),
        "nip": rapikan(form.get("nip" + akhiran, ""), NIP_MAKS),
    }
    sumber = ambil_petugas(angka_id(form.get("dari_petugas" + akhiran, "")))
    if sumber is not None:
        for kolom in data:
            if not data[kolom]:
                data[kolom] = nama_rapi(sumber[kolom]) if kolom == "nama" else (sumber[kolom] or "")
    return data


def _periksa_penandatangan(data):
    galat = {}
    if not data["jabatan"]:
        galat["jabatan"] = "Isi jabatan penandatangan."
    if not data["nama"]:
        galat["nama"] = "Isi nama penandatangan."
    if galat:
        raise GalatIsian(galat)


def tambah_penandatangan(data):
    _periksa_penandatangan(data)
    db = ambil_db()
    ada = db.execute("SELECT COUNT(*) FROM spt_penandatangan").fetchone()[0]
    urutan = db.execute("SELECT COALESCE(MAX(urutan), 0) + 1 FROM spt_penandatangan").fetchone()[0]
    cur = db.execute("INSERT INTO spt_penandatangan (jabatan, nama, pangkat, nip, bawaan, urutan) "
                     "VALUES (?, ?, ?, ?, ?, ?)",
                     (data["jabatan"], data["nama"], data["pangkat"], data["nip"], 0 if ada else 1, urutan))
    db.commit()
    return cur.lastrowid


def ubah_penandatangan(ttd_id, data):
    _periksa_penandatangan(data)
    db = ambil_db()
    db.execute("UPDATE spt_penandatangan SET jabatan = ?, nama = ?, pangkat = ?, nip = ? WHERE id = ?",
               (data["jabatan"], data["nama"], data["pangkat"], data["nip"], ttd_id))
    db.commit()


def jadikan_bawaan(ttd_id):
    db = ambil_db()
    db.execute("UPDATE spt_penandatangan SET bawaan = CASE WHEN id = ? THEN 1 ELSE 0 END", (ttd_id,))
    db.commit()


def hapus_penandatangan(ttd_id):
    """Hapus; bila yang dihapus adalah bawaan, penandatangan pertama yang tersisa menjadi bawaan."""
    db = ambil_db()
    db.execute("DELETE FROM spt_penandatangan WHERE id = ?", (ttd_id,))
    if not db.execute("SELECT 1 FROM spt_penandatangan WHERE bawaan = 1").fetchone():
        db.execute("UPDATE spt_penandatangan SET bawaan = 1 WHERE id = "
                   "(SELECT id FROM spt_penandatangan ORDER BY urutan, id LIMIT 1)")
    db.commit()
