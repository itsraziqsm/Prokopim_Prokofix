"""Sistem autentikasi: penyiapan akun pertama, masuk, keluar, ganti kata sandi.

Alur:
  1. Belum ada pengguna sama sekali  -> semua halaman diarahkan ke /siapkan (buat akun pertama).
  2. Sudah ada pengguna, belum masuk  -> diarahkan ke /masuk.
  3. Sudah masuk                      -> bebas membuka halaman.
"""
import os
import re
import secrets
from urllib.parse import urlparse

import click
from datetime import date
from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from . import di_belakang, foto_profil, keamanan, log_proses, peran
from .db import ambil_db

bp = Blueprint("auth", __name__)

PANJANG_SANDI_MIN = 8
# Batas atas: hash scrypt untuk teks sangat panjang memakan CPU (bisa dipakai membebani server)
PANJANG_SANDI_MAKS = 256
# Kata sandi yang paling sering ditebak lebih dulu oleh penyerang; ditolak walau panjangnya cukup
SANDI_UMUM = {
    "12345678", "123456789", "1234567890", "password", "password1", "password123", "qwertyuiop", "qwerty123",
    "11111111", "00000000", "87654321", "iloveyou", "admin123", "administrator", "katasandi",
    "bismillah", "indonesia", "sayangku", "abcd1234", "1q2w3e4r", "passw0rd", "welcome1", "superapp",
    "prokopim", "prokofix",
}
# Halaman yang boleh dibuka tanpa masuk
ENDPOINT_PUBLIK = {"auth.masuk", "auth.siapkan", "static"}
# Satu-satunya halaman yang boleh dibuka selama akun masih memakai kata sandi sementara dari Admin
ENDPOINT_GANTI_SANDI = {"auth.akun", "auth.keluar", "auth.foto_profil_tampil"}


# ---------- Gambar sisi kanan halaman masuk ----------
# Letakkan gambar di app/static/img/ dengan salah satu nama ini; bila tidak ada, tampil placeholder.
NAMA_GAMBAR_AUTH = ("masuk.jpg", "masuk.jpeg", "masuk.png", "masuk.webp")


@bp.app_context_processor
def _gambar_auth():
    def gambar_auth():
        for nama in NAMA_GAMBAR_AUTH:
            if os.path.exists(os.path.join(current_app.static_folder, "img", nama)):
                return url_for("static", filename=f"img/{nama}")
        return None
    return {"gambar_auth": gambar_auth}


# ---------- Fungsi bantu ----------
def ada_pengguna():
    return ambil_db().execute("SELECT 1 FROM pengguna LIMIT 1").fetchone() is not None


def cek_sandi_baru(sandi, konfirmasi, nama_pengguna=""):
    """Mengembalikan pesan galat, atau None bila sandi valid."""
    if len(sandi) < PANJANG_SANDI_MIN:
        return f"Kata sandi minimal {PANJANG_SANDI_MIN} karakter."
    if len(sandi) > PANJANG_SANDI_MAKS:
        return f"Kata sandi maksimal {PANJANG_SANDI_MAKS} karakter."
    if sandi.lower() in SANDI_UMUM or len(set(sandi)) < 3:
        return "Kata sandi terlalu mudah ditebak. Gunakan gabungan kata, angka, atau simbol lain."
    if nama_pengguna and sandi.lower() == nama_pengguna.lower():
        return "Kata sandi tidak boleh sama dengan nama pengguna."
    if sandi != konfirmasi:
        return "Konfirmasi kata sandi tidak sama."
    return None


def periksa_isian_akun(nama_lengkap, nama_pengguna):
    """Galat per kolom untuk nama lengkap & nama pengguna akun baru (dipakai /siapkan dan halaman Pengguna)."""
    galat = {}
    if not nama_lengkap:
        galat["nama_lengkap"] = "Nama lengkap wajib diisi."
    elif len(nama_lengkap) > 150:
        galat["nama_lengkap"] = "Nama lengkap maksimal 150 karakter."
    if not nama_pengguna.replace(".", "").replace("_", "").isalnum() or len(nama_pengguna) > 64:
        galat["nama_pengguna"] = "Gunakan huruf, angka, titik, atau garis bawah tanpa spasi (maks. 64 karakter)."
    elif ambil_db().execute("SELECT 1 FROM pengguna WHERE nama_pengguna = ?", (nama_pengguna,)).fetchone():
        galat["nama_pengguna"] = "Nama pengguna ini sudah dipakai akun lain."
    return galat


