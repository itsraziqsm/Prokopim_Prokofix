"""Akses data Buat SPT: isian tersimpan (spt_buat), pembuatan berkas, dan penghapusan.

Setiap SPT buatan tercatat sebagai SATU batch Pemecah SPT (spt_batch.jenis = 'buat', folder instance/data/spt/<id>)
berisi SATU baris spt. Dengan begitu SPT buatan otomatis muncul di "SPT terkait" Arsip Lembur, Dashboard, dan
Cadangan, tanpa mengubah perilaku Pemecah SPT (riwayat & halaman batch Pemecah hanya menampilkan jenis 'pecah').
"Buat ulang" menulis ke batch & baris spt yang SAMA sehingga spt.id tetap (tautan dari kegiatan Lembur tidak putus).

DAFTAR HADIR LEMBUR (spt_buat.daftar_hadir = 1): dokumen kedua dari isian yang sama ("<nomor> - Daftar Hadir.docx|pdf",
templat app/templat_docx/daftar_hadir.docx dari templat_hadir.py), dibuat bersama SPT di folder batch yang sama;
nama berkasnya di spt_buat.hadir_docx/hadir_pdf. Kiri = penandatangan SPT ("Mengetahui,"), kanan = PPTK (pptk).
"""
import json
import shutil
import tempfile
from pathlib import Path

from flask import current_app

from ... import akses, progres
from ...db import ambil_db
from ..pemecah_spt import layanan as layanan_spt, pdf
from ..pemecah_spt.penamaan import bersihkan
from . import dokumen, teks, templat_hadir

NAMA_TEMPLAT = "spt.docx"              # di app/templat_docx (FOLDER_TEMPLAT; ikut Cadangan)
NAMA_TEMPLAT_HADIR = "daftar_hadir.docx"
AKHIRAN_HADIR = " - Daftar Hadir"
FORMAT_LABEL = layanan_spt.FORMAT_LABEL
MAKS_RIWAYAT = 200


def jalur_templat():
    return Path(current_app.config["FOLDER_TEMPLAT"]) / NAMA_TEMPLAT


def jalur_templat_hadir():
    """Templat Daftar Hadir; dibuat otomatis (templat_hadir.py) bila belum ada, mis. setelah memulihkan cadangan lama."""
    jalur = Path(current_app.config["FOLDER_TEMPLAT"]) / NAMA_TEMPLAT_HADIR
    if not jalur.is_file():
        templat_hadir.buat_templat(jalur)
    return jalur


class GalatBerkas(Exception):
    """Pesan aman untuk pengguna saat berkas tidak dapat dibuat/diganti."""


# ---------- Baca ----------
_PILIH = """
    SELECT sb.*, b.status AS status_batch, b.catatan, b.folder, s.id AS spt_id, s.nama_docx, s.nama_pdf
    FROM spt_buat sb
    LEFT JOIN spt_batch b ON b.id = sb.batch_id
    LEFT JOIN spt s ON s.batch_id = b.id
"""


def _ke_dict(baris):
    data = dict(baris)
    data["penandatangan"] = json.loads(data["penandatangan"] or "{}")
    data["petugas"] = json.loads(data["petugas"] or "[]")
    data["pptk"] = json.loads(data.get("pptk") or "{}")
    data["jalur_hadir_docx"] = layanan_spt.jalur_berkas_aman(data["folder"], data.get("hadir_docx"))
    data["jalur_hadir_pdf"] = layanan_spt.jalur_berkas_aman(data["folder"], data.get("hadir_pdf"))
    data["jalur_docx"] = layanan_spt.jalur_berkas_aman(data["folder"], data["nama_docx"])
    data["jalur_pdf"] = layanan_spt.jalur_berkas_aman(data["folder"], data["nama_pdf"])
    return data


def pptk_terakhir(pengguna_id):
    """PPTK yang terakhir dipakai pengguna ini (pilihan bawaan di formulir SPT baru), atau None."""
    baris = ambil_db().execute(
        "SELECT sb.pptk_id FROM spt_buat sb JOIN spt_penandatangan t ON t.id = sb.pptk_id "
        "WHERE sb.pengguna_id = ? ORDER BY sb.diubah DESC, sb.id DESC LIMIT 1", (pengguna_id,)).fetchone()
    return baris["pptk_id"] if baris else None


