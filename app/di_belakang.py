"""Aplikasi Python DI BELAKANG program inti Go (folder inti/, docs/rencana-go.md).

Dinyalakan oleh program Go, bukan dengan tangan:  python -m app.di_belakang <port> [--instance FOLDER] [--kembang]
Cara lama tanpa Go tetap berlaku: python run.py

Pintu() memastikan hanya program Go yang dilayani. Tanpa itu, program lain di komputer yang sama bisa langsung
menghubungi port Python dan memalsukan alamat pengirim yang dipakai pembatas percobaan masuk.
"""
import argparse
import base64
import hmac
import json
import logging
import os
import signal
import sys
import threading

from flask import abort

from . import keamanan

JALUR_SIAP = "/__inti/siap"


class Pintu:
    """Pembungkus WSGI = lapisan paling luar, dijalankan sebelum Flask. Go mengirim kunci acak (baru setiap kali aplikasi
    dinyalakan) di X-Inti-Kunci dan alamat pengirim asli di X-Inti-Alamat; kiriman tanpa kunci yang benar ditolak."""

    def __init__(self, wsgi, kunci, keterangan):
        self.wsgi, self.kunci, self.keterangan = wsgi, kunci.encode(), json.dumps(keterangan).encode()

    def __call__(self, environ, mulai):
        kunci = environ.pop("HTTP_X_INTI_KUNCI", "").encode("utf-8", "ignore")
        alamat, pengguna, tolak, galat = (environ.pop(f"HTTP_X_INTI_{n}", "") for n in ("ALAMAT", "PENGGUNA", "TOLAK", "GALAT"))
        if not hmac.compare_digest(kunci, self.kunci):
            mulai("403 FORBIDDEN", [("Content-Type", "text/plain; charset=utf-8")])
            return ["Buka aplikasi lewat alamat yang dicetak program inti.".encode()]
        if environ.get("PATH_INFO") == JALUR_SIAP:
            mulai("200 OK", [("Content-Type", "application/json")])
            return [self.keterangan]
        if alamat:
            environ["REMOTE_ADDR"] = alamat         # yang dilihat request.remote_addr
        # Keputusan gerbang Go (inti/gerbang.go). Nama ber-"inti." tidak bisa dikirim dari luar: hanya dipasang di sini.
        environ["inti.pengguna"], environ["inti.tolak"] = int(pengguna or 0), int(tolak or 0)
        if galat:
            environ["inti.galat"] = json.loads(base64.b64decode(galat))
        return self.wsgi(environ, mulai)


# Formulir yang dikerjakan Go. Python tidak ikut melayaninya: pembatas percobaan masuk hanya ada satu, di Go.
DIPEGANG_GO = {"auth.masuk", "auth.siapkan", "auth.keluar", "auth.akun"}


def periksa_awal(permintaan):
    """Sebelum apa pun: permintaan yang sudah ditolak Go (selain 403 & 404) hanya perlu halaman galatnya."""
    tolak = permintaan.environ.get("inti.tolak", 0)
    if tolak and tolak not in (403, 404):
        abort(tolak, description=keamanan.PESAN_CSRF if tolak == 400 else None)
    if "inti.pengguna" in permintaan.environ and permintaan.method == "POST" and permintaan.endpoint in DIPEGANG_GO:
        abort(404)


def akun_sama(permintaan, pengguna):
    """Akun yang dikenali Python harus sama dengan yang dikenali Go. Tanpa Go: selalu benar."""
    return permintaan.environ.get("inti.pengguna", pengguna["id"]) == pengguna["id"]


def periksa_akhir(permintaan):
    """Setelah login & CSRF: hak fitur / khusus Admin (403) atau data yang tidak ada (404) menurut Go. Halaman galatnya lengkap
    dengan sidebar. Alamat yang tidak ada tetap dijawab 404."""
    tolak = permintaan.environ.get("inti.tolak")
    if tolak == 404 or tolak == 403 and permintaan.endpoint:
        abort(tolak)