def jalur_lokal_aman(tujuan):
    """True bila `tujuan` adalah jalur internal yang aman untuk pengalihan (bukan ke situs luar).

    Menolak bukan hanya "//host", tetapi juga bentuk yang DIRINGKAS peramban menjadi "//host":
    karakter kontrol (tab/baris-baru) dan backslash yang dibuang peramban ("/<tab>/evil.com" -> "//evil.com"),
    serta segmen titik di awal ("/.//evil.com", "/..//evil.com" -> "//evil.com"). Jalur persen seperti
    "/%09/evil.com" aman karena tetap berada di host ini (tidak diringkas)."""
    if not tujuan or not tujuan.startswith("/") or tujuan.startswith("//"):
        return False
    if any(ord(c) < 0x20 or ord(c) == 0x7f for c in tujuan) or "\\" in tujuan:
        return False
    p = urlparse(tujuan)
    if p.scheme or p.netloc:
        return False
    if re.match(r"/\.\.?(/|$)", tujuan):     # /./  /../  /.  /..  -> bisa diringkas jadi //host
        return False
    return True


def tujuan_aman(tujuan):
    """Jalur pengalihan yang sudah dipastikan internal; selain itu kembali ke Beranda (cegah open redirect)."""
    return tujuan if jalur_lokal_aman(tujuan) else url_for("utama.dashboard")


_HASH_TIRUAN = []


def _hash_tiruan():
    """Hash kata sandi acak (dibuat sekali) untuk menyamakan lama pemeriksaan bila nama pengguna tidak ada."""
    if not _HASH_TIRUAN:
        _HASH_TIRUAN.append(generate_password_hash(secrets.token_hex(16)))
    return _HASH_TIRUAN[0]


def masukkan_ke_sesi(pengguna, ingat=False):
    session.clear()  # cegah session fixation
    session["uid"] = pengguna["id"]
    session["token"] = pengguna["sesi_token"]
    session.permanent = bool(ingat)  # True = tetap masuk 30 hari; False = sampai browser ditutup


# ---------- Dijalankan sebelum SETIAP request ----------
@bp.before_app_request
def jaga_halaman():
    di_belakang.periksa_awal(request)       # hanya bila dijalankan program inti Go
    keamanan.periksa_csrf()

    # Muat pengguna yang sedang masuk (bila ada) ke g.pengguna
    g.pengguna = None
    uid = session.get("uid")
    if uid is not None:
        baris = ambil_db().execute("SELECT * FROM pengguna WHERE id = ?", (uid,)).fetchone()
        if baris and secrets.compare_digest(session.get("token", ""), baris["sesi_token"]):
            if di_belakang.akun_sama(request, baris):
                g.pengguna = baris
        else:
            session.clear()  # akun dihapus atau sandi diganti di tempat lain
        if g.pengguna is not None and not g.pengguna["aktif"]:
            # Dinonaktifkan Admin saat sedang masuk: keluarkan pada permintaan berikutnya
            session.clear()
            g.pengguna = None
            flash("Akun Anda dinonaktifkan. Hubungi Admin.", "galat")

    if request.endpoint in ENDPOINT_PUBLIK:
        return None
    if not ada_pengguna():
        return redirect(url_for("auth.siapkan"))
    if g.pengguna is None:
        tujuan = request.full_path.rstrip("?")
        return redirect(url_for("auth.masuk", next=tujuan if tujuan != "/" else None))
    if g.pengguna["wajib_ganti_sandi"] and request.endpoint not in ENDPOINT_GANTI_SANDI:
        # Kata sandi sementara dari Admin: wajib diganti dulu sebelum membuka halaman lain
        return redirect(url_for("auth.akun"))
    di_belakang.periksa_akhir(request)
    return None