def daftar(pengguna_id, q=""):
    """Riwayat SPT buatan milik pengguna, terbaru dulu. q menyaring nomor, kegiatan, tokoh, dan tempat."""
    syarat, param = akses.syarat_milik("sb.pengguna_id", pengguna_id)     # milik sendiri; Admin semua
    sql = _PILIH + f" WHERE {syarat}"
    if q:
        pola = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += (" AND (sb.nomor LIKE ? ESCAPE '\\' OR sb.kegiatan LIKE ? ESCAPE '\\' "
                "OR sb.tokoh LIKE ? ESCAPE '\\' OR sb.tempat LIKE ? ESCAPE '\\')")
        param += [pola] * 4
    sql += " ORDER BY sb.id DESC LIMIT ?"
    param.append(MAKS_RIWAYAT)
    return [_ke_dict(b) for b in ambil_db().execute(sql, param).fetchall()]


def ambil(spt_buat_id, pengguna_id):
    syarat, param = akses.syarat_milik("sb.pengguna_id", pengguna_id)
    baris = ambil_db().execute(_PILIH + f" WHERE sb.id = ? AND {syarat}", (spt_buat_id, *param)).fetchone()
    return _ke_dict(baris) if baris else None


def nomor_terpakai(nomor, kecuali_batch=None):
    """SPT lain (Pemecah maupun Buat SPT, semua pengguna) yang nama berkasnya sama dengan nomor ini.
    Mengembalikan daftar {nomor, dibuat, jenis}. Nama berkas = nomor yang disanitasi, jadi '800/12' == '800-12'."""
    kunci = bersihkan(nomor, "").casefold()
    if not kunci:
        return []
    hasil = []
    for b in ambil_db().execute(
            "SELECT s.nomor, s.dibuat, b.jenis, b.id AS batch_id FROM spt s JOIN spt_batch b ON b.id = s.batch_id "
            "WHERE s.status != 'gagal' ORDER BY s.id DESC"):
        if b["batch_id"] != kecuali_batch and bersihkan(b["nomor"], "").casefold() == kunci:
            hasil.append({"nomor": b["nomor"], "dibuat": b["dibuat"], "jenis": b["jenis"]})
    return hasil


# ---------- Buat berkas ----------
def _folder_kerja():
    akar = Path(current_app.instance_path) / "tmp" / "buat_spt"
    akar.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="kerja-", dir=akar))


def cuplikan(isian):
    nama = ", ".join(p["nama"] for p in isian["petugas"] if p.get("nama"))
    return teks.kalimat(isian) + (f"\nPetugas: {nama}" if nama else "")


def _pangkat_petugas(petugas):
    """Pangkat untuk Daftar Hadir: dari salinan baris SPT, atau (SPT lama tanpa pangkat) dari daftar petugas."""
    hasil = []
    for o in petugas:
        pangkat = o.get("pangkat")
        if pangkat is None and o.get("petugas_id"):
            baris = ambil_db().execute("SELECT pangkat FROM spt_petugas WHERE id = ?", (o["petugas_id"],)).fetchone()
            pangkat = baris["pangkat"] if baris else ""
        hasil.append({**o, "pangkat": pangkat or ""})
    return hasil


def nilai_hadir(isian):
    """Nilai penanda templat Daftar Hadir: penanda SPT + PPTK."""
    pptk = isian.get("pptk") or {}
    return {**teks.nilai_penanda(isian, isian["penandatangan"]),
            "pptk_nama": teks.nama_rapi(pptk.get("nama", "")), "pptk_pangkat": pptk.get("pangkat", ""),
            "pptk_nip": pptk.get("nip", "")}


