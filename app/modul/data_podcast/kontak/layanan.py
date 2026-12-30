"""Database Kontak OPD: opd -> opd_kontak, opd_pertanyaan -> opd_penerima. Data bersama semua pemegang fitur + Admin.

Penerima menyimpan SALINAN nama/jabatan/tujuan: selama belum ditandai terkirim salinannya mengikuti kontak, setelah itu
tidak berubah lagi (riwayat). Isi pertanyaan terkunci begitu ada yang ditandai terkirim.
"""
import sqlite3

from flask import g

from .... import akses
from ....db import ambil_db
from . import teks

SALURAN = {"wa": "WhatsApp", "email": "Email"}
STATUS = {"belum": ("Belum dikirim", "netral"), "terkirim": ("Terkirim", "peringatan"), "dijawab": ("Sudah dijawab", "siap")}
_STATUS_SQL = """CASE WHEN p.dijawab THEN 'dijawab'
    WHEN EXISTS (SELECT 1 FROM opd_penerima x WHERE x.pertanyaan_id = p.id AND x.dikirim IS NOT NULL) THEN 'terkirim'
    ELSE 'belum' END"""


class NamaDipakai(ValueError):
    """Nama OPD sudah terdaftar."""


def _pengguna():
    return akses.pengubah() or (g.pengguna["id"] if g.get("pengguna") else None)


# ---------- OPD ----------
def daftar_opd():
    """Semua OPD urut nama, dengan jumlah kontak & pertanyaan (satu kueri)."""
    return ambil_db().execute(f"""
        SELECT o.*, (SELECT COUNT(*) FROM opd_kontak k WHERE k.opd_id = o.id) AS jumlah_kontak,
               (SELECT group_concat(k.nama, ', ') FROM opd_kontak k WHERE k.opd_id = o.id) AS nama_kontak,
               COALESCE(s.total, 0) AS jumlah_pertanyaan, COALESCE(s.menunggu, 0) AS menunggu
        FROM opd o LEFT JOIN (SELECT p.opd_id, COUNT(*) AS total, SUM({_STATUS_SQL} = 'terkirim') AS menunggu
                              FROM opd_pertanyaan p GROUP BY p.opd_id) s ON s.opd_id = o.id
        ORDER BY o.nama COLLATE NOCASE""").fetchall()


def ambil_opd(opd_id):
    return ambil_db().execute("SELECT * FROM opd WHERE id = ?", (opd_id,)).fetchone()


def kontak_opd(opd_id):
    return ambil_db().execute("SELECT * FROM opd_kontak WHERE opd_id = ? ORDER BY id", (opd_id,)).fetchall()


def simpan_opd(opd_id, nama, pj, kontak):
    """Simpan OPD beserta kontaknya dalam satu transaksi. opd_id None = baru. kontak = [{id|None, nama, jabatan, wa,
    email, catatan}]; id milik OPD lain diabaikan. Mengembalikan id OPD. Nama kembar -> NamaDipakai."""
    db = ambil_db()
    try:
        if opd_id is None:
            opd_id = db.execute("INSERT INTO opd (nama, nama_normal, pj, pengguna_id) VALUES (?, ?, ?, ?)",
                                (nama, teks.normal(nama), pj, _pengguna())).lastrowid
        else:
            db.execute("UPDATE opd SET nama = ?, nama_normal = ?, pj = ?, diubah = datetime('now', 'localtime'), "
                       "diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?",
                       (nama, teks.normal(nama), pj, _pengguna(), opd_id))
        for k in kontak:
            _simpan_kontak(db, opd_id, k)
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise NamaDipakai from None
    except Exception:
        db.rollback()
        raise
    return opd_id


def _simpan_kontak(db, opd_id, k):
    nilai = (k["nama"], k["jabatan"], k["wa"], k["email"], k["catatan"])
    if k.get("id") is None:
        db.execute("INSERT INTO opd_kontak (nama, jabatan, wa, email, catatan, opd_id) VALUES (?, ?, ?, ?, ?, ?)",
                   (*nilai, opd_id))
        return
    if not db.execute("UPDATE opd_kontak SET nama = ?, jabatan = ?, wa = ?, email = ?, catatan = ? WHERE id = ? AND opd_id = ?",
                      (*nilai, k["id"], opd_id)).rowcount:
        return
    # Penerima yang belum terkirim mengikuti kontak; salurannya dihapus bila nomor/emailnya dikosongkan
    for saluran in SALURAN:
        db.execute("UPDATE opd_penerima SET nama = ?, jabatan = ?, tujuan = ? "
                   "WHERE kontak_id = ? AND saluran = ? AND dikirim IS NULL",
                   (k["nama"], k["jabatan"], k[saluran], k["id"], saluran))
    db.execute("DELETE FROM opd_penerima WHERE kontak_id = ? AND dikirim IS NULL AND tujuan = ''", (k["id"],))


