"""Aplikasi Python DI BELAKANG program inti Go (folder inti/, docs/rencana-go.md).

Dinyalakan oleh program Go, bukan dengan tangan:  python -m app.di_belakang <port> [--instance FOLDER] [--kembang]

Pintu() memastikan hanya program Go yang dilayani. Tanpa itu, program lain di komputer yang sama bisa langsung
menghubungi port Python dan memalsukan alamat pengirim yang dipakai pembatas percobaan masuk.
"""
import argparse
import base64
import hmac
import json
import logging
import os
import secrets
import signal
import sys
import threading

from . import katalog

JALUR_SIAP = "/__inti/siap"


class Pintu:
    """Pembungkus WSGI = lapisan paling luar, dijalankan sebelum Flask. Go mengirim kunci acak (baru setiap kali aplikasi
    dinyalakan) di X-Inti-Kunci dan alamat pengirim asli di X-Inti-Alamat; kiriman tanpa kunci yang benar ditolak."""

    def __init__(self, app, kunci):
        self.app, self.wsgi, self.kunci, self._siap = app, app.wsgi_app, kunci.encode(), None

    def __call__(self, environ, mulai):
        kunci = environ.pop("HTTP_X_INTI_KUNCI", "").encode("utf-8", "ignore")
        alamat, akun, tolak, galat, nonce = (environ.pop(f"HTTP_X_INTI_{n}", "") for n in ("ALAMAT", "AKUN", "TOLAK", "GALAT", "NONCE"))
        if not hmac.compare_digest(kunci, self.kunci):
            mulai("403 FORBIDDEN", [("Content-Type", "text/plain; charset=utf-8")])
            return ["Buka aplikasi lewat alamat yang dicetak program inti (python run.py).".encode()]
        if environ.get("PATH_INFO") == JALUR_SIAP:
            if self._siap is None:
                self._siap = json.dumps(katalog.keterangan(self.app)).encode()
            mulai("200 OK", [("Content-Type", "application/json")])
            return [self._siap]
        if alamat:
            environ["REMOTE_ADDR"] = alamat         # yang dilihat request.remote_addr
        # Keputusan gerbang Go (inti/gerbang.go). Nama ber-"inti." tidak bisa dikirim dari luar: hanya dipasang di sini.
        environ["inti.akun"] = json.loads(base64.b64decode(akun)) if akun else None     # {id, admin, fitur, tim, sematan}
        environ["inti.tolak"], environ["inti.nonce"] = int(tolak or 0), nonce
        if galat:
            environ["inti.galat"] = json.loads(base64.b64decode(galat))
        return self.wsgi(environ, mulai)


def pasang(app):
    """Dipanggil create_app(). Tanpa SUPERAPP_KUNCI_INTI (perintah terminal, flask run, gunicorn langsung) kuncinya acak dan tidak diketahui siapa
    pun: tidak ada permintaan yang dilayani, karena login hanya ada di program Go."""
    # pop: kuncinya tidak ikut diwariskan ke Word/LibreOffice yang dijalankan aplikasi
    app.wsgi_app = Pintu(app, os.environ.pop("SUPERAPP_KUNCI_INTI", "") or secrets.token_hex(32))


def _ikut_berhenti():
    """Go memegang ujung lain stdin. Begitu Go berhenti, dengan cara apa pun, pipa itu tertutup dan Python ikut berhenti:
    tidak ada proses tertinggal yang mengunci database."""
    pipa = os.dup(0)                                # salinan pribadi: tidak diwariskan ke proses anak
    kosong = os.open(os.devnull, os.O_RDONLY)
    os.dup2(kosong, 0)                              # di Windows, proses anak bisa macet bila mewarisi pipa yang sedang dibaca
    os.close(kosong)

    def tunggu():
        try:
            while os.read(pipa, 1):
                pass
        except OSError:
            pass
        os._exit(0)

    threading.Thread(target=tunggu, daemon=True).start()


def utama():
    ap = argparse.ArgumentParser(prog="python -m app.di_belakang")
    ap.add_argument("port", type=int)
    ap.add_argument("--instance")
    ap.add_argument("--kembang", action="store_true", help="muat ulang otomatis saat kode diubah")
    opsi = ap.parse_args()
    if not os.environ.get("SUPERAPP_KUNCI_INTI"):
        sys.exit("Dijalankan oleh program inti (bin/prokopim). Jalankan: python run.py")

    from werkzeug.serving import run_simple

    from app import create_app

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    signal.signal(signal.SIGINT, signal.SIG_IGN)    # Ctrl+C diurus Go: permintaan yang berjalan diselesaikan dulu
    # Dengan --kembang, proses pertama hanya menunggui; yang melayani proses kedua (WERKZEUG_RUN_MAIN)
    if opsi.kembang and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        aplikasi = None
    else:
        _ikut_berhenti()
        aplikasi = create_app(instance_path=opsi.instance)
        aplikasi.jinja_env.auto_reload = opsi.kembang
    run_simple("127.0.0.1", opsi.port, aplikasi, threaded=True, use_reloader=opsi.kembang)


if __name__ == "__main__":
    utama()
