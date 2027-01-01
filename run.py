"""Titik masuk aplikasi.

Cara menjalankan (dari folder proyek):
    python run.py                          -> otomatis memilih port yang bisa dipakai
    python run.py 8080                     -> memakai port tertentu
    python run.py reset-sandi <pengguna>   -> lupa kata sandi
Alamat yang dipakai akan dicetak di terminal, buka alamat itu di browser.

Yang dijalankan sebenarnya program inti Go (folder inti/): login, hak akses, dan semua halaman inti ada di sana, dan program
itulah yang menyalakan bagian Python. Skrip ini hanya membangunnya bila Go terpasang, lalu menjalankannya.
"""
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent
PROGRAM = AKAR / "bin" / ("prokopim.exe" if os.name == "nt" else "prokopim")


def siapkan_program():
    """Bangun ulang program Go (hanya sekejap bila kodenya tidak berubah). Tanpa Go, program yang sudah ada dipakai."""
    go = shutil.which("go") or shutil.which("go", path="/usr/local/go/bin")
    if go:
        if subprocess.run([go, "-C", str(AKAR / "inti"), "build", "-trimpath", "-o", str(PROGRAM), "."]).returncode:
            sys.exit("\n  Program inti gagal dibangun; sebabnya ada di pesan di atas.")
    elif not PROGRAM.exists():
        sys.exit("\n  Program inti belum ada dan Go belum terpasang.\n"
                 "  Pasang Go 1.26 atau lebih baru dari https://go.dev/dl/ , buka terminal baru, lalu ulangi: python run.py")


def utama():
    siapkan_program()
    # -python: paket yang dipakai = milik Python yang menjalankan skrip ini. -kembang: kode yang diubah langsung dimuat ulang.
    perintah = [str(PROGRAM), "-akar", str(AKAR), "-python", sys.executable, "-kembang", *sys.argv[1:]]
    if os.name != "nt":
        sys.stdout.flush()
        os.execv(perintah[0], perintah)               # skrip ini DIGANTI program Go: Ctrl+C langsung diterimanya
    signal.signal(signal.SIGINT, signal.SIG_IGN)      # Windows: Ctrl+C diurus program Go, skrip ini hanya menunggu
    sys.exit(subprocess.call(perintah))


if __name__ == "__main__":
    utama()
else:
    # Untuk "flask --app run cadangan ..." dan server WSGI yang dinyalakan program inti (-perintah "gunicorn run:app ...")
    from app import create_app

    app = create_app()