def hapus_kontak(opd_id, kontak_id):
    """Nama kontak yang dihapus, atau None. Riwayat yang sudah terkirim tetap menyimpan namanya."""
    db = ambil_db()
    baris = db.execute("SELECT nama FROM opd_kontak WHERE id = ? AND opd_id = ?", (kontak_id, opd_id)).fetchone()
    if baris is None:
        return None
    db.execute("DELETE FROM opd_penerima WHERE kontak_id = ? AND dikirim IS NULL", (kontak_id,))
    db.execute("DELETE FROM opd_kontak WHERE id = ?", (kontak_id,))
    db.commit()
    return baris["nama"]


def hapus_opd(opd_id):
    db = ambil_db()
    db.execute("DELETE FROM opd WHERE id = ?", (opd_id,))
    db.commit()


def impor(baris, perbarui=False):
    """Masukkan hasil impor.baris_kontak() dalam satu transaksi. Kontak sama = nomor WA sama atau nama sama di OPD itu:
    dilewati, atau (perbarui) kolom yang terisi di berkas menggantikan. Kolom kosong di berkas tidak pernah mengosongkan."""
    db = ambil_db()
    hasil = {"opd": 0, "ditambah": 0, "diperbarui": 0, "dilewati": 0, "catatan": []}
    opd = {o["nama_normal"]: dict(o) for o in db.execute("SELECT id, nama, nama_normal, pj FROM opd")}
    try:
        for b in baris:
            normal = teks.normal(b["opd"])
            if not normal:
                hasil["catatan"].append(f"baris {b['baris']}: OPD kosong, dilewati")
                continue
            o = opd.get(normal)
            if o is None:
                oid = db.execute("INSERT INTO opd (nama, nama_normal, pj, pengguna_id) VALUES (?, ?, ?, ?)",
                                 (b["opd"], normal, b["pj"], _pengguna())).lastrowid
                o = opd[normal] = {"id": oid, "nama": b["opd"], "pj": b["pj"]}
                hasil["opd"] += 1
            elif b["pj"] and b["pj"] != o["pj"] and (perbarui or not o["pj"]):
                db.execute("UPDATE opd SET pj = ? WHERE id = ?", (b["pj"], o["id"]))
                o["pj"] = b["pj"]
            data = {k: b[k] or "" for k in ("nama", "jabatan", "wa", "email", "catatan")}
            if b["wa"] is None:
                hasil["catatan"].append(f"baris {b['baris']}: nomor WA tidak bisa dipakai, dikosongkan")
            if data["email"] and not teks.email_sah(data["email"]):
                hasil["catatan"].append(f"baris {b['baris']}: email tidak sah, dikosongkan")
                data["email"] = ""
            if not data["nama"]:
                if data["wa"] or data["email"]:
                    hasil["catatan"].append(f"baris {b['baris']}: nama kontak kosong, kontak dilewati")
                continue
            lama = next((k for k in kontak_opd(o["id"]) if (data["wa"] and k["wa"] == data["wa"])
                         or teks.normal(k["nama"]) == teks.normal(data["nama"])), None)
            if lama is None:
                _simpan_kontak(db, o["id"], data)
                hasil["ditambah"] += 1
            elif perbarui and any(v and v != lama[k] for k, v in data.items()):
                _simpan_kontak(db, o["id"], {"id": lama["id"], **{k: v or lama[k] for k, v in data.items()}})
                hasil["diperbarui"] += 1
            else:
                hasil["dilewati"] += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    return hasil


# ---------- Pertanyaan ----------
def riwayat(opd_id):
    return ambil_db().execute(f"""
        SELECT p.*, {_STATUS_SQL} AS status,
               (SELECT group_concat(nama, ', ') FROM (SELECT DISTINCT r.nama FROM opd_penerima r
                                                      WHERE r.pertanyaan_id = p.id ORDER BY r.id)) AS nama_penerima
        FROM opd_pertanyaan p WHERE p.opd_id = ? ORDER BY p.id DESC""", (opd_id,)).fetchall()


