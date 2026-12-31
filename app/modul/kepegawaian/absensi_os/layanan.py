"""Data Absensi OS: satu rekaman per bulan (tabel absensi_os) + berkas di instance/data/absensi_os/<id>/.

Pegawai disimpan sebagai salinan JSON [{id, nama, ikut, sakit, izin, tanpa, keterangan}]; namanya mengikuti Pengaturan
selama pegawai itu masih terdaftar. Berkas dibuat dulu di folder kerja, baru berkas lama diganti (terkunci -> GalatBerkas).
"""
import json
import shutil
import sqlite3
import tempfile
from datetime import date
from pathlib import Path

from flask import current_app
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from .... import akses, progres
from ....db import ambil_db
from ...buat_spt import pengaturan
from ...pemecah_spt import pdf
from ...protokol.boarding_pass.layanan import GalatBerkas, _ganti_isi_folder
from ...protokol.jadwal_kegiatan.layanan import bentrok
from ..presensi import dokumen
from . import excel, pegawai, teks

__all__ = ["GalatBerkas", "bentrok"]
GalatTemplat = dokumen.GalatTemplat
NAMA_TEMPLAT = "absensi_os_nota.docx"
KETERANGAN_MAKS = 120
F4_MENDATAR = (330 / 25.4 * 72, 210 / 25.4 * 72)        # poin


# ---------- Folder ----------
def folder_absensi(absensi_id):
    """instance/data/absensi_os/<id> — HANYA bila jalurnya persis di bawah folder data (tanpa symlink)."""
    akar = Path(current_app.instance_path) / "data" / "absensi_os"
    folder = (akar / str(int(absensi_id))).resolve()
    if folder.parent != akar.resolve() or folder.name != str(int(absensi_id)):
        raise GalatBerkas("Folder berkas absensi ini tidak valid.")
    return folder


def _jalur(absensi_id, nama):
    if not nama:
        return None
    folder = folder_absensi(absensi_id)
    jalur = (folder / nama).resolve()
    return jalur if jalur.parent == folder and jalur.is_file() else None


# ---------- Baca ----------
def _ke_dict(b):
    data = dict(b)
    for k in ("libur", "pegawai", "penandatangan"):
        data[k] = json.loads(data[k])
    data["periode"] = teks.periode_teks(data["bulan"])
    data["hari_kerja"] = teks.hari_kerja(data["bulan"], data["libur"])
    return data


def daftar():
    return [_ke_dict(b) for b in ambil_db().execute(
        "SELECT a.*, (SELECT COUNT(*) FROM absensi_os_berkas b WHERE b.absensi_id = a.id) AS jumlah_berkas "
        "FROM absensi_os a ORDER BY a.bulan DESC")]


def ambil(absensi_id):
    b = ambil_db().execute("SELECT * FROM absensi_os WHERE id = ?", (absensi_id,)).fetchone()
    return _ke_dict(b) if b else None


def daftar_berkas(absensi_id):
    hasil = [dict(b) for b in ambil_db().execute("SELECT * FROM absensi_os_berkas WHERE absensi_id = ?", (absensi_id,))]
    urutan = list(teks.JENIS)
    for b in hasil:
        b["label"] = teks.JENIS[b["jenis"]]
        b["jalur_asli"], b["jalur_pdf"] = _jalur(absensi_id, b["nama_asli"]), _jalur(absensi_id, b["nama_pdf"])
    return sorted(hasil, key=lambda b: urutan.index(b["jenis"]))


def ambil_berkas(berkas_id):
    b = ambil_db().execute("SELECT * FROM absensi_os_berkas WHERE id = ?", (berkas_id,)).fetchone()
    return next((x for x in daftar_berkas(b["absensi_id"]) if x["id"] == berkas_id), None) if b else None


def _orang(id_, nama, ikut):
    return {"id": id_, "nama": nama, "ikut": ikut, "sakit": 0, "izin": 0, "tanpa": 0, "keterangan": ""}


def baris_pegawai(absensi, sudah_dibuat):
    """Baris formulir: pegawai tersimpan (nama terbaru dari Pengaturan) + pegawai terdaftar yang belum ada di sini.
    Yang baru didaftarkan langsung ikut selama berkas bulan itu belum pernah dibuat."""
    terdaftar = {p["id"]: p["nama"] for p in pegawai.daftar()}
    baris = [{**o, "nama": terdaftar.get(o["id"], o["nama"])} for o in absensi["pegawai"]]
    ada = {o["id"] for o in baris}
    # Yang sudah dihapus dari Pengaturan & tidak ikut tidak perlu ditawarkan lagi
    baris = [o for o in baris if o["ikut"] or o["id"] in terdaftar]
    baris += [_orang(i, n, not sudah_dibuat) for i, n in terdaftar.items() if i not in ada]
    return sorted(baris, key=lambda o: o["nama"].casefold())


