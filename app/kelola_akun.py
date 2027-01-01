"""Pengaturan › Sistem › Pengguna: Admin mengelola akun pegawai lain.

- Tambah akun: nama, nama pengguna, peran, kata sandi SEMENTARA (wajib diganti pemiliknya saat masuk pertama).
- Ubah nama & peran, nonaktifkan/aktifkan, atur ulang kata sandi (sementara lagi).
- Akun TIDAK pernah dihapus: banyak tabel memakai ON DELETE CASCADE ke pengguna, jadi menghapus akun bisa ikut
  menghapus SPT, surat, dan lognya. Akun yang tidak dipakai lagi cukup dinonaktifkan.
- Fitur per akun (app/fitur.py): alat yang boleh dibuka; akun baru kosong kecuali dicentang saat dibuat.
- Akses tambahan (tahap 4): akun boleh melihat & mengubah data tim lain per modul data tim (akses.MODUL_TIM);
  tidak berlaku untuk Admin (Admin sudah melihat semua).
- Selalu tersisa minimal satu Admin aktif; Admin tidak bisa menonaktifkan/menurunkan dirinya sendiri.
"""
import secrets

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from . import akses, fitur, log_proses, peran
from .auth import cek_sandi_baru, periksa_isian_akun
from .db import ambil_db
from .modules_registry import cari_modul, kelompok_alat

bp = Blueprint("kelola_akun", __name__, url_prefix="/pengaturan/pengguna")


@bp.before_request
def hanya_admin():
    peran.tolak_bukan_admin()


def _daftar():
    return ambil_db().execute(
        "SELECT id, nama_lengkap, nama_pengguna, peran, aktif, wajib_ganti_sandi, login_terakhir, dibuat_pada "
        "FROM pengguna ORDER BY aktif DESC, nama_lengkap COLLATE NOCASE").fetchall()


def _akun_templat():
    """Semua akun beserta fitur dan akses tambahannya (masing-masing satu query)."""
    fitur_akun, tambahan = fitur.milik_semua(), {}
    for b in ambil_db().execute("SELECT pengguna_id, modul, tim FROM akses_tambahan ORDER BY modul, tim"):
        if b["modul"] in akses.MODUL_TIM:
            tambahan.setdefault(b["pengguna_id"], []).append((b["modul"], b["tim"]))
    hasil = []
    for a in _daftar():
        milik, lain = fitur_akun.get(a["id"], ()), tambahan.get(a["id"], [])
        hasil.append({**dict(a), "fitur": list(milik), "nama_fitur": ", ".join(m["nama"] for k in kelompok_alat() for m in k["modul"] if m["id"] in milik),
                      "tambahan": [f"{m}:{t}" for m, t in lain],
                      "nama_tambahan": "; ".join(f"{akses.MODUL_TIM[m]} – Tim {peran.label(t)}" for m, t in lain)})
    return hasil


def _halaman(galat=None, isian=None, status_kode=200):
    return render_template("pengaturan/pengguna.html", judul_sub="Pengguna", bagian_sub="pengguna",
                           pengguna=_akun_templat(), pilihan_peran=list(peran.PERAN.items()),
                           modul_tim=list(akses.MODUL_TIM.items()), kelompok_fitur=kelompok_alat(),
                           galat=galat or {}, isian=isian or {}), status_kode


def _nama_fitur(daftar):
    return ", ".join(cari_modul(m)["nama"] for m in daftar) or "tidak ada"


def _ambil(uid):
    baris = ambil_db().execute("SELECT * FROM pengguna WHERE id = ?", (uid,)).fetchone()
    if baris is None:
        abort(404)
    return baris


def _admin_aktif_lain(uid):
    """Jumlah Admin aktif SELAIN akun uid (penjaga: minimal satu Admin aktif tersisa)."""
    return ambil_db().execute("SELECT COUNT(*) FROM pengguna WHERE peran = ? AND aktif = 1 AND id != ?",
                              (peran.PERAN_ADMIN, uid)).fetchone()[0]


