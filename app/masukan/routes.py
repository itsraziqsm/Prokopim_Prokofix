"""Halaman Laporkan Bug, Sarankan Fitur Baru, Kiriman saya, Notifikasi (Admin), dan Pengaturan email (Admin)."""
import math

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, url_for)

from .. import fitur, log_proses
from ..panduan_isi import wa_link
from ..peran import adalah_admin, wajib_admin
from . import isian as isian_murni, layanan, surel

bp = Blueprint("masukan", __name__)

BATAS_UNGGAH = layanan.MAKS_LAMPIRAN * layanan.MAKS_BYTE + 1024 * 1024
PER_HALAMAN = 20
MAKS_BALASAN = 2000


@bp.app_context_processor
def _konteks_notifikasi():
    """Angka di ikon lonceng (sidebar & navigasi ponsel); kueri hanya jalan bila dipakai templat."""
    return {"jumlah_notifikasi": lambda: layanan.jumlah_belum_dibaca(g.pengguna["id"])}


# ---------- Formulir ----------
def _pilihan_alat():
    return [m for k in fitur.kelompok_boleh() for m in k["modul"]]


def _asal():
    """Halaman yang bermasalah: dari ?dari= (tautan di halaman galat) atau halaman yang dibuka sebelumnya."""
    dari = request.values.get("dari", "")
    return dari[:200] if dari.startswith("/") else ""            # hanya ditampilkan sebagai teks


def _formulir(jenis, isian=None, galat=None, kode=200):
    return render_template(f"masukan/{jenis}.html", isian=isian or {}, galat=galat or {},
                           kolom={k.nama: k for k in isian_murni.KOLOM[jenis]}, langkah=isian_murni.LANGKAH_FITUR,
                           alat=_pilihan_alat(), dari=_asal(), maks_lampiran=layanan.MAKS_LAMPIRAN,
                           maks_byte=layanan.MAKS_BYTE), kode


def _terima(jenis):
    isian, galat = isian_murni.periksa(jenis, request.form)
    if jenis == "bug" and isian["alat"] and isian["alat"] not in {m["id"] for m in _pilihan_alat()}:
        isian["alat"] = ""
    lampiran = []
    try:
        lampiran = layanan.siapkan_lampiran(request.files.getlist("lampiran"), hanya_gambar=jenis == "bug")
    except layanan.GalatLampiran as e:
        galat["lampiran"] = str(e)
    if galat:
        ulang = " Pilih ulang lampirannya." if any(b.filename for b in request.files.getlist("lampiran")) else ""
        flash("Belum terkirim. Periksa isian yang ditandai." + ulang, "galat")
        return _formulir(jenis, isian, galat, 400)
    uid = g.pengguna["id"]
    if layanan.terlalu_sering(uid):
        flash(f"Batas {layanan.MAKS_PER_JAM} kiriman per jam tercapai. Coba lagi nanti.", "galat")
        return _formulir(jenis, isian, {}, 429)
    catatan = ""
    if jenis == "bug":
        catatan = layanan.susun_catatan(uid, isian["alat"], _asal(), request.headers.get("User-Agent", ""))
    mid = layanan.buat(jenis, uid, isian, lampiran, catatan)
    log_proses.catat("masukan", f"{isian_murni.JENIS[jenis]} dikirim", detail=f"#{mid}")
    flash("Laporan bug terkirim. Terima kasih." if jenis == "bug" else "Saran fitur terkirim. Terima kasih.", "sukses")
    return redirect(url_for("masukan.rincian", masukan_id=mid, baru=1))


@bp.route("/panduan/laporkan-bug", methods=["GET", "POST"])
def bug():
    if request.method == "POST":
        return _terima("bug")
    alat = request.args.get("alat", "")
    return _formulir("bug", {"alat": alat})


@bp.route("/panduan/sarankan-fitur", methods=["GET", "POST"])
def saran():
    return _terima("fitur") if request.method == "POST" else _formulir("fitur")


# ---------- Kiriman saya & rincian ----------
def _halaman_ke():
    return min(max(request.args.get("hal", 1, type=int), 1), 100_000)


@bp.route("/panduan/kiriman")
def kiriman():
    hal, uid = _halaman_ke(), g.pengguna["id"]
    total, baris = layanan.daftar(uid, pengirim_id=uid, batas=PER_HALAMAN, mulai=(hal - 1) * PER_HALAMAN)
    return render_template("masukan/kiriman.html", daftar=baris, total=total, hal=hal, status=isian_murni.STATUS,
                           jenis=isian_murni.JENIS, jumlah_halaman=max(math.ceil(total / PER_HALAMAN), 1))


def _ambil(masukan_id):
    """Masukan yang boleh dilihat: milik sendiri, atau semua untuk Admin. Selain itu 404."""
    m = layanan.ambil(masukan_id)
    if m is None or not (adalah_admin() or m["pengguna_id"] == g.pengguna["id"]):
        abort(404)
    return m


@bp.route("/panduan/kiriman/<int:masukan_id>")
def rincian(masukan_id):
    m = _ambil(masukan_id)
    # Pengirim yang juga Admin baru saja mengirim (?baru=1): notifikasinya tetap belum dibaca
    if adalah_admin() and not request.args.get("baru"):
        layanan.tandai_dibaca(g.pengguna["id"], masukan_id)
    label = isian_murni.JENIS[m["jenis"]]
    return render_template(
        "masukan/rincian.html", m=m, label=label, status=isian_murni.STATUS, maks_balasan=MAKS_BALASAN,
        rincian=isian_murni.baris_rincian(m["jenis"], layanan.tampil(m)), lampiran=layanan.daftar_lampiran(masukan_id),
        wa=wa_link(pesan=f"Halo, saya sudah mengirim {label.lower()} #{m['id']}: {m['judul']}"))


