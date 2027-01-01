"""Semua uji berjalan lewat program inti Go yang sungguhan, sama seperti aplikasinya (docs/rencana-go.md, Tahap 6).

app.test_client() bawaan Flask diganti KlienInti: setiap permintaannya dikirim lewat HTTP ke program Go, yang meneruskan halaman
milik Python ke aplikasi uji DI DALAM proses ini. Jadi mock.patch, app.config, dan database sementara tetap berfungsi seperti biasa.
Hanya dua program Go terakhir yang dibiarkan hidup; yang lain dinyalakan lagi bila klien lamanya dipakai kembali."""
import atexit
import http.client
import logging
import os
import re
import secrets
import shutil
import socket
import string
import subprocess
import tempfile
import threading
import weakref
from pathlib import Path
from urllib.parse import quote

import flask
import flask.testing
import werkzeug.test
from werkzeug.datastructures import Headers
from werkzeug.serving import WSGIRequestHandler, make_server
from werkzeug.test import run_wsgi_app

AKAR = Path(__file__).resolve().parents[1]
GO = shutil.which("go") or shutil.which("go", path="/usr/local/go/bin")
SETELAN = ("SESSION_COOKIE_SECURE", "PERCAYA_PROXY", "BETA_AKTIF", "IZINKAN_BUKA_FOLDER", "SESSION_COOKIE_NAME")
_hidup, _program = [], []
Thread = threading.Thread


def program():
    """Program Go terbaru, dibangun sekali per proses uji (beberapa proses boleh bersamaan)."""
    if not _program:
        if not GO:
            raise RuntimeError("Uji memerlukan Go 1.26+ (https://go.dev/dl/).")
        folder = tempfile.mkdtemp(prefix="prokopim-uji-")
        atexit.register(shutil.rmtree, folder, True)
        jalur = str(Path(folder, "prokopim" + (".exe" if os.name == "nt" else "")))
        subprocess.run([GO, "-C", str(AKAR / "inti"), "build", "-o", jalur, "."], check=True)
        _program.append(jalur)
    return _program[0]


class _Diam(WSGIRequestHandler):
    def log(self, *_):
        pass


class Gerbang:
    """Satu program Go di depan satu aplikasi Flask uji."""

    def __init__(self, app):
        self.kunci = secrets.token_hex(16)
        self.setelan = setelan(app)
        app.wsgi_app.kunci, app.wsgi_app._siap = self.kunci.encode(), None     # Pintu yang dipasang create_app() (app/di_belakang.py)
        self.server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=_Diam)
        self.server.daemon_threads = True
        self.server.process_request = self._layani
        Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.proses = subprocess.Popen(
            [program(), "-akar", str(AKAR), "-instance", app.instance_path, "-port", str(self.port), "-python-di", f"127.0.0.1:{self.server.port}"],
            env={**os.environ, "SUPERAPP_KUNCI_INTI": self.kunci}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        self.catatan = []
        for baris in self.proses.stdout:
            self.catatan.append(baris)
            if "berjalan di" in baris:
                break
        else:
            raise RuntimeError("program inti tidak menyala: " + "".join(self.catatan))
        self.pembaca = Thread(target=lambda: self.catatan.extend(self.proses.stdout), daemon=True)
        self.pembaca.start()

    def _layani(self, permintaan, alamat):
        """Sama dengan ThreadingMixIn, tetapi tetap berfungsi saat uji mengganti threading.Thread."""
        Thread(target=self.server.process_request_thread, args=(permintaan, alamat), daemon=True).start()

    def tutup(self, rapi=False):
        self.proses.terminate() if rapi else self.proses.kill()
        self.proses.wait()
        self.pembaca.join()
        self.proses.stdout.close()
        self.server.shutdown()
        self.server.server_close()

    def __call__(self, environ, mulai):
        """Meneruskan satu permintaan uji ke program Go (WSGI, dipakai run_wsgi_app)."""
        kepala = {re.sub("_", "-", k[5:]).title(): v for k, v in environ.items() if k.startswith("HTTP_")}
        if environ.get("CONTENT_TYPE"):
            kepala["Content-Type"] = environ["CONTENT_TYPE"]
        badan = environ["wsgi.input"].read()
        if badan or environ["REQUEST_METHOD"] not in ("GET", "HEAD"):
            kepala["Content-Length"] = str(len(badan))
        alamat = environ["REQUEST_URI"]                 # belum berisi isian query_string=...
        if "?" not in alamat and environ.get("QUERY_STRING"):
            alamat += "?" + environ["QUERY_STRING"]
        s = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        try:
            s.putrequest(environ["REQUEST_METHOD"], quote(alamat, safe=string.punctuation), skip_host=True, skip_accept_encoding=True)
            for k, v in kepala.items():
                s.putheader(k, v.encode("latin-1"))
            s.endheaders()
            try:
                s.send(badan)
            except (BrokenPipeError, ConnectionResetError):
                pass                                    # ditolak sebelum kirimannya habis; jawabannya tetap dibaca
            r = s.getresponse()
            isi = r.read()
        finally:
            s.close()
        mulai(f"{r.status} {r.reason}", [(k, v) for k, v in r.getheaders() if k.lower() not in ("connection", "transfer-encoding")])
        return [isi]


def setelan(app):
    return tuple(app.config.get(n) for n in SETELAN)


def gerbang(app):
    g = next((x for a, x in _hidup if a() is app), None)
    if g is None or g.proses.poll() is not None or g.setelan != setelan(app):
        g = Gerbang(app)
        _hidup[:] = [(a, x) for a, x in _hidup if a() is not app or x.tutup()]
        _hidup.append((weakref.ref(app), g))
        while len(_hidup) > 2:
            _hidup.pop(0)[1].tutup()
    return g


def matikan(app):
    """Mematikan program Go di depan `app`, seperti pengguna menghentikan aplikasi (wajib sebelum memulihkan cadangan)."""
    for a, g in _hidup[:]:
        if a() is app:
            g.tutup(rapi=True)
            _hidup.remove((a, g))


@atexit.register
def _tutup_semua():
    while _hidup:
        _hidup.pop()[1].tutup()


class KlienInti(flask.testing.FlaskClient):
    def run_wsgi_app(self, environ, buffered=False):
        self._add_cookies_to_wsgi(environ)
        rv = run_wsgi_app(gerbang(self.application), environ, buffered=buffered)
        self._update_cookies_from_response("localhost", environ.get("PATH_INFO", "/"), Headers(rv[2]).getlist("Set-Cookie"))
        return rv


flask.Flask.test_client_class = KlienInti
logging.getLogger("werkzeug").setLevel(logging.ERROR)
assert werkzeug.test                                    # KlienInti menggantikan Client.run_wsgi_app di modul itu
