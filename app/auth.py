"""Akun yang sedang masuk dan halaman Akun (profil, foto).

Login, pembuatan akun pertama, keluar, ganti kata sandi, dan semua penolakannya dikerjakan program inti Go (inti/masuk.go, gerbang.go). Python
hanya menerima akun yang SUDAH dikenali Go (g.akun, app/di_belakang.py) dan memuat barisnya ke g.pengguna.
"""
from datetime import date

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, send_file, url_for

from . import foto_profil, keamanan, log_proses
from .db import ambil_db

bp = Blueprint("auth", __name__)


@bp.before_app_request
def kenali():
    """Dijalankan sebelum SETIAP permintaan."""
    g.pengguna, g.akun = None, request.environ.get("inti.akun")
    tolak = request.environ.get("inti.tolak", 0)
    if tolak and tolak not in (403, 404):               # Go sudah menolaknya; tinggal halaman galatnya
        abort(tolak, description=keamanan.PESAN_CSRF if tolak == 400 else None)
    keamanan.periksa_csrf()
    if g.akun:
        g.pengguna = ambil_db().execute("SELECT * FROM pengguna WHERE id = ?", (g.akun["id"],)).fetchone()
    # 403 = tidak berhak, 404 = data tidak ada. Halaman galatnya lengkap dengan sidebar. Alamat yang tidak ada tetap dijawab 404.
    if tolak == 404 or tolak == 403 and request.endpoint:
        abort(tolak)
    if g.pengguna is None and request.endpoint != "static":
        abort(403)                                      # tidak terjadi selama Go yang meneruskan: tanpa akun tidak ada yang dilayani


@bp.route("/akun", methods=["GET", "POST"])
def akun():
    """Profil singkat & ganti kata sandi. Formulir sandinya diperiksa Go; di sini galat per kolomnya ditampilkan."""
    if request.method == "POST":
        abort(404)
    galat = request.environ.get("inti.galat", {})
    if galat:
        flash("Kata sandi belum diganti. Periksa isian yang ditandai.", "galat")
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