@bp.route("/siapkan", methods=["GET", "POST"])
def siapkan():
    """Membuat akun pertama. Hanya tersedia selama belum ada pengguna."""
    if ada_pengguna():
        return redirect(url_for("auth.masuk"))

    galat, isian = {}, {}
    if request.method == "POST":
        isian = {
            "nama_lengkap": request.form.get("nama_lengkap", "").strip(),
            "nama_pengguna": request.form.get("nama_pengguna", "").strip(),
        }
        sandi = request.form.get("sandi", "")
        galat.update(periksa_isian_akun(isian["nama_lengkap"], isian["nama_pengguna"]))
        pesan = cek_sandi_baru(sandi, request.form.get("konfirmasi", ""), isian["nama_pengguna"])
        if pesan:
            galat["sandi"] = pesan

        if not galat:
            db = ambil_db()
            cur = db.execute(
                "INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token, peran) "
                "VALUES (?, ?, ?, ?, ?)",   # akun pertama selalu Admin (mengelola akun lain)
                (isian["nama_lengkap"], isian["nama_pengguna"],
                 generate_password_hash(sandi), secrets.token_hex(16), peran.PERAN_ADMIN),
            )
            db.commit()
            pengguna = db.execute("SELECT * FROM pengguna WHERE id = ?", (cur.lastrowid,)).fetchone()
            masukkan_ke_sesi(pengguna)
            log_proses.catat("akun", "Akun dibuat", pengguna_id=pengguna["id"])
            flash("Akun berhasil dibuat. Selamat datang!", "sukses")
            return redirect(url_for("utama.dashboard"))

    if galat:
        flash("Periksa kembali isian yang ditandai.", "galat")
    return render_template("auth/siapkan.html", galat=galat, isian=isian), (400 if galat else 200)