def buat_berkas(isian, kerja):
    """Word (+ PDF) SPT — dan Daftar Hadir bila dipilih — di folder kerja.
    Mengembalikan dict {docx, pdf, hadir_docx, hadir_pdf (nama|None), status, catatan}."""
    nama = bersihkan(isian["nomor"])
    jalur_docx = kerja / f"{nama}.docx"
    dengan_pdf = isian["format_keluaran"] in ("pdf", "keduanya")
    progres.tahap("Menyusun Word…", 20 if dengan_pdf else 90)
    petugas = [{**o, "nama": teks.nama_rapi(o.get("nama", ""))} for o in isian["petugas"]]   # penjaga nama kapital
    dokumen.buat_word(jalur_templat(), jalur_docx, teks.nilai_penanda(isian, isian["penandatangan"]), petugas)
    word = [jalur_docx]
    if isian.get("daftar_hadir"):
        jalur_hadir = kerja / f"{nama}{AKHIRAN_HADIR}.docx"
        dokumen.buat_word(jalur_templat_hadir(), jalur_hadir, nilai_hadir(isian), _pangkat_petugas(petugas))
        word.append(jalur_hadir)
    hasil = {"docx": None, "pdf": None, "hadir_docx": None, "hadir_pdf": None, "status": "sukses", "catatan": None}
    kunci = ("docx", "hadir_docx")
    for k, j in zip(kunci, word):
        hasil[k] = j.name
    if dengan_pdf:
        progres.tahap("Membuat PDF…", 92, len(word))
        konversi = pdf.konversi_ke_pdf(word, kerja, lambda n, _: progres.maju(n))
        for k, j in zip(kunci, word):
            if (kerja / f"{j.stem}.pdf").is_file():
                hasil[k.replace("docx", "pdf")] = f"{j.stem}.pdf"
                if isian["format_keluaran"] == "pdf":
                    j.unlink()
                    hasil[k] = None
            else:
                hasil["status"] = "sebagian"
                hasil["catatan"] = (konversi.galat or "PDF tidak dapat dibuat.") + " Hasil tersedia dalam bentuk Word."
    return hasil


def _ganti_isi_folder(folder, kerja):
    """Berkas lama di folder batch dihapus, lalu berkas baru dipindah dari folder kerja. Bila berkas lama tidak dapat
    dihapus (mis. sedang dibuka di Word), tidak ada yang diubah."""
    lama = [f for f in folder.iterdir() if f.is_file()] if folder.is_dir() else []
    cadangan = folder / ".ganti"
    try:
        cadangan.mkdir(exist_ok=True)
        dipindah = []
        try:
            for f in lama:
                f.replace(cadangan / f.name)
                dipindah.append(f)
        except OSError:
            for f in dipindah:                      # kembalikan yang sudah terlanjur dipindah
                (cadangan / f.name).replace(f)
            raise GalatBerkas("Berkas SPT lama sedang dibuka (mis. di Word atau pembaca PDF). "
                              "Tutup berkasnya lalu coba lagi.")
        folder.mkdir(parents=True, exist_ok=True)
        for f in kerja.iterdir():
            if f.is_file():
                shutil.move(str(f), str(folder / f.name))
    finally:
        shutil.rmtree(cadangan, ignore_errors=True)


def _buat_batch(db, pengguna_id, isian):
    cur = db.execute(
        "INSERT INTO spt_batch (pengguna_id, nama_berkas_asli, format_keluaran, status, jumlah, jenis) "
        "VALUES (?, ?, ?, 'proses', 1, 'buat')", (pengguna_id, "Buat SPT", isian["format_keluaran"]))
    folder = layanan_spt.folder_data() / str(cur.lastrowid)
    folder.mkdir(parents=True, exist_ok=True)
    db.execute("UPDATE spt_batch SET folder = ? WHERE id = ?", (str(folder.resolve()), cur.lastrowid))
    return cur.lastrowid, folder


def susun_pratinjau(isian, kerja):
    """[(label, jalur)] PDF untuk Buka Pratinjau (Word bila PDF gagal: dicoba lagi & dijelaskan app/cetak.py). Tidak menyimpan."""
    b = buat_berkas({**isian, "format_keluaran": "keduanya"}, kerja)
    hasil = [("SPT", kerja / (b["pdf"] or b["docx"]))]
    if b["hadir_docx"]:
        hasil.append(("Daftar Hadir", kerja / (b["hadir_pdf"] or b["hadir_docx"])))
    return hasil


