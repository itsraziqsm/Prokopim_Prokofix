"""Buat ulang Word Lembur MASSAL (beberapa kegiatan sekaligus) di thread latar, dengan progres.

Status pekerjaan disimpan sebagai berkas JSON kecil di instance/tmp/buat_ulang_lembur/<token>.json (tanpa tabel baru,
sehingga Cadangan tidak terdampak). Token acak terikat ke pengguna yang memulai. Satu kegiatan yang gagal tidak
menghentikan yang lain. Pekerjaan yang terhenti (mis. aplikasi ditutup di tengah jalan) terdeteksi dari berkas status
yang lama tidak diperbarui, lalu dianggap gagal.
"""
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from ... import log_proses
from . import layanan
from .kelengkapan import daftar_kelengkapan, wajib_belum

ID_MODUL = "arsip_liputan"
MAKS_KEGIATAN = 100          # sama dengan batas Unduh ZIP
UMUR_DETIK = 24 * 3600       # berkas status dihapus setelah 24 jam
MACET_DETIK = 10 * 60        # "proses" tanpa pembaruan selama ini = thread sudah mati
_POLA_TOKEN = re.compile(r"[A-Za-z0-9_-]{16,64}")


# ---------- Berkas status ----------
def _folder(instance_path):
    return Path(instance_path) / "tmp" / "buat_ulang_lembur"


def _jalur(instance_path, token):
    if not token or not _POLA_TOKEN.fullmatch(token):
        return None
    return _folder(instance_path) / f"{token}.json"


def _tulis(jalur, data):
    """Tulis atomik: berkas sementara lalu os.replace, agar pembaca tidak pernah melihat JSON setengah jadi."""
    sementara = jalur.with_suffix(".sementara")
    sementara.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(sementara, jalur)


def bersihkan(instance_path):
    """Hapus berkas status yang lebih tua dari 24 jam."""
    folder = _folder(instance_path)
    if not folder.is_dir():
        return
    batas = time.time() - UMUR_DETIK
    for berkas in folder.iterdir():
        try:
            if berkas.is_file() and berkas.stat().st_mtime < batas:
                berkas.unlink()
        except OSError:
            pass


def baca(instance_path, token, pengguna_id):
    """Status pekerjaan milik pengguna, atau None (token salah, kedaluwarsa, atau milik orang lain)."""
    jalur = _jalur(instance_path, token)
    if jalur is None or not jalur.is_file():
        return None
    try:
        data = json.loads(jalur.read_text(encoding="utf-8"))
        umur = time.time() - jalur.stat().st_mtime
    except (OSError, ValueError):
        return None
    if data.get("pengguna_id") != pengguna_id:
        return None
    if data.get("status") == "proses" and umur > MACET_DETIK:
        data.update(status="gagal", tahap="Proses terhenti sebelum selesai (aplikasi ditutup?). Silakan ulangi.")
    return data


def mulai(app, ids, pengguna_id):
    """Siapkan berkas status lalu jalankan thread. `app` = objek Flask asli (bukan proxy current_app)."""
    bersihkan(app.instance_path)
    folder = _folder(app.instance_path)
    folder.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(18)
    data = {"pengguna_id": pengguna_id, "status": "proses", "progres": 0, "total": len(ids),
            "tahap": "Menyiapkan...", "hasil": [{"id": i, "judul": "", "status": "menunggu", "keterangan": ""}
                                                for i in ids]}
    _tulis(_jalur(app.instance_path, token), data)
    threading.Thread(target=_kerjakan, name=f"buat-ulang-{token[:8]}", daemon=True,
                     args=(app, token, pengguna_id)).start()
    return token


# ---------- Pekerja ----------
def _kerjakan(app, token, pengguna_id):
    # Thread tidak punya konteks request; konteks aplikasi cukup untuk database & log
    with app.app_context():
        jalur = _jalur(app.instance_path, token)
        data = json.loads(jalur.read_text(encoding="utf-8"))
        try:
            proses(data, lambda: _tulis(jalur, data))
        except Exception as e:   # jaring pengaman: jangan biarkan halaman menunggu selamanya
            data.update(status="gagal", tahap="Galat tak terduga.")
            _tulis(jalur, data)
            log_proses.catat(ID_MODUL, "Buat ulang Word massal", status="gagal",
                             detail=f"Galat tak terduga: {e}"[:500], pengguna_id=pengguna_id)
            return
        berhasil, dilewati, gagal = hitung(data)
        detail = f"{berhasil} dari {len(data['hasil'])} kegiatan"
        if dilewati:
            detail += f", {dilewati} dilewati"
        if gagal:
            detail += f", {gagal} gagal"
        log_proses.catat(ID_MODUL, "Buat ulang Word massal", status="sukses" if berhasil else "gagal",
                         detail=detail, pengguna_id=pengguna_id)


def proses(data, simpan):
    """Buat ulang Word tiap kegiatan berurutan; `simpan()` dipanggil setelah tiap langkah (progres)."""
    n = len(data["hasil"])
    for ke, butir in enumerate(data["hasil"], start=1):
        data["tahap"] = f"Membuat Word {ke} dari {n}"
        simpan()
        liputan = layanan.ambil(butir["id"])
        if liputan is None:
            butir.update(status="dilewati", keterangan="Kegiatan sudah dihapus.")
        else:
            butir["judul"] = liputan["judul"]
            kurang = wajib_belum(daftar_kelengkapan(dict(liputan), layanan.daftar_foto(liputan["id"])))
            if kurang:
                butir.update(status="dilewati", keterangan=f"Belum lengkap: {', '.join(kurang).lower()}.")
            else:
                try:
                    jalur_word, _ = layanan.ekspor(liputan)
                    butir.update(status="berhasil", keterangan=jalur_word.name)
                except PermissionError:
                    butir.update(status="gagal", keterangan="Word lama sedang dibuka. Tutup Word lalu ulangi.")
                except Exception as e:   # foto/templat rusak, disk penuh, dsb.
                    butir.update(status="gagal", keterangan=str(e)[:200] or "Word gagal dibuat.")
        data["progres"] = ke
    data.update(status="selesai", tahap="Selesai")
    simpan()


def hitung(data):
    """(berhasil, dilewati, gagal)."""
    status = [b["status"] for b in data["hasil"]]
    return status.count("berhasil"), status.count("dilewati"), status.count("gagal")


def pesan_selesai(data):
    """(pesan notifikasi, jenis) setelah selesai."""
    if data["status"] == "gagal":
        return data.get("tahap") or "Proses gagal.", "galat"
    berhasil, dilewati, gagal = hitung(data)
    pesan = f"{berhasil} Word dibuat ulang"
    if dilewati:
        pesan += f", {dilewati} dilewati"
    if gagal:
        pesan += f", {gagal} gagal"
    jenis = "sukses" if berhasil and not (dilewati or gagal) else ("info" if berhasil else "galat")
    return pesan + ".", jenis