def ambil_pertanyaan(pertanyaan_id):
    return ambil_db().execute(f"SELECT p.*, {_STATUS_SQL} AS status FROM opd_pertanyaan p WHERE p.id = ?",
                              (pertanyaan_id,)).fetchone()


def penerima(pertanyaan_id):
    return ambil_db().execute("SELECT * FROM opd_penerima WHERE pertanyaan_id = ? ORDER BY id", (pertanyaan_id,)).fetchall()


def kalimat_terakhir():
    """(pembuka, penutup) dari pertanyaan terakhir, atau kalimat bawaan."""
    b = ambil_db().execute("SELECT pembuka, penutup FROM opd_pertanyaan ORDER BY id DESC LIMIT 1").fetchone()
    return (b["pembuka"], b["penutup"]) if b else (teks.PEMBUKA_BAWAAN, teks.PENUTUP_BAWAAN)


def simpan_pertanyaan(pertanyaan_id, opd_id, isian, pilihan):
    """pilihan = {(saluran, kontak_id)} yang dicentang. Isi hanya diubah bila belum ada yang terkirim; penerima yang sudah
    terkirim tidak pernah dilepas. Mengembalikan id."""
    db = ambil_db()
    nilai = (isian["perihal"], isian["pembuka"], isian["pertanyaan"], isian["penutup"])
    try:
        if pertanyaan_id is None:
            pertanyaan_id = db.execute("INSERT INTO opd_pertanyaan (perihal, pembuka, pertanyaan, penutup, opd_id, pengguna_id) "
                                       "VALUES (?, ?, ?, ?, ?, ?)", (*nilai, opd_id, _pengguna())).lastrowid
        elif not any(r["dikirim"] for r in penerima(pertanyaan_id)):
            db.execute("UPDATE opd_pertanyaan SET perihal = ?, pembuka = ?, pertanyaan = ?, penutup = ? WHERE id = ?",
                       (*nilai, pertanyaan_id))
            _sentuh(db, pertanyaan_id)
        ada = {(r["saluran"], r["kontak_id"]): r for r in penerima(pertanyaan_id)}
        for kunci_lama, r in ada.items():
            if kunci_lama not in pilihan and not r["dikirim"]:
                db.execute("DELETE FROM opd_penerima WHERE id = ?", (r["id"],))
        for k in kontak_opd(opd_id):
            for saluran in SALURAN:
                if (saluran, k["id"]) in pilihan and (saluran, k["id"]) not in ada and k[saluran]:
                    db.execute("INSERT INTO opd_penerima (pertanyaan_id, kontak_id, saluran, nama, jabatan, tujuan) "
                               "VALUES (?, ?, ?, ?, ?, ?)",
                               (pertanyaan_id, k["id"], saluran, k["nama"], k["jabatan"], k[saluran]))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return pertanyaan_id


def _sentuh(db, pertanyaan_id):
    db.execute("UPDATE opd_pertanyaan SET diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) "
               "WHERE id = ?", (_pengguna(), pertanyaan_id))


def tandai_kirim(pertanyaan_id, penerima_id, terkirim):
    """Tandai/lepas tanda terkirim satu penerima. Mengembalikan baris penerima atau None."""
    db = ambil_db()
    r = db.execute("SELECT * FROM opd_penerima WHERE id = ? AND pertanyaan_id = ?", (penerima_id, pertanyaan_id)).fetchone()
    if r is None:
        return None
    if bool(r["dikirim"]) != terkirim:
        if terkirim:
            db.execute("UPDATE opd_penerima SET dikirim = datetime('now', 'localtime'), dikirim_oleh = ? WHERE id = ?",
                       (_pengguna(), penerima_id))
        else:
            db.execute("UPDATE opd_penerima SET dikirim = NULL, dikirim_oleh = NULL WHERE id = ?", (penerima_id,))
        _sentuh(db, pertanyaan_id)
        db.commit()
    return r


def simpan_jawaban(pertanyaan_id, jawaban, dijawab):
    db = ambil_db()
    db.execute("UPDATE opd_pertanyaan SET jawaban = ?, dijawab = ? WHERE id = ?", (jawaban, int(dijawab), pertanyaan_id))
    _sentuh(db, pertanyaan_id)
    db.commit()


def hapus_pertanyaan(pertanyaan_id):
    db = ambil_db()
    db.execute("DELETE FROM opd_pertanyaan WHERE id = ?", (pertanyaan_id,))
    db.commit()