def simpan_dan_buat(spt_buat_id, isian, pengguna_id):
    """Simpan isian lalu buat berkasnya. spt_buat_id None = SPT baru. Mengembalikan (id, rekaman).
    Templat rusak -> dokumen.GalatTemplat; berkas lama terkunci -> GalatBerkas (isian tidak disimpan)."""
    db = ambil_db()
    kerja = _folder_kerja()
    try:
        berkas = buat_berkas(isian, kerja)
        progres.tahap("Menyimpan…", 98)
        nama_docx, nama_pdf, status, catatan = berkas["docx"], berkas["pdf"], berkas["status"], berkas["catatan"]
        lama = ambil(spt_buat_id, pengguna_id) if spt_buat_id else None
        batch = lama and lama["batch_id"] and db.execute(
            "SELECT * FROM spt_batch WHERE id = ? AND jenis = 'buat'", (lama["batch_id"],)).fetchone()
        if batch:
            batch_id = batch["id"]
            folder = layanan_spt.folder_batch_aman(batch)
            if folder is None:
                raise GalatBerkas("Folder berkas SPT ini tidak valid.")
        else:
            batch_id, folder = _buat_batch(db, pengguna_id, isian)
        _ganti_isi_folder(folder, kerja)

        nilai = (isian["nomor"], isian["tokoh"], isian["sebutan"], isian["tanggal"], isian["jam_mulai"],
                 isian["jam_selesai"], isian["kegiatan"], isian["tempat"], isian["tanggal_penetapan"],
                 isian["penandatangan_id"], json.dumps(isian["penandatangan"], ensure_ascii=False),
                 json.dumps(isian["petugas"], ensure_ascii=False), isian["format_keluaran"], batch_id,
                 1 if isian.get("daftar_hadir") else 0, isian.get("pptk_id"),
                 json.dumps(isian.get("pptk") or {}, ensure_ascii=False), berkas["hadir_docx"], berkas["hadir_pdf"])
        if lama:
            db.execute("UPDATE spt_buat SET nomor = ?, tokoh = ?, sebutan = ?, tanggal = ?, jam_mulai = ?, "
                       "jam_selesai = ?, kegiatan = ?, tempat = ?, tanggal_penetapan = ?, penandatangan_id = ?, "
                       "penandatangan = ?, petugas = ?, format_keluaran = ?, batch_id = ?, daftar_hadir = ?, "
                       "pptk_id = ?, pptk = ?, hadir_docx = ?, hadir_pdf = ?, "
                       "diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?",
                       (*nilai, akses.pengubah() or pengguna_id, lama["id"]))
            spt_buat_id = lama["id"]
        else:
            spt_buat_id = db.execute(
                "INSERT INTO spt_buat (nomor, tokoh, sebutan, tanggal, jam_mulai, jam_selesai, kegiatan, tempat, "
                "tanggal_penetapan, penandatangan_id, penandatangan, petugas, format_keluaran, batch_id, "
                "daftar_hadir, pptk_id, pptk, hadir_docx, hadir_pdf, pengguna_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (*nilai, pengguna_id)).lastrowid

        ada_spt = db.execute("SELECT id FROM spt WHERE batch_id = ?", (batch_id,)).fetchone()
        nilai_spt = (isian["nomor"], nama_docx, nama_pdf, cuplikan(isian), status, catatan)
        if ada_spt:
            db.execute("UPDATE spt SET nomor = ?, nama_docx = ?, nama_pdf = ?, cuplikan = ?, status = ?, galat = ? "
                       "WHERE id = ?", (*nilai_spt, ada_spt["id"]))
        else:
            db.execute("INSERT INTO spt (nomor, nama_docx, nama_pdf, cuplikan, status, galat, batch_id, urutan) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, 1)", (*nilai_spt, batch_id))
        db.execute("UPDATE spt_batch SET format_keluaran = ?, jumlah = 1, status = ?, catatan = ?, tahap = NULL "
                   "WHERE id = ?", (isian["format_keluaran"], status, catatan, batch_id))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        shutil.rmtree(kerja, ignore_errors=True)
    return spt_buat_id, ambil(spt_buat_id, pengguna_id)


# ---------- Hapus ----------
def hapus(rekaman):
    """Hapus berkas + batch + baris spt (lewat Pemecah SPT: kegiatan Lembur yang memakainya menjadi tanpa SPT),
    lalu isian SPT-nya. Berkas terkunci -> layanan_spt.GalatHapus dan tidak ada yang dihapus."""
    db = ambil_db()
    if rekaman["batch_id"]:
        batch = db.execute("SELECT * FROM spt_batch WHERE id = ? AND jenis = 'buat'",
                           (rekaman["batch_id"],)).fetchone()
        if batch is not None:
            layanan_spt.hapus_batch(batch)
    db.execute("DELETE FROM spt_buat WHERE id = ?", (rekaman["id"],))
    db.commit()