@bp.route("/masuk", methods=["GET", "POST"])
def masuk():
    if not ada_pengguna():
        return redirect(url_for("auth.siapkan"))
    if g.pengguna is not None:
        return redirect(url_for("utama.dashboard"))

    tujuan = request.values.get("next", "")
    nama_pengguna, pesan_galat = "", None

    if request.method == "POST":
        nama_pengguna = request.form.get("nama_pengguna", "").strip()[:150]
        sandi = request.form.get("sandi", "")
        pembatas, ip = keamanan.pembatas_masuk(), keamanan.ip_klien()

        # Terlalu banyak percobaan gagal -> tolak sebelum memeriksa sandi (OWASP A07, brute force)
        tunggu = pembatas.sisa_tunggu(nama_pengguna, ip)
        if tunggu:
            menit = max(1, -(-tunggu // 60))
            current_app.logger.warning("Masuk ditahan sementara: pengguna=%r ip=%s", nama_pengguna, ip)
            flash(f"Terlalu banyak percobaan masuk yang gagal. Coba lagi dalam {menit} menit.", "galat")
            respons = current_app.make_response((render_template(
                "auth/masuk.html", nama_pengguna=nama_pengguna, tujuan=tujuan), 429))
            respons.headers["Retry-After"] = str(tunggu)
            return respons

        db = ambil_db()
        pengguna = db.execute("SELECT * FROM pengguna WHERE nama_pengguna = ?", (nama_pengguna,)).fetchone()
        # Selalu hitung satu hash (juga bila nama pengguna tidak ada) agar lama respons tidak membocorkan
        # nama pengguna mana yang terdaftar
        sandi_cocok = len(sandi) <= PANJANG_SANDI_MAKS and check_password_hash(
            pengguna["sandi_hash"] if pengguna else _hash_tiruan(), sandi)
        if pengguna and sandi_cocok and not pengguna["aktif"]:
            pembatas.catat_berhasil(nama_pengguna)
            flash("Akun ini dinonaktifkan. Hubungi Admin untuk mengaktifkannya kembali.", "galat")
            return render_template("auth/masuk.html", nama_pengguna=nama_pengguna, tujuan=tujuan), 403
        if pengguna and sandi_cocok:
            pembatas.catat_berhasil(nama_pengguna)
            db.execute("UPDATE pengguna SET login_terakhir = datetime('now', 'localtime') WHERE id = ?",
                       (pengguna["id"],))
            db.commit()
            masukkan_ke_sesi(pengguna, ingat=request.form.get("ingat") == "1")
            log_proses.catat("akun", "Masuk ke aplikasi", pengguna_id=pengguna["id"])
            return redirect(tujuan_aman(tujuan))
        pembatas.catat_gagal(nama_pengguna, ip)
        current_app.logger.warning("Percobaan masuk gagal: pengguna=%r ip=%s", nama_pengguna, ip)
        if pengguna:  # dicatat agar pemilik akun tahu ada percobaan salah sandi
            asal = f" dari {ip}" if current_app.config.get("PERCAYA_PROXY") else ""
            log_proses.catat("akun", f"Percobaan masuk gagal (kata sandi salah){asal}",
                             status="gagal", pengguna_id=pengguna["id"])
        pesan_galat = "Nama pengguna atau kata sandi salah."

    if pesan_galat:
        flash(pesan_galat, "galat")  # tampil sebagai notifikasi pop-up
    return render_template("auth/masuk.html", nama_pengguna=nama_pengguna, tujuan=tujuan), \
        (401 if pesan_galat else 200)


@bp.route("/keluar", methods=["POST"])
def keluar():
    # Putar token sesi: cookie lama (mis. yang sempat tersalin/tercuri) langsung tidak berlaku lagi di SEMUA
    # perangkat. Tanpa ini, session.clear() hanya membuang cookie di peramban ini; cookie bertanda tangan lama
    # tetap lolos verifikasi karena sesi_token di basis data belum berubah.
    if g.pengguna is not None:
        db = ambil_db()
        db.execute("UPDATE pengguna SET sesi_token = ? WHERE id = ?",
                   (secrets.token_hex(16), g.pengguna["id"]))
        db.commit()
    session.clear()
    flash("Anda telah keluar.", "info")
    return redirect(url_for("auth.masuk"))


@bp.route("/akun", methods=["GET", "POST"])
def akun():
    """Profil singkat & ganti kata sandi."""
    galat = request.environ.get("inti.galat", {})      # formulirnya diperiksa Go, halamannya dirangkai di sini
    if galat:
        flash("Kata sandi belum diganti. Periksa isian yang ditandai.", "galat")
    if request.method == "POST":
        if not check_password_hash(g.pengguna["sandi_hash"], request.form.get("sandi_lama", "")):
            galat["sandi_lama"] = "Kata sandi saat ini salah."
        pesan = cek_sandi_baru(request.form.get("sandi_baru", ""), request.form.get("konfirmasi", ""),
                               g.pengguna["nama_pengguna"])
        if pesan:
            galat["sandi_baru"] = pesan
        elif g.pengguna["wajib_ganti_sandi"] and request.form.get("sandi_baru") == request.form.get("sandi_lama"):
            galat["sandi_baru"] = "Gunakan kata sandi yang berbeda dari kata sandi sementara."
        if galat:
            flash("Kata sandi belum diganti. Periksa isian yang ditandai.", "galat")
        else:
            token_baru = secrets.token_hex(16)  # sesi lain di browser/perangkat lain otomatis keluar
            db = ambil_db()
            db.execute("UPDATE pengguna SET sandi_hash = ?, sesi_token = ?, wajib_ganti_sandi = 0 WHERE id = ?",
                       (generate_password_hash(request.form["sandi_baru"]), token_baru, g.pengguna["id"]))
            db.commit()
            session["token"] = token_baru  # sesi ini tetap masuk
            log_proses.catat("akun", "Kata sandi diganti")
            flash("Kata sandi berhasil diganti.", "sukses")
            if g.pengguna["wajib_ganti_sandi"]:
                return redirect(url_for("utama.dashboard"))
            return redirect(url_for("auth.akun"))
    return render_template("auth/akun.html", galat=galat, posisi_foto=foto_profil.posisi(g.pengguna["foto_posisi"]),
                           zoom_maks=foto_profil.ZOOM_MAKS,
                           tgl_lahir=_tanggal_lahir_tampil(g.pengguna["tanggal_lahir"])), (400 if galat else 200)


def _tanggal_lahir_tampil(iso):
    """ISO 'YYYY-MM-DD' -> '12 Maret 1990' untuk kartu profil; kosong/tak valid -> ''."""
    from .waktu import BULAN
    if not iso:
        return ""
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return ""
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


@bp.route("/akun/profil", methods=["POST"])
def simpan_profil():
    """Pengguna mengubah foto & tanggal lahir AKUN SENDIRI (nama/username/peran tetap diatur Admin)."""
    db, uid = ambil_db(), g.pengguna["id"]
    aksi = request.form.get("aksi", "")

    if aksi == "hapus-foto":
        if g.pengguna["foto"]:
            foto_profil.hapus(g.pengguna["foto"])
            db.execute("UPDATE pengguna SET foto = NULL, foto_posisi = NULL WHERE id = ?", (uid,))
            db.commit()
            flash("Foto profil dihapus.", "sukses")
        return redirect(url_for("auth.akun") + "#profil")

    # Tanggal lahir: boleh kosong; bila diisi harus tanggal yang masuk akal (tidak di masa depan).
    tgl = request.form.get("tanggal_lahir", "").strip()
    if tgl:
        try:
            if date.fromisoformat(tgl) > date.today():
                flash("Tanggal lahir tidak boleh di masa depan.", "galat")
                return redirect(url_for("auth.akun") + "#profil")
        except ValueError:
            flash("Tanggal lahir tidak valid.", "galat")
            return redirect(url_for("auth.akun") + "#profil")

    nama_foto, letak = g.pengguna["foto"], g.pengguna["foto_posisi"]
    berkas = request.files.get("foto")
    if berkas and berkas.filename:
        try:
            nama_foto = foto_profil.simpan(uid, berkas.read(foto_profil.MAKS_BYTE + 1))
            letak = None                            # foto baru mulai dari letak bawaan
        except foto_profil.GalatFoto as e:
            flash(str(e), "galat")
            return redirect(url_for("auth.akun") + "#profil")

    db.execute("UPDATE pengguna SET tanggal_lahir = ?, foto = ?, foto_posisi = ? WHERE id = ?",
               (tgl or None, nama_foto, letak, uid))
    db.commit()
    log_proses.catat("akun", "Ubah profil")
    flash("Profil disimpan.", "sukses")
    return redirect(url_for("auth.akun") + "#profil")


@bp.route("/akun/foto/posisi", methods=["POST"])
def simpan_posisi_foto():
    """Letak foto di kartu profil (digeser/diperbesar di browser, app.js bagian 40). Jawaban JSON."""
    letak = foto_profil.baca_posisi(*(request.form.get(n) for n in ("x", "y", "zoom")))
    if letak is None or not g.pengguna["foto"]:
        return jsonify(ok=False), 400
    db = ambil_db()
    db.execute("UPDATE pengguna SET foto_posisi = ? WHERE id = ?", (letak, g.pengguna["id"]))
    db.commit()
    return jsonify(ok=True)


@bp.route("/akun/foto")
def foto_profil_tampil():
    """Foto profil pengguna yang sedang masuk (wajib login; bukan folder static)."""
    p = foto_profil.jalur(g.pengguna["foto"]) if g.pengguna else None
    if p is None:
        abort(404)
    respons = send_file(p, mimetype="image/jpeg")
    respons.headers["Cache-Control"] = "private, max-age=0, must-revalidate"
    return respons


# ---------- Perintah terminal: lupa kata sandi ----------
@bp.cli.command("reset-sandi")
@click.argument("nama_pengguna")
def reset_sandi(nama_pengguna):
    """Atur ulang kata sandi.  Pemakaian:  flask --app run auth reset-sandi admin"""
    db = ambil_db()
    pengguna = db.execute("SELECT id FROM pengguna WHERE nama_pengguna = ?", (nama_pengguna,)).fetchone()
    if not pengguna:
        raise click.ClickException(f"Pengguna '{nama_pengguna}' tidak ditemukan.")
    sandi = click.prompt("Kata sandi baru", hide_input=True, confirmation_prompt="Ulangi kata sandi")
    pesan = cek_sandi_baru(sandi, sandi, nama_pengguna)
    if pesan:
        raise click.ClickException(pesan)
    db.execute("UPDATE pengguna SET sandi_hash = ?, sesi_token = ?, wajib_ganti_sandi = 0 WHERE id = ?",
               (generate_password_hash(sandi), secrets.token_hex(16), pengguna["id"]))
    db.commit()
    click.echo("Kata sandi berhasil diatur ulang.")