@bp.route("")
def index():
    return _halaman()


@bp.route("", methods=["POST"])
def tambah():
    isian = {k: request.form.get(k, "").strip() for k in ("nama_lengkap", "nama_pengguna", "peran")}
    sandi = request.form.get("sandi", "")
    galat = periksa_isian_akun(isian["nama_lengkap"], isian["nama_pengguna"])
    if isian["peran"] not in peran.PERAN:
        galat["peran"] = "Pilih peran akun."
    pesan = cek_sandi_baru(sandi, request.form.get("konfirmasi", ""), isian["nama_pengguna"])
    if pesan:
        galat["sandi"] = pesan
    if galat:
        flash("Akun belum dibuat. Periksa isian yang ditandai.", "galat")
        return _halaman(galat, {**isian, "fitur": request.form.getlist("fitur")}, 400)
    db = ambil_db()
    uid = db.execute(
        "INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token, peran, wajib_ganti_sandi) "
        "VALUES (?, ?, ?, ?, ?, 1)",
        (isian["nama_lengkap"], isian["nama_pengguna"], generate_password_hash(sandi), secrets.token_hex(16),
         isian["peran"])).lastrowid
    diberi = [] if isian["peran"] == peran.PERAN_ADMIN else fitur.atur(uid, request.form.getlist("fitur"))
    db.commit()
    log_proses.catat("akun", "Tambah akun", detail=f"{isian['nama_pengguna']} ({peran.label(isian['peran'])})"
                     + (f"; fitur: {_nama_fitur(diberi)}" if diberi else ""))
    flash(f"Akun {isian['nama_pengguna']} dibuat. Kata sandi sementara wajib diganti saat masuk pertama.", "sukses")
    return redirect(url_for("kelola_akun.index"))