def _keterangan(app):
    """Setelan yang perlu diketahui Go. Kunci rahasia tidak ikut: Go membacanya sendiri dari instance/secret_key."""
    from . import fitur
    with app.app_context():
        kartu = set(fitur.semua_id())
    return {"instance": app.instance_path, "database": app.config["DATABASE"], "https": bool(app.config["SESSION_COOKIE_SECURE"]),
            "percaya_proxy": bool(app.config["PERCAYA_PROXY"]), "cookie": app.config["SESSION_COOKIE_NAME"],
            "umur_sesi": int(app.permanent_session_lifetime.total_seconds()),
            "alat": [{"id": n, "awalan": b.url_prefix} for n, b in app.blueprints.items() if n in kartu],
            "katalog": _katalog(app)}


def _katalog(app):
    """Isi halaman inti yang hanya ditulis di Python tetapi dirangkai Go (inti/katalog.go): daftar alat, alamat semua halaman,
    isi Panduan, dan daftar halaman untuk Cari."""
    from . import akses, berkas, fitur, modules_registry as registry, nama, panduan_isi, peran, routes
    from .alamat_lama import KELOMPOK_CARI_LAMA, TAB_PENGATURAN_LAMA
    from .cari import penyedia_inti, registri
    from .modul.arsip_liputan import cari_berita
    from .modul.protokol.surat_disposisi import lembar
    alamat = {}
    for r in app.url_map.iter_rules():
        alamat.setdefault(r.endpoint, []).append(r.rule)
    with app.test_request_context():                        # untuk url_for; tanpa akun = semua alat ikut
        return {
            "modul": registry.semua_modul(), "kelompok": registry.kelompok_alat(), "kartu": fitur.semua_id(),
            "status_label": registry.STATUS_LABEL, "buat_baru": registry.DIALOG_BUAT_BARU, "peran": peran.PERAN,
            "urutan_peran": list(peran.PERAN), "perlu": fitur.PERLU, "modul_tim": list(akses.MODUL_TIM.items()),
            "tab_pengaturan": list(routes.TAB_PENGATURAN.items()), "tab_lama": TAB_PENGATURAN_LAMA, "tab_sub": routes.TAB_SUB,
            "judul_sub": {**{k: v[0] for k, v in routes.SUB_PENGATURAN.items()}, "pengguna": "Pengguna"},
            "penanda": cari_berita.PENANDA, "gelar": nama.GELAR, "kata_kecil": sorted(nama.KATA_KECIL), "singkatan": sorted(nama.SINGKATAN),
            "alamat": alamat, "sumber_log": routes.NAMA_SUMBER_LOG,
            "remah": {k: routes.remah_pengaturan(k) for k in routes.TAB_SUB},
            "beta": bool(app.config["BETA_AKTIF"]), "buka_folder": bool(app.config.get("IZINKAN_BUKA_FOLDER", True)),
            "tutorial": panduan_isi.TUTORIAL, "wa": panduan_isi.wa_link(), "whatsapp": panduan_isi.WHATSAPP,
            "alat_berkas": berkas.ALAT_BERKAS, "alat_terbuka": berkas.ALAT_TERBUKA, "alat_tim": list(akses.MODUL_TIM),
            "rute_berkas": berkas.RUTE, "halaman_cari": penyedia_inti.HALAMAN_TETAP, "ikon_cari": registri.IKON_HASIL,
            "penyedia": [{"id": p.id, "label": p.label, "ikon": p.ikon, "modul": p.modul or ""} for p in registri.semua_penyedia()],
            "kelompok_lama": KELOMPOK_CARI_LAMA,
            "kolom_disposisi": [(k, v[0]) for k, v in lembar.KOLOM.items()],
        }


def pasang(app):
    """Dipanggil create_app(). Tanpa SUPERAPP_KUNCI_INTI (python run.py, uji, terminal) tidak melakukan apa-apa."""
    # pop: kuncinya tidak ikut diwariskan ke Word/LibreOffice yang dijalankan aplikasi
    kunci = os.environ.pop("SUPERAPP_KUNCI_INTI", "")
    if kunci:
        app.wsgi_app = Pintu(app.wsgi_app, kunci, _keterangan(app))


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
        sys.exit("Dijalankan oleh program inti (bin/prokopim). Tanpa program itu: python run.py")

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