# ---------- Simpan ----------
def _cuplikan(bulan, baris):
    return " ".join([teks.periode_teks(bulan), *(o["nama"] for o in baris if o["ikut"])])


def buat(bulan, pengguna_id):
    """(id, baru?). Satu rekaman per bulan: bulan yang sudah ada dibuka, bukan digandakan."""
    db = ambil_db()
    ttd = pengaturan.penandatangan_bawaan()
    baris = [_orang(p["id"], p["nama"], True) for p in pegawai.daftar()]
    akhir = teks.tanggal_bulan(bulan)[-1]
    try:
        id_ = db.execute(
            "INSERT INTO absensi_os (pengguna_id, bulan, tanggal, penandatangan_id, penandatangan, pegawai, cuplikan) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (pengguna_id, bulan, akhir.isoformat(), ttd["id"] if ttd else None,
             json.dumps(pengaturan.salinan_penandatangan(ttd) if ttd else {}, ensure_ascii=False),
             json.dumps(baris, ensure_ascii=False), _cuplikan(bulan, baris))).lastrowid
        db.commit()
        return id_, True
    except sqlite3.IntegrityError:
        db.rollback()
        return db.execute("SELECT id FROM absensi_os WHERE bulan = ?", (bulan,)).fetchone()["id"], False


def _penandatangan(absensi, isian):
    """(baris | None, salinan). Penandatangan yang sudah dihapus dari Pengaturan: salinan lama tetap dipakai."""
    ttd = pengaturan.ambil_penandatangan(isian["penandatangan_id"]) if isian["penandatangan_id"] else None
    return ttd, pengaturan.salinan_penandatangan(ttd) if ttd else absensi["penandatangan"]


def dengan_isian(absensi, isian):
    """Absensi seolah-olah isian formulir sudah disimpan (untuk Buka Pratinjau)."""
    return {**absensi, **isian, "penandatangan": _penandatangan(absensi, isian)[1],
            "hari_kerja": teks.hari_kerja(absensi["bulan"], isian["libur"])}


def simpan(absensi, isian):
    """isian: libur, nomor, tanggal, penandatangan_id, pegawai. diubah & perlu_buat hanya naik bila ada yang berbeda."""
    ttd, salinan = _penandatangan(absensi, isian)
    baru = {**{k: isian[k] for k in ("libur", "nomor", "tanggal", "pegawai")}, "penandatangan": salinan}
    if all(absensi[k] == v for k, v in baru.items()):
        return False
    db = ambil_db()
    db.execute(
        "UPDATE absensi_os SET libur = ?, nomor = ?, tanggal = ?, pegawai = ?, penandatangan = ?, penandatangan_id = ?, "
        "cuplikan = ?, perlu_buat = 1, diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?",
        (json.dumps(baru["libur"]), baru["nomor"], baru["tanggal"], json.dumps(baru["pegawai"], ensure_ascii=False),
         json.dumps(salinan, ensure_ascii=False), ttd["id"] if ttd else None, _cuplikan(absensi["bulan"], baru["pegawai"]),
         akses.pengubah(), absensi["id"]))
    db.commit()
    return True


def kekurangan(absensi):
    """Alasan berkas belum bisa dibuat (kosong = bisa)."""
    hasil = []
    if not any(o["ikut"] for o in absensi["pegawai"]):
        hasil.append("Pilih minimal satu pegawai")
    if not absensi["penandatangan"].get("nama"):
        hasil.append("Pilih penandatangan")
    return hasil


# ---------- Berkas ----------
def pas_f4(jalur):
    """Halaman PDF dari Excel (Folio 21,6 x 33 cm) dipotong rata kiri-kanan/atas-bawah menjadi tepat F4 21 x 33 cm;
    yang terpotong hanya tepi putih 3 mm. Halaman berukuran lain dibiarkan."""
    tulis = PdfWriter(clone_from=str(jalur))
    for hal in tulis.pages:
        kotak = hal.mediabox
        l, t = float(kotak.width), float(kotak.height)
        if hal.get("/Rotate") or not (F4_MENDATAR[0] - 2 <= l <= F4_MENDATAR[0] + 20 and F4_MENDATAR[1] - 2 <= t <= F4_MENDATAR[1] + 20):
            continue
        dx, dy = (l - F4_MENDATAR[0]) / 2, (t - F4_MENDATAR[1]) / 2
        baru = RectangleObject((float(kotak.left) + dx, float(kotak.bottom) + dy, float(kotak.right) - dx, float(kotak.top) - dy))
        for nama in ("mediabox", "cropbox", "trimbox", "bleedbox", "artbox"):
            setattr(hal, nama, baru)
    tulis.write(str(jalur))


def _gabungkan(daftar_pdf, tujuan, judul):
    tulis = PdfWriter()
    for jalur, bookmark in daftar_pdf:
        tulis.append(PdfReader(str(jalur)), outline_item=bookmark)
    tulis.add_metadata({"/Title": judul})
    tulis.write(str(tujuan))


