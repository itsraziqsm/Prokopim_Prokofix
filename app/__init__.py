"""Paket utama aplikasi.

Pola "app factory": aplikasi dibuat di dalam fungsi create_app(),
sehingga mudah dikonfigurasi dan diuji. Mirip "bootstrap" pada framework web lain.
"""
import os
import secrets
from datetime import timedelta

from flask import Flask, render_template, request
from werkzeug.exceptions import HTTPException
from werkzeug.routing import IntegerConverter, ValidationError

from .modules_registry import NAMA_APLIKASI, tersedia


PESAN_NILAI = "Ada nilai yang tidak valid pada permintaan ini. Muat ulang halaman lalu coba lagi."


class IntTerbatas(IntegerConverter):
    """Konverter <int:...> yang menolak bilangan di luar jangkauan INTEGER SQLite (64-bit). Tanpa ini, id
    raksasa di jalur URL diteruskan ke basis data dan memicu OverflowError (Error 500); di sini -> 404."""

    def to_python(self, value):
        angka = super().to_python(value)
        if angka > 9223372036854775807:
            raise ValidationError()
        return angka


def _kunci_rahasia(folder):
    """Kunci untuk menandatangani cookie sesi. Dibuat sekali, disimpan di instance/secret_key."""
    lokasi = os.path.join(folder, "secret_key")
    if not os.path.exists(lokasi):
        # 0o600 = hanya pemilik berkas yang bisa membaca/menulis (di Windows diabaikan)
        with os.fdopen(os.open(lokasi, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    elif os.name != "nt" and os.stat(lokasi).st_mode & 0o077:
        os.chmod(lokasi, 0o600)  # kunci lama yang terlanjur bisa dibaca pengguna lain
    with open(lokasi, encoding="utf-8") as f:
        return f.read().strip()


def _bendera(nama):
    """True bila variabel lingkungan bernilai 1/true/ya (dipakai untuk mode server)."""
    return os.environ.get(nama, "").strip().lower() in ("1", "true", "ya", "yes")


def _pasang_versi_statis(app):
    """Alamat CSS/JS/gambar di app/static diberi tanda versi otomatis (url_for -> "app.css?v=1a2b3c4d") = potongan sidik isi berkas. Berkasnya dikirim
    program inti Go (inti/statis.go), yang mengizinkan browser menyimpannya 1 tahun bila versinya cocok. Begitu berkas berubah (build CSS baru,
    app.js diedit), sidiknya berubah -> alamat baru -> browser mengambil versi baru. Sidik dihitung ulang hanya bila waktu ubah/ukuran berubah."""
    import hashlib

    sidik = {}

    @app.url_defaults
    def tanda_versi_statis(endpoint, nilai):
        if endpoint != "static" or "filename" not in nilai or "v" in nilai:
            return
        jalur = os.path.join(app.static_folder, nilai["filename"])
        try:
            st = os.stat(jalur)
        except OSError:
            return
        kunci = (jalur, st.st_mtime_ns, st.st_size)
        if kunci not in sidik:
            with open(jalur, "rb") as f:
                sidik[kunci] = hashlib.sha256(f.read()).hexdigest()[:10]
        nilai["v"] = sidik[kunci]


def create_app(konfigurasi=None, instance_path=None):
    """konfigurasi: dict tambahan; instance_path: folder data lain (dipakai saat pengujian)."""
    # Folder "instance/" (di samping folder app/) menyimpan database & kunci rahasia
    app = Flask(__name__, instance_relative_config=True, instance_path=instance_path)
    os.makedirs(app.instance_path, exist_ok=True)

    app.config.update(
        SECRET_KEY=_kunci_rahasia(app.instance_path),
        DATABASE=os.path.join(app.instance_path, "superapp.db"),
        SESSION_COOKIE_HTTPONLY=True,          # cookie tidak bisa dibaca JavaScript
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),  # berlaku bila "Ingat saya" dicentang
        MAX_CONTENT_LENGTH=30 * 1024 * 1024,   # batas unggahan (berkas SPT maks. 25 MB + formulir)
        # True HANYA bila aplikasi di belakang proxy di mesin yang sama (Cloudflare Tunnel/nginx): IP asli
        # pengunjung untuk pembatas percobaan masuk dibaca dari header proxy (alamatKlien di inti/gerbang.go)
        PERCAYA_PROXY=False,
        # Fitur berstatus "beta" (modules_registry.py) hanya hidup di luar server: layanan Deploy memasang
        # SUPERAPP_SERVER=1, sehingga beta di sana mati total walau kodenya ikut tergabung.
        BETA_AKTIF=os.environ.get("SUPERAPP_SERVER", "").strip().lower() not in ("1", "true", "ya", "yes"),
    )
    # Folder templat Word (ikut dicadangkan); bisa diganti lewat konfigurasi (dipakai uji)
    app.config["FOLDER_TEMPLAT"] = os.path.join(app.root_path, "templat_docx")

    # Mode server (KHUSUS branch Deploy; lihat deploy/README.md). Diatur lewat variabel lingkungan di berkas
    # layanan systemd, sehingga "python run.py" di komputer sendiri tidak berubah perilakunya:
    # Setelan ini dikirim ke program inti Go saat menyala (app/katalog.py), jadi cukup diatur sekali:
    #   SUPERAPP_SERVER=1         -> tombol "Buka folder"/"Buka dokumen" dimatikan (di server, tombol itu membuka
    #                                folder di mesin SERVER, bukan di komputer pengguna)
    #   SUPERAPP_HTTPS=1          -> cookie sesi hanya lewat HTTPS (nama __Host-session) + HSTS; aktifkan bila situs
    #                                dibuka lewat https:// (Cloudflare Tunnel atau sertifikat di nginx)
    #   SUPERAPP_PERCAYA_PROXY=1  -> IP asli pengunjung dibaca dari header proxy (CF-Connecting-IP / X-Forwarded-For)
    #                                untuk pembatas percobaan masuk; hanya bila proxy berjalan di mesin yang sama
    # Skema http/https dari proxy dibaca gunicorn sendiri (forwarded_allow_ips di deploy/gunicorn.conf.py).
    if _bendera("SUPERAPP_SERVER"):
        app.config.update(MODE_SERVER=True, IZINKAN_BUKA_FOLDER=False)
    if _bendera("SUPERAPP_HTTPS"):
        app.config.update(SESSION_COOKIE_SECURE=True, SESSION_COOKIE_NAME="__Host-session",
                          PREFERRED_URL_SCHEME="https")
    if _bendera("SUPERAPP_PERCAYA_PROXY"):
        app.config["PERCAYA_PROXY"] = True
    if konfigurasi:
        app.config.update(konfigurasi)

    # Jalur <int:...> dibatasi agar id raksasa (mis. /liputan/999...9) -> 404, bukan OverflowError SQLite.
    # Harus dipasang SEBELUM blueprint didaftarkan (konverter dikompilasi saat rute ditambahkan).
    app.url_map.converters["int"] = IntTerbatas

    _pasang_versi_statis(app)

    from . import db
    db.siapkan_db(app)

    from . import alamat_inti, alamat_lama, auth, cadangan, di_belakang, fitur, masukan, progres, routes
    from .modul import arsip_liputan, buat_spt, data_podcast, kepegawaian, pemecah_spt, protokol, seragamkan_berkas, utilitas

    # Batas unggahan khusus per rute. Harus dipasang SEBELUM penjaga login (yang membaca formulir untuk
    # cek CSRF), karena batas ukuran berlaku saat formulir pertama kali dibaca.
    batas_khusus = {
        "arsip_liputan.unggah_foto": arsip_liputan.routes.BATAS_UNGGAH_FOTO,
        "gabung_dokumen.unggah": utilitas.gabung_dokumen.routes.BATAS_UNGGAH,
        "gabung_dokumen.tambah": utilitas.gabung_dokumen.routes.BATAS_UNGGAH,
        "perkecil_berkas.unggah": utilitas.perkecil_berkas.routes.BATAS_UNGGAH,
        "seragamkan_berkas.unggah": seragamkan_berkas.routes.BATAS_UNGGAH,
        "presensi_mandiri.simpan_pegawai": kepegawaian.presensi.routes.BATAS_UNGGAH,
        "utama.impor_petugas": routes.BATAS_IMPOR_PETUGAS,
        "utama.impor_pegawai_os": routes.BATAS_IMPOR_PETUGAS,
        "auth.simpan_profil": auth.foto_profil.MAKS_BYTE + 1 * 1024 * 1024,
        "masukan.bug": masukan.routes.BATAS_UNGGAH,
        "masukan.saran": masukan.routes.BATAS_UNGGAH,
        "kontak_opd.impor": data_podcast.kontak.routes.BATAS_IMPOR,
    }

    @app.before_request
    def batas_unggahan():
        if request.endpoint in batas_khusus:
            request.max_content_length = batas_khusus[request.endpoint]
        # Formulir dengan banyak isian: bawaan Werkzeug 1.000 bagian (multipart, dipakai Ctrl+P) & 500 kB teks
        if request.blueprint == "jadwal_kegiatan":
            request.max_form_parts = protokol.jadwal_kegiatan.routes.BATAS_BAGIAN_FORM
            request.max_form_memory_size = protokol.jadwal_kegiatan.routes.BATAS_TEKS_FORM
        if request.blueprint == "kata_sambutan":
            request.max_form_memory_size = protokol.kata_sambutan.routes.BATAS_TEKS_FORM

    app.register_blueprint(auth.bp)
    app.before_request(progres.mulai)           # setelah penjaga login: progres tombol (app/progres.py)
    app.before_request(fitur.jaga)              # alat yang belum diberikan ke akun ini -> 403 (app/fitur.py)
    app.register_blueprint(progres.bp)
    app.register_blueprint(routes.bp)
    app.register_blueprint(cadangan.bp)          # halaman sistem (sidebar), bukan modul registry
    alamat_inti.pasang(app)                      # nama halaman yang dikerjakan program inti Go
    if app.config["BETA_AKTIF"]:                 # Laporkan Bug & Sarankan Fitur (beta): di server tidak ada sama sekali
        masukan.catatan_galat.pasang(app)
        app.register_blueprint(masukan.bp)
    app.register_blueprint(alamat_lama.bp)       # alamat yang sudah diganti -> alamat baru
    app.register_blueprint(pemecah_spt.bp)
    app.register_blueprint(arsip_liputan.bp)
    app.register_blueprint(buat_spt.bp)
    app.register_blueprint(buat_spt.bp_hadir)    # Daftar Hadir Lembur (kartu sendiri, data dari Buat SPT)
    app.register_blueprint(seragamkan_berkas.bp)
    for bp in (data_podcast.SEMUA_BLUEPRINT + protokol.SEMUA_BLUEPRINT + utilitas.SEMUA_BLUEPRINT
               + kepegawaian.SEMUA_BLUEPRINT):   # induk + fitur anaknya
        with app.app_context():
            aktif = tersedia(bp.name)
        if aktif:                                # fitur beta di server: alamatnya tidak ada sama sekali (404)
            app.register_blueprint(bp)

    # Tersedia otomatis di SEMUA template Jinja
    from .keamanan import csp_nonce, csrf_field

    @app.context_processor
    def variabel_global():
        return {"nama_aplikasi": NAMA_APLIKASI, "csrf_field": csrf_field, "csp_nonce": csp_nonce,
                "boleh_fitur": fitur.boleh}

    app.after_request(progres.ubah_respons)     # header keamanan HTTP dipasang Go (inti/pintu.go)

    # Halaman galat (400, 404, dst.) yang senada dengan desain, bukan error mentah
    @app.errorhandler(HTTPException)
    def halaman_galat(e):
        judul = {404: "Halaman tidak ditemukan", 400: "Permintaan tidak valid", 403: "Khusus Admin",
                 405: "Metode tidak diizinkan", 413: "Berkas terlalu besar"}.get(e.code, e.name)
        pesan = {404: "Alamat yang Anda buka tidak tersedia, atau modul tersebut belum terdaftar.",
                 400: PESAN_NILAI if e.description == type(e).description else e.description,
                 403: "Halaman ini hanya bisa dibuka akun Admin.",
                 413: "Ukuran unggahan melebihi batas (berkas SPT maks. 25 MB, foto maks. 15 MB per berkas, "
                      "PDF untuk digabung maks. 200 MB per penggabungan)."
                 }.get(e.code, e.description)
        alat = fitur.tertutup() if e.code == 403 else None
        if alat:
            judul, pesan = "Fitur belum diberikan", f"{alat['nama']} belum diberikan ke akun Anda. Hubungi Admin."
        return render_template("galat.html", kode=e.code, judul=judul, pesan=pesan), e.code

    # Sabuk pengaman untuk nilai cacat dari pengguna (mis. angka raksasa di parameter yang melebihi jangkauan
    # SQLite -> OverflowError, atau karakter "angka" non-ASCII seperti "²" yang lolos str.isdigit() lalu
    # memicu int() -> ValueError). Dicatat lalu dijawab 404/400 yang rapi, bukan Error 500 mentah.
    @app.errorhandler(OverflowError)
    @app.errorhandler(ValueError)
    def galat_nilai(e):
        kode = 404 if isinstance(e, OverflowError) else 400
        app.logger.warning("Nilai permintaan tidak valid (%s): %s", type(e).__name__, e)
        judul = {404: "Halaman tidak ditemukan", 400: "Permintaan tidak valid"}[kode]
        pesan = {404: "Alamat yang Anda buka tidak tersedia.",
                 400: PESAN_NILAI}[kode]
        return render_template("galat.html", kode=kode, judul=judul, pesan=pesan), kode

    # Hanya melayani permintaan dari program inti Go (app/di_belakang.py)
    di_belakang.pasang(app)
    return app
