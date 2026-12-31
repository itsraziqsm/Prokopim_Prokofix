"""Buka Word: membuka SALINAN sementara Word hasil ekspor di aplikasi bawaan .docx komputer ini.

Berkas asli di folder ekspor/ tidak pernah dibuka langsung, jadi tidak terkunci oleh Word dan tidak tertimpa.

Susunan:  instance/tmp/buka_word/<jenis><id>-<6 heksa>/<nama berkas asli>.docx   (read-only)
  - jenis = "" untuk kegiatan Arsip Lembur, "spt" untuk SPT (Pemecah SPT & Buat SPT), "bp" untuk surat Boarding Pass
    (satu akar & satu sapuan untuk semua). Berkas PDF juga boleh disalin dengan cara yang sama.
  - Token pendek karena batas jalur Windows 260 karakter.
  - Read-only agar Word membukanya "Read-Only" dan Ctrl+S memunculkan Simpan Sebagai.
  - Umur salinan = waktu ubah FOLDER-nya (diperbarui saat salinan dipakai ulang). Waktu ubah berkas salinan sama
    dengan berkas asli (shutil.copy2), dipakai untuk memutuskan apakah salinan masih sesuai Word terbaru.

Pembersihan: salinan berumur > UMUR_HAPUS dicoba dihapus. Folder salinan lebih dulu DIGANTI NAMA ke "_hapus-...":
di Windows itu gagal (PermissionError) selama berkas di dalamnya masih terbuka di Word -> dianggap sedang dipakai,
dibiarkan, dan dicoba lagi nanti. Setelah berhasil diganti nama, atribut read-only dilepas lalu foldernya dihapus
(termasuk sisa ~$nama.docx). Berkas/folder yang sudah hilang (mis. dihapus proses lain dalam mode debug) diabaikan.

Modul ini tanpa Flask; folder akar selalu dikirim pemanggil (lihat routes.py) agar mudah diuji.
"""
import os
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

UMUR_HAPUS = 5 * 60            # detik: salinan lebih tua dari ini dicoba dihapus
JEDA_ULANG = 5 * 60            # detik: jeda percobaan ulang bila salinan masih terbuka
BATAS_ULANG = 12 * 60 * 60     # detik: timer berhenti mencoba setelah ini (sapuan berikutnya tetap membersihkan)
MAKS_SALINAN = 5               # salinan aktif per kegiatan
AWALAN_HAPUS = "_hapus-"


class TidakAdaAplikasi(Exception):
    """Tidak ada aplikasi yang terdaftar untuk membuka .docx."""


class GagalMembuka(Exception):
    """Aplikasi pembuka gagal dijalankan."""


def folder_akar(instance_path):
    return Path(instance_path) / "tmp" / "buka_word"


# ---------- Keamanan jalur ----------
def di_dalam_akar(jalur, akar):
    """True bila jalur adalah folder LANGSUNG di bawah akar (bukan akar itu sendiri, bukan symlink).
    Semua penghapusan melewati pemeriksaan ini."""
    try:
        jalur = Path(jalur)
        if jalur.is_symlink():
            return False
        return jalur.resolve().parent == Path(akar).resolve() and jalur.name not in ("", ".", "..")
    except OSError:
        return False


# ---------- Pembuka berkas ----------
def buka_berkas(jalur):
    """Buka BERKAS dengan aplikasi bawaan sistem (bukan folder; lihat log_proses.buka_di_penjelajah untuk folder).
    Windows: os.startfile, macOS: open, Linux: xdg-open."""
    jalur = str(jalur)
    if sys.platform.startswith("win"):
        try:
            os.startfile(jalur)  # noqa: S606 — jalur dari salinan yang dibuat aplikasi sendiri
        except OSError as e:
            # 1155 = ERROR_NO_ASSOCIATION (tidak ada aplikasi untuk ekstensi ini)
            if getattr(e, "winerror", None) == 1155:
                raise TidakAdaAplikasi() from e
            raise GagalMembuka(str(e)) from e
        return
    perintah = ["open", jalur] if sys.platform == "darwin" else ["xdg-open", jalur]
    try:
        hasil = subprocess.run(perintah, capture_output=True, timeout=20, check=False)
    except FileNotFoundError as e:          # open/xdg-open tidak terpasang
        raise TidakAdaAplikasi() from e
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GagalMembuka(str(e)) from e
    if hasil.returncode == 3 and perintah[0] == "xdg-open":   # 3 = tidak ada aplikasi yang cocok
        raise TidakAdaAplikasi()
    if hasil.returncode != 0:
        raise GagalMembuka(hasil.stderr.decode(errors="replace").strip() or f"kode {hasil.returncode}")


# ---------- Salinan ----------
JENIS_SAH = ("", "spt", "bp", "dh", "jk", "ks", "sd")   # jk = Jadwal Kegiatan; ks = Kata Sambutan; sd = Surat Disposisi; dh = Daftar Hadir Lembur (id spt_buat)


def _awalan(jenis, id_):
    """Awalan nama folder salinan: "<jenis><id>-" (id selalu bilangan bulat, jenis dari daftar tetap)."""
    if jenis not in JENIS_SAH:
        raise ValueError("jenis salinan tidak dikenal")
    return f"{jenis}{int(id_)}-"


def _salinan_kegiatan(akar, liputan_id, jenis=""):
    """Folder salinan milik satu kegiatan (atau satu SPT bila jenis="spt"), terlama dulu."""
    if not akar.is_dir():
        return []
    awalan = _awalan(jenis, liputan_id)
    hasil = []
    for folder in akar.iterdir():
        try:
            if folder.name.startswith(awalan) and folder.is_dir() and not folder.is_symlink():
                hasil.append((folder.stat().st_mtime, folder))
        except OSError:
            continue
    return [f for _, f in sorted(hasil)]