@bp.route("/<int:uid>", methods=["POST"])
def aksi(uid):
    akun = _ambil(uid)
    aksi = request.form.get("aksi", "")
    db = ambil_db()
    diri_sendiri = uid == g.pengguna["id"]

    if aksi == "simpan":
        kn, kp = f"nama_{uid}", f"peran_{uid}"
        isian = {kn: request.form.get(kn, "").strip(), kp: request.form.get(kp, "")}
        galat = {}
        if not isian[kn]:
            galat[kn] = "Nama lengkap wajib diisi."
        elif len(isian[kn]) > 150:
            galat[kn] = "Nama lengkap maksimal 150 karakter."
        if isian[kp] not in peran.PERAN:
            galat[kp] = "Pilih peran akun."
        elif (akun["peran"] == peran.PERAN_ADMIN and isian[kp] != peran.PERAN_ADMIN
              and (diri_sendiri or (akun["aktif"] and not _admin_aktif_lain(uid)))):
            galat[kp] = ("Anda tidak bisa menurunkan peran akun Anda sendiri." if diri_sendiri
                         else "Harus tersisa minimal satu Admin aktif.")
        if galat:
            galat["akun"] = uid
            flash("Perubahan belum disimpan. Periksa isian yang ditandai.", "galat")
            return _halaman(galat, isian, 400)
        db.execute("UPDATE pengguna SET nama_lengkap = ?, peran = ? WHERE id = ?", (isian[kn], isian[kp], uid))
        db.commit()
        log_proses.catat("akun", "Ubah akun",
                         detail=f"{akun['nama_pengguna']} ({peran.label(isian[kp])})")
        flash(f"Akun {akun['nama_pengguna']} disimpan.", "sukses")

    elif aksi == "fitur":
        if akun["peran"] == peran.PERAN_ADMIN:
            flash("Admin sudah bisa memakai semua fitur.", "info")
            return redirect(url_for("kelola_akun.index", fokus=f"akun-{uid}"))
        dipilih = request.form.getlist(f"fitur_{uid}")
        diberi = fitur.atur(uid, dipilih)
        db.commit()
        ikut = [m for m in diberi if m not in dipilih]
        log_proses.catat("akun", "Ubah fitur akun", detail=f"{akun['nama_pengguna']}: {_nama_fitur(diberi)}")
        flash(f"Fitur {akun['nama_pengguna']} disimpan."
              + (f" {_nama_fitur(ikut)} ikut diberikan karena diperlukan." if ikut else ""), "sukses")

    elif aksi == "akses":
        if akun["peran"] == peran.PERAN_ADMIN:
            flash("Admin sudah melihat data semua tim; akses tambahan tidak diperlukan.", "info")
            return redirect(url_for("kelola_akun.index", fokus=f"akun-{uid}"))
        pasangan = []
        for nilai in request.form.getlist(f"akses_{uid}"):
            modul, _, tim = nilai.partition(":")
            if modul in akses.MODUL_TIM and tim in peran.PERAN and tim != akun["peran"]:
                pasangan.append((modul, tim))
        akses.atur_akses_tambahan(uid, pasangan)
        db.commit()
        rincian = ", ".join(f"{akses.MODUL_TIM[m]} – {peran.label(t)}" for m, t in sorted(set(pasangan))) or "tidak ada"
        log_proses.catat("akun", "Ubah akses tambahan", detail=f"{akun['nama_pengguna']}: {rincian}")
        flash(f"Akses tambahan {akun['nama_pengguna']} disimpan.", "sukses")

    elif aksi in ("nonaktif", "aktif"):
        if aksi == "nonaktif":
            if diri_sendiri:
                flash("Anda tidak bisa menonaktifkan akun Anda sendiri.", "galat")
                return redirect(url_for("kelola_akun.index"))
            if akun["peran"] == peran.PERAN_ADMIN and not _admin_aktif_lain(uid):
                flash("Harus tersisa minimal satu Admin aktif.", "galat")
                return redirect(url_for("kelola_akun.index"))
            # Token baru -> sesi akun itu di semua perangkat langsung berakhir
            db.execute("UPDATE pengguna SET aktif = 0, sesi_token = ? WHERE id = ?", (secrets.token_hex(16), uid))
        else:
            db.execute("UPDATE pengguna SET aktif = 1 WHERE id = ?", (uid,))
        db.commit()
        teks = "dinonaktifkan" if aksi == "nonaktif" else "diaktifkan kembali"
        log_proses.catat("akun", f"Akun {teks}", detail=akun["nama_pengguna"])
        flash(f"Akun {akun['nama_pengguna']} {teks}.", "sukses")

    elif aksi == "sandi":
        if diri_sendiri:
            flash("Ganti kata sandi Anda sendiri di halaman Akun.", "galat")
            return redirect(url_for("auth.akun"))
        ks = f"sandi_{uid}"
        pesan = cek_sandi_baru(request.form.get(ks, ""), request.form.get(f"konfirmasi_{uid}", ""),
                               akun["nama_pengguna"])
        if pesan:
            flash("Kata sandi belum diatur ulang. Periksa isian yang ditandai.", "galat")
            return _halaman({ks: pesan, "akun": uid}, {}, 400)
        db.execute("UPDATE pengguna SET sandi_hash = ?, sesi_token = ?, wajib_ganti_sandi = 1 WHERE id = ?",
                   (generate_password_hash(request.form[ks]), secrets.token_hex(16), uid))
        db.commit()
        log_proses.catat("akun", "Atur ulang kata sandi", detail=akun["nama_pengguna"])
        flash(f"Kata sandi {akun['nama_pengguna']} diatur ulang. Sampaikan kata sandi sementara itu kepadanya; "
              "ia wajib menggantinya saat masuk.", "sukses")
    else:
        abort(400)
    return redirect(url_for("kelola_akun.index", fokus=f"akun-{uid}"))
