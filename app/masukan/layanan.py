"""Masukan: database, lampiran, log terkait, email di latar, dan hitungan notifikasi Admin.

Lampiran di instance/data/masukan/<id>/<acak>.<ext>; folder dihitung dari id (tanpa kolom jalur). Gambar disimpan
ulang lewat Pillow sehingga metadata (mis. lokasi GPS) tidak ikut; dokumen diperiksa tandanya lalu disimpan apa adanya.
"""
import io
import json
import re
import secrets
import shutil
import threading
import time
import zipfile
from pathlib import Path

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError

from ..db import ambil_db
from ..modules_registry import cari_modul
from . import isian as isian_murni, surel
from .catatan_galat import PENANGKAP

MAKS_LAMPIRAN = 5
MAKS_BYTE = 10 * 1024 * 1024
PIKSEL_MAKS = 60_000_000
SISI_MAKS = 2560                    # tangkapan layar tetap terbaca
MAKS_LAMPIRAN_EMAIL = 15 * 1024 * 1024   # Gmail menolak email > 25 MB setelah penyandian
MAKS_PER_JAM = 10                   # kiriman per akun per jam (menahan banjir email)
JEDA_ULANG = (10, 60)               # detik sebelum percobaan email ke-2 & ke-3
GAMBAR = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
DOKUMEN = {".pdf": "application/pdf",
           ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
           ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
MIME = {".jpg": "image/jpeg", ".png": "image/png", **DOKUMEN}
_POLA_BERKAS = re.compile(r"\A[0-9a-f]{16}\.(jpg|png|pdf|docx|xlsx)\Z")


class GalatLampiran(Exception):
    """Pesan aman untuk pengguna."""


# ---------- Lampiran ----------
def folder(masukan_id):
    return Path(current_app.instance_path) / "data" / "masukan" / str(int(masukan_id))


def jalur_lampiran(lampiran):
    """Jalur berkas satu baris masukan_lampiran; None bila nama tak sah / berkas tidak ada."""
    if not _POLA_BERKAS.match(lampiran["berkas"]):
        return None
    induk = folder(lampiran["masukan_id"]).resolve()
    p = (induk / lampiran["berkas"]).resolve()
    return p if p.parent == induk and p.is_file() else None


def _olah_gambar(nama, data):
    try:
        with Image.open(io.BytesIO(data)) as uji:
            uji.verify()
        gambar = Image.open(io.BytesIO(data))
        if gambar.width * gambar.height > PIKSEL_MAKS:
            raise GalatLampiran(f"{nama}: resolusi gambar terlalu besar.")
        asal_foto = gambar.format in ("JPEG", "MPO")
        gambar = ImageOps.exif_transpose(gambar).convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise GalatLampiran(f"{nama}: bukan gambar yang valid atau rusak.")
    gambar.thumbnail((SISI_MAKS, SISI_MAKS))
    keluar = io.BytesIO()
    if asal_foto:
        gambar.save(keluar, "JPEG", quality=85)
        return ".jpg", keluar.getvalue()
    gambar.save(keluar, "PNG", optimize=True)        # tangkapan layar: teks tetap tajam
    return ".png", keluar.getvalue()


def _periksa_dokumen(nama, akhiran, data):
    if akhiran == ".pdf":
        sah = b"%PDF-" in data[:1024]
    else:
        inti = "word/document.xml" if akhiran == ".docx" else "xl/workbook.xml"
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                sah = inti in z.namelist()
        except zipfile.BadZipFile:
            sah = False
    if not sah:
        raise GalatLampiran(f"{nama}: isi berkas tidak sesuai jenisnya.")


def siapkan_lampiran(berkas, hanya_gambar=False):
    """[(nama asli, akhiran, byte)] dari request.files.getlist(). Melempar GalatLampiran."""
    berkas = [b for b in berkas if b and b.filename]
    if len(berkas) > MAKS_LAMPIRAN:
        raise GalatLampiran(f"Maksimal {MAKS_LAMPIRAN} berkas.")
    hasil = []
    for b in berkas:
        nama = isian_murni.satu_baris(re.split(r"[\\/]", isian_murni.rapikan(b.filename))[-1], 120) or "lampiran"
        akhiran = Path(b.filename).suffix.lower()
        data = b.read(MAKS_BYTE + 1)
        if len(data) > MAKS_BYTE:
            raise GalatLampiran(f"{nama}: lebih dari {MAKS_BYTE // 1048576} MB.")
        if akhiran in GAMBAR:
            hasil.append((nama, *_olah_gambar(nama, data)))
        elif akhiran in DOKUMEN and not hanya_gambar:
            _periksa_dokumen(nama, akhiran, data)
            hasil.append((nama, akhiran, data))
        else:
            raise GalatLampiran(f"{nama}: jenis berkas tidak didukung.")
    return hasil


# ---------- Log terkait (laporan bug) ----------
def susun_catatan(pengguna_id, alat="", halaman="", peramban=""):
    """Teks teknis untuk laporan bug: galat server & aktivitas milik pelapor. Lokasi berkas tidak disertakan."""
    db = ambil_db()
    kolom = "SELECT waktu, modul, aksi, status, detail FROM log_proses WHERE pengguna_id = ?"
    terbaru = db.execute(kolom + " ORDER BY id DESC LIMIT 20", (pengguna_id,)).fetchall()
    terkait = db.execute(kolom + " AND modul = ? ORDER BY id DESC LIMIT 10",
                         (pengguna_id, alat)).fetchall() if alat else []

    def baris(b):
        detail = isian_murni.satu_baris(b["detail"], 300)
        return f"{b['waktu']} [{b['modul']}] {b['aksi']} - {b['status']}" + (f": {detail}" if detail else "")

    bagian = [f"Halaman asal: {halaman or '-'}\nPeramban: {isian_murni.satu_baris(peramban, 300) or '-'}"]
    galat = PENANGKAP.milik(pengguna_id)
    if galat:
        bagian.append("GALAT SERVER\n" + "\n\n".join(f"{x['waktu']} {x['alamat']}\n{x['teks']}" for x in galat))
    if terkait:
        bagian.append(f"AKTIVITAS {cari_modul(alat)['nama']}\n" + "\n".join(map(baris, terkait)))
    bagian.append("AKTIVITAS TERAKHIR\n" + ("\n".join(map(baris, terbaru)) or "-"))
    return "\n\n".join(bagian)


# ---------- Database ----------
def terlalu_sering(pengguna_id):
    return ambil_db().execute(
        "SELECT COUNT(*) FROM masukan WHERE pengguna_id = ? AND dibuat > datetime('now', 'localtime', '-1 hour')",
        (pengguna_id,)).fetchone()[0] >= MAKS_PER_JAM


def buat(jenis, pengguna_id, isian, lampiran=(), catatan=""):
    """Simpan masukan + lampirannya, lalu kirim email di latar. Mengembalikan id."""
    db = ambil_db()
    mid = db.execute(
        "INSERT INTO masukan (jenis, pengguna_id, judul, isian, catatan, surel) VALUES (?, ?, ?, ?, ?, ?)",
        (jenis, pengguna_id, isian_murni.judul(jenis, isian), json.dumps(isian, ensure_ascii=False), catatan,
         "antre" if surel.baca(current_app.instance_path) else "mati")).lastrowid
    try:
        if lampiran:
            folder(mid).mkdir(parents=True, exist_ok=True)
        for nama, akhiran, data in lampiran:
            berkas = secrets.token_hex(8) + akhiran
            (folder(mid) / berkas).write_bytes(data)
            db.execute("INSERT INTO masukan_lampiran (masukan_id, nama_asli, berkas, ukuran) VALUES (?, ?, ?, ?)",
                       (mid, nama, berkas, len(data)))
        db.commit()
    except OSError:
        db.rollback()
        shutil.rmtree(folder(mid), ignore_errors=True)
        raise
    kirim_latar(mid)
    return mid


def ambil(masukan_id):
    baris = ambil_db().execute(
        "SELECT m.*, p.nama_lengkap AS nama_pengirim, p.peran AS peran_pengirim FROM masukan m "
        "LEFT JOIN pengguna p ON p.id = m.pengguna_id WHERE m.id = ?", (masukan_id,)).fetchone()
    return dict(baris, isian=json.loads(baris["isian"])) if baris else None


def daftar_lampiran(masukan_id):
    return ambil_db().execute("SELECT * FROM masukan_lampiran WHERE masukan_id = ? ORDER BY id", (masukan_id,)).fetchall()


def daftar(pembaca_id, pengirim_id=None, jenis="", status="", batas=20, mulai=0):
    """(total, baris) terbaru di atas; kolom dibaca = sudah dibuka oleh pembaca_id."""
    syarat, param = ["1 = 1"], []
    for kolom, nilai in (("pengguna_id", pengirim_id), ("jenis", jenis), ("status", status)):
        if nilai:
            syarat.append(f"m.{kolom} = ?")
            param.append(nilai)
    di_mana = " AND ".join(syarat)
    db = ambil_db()
    total = db.execute(f"SELECT COUNT(*) FROM masukan m WHERE {di_mana}", param).fetchone()[0]
    baris = db.execute(
        f"SELECT m.id, m.jenis, m.judul, m.status, m.balasan, m.surel, m.dibuat, m.isian, "
        f"p.nama_lengkap AS nama_pengirim, d.masukan_id IS NOT NULL AS dibaca FROM masukan m "
        f"LEFT JOIN pengguna p ON p.id = m.pengguna_id "
        f"LEFT JOIN masukan_dibaca d ON d.masukan_id = m.id AND d.pengguna_id = ? "
        f"WHERE {di_mana} ORDER BY m.id DESC LIMIT ? OFFSET ?", [pembaca_id, *param, batas, mulai]).fetchall()
    return total, [dict(b, kegentingan=json.loads(b["isian"]).get("kegentingan", "")) for b in baris]


def jumlah_belum_dibaca(pengguna_id):
    return ambil_db().execute(
        "SELECT COUNT(*) FROM masukan m WHERE NOT EXISTS (SELECT 1 FROM masukan_dibaca d "
        "WHERE d.masukan_id = m.id AND d.pengguna_id = ?)", (pengguna_id,)).fetchone()[0]


def tandai_dibaca(pengguna_id, masukan_id=None):
    """Tandai satu masukan (atau semuanya bila None) sudah dibaca akun ini."""
    db = ambil_db()
    db.execute("INSERT OR IGNORE INTO masukan_dibaca (masukan_id, pengguna_id) SELECT id, ? FROM masukan"
               + (" WHERE id = ?" if masukan_id else ""), (pengguna_id, masukan_id) if masukan_id else (pengguna_id,))
    db.commit()


def tindak_lanjut(masukan_id, status, balasan, pengguna_id):
    db = ambil_db()
    db.execute("UPDATE masukan SET status = ?, balasan = ?, diubah_oleh = ?, diubah = datetime('now', 'localtime') "
               "WHERE id = ?", (status, balasan, pengguna_id, masukan_id))
    db.commit()


# ---------- Email ----------
def _susun_email(pengaturan, m):
    label = isian_murni.JENIS[m["jenis"]]
    baris = [f"{label} #{m['id']}", f"Dari: {m['nama_pengirim'] or '-'}", f"Waktu: {m['dibuat']}", ""]
    for nama, nilai in isian_murni.baris_rincian(m["jenis"], tampil(m)):
        baris += [nama.upper(), nilai, ""]
    lampiran, total, tertinggal = [], 0, []
    for b in daftar_lampiran(m["id"]):
        jalur = jalur_lampiran(b)
        if jalur is None or total + b["ukuran"] > MAKS_LAMPIRAN_EMAIL:
            tertinggal.append(b["nama_asli"])
            continue
        total += b["ukuran"]
        nama = Path(b["nama_asli"]).stem + jalur.suffix      # gambar bisa berganti format saat disimpan
        lampiran.append((nama, jalur.read_bytes(), MIME[jalur.suffix]))
    if m["catatan"]:
        lampiran.append((f"log-{m['id']}.txt", m["catatan"].encode("utf-8"), "text/plain"))
    if tertinggal:
        baris.append("Lampiran yang hanya ada di aplikasi: " + ", ".join(tertinggal))
    genting = "[Tinggi] " if m["isian"].get("kegentingan") == "tinggi" else ""
    return surel.susun(pengaturan, f"[Prokopim] {genting}{label} #{m['id']}: {m['judul']}", "\n".join(baris), lampiran)


def tampil(m):
    """Isian siap tampil: id alat diganti namanya."""
    alat = cari_modul(m["isian"].get("alat", "")) if m["jenis"] == "bug" else None
    return {**m["isian"], "alat": alat["nama"]} if alat else m["isian"]


def _catat_surel(masukan_id, hasil, galat=None):
    db = ambil_db()
    db.execute("UPDATE masukan SET surel = ?, surel_galat = ? WHERE id = ?", (hasil, galat, masukan_id))
    db.commit()


def kirim_email(masukan_id):
    """Kirim satu masukan lewat email; hasilnya dicatat di kolom surel. Gangguan jaringan dicoba ulang."""
    pengaturan = surel.baca(current_app.instance_path)
    m = ambil(masukan_id)
    if m is None:
        return
    if pengaturan is None:
        _catat_surel(masukan_id, "mati")
        return
    for jeda in (*JEDA_ULANG, None):
        try:
            surel.kirim(pengaturan, _susun_email(pengaturan, m))
        except surel.GalatSurel as e:
            if e.ulangi and jeda is not None:
                time.sleep(jeda)
                continue
            _catat_surel(masukan_id, "gagal", str(e))
        except Exception:
            current_app.logger.exception("Email masukan #%s gagal disusun", masukan_id)
            _catat_surel(masukan_id, "gagal", "Email gagal disusun.")
        else:
            _catat_surel(masukan_id, "terkirim")
        return


def kirim_latar(masukan_id):
    """Kirim email tanpa membuat pengirim menunggu. Tanpa pengaturan email: cukup notifikasi Admin."""
    app = current_app._get_current_object()
    if surel.baca(app.instance_path) is None:
        return
    db = ambil_db()
    db.execute("UPDATE masukan SET surel = 'antre', surel_galat = NULL WHERE id = ?", (masukan_id,))
    db.commit()

    def kerja():
        with app.app_context():
            kirim_email(masukan_id)
    threading.Thread(target=kerja, daemon=True, name=f"surel-masukan-{masukan_id}").start()