def siapkan_salinan(akar, liputan_id, asli, jenis=""):
    """Kembalikan (jalur salinan, dipakai_ulang). Salinan yang masih ada dipakai ulang bila waktu ubahnya tidak lebih
    lama dari Word asli; selain itu dibuat salinan baru (read-only). Maks. MAKS_SALINAN per kegiatan."""
    akar = Path(akar)
    asli = Path(asli)
    waktu_asli = asli.stat().st_mtime
    for folder in reversed(_salinan_kegiatan(akar, liputan_id, jenis)):       # terbaru dulu
        salinan = folder / asli.name
        try:
            if salinan.is_file() and salinan.stat().st_mtime >= waktu_asli:
                os.utime(folder)                                     # umur dihitung ulang dari sekarang
                return salinan, True
        except OSError:
            continue
    # Batasi jumlah: hapus yang tertua (yang masih terbuka dilewati)
    lama = _salinan_kegiatan(akar, liputan_id, jenis)
    while len(lama) >= MAKS_SALINAN and lama:
        hapus_salinan(lama.pop(0), akar)
    akar.mkdir(parents=True, exist_ok=True)
    while True:
        folder = akar / f"{_awalan(jenis, liputan_id)}{secrets.token_hex(3)}"
        try:
            folder.mkdir()
            break
        except FileExistsError:
            continue
    salinan = folder / asli.name
    shutil.copy2(asli, salinan)
    os.chmod(salinan, stat.S_IREAD)          # Windows: atribut read-only; POSIX: r--------
    return salinan, False


# ---------- Pembersihan ----------
def _lepas_baca_saja(fungsi, jalur, _info):
    """Penanganan galat rmtree: lepas read-only lalu ulangi (Windows menolak menghapus berkas read-only).
    Galat lain (berkas terkunci) diteruskan ke pemanggil."""
    try:
        os.chmod(jalur, stat.S_IWRITE | stat.S_IREAD)
        fungsi(jalur)
    except FileNotFoundError:
        pass


def _hapus_pohon(folder):
    for akar_, daftar_folder, daftar_berkas in os.walk(folder):
        for nama in daftar_folder + daftar_berkas:
            try:
                os.chmod(os.path.join(akar_, nama), stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            except OSError:
                pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(folder, onexc=_lepas_baca_saja)     # onerror usang sejak Python 3.12
    else:
        shutil.rmtree(folder, onerror=_lepas_baca_saja)


def hapus_salinan(folder, akar):
    """Coba hapus satu folder salinan. True = sudah tidak ada (terhapus atau memang hilang);
    False = masih dipakai (terkunci) atau jalur tidak sah."""
    folder = Path(folder)
    if not di_dalam_akar(folder, akar):
        return False
    if not folder.exists():
        return True
    if folder.name.startswith(AWALAN_HAPUS):
        sasaran = folder
    else:
        sasaran = folder.with_name(AWALAN_HAPUS + folder.name)
        try:
            os.rename(folder, sasaran)       # gagal di Windows selama berkas di dalamnya terbuka
        except FileNotFoundError:
            return True                      # sudah dihapus proses lain
        except OSError:
            return False                     # terkunci = sedang dipakai
    try:
        _hapus_pohon(sasaran)
    except FileNotFoundError:
        pass
    except OSError:
        return False                         # sisa "_hapus-..." dibersihkan sapuan berikutnya
    return not sasaran.exists()


def _umur(folder):
    return time.time() - folder.stat().st_mtime


def sapu(akar, umur_min=UMUR_HAPUS):
    """Coba hapus semua salinan yang lebih tua dari umur_min (sisa "_hapus-..." selalu). Mengembalikan daftar folder
    yang masih tertinggal (terlalu muda atau terkunci)."""
    akar = Path(akar)
    if not akar.is_dir():
        return []
    sisa = []
    for folder in list(akar.iterdir()):
        try:
            if not folder.is_dir() or folder.is_symlink():
                continue
            muda = not folder.name.startswith(AWALAN_HAPUS) and _umur(folder) < umur_min
        except FileNotFoundError:
            continue
        except OSError:
            sisa.append(folder)
            continue
        if muda or not hapus_salinan(folder, akar):
            if folder.exists():
                sisa.append(folder)
    return sisa


def _coba_hapus_berkala(folder, akar, jeda, batas_waktu):
    try:
        if not folder.exists():
            return
        if _umur(folder) >= UMUR_HAPUS and hapus_salinan(folder, akar):
            return
    except FileNotFoundError:
        return
    except OSError:
        pass
    if time.time() + jeda <= batas_waktu:
        jadwalkan_hapus(folder, akar, jeda=jeda, batas_waktu=batas_waktu)


def jadwalkan_hapus(folder, akar, jeda=JEDA_ULANG, batas_waktu=None):
    """Timer thread daemon: setelah `jeda`, coba hapus folder salinan; bila masih terbuka/terlalu muda, ulangi tiap
    `jeda` sampai batas_waktu (bawaan BATAS_ULANG dari sekarang)."""
    if batas_waktu is None:
        batas_waktu = time.time() + BATAS_ULANG
    timer = threading.Timer(jeda, _coba_hapus_berkala, args=(Path(folder), Path(akar), jeda, batas_waktu))
    timer.daemon = True
    timer.start()
    return timer