def _susun(absensi, kerja, dengan_gabungan=True):
    """Tulis semua dokumen ke folder kerja -> (asli {jenis: Word/Excel}, jadi {jenis: PDF}, sebab PDF tidak lengkap | None)."""
    bulan, ttd = absensi["bulan"], absensi["penandatangan"]
    asli = {j: kerja / (teks.nama_berkas(j, bulan) + e) for j, e in (("nota", ".docx"), ("daftar", ".xlsx"))}
    progres.tahap("Menyusun berkas…", 15)
    dokumen.buat_word(Path(current_app.config["FOLDER_TEMPLAT"]) / NAMA_TEMPLAT, asli["nota"], {
        "periode": absensi["periode"], "nomor": absensi["nomor"], "tanggal": teks.tanggal_nota(absensi["tanggal"], bulan),
        "ttd_jabatan": "\n".join(teks.baris_jabatan(ttd["jabatan"])), "ttd_nama": ttd["nama"],
        "ttd_pangkat": ttd.get("pangkat") or "", "ttd_nip": ttd.get("nip") or ""})
    excel.buat_excel(asli["daftar"], {**absensi, "pegawai": [o for o in absensi["pegawai"] if o["ikut"]]})
    progres.tahap("Membuat PDF…", 85, len(asli))
    hasil = pdf.konversi_ke_pdf(list(asli.values()), kerja, lambda n, _: progres.maju(n))
    jadi = {j: a.with_suffix(".pdf") for j, a in asli.items() if a.with_suffix(".pdf").is_file()}
    if "daftar" in jadi:
        pas_f4(jadi["daftar"])
    if len(jadi) < len(asli):
        return asli, jadi, hasil.galat or "Sebagian PDF tidak dapat dibuat."
    if dengan_gabungan:
        progres.tahap("Menggabungkan…", 95)
        nama = teks.nama_berkas("gabungan", bulan)
        jadi["gabungan"] = kerja / f"{nama}.pdf"
        _gabungkan([(jadi[j], teks.JENIS[j]) for j in asli], jadi["gabungan"], nama)
    return asli, jadi, None


def susun_pratinjau(absensi, kerja):
    """[(label, jalur PDF)] untuk Buka Pratinjau; tidak menyimpan apa pun."""
    asli, jadi, sebab = _susun(absensi, kerja, dengan_gabungan=False)
    if sebab:
        raise GalatBerkas(sebab)
    return [(teks.JENIS[j], jadi[j]) for j in asli]


def buat_berkas(absensi):
    """Buat ulang semua berkas. Mengembalikan catatan (None = lengkap)."""
    akar_tmp = Path(current_app.instance_path) / "tmp" / "absensi_os"
    akar_tmp.mkdir(parents=True, exist_ok=True)
    kerja = Path(tempfile.mkdtemp(prefix="kerja-", dir=akar_tmp))
    db = ambil_db()
    try:
        asli, jadi, sebab = _susun(absensi, kerja)
        catatan = f"{sebab} Word dan Excel tetap tersedia." if sebab else None
        progres.tahap("Menyimpan…", 98)
        db.execute("DELETE FROM absensi_os_berkas WHERE absensi_id = ?", (absensi["id"],))
        for jenis in teks.JENIS:
            if jenis in asli or jenis in jadi:
                db.execute("INSERT INTO absensi_os_berkas (absensi_id, jenis, nama_asli, nama_pdf) VALUES (?, ?, ?, ?)",
                           (absensi["id"], jenis, asli[jenis].name if jenis in asli else None,
                            jadi[jenis].name if jenis in jadi else None))
        db.execute("UPDATE absensi_os SET status = ?, catatan = ?, perlu_buat = 0 WHERE id = ?",
                   ("sebagian" if catatan else "sukses", catatan, absensi["id"]))
        _ganti_isi_folder(folder_absensi(absensi["id"]), kerja)
        db.commit()
        return catatan
    except Exception:
        db.rollback()
        raise
    finally:
        shutil.rmtree(kerja, ignore_errors=True)


def hapus(absensi):
    """Berkas dulu, baru rekamannya. Berkas terkunci -> GalatBerkas dan rekaman dipertahankan."""
    folder = folder_absensi(absensi["id"])
    if folder.is_dir():
        try:
            shutil.rmtree(folder)
        except OSError:
            raise GalatBerkas("Berkasnya sedang dibuka (mis. di Word atau Excel). Tutup berkasnya lalu coba lagi.")
    db = ambil_db()
    db.execute("DELETE FROM absensi_os WHERE id = ?", (absensi["id"],))
    db.commit()


def tanggal_sah(nilai):
    """'' | ISO sah; selain itu ValueError."""
    return date.fromisoformat(nilai).isoformat() if nilai else ""