@bp.route("/panduan/kiriman/<int:masukan_id>/lampiran/<int:lampiran_id>")
def lampiran(masukan_id, lampiran_id):
    _ambil(masukan_id)
    b = next((x for x in layanan.daftar_lampiran(masukan_id) if x["id"] == lampiran_id), None)
    jalur = layanan.jalur_lampiran(b) if b else None
    if jalur is None:
        abort(404)
    gambar = jalur.suffix in (".jpg", ".png")
    return send_file(jalur, mimetype=layanan.MIME[jalur.suffix], as_attachment=not gambar, download_name=b["nama_asli"])


# ---------- Notifikasi (Admin) ----------
@bp.route("/notifikasi")
@wajib_admin
def notifikasi():
    hal = _halaman_ke()
    jenis, status = request.args.get("jenis", ""), request.args.get("status", "")
    jenis = jenis if jenis in isian_murni.JENIS else ""
    status = status if status in isian_murni.STATUS else ""
    total, baris = layanan.daftar(g.pengguna["id"], jenis=jenis, status=status, batas=PER_HALAMAN,
                                  mulai=(hal - 1) * PER_HALAMAN)
    return render_template("masukan/notifikasi.html", daftar=baris, total=total, hal=hal, saring_jenis=jenis,
                           saring_status=status, status=isian_murni.STATUS, jenis=isian_murni.JENIS,
                           email_aktif=surel.baca(current_app.instance_path) is not None,
                           jumlah_halaman=max(math.ceil(total / PER_HALAMAN), 1))


@bp.route("/notifikasi/baca-semua", methods=["POST"])
@wajib_admin
def baca_semua():
    layanan.tandai_dibaca(g.pengguna["id"])
    return redirect(url_for("masukan.notifikasi"))


@bp.route("/notifikasi/<int:masukan_id>", methods=["POST"])
@wajib_admin
def tindak_lanjut(masukan_id):
    m = _ambil(masukan_id)
    status, balasan = request.form.get("status", ""), isian_murni.rapikan(request.form.get("balasan", ""))
    if status not in isian_murni.STATUS:
        abort(400)
    if len(balasan) > MAKS_BALASAN:
        flash(f"Balasan maksimal {MAKS_BALASAN} karakter.", "galat")
    else:
        layanan.tindak_lanjut(masukan_id, status, balasan, g.pengguna["id"])
        log_proses.catat("masukan", f"Tindak lanjut {isian_murni.JENIS[m['jenis']].lower()}",
                         detail=f"#{masukan_id}: {isian_murni.STATUS[status][0]}")
        flash("Tindak lanjut disimpan.", "sukses")
    return redirect(url_for("masukan.rincian", masukan_id=masukan_id))


@bp.route("/notifikasi/<int:masukan_id>/kirim-ulang", methods=["POST"])
@wajib_admin
def kirim_ulang(masukan_id):
    _ambil(masukan_id)
    if surel.baca(current_app.instance_path) is None:
        flash("Email pengirim belum diatur.", "galat")
        return redirect(url_for("masukan.pengaturan"))
    layanan.kirim_latar(masukan_id)
    flash("Email sedang dikirim ulang.", "info")
    return redirect(url_for("masukan.rincian", masukan_id=masukan_id))


# ---------- Pengaturan › Sistem › Email masukan (Admin) ----------
def _halaman_surel(isian=None, galat=None, kode=200):
    tersimpan = surel.baca(current_app.instance_path)
    nilai = isian or {k: v for k, v in (tersimpan or {}).items() if k != "sandi"}      # sandi tidak pernah ke browser
    return render_template("masukan/surel.html", judul_sub="Email masukan", bagian_sub="surel", isian=nilai,
                           galat=galat or {}, aktif=tersimpan is not None, port=surel.PORT,
                           server_bawaan=surel.SERVER_BAWAAN), kode


@bp.route("/pengaturan/email-masukan")
@wajib_admin
def pengaturan():
    return _halaman_surel()


@bp.route("/pengaturan/email-masukan", methods=["POST"])
@wajib_admin
def simpan_pengaturan():
    aksi, folder = request.form.get("aksi", ""), current_app.instance_path
    if aksi == "matikan":
        surel.hapus(folder)
        log_proses.catat("masukan", "Email masukan dimatikan")
        flash("Email dimatikan. Masukan tetap masuk ke Notifikasi.", "sukses")
    elif aksi == "uji":
        pengaturan = surel.baca(folder)
        if pengaturan is None:
            abort(400)
        try:
            surel.kirim(pengaturan, surel.susun(pengaturan, "[Prokopim] Uji email masukan",
                                                "Email ini dikirim dari Pengaturan untuk menguji pengiriman."))
            flash(f"Email uji terkirim ke {pengaturan['tujuan']}.", "sukses")
        except surel.GalatSurel as e:
            flash(str(e), "galat")
    elif aksi == "simpan":
        isian, galat = surel.simpan(folder, request.form)
        if galat:
            flash("Belum disimpan. Periksa isian yang ditandai.", "galat")
            return _halaman_surel(isian, galat, 400)
        log_proses.catat("masukan", "Ubah email masukan")
        flash("Pengaturan email disimpan. Kirim email uji untuk memastikannya.", "sukses")
    else:
        abort(400)
    return redirect(url_for("masukan.pengaturan"))
