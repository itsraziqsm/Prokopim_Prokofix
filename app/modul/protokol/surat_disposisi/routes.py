"""Halaman web Surat Disposisi (alamat diawali /protokol/surat-disposisi). Data bersama semua akun yang diberi fitur ini.

Pratinjau & hitungan baris saat mengetik ada di app.js bagian 44; server menghitung ulang dengan lembar.tidak_muat()."""
import json

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

from .... import akses, buka_dokumen, cetak, log_proses
from ...pemecah_spt import pdf
from . import layanan, lembar

bp = Blueprint("surat_disposisi", __name__, url_prefix="/protokol/surat-disposisi")
ID_MODUL = "surat_disposisi"


# ---------- Formulir ----------
def _baca_form():
    """(isian, galat {kolom: pesan}). Kolom yang tidak muat ditolak: teksnya akan terpotong atau menimpa garis."""
    f = request.form
    isian = {**{k: lembar.rapikan(f.get(k), k) for k in lembar.KOLOM}, **lembar.BAWAAN, "format_keluaran": f.get("format", "keduanya")}
    if isian["format_keluaran"] not in layanan.FORMAT_LABEL:
        isian["format_keluaran"] = "keduanya"
    if f.get("huruf") in lembar.LEBAR_HURUF:
        isian["huruf"] = f["huruf"]
    if f.get("ukuran") in {str(u) for u in lembar.UKURAN}:
        isian["ukuran"] = int(f["ukuran"])
    galat = lembar.tidak_muat(isian)
    if not isian["perihal"]:
        galat["perihal"] = "Isi perihal."
    return isian, galat


def _render_form(rekaman=None, isian=None, galat=None, peringatan=None, versi=None, status_kode=200):
    isian = dict(isian or rekaman or {**dict.fromkeys(lembar.KOLOM, ""), **lembar.BAWAAN, "format_keluaran": "keduanya"})
    return render_template(
        "protokol/surat_disposisi/form.html", rekaman=rekaman, isian=isian, galat=galat or {}, peringatan=peringatan,
        versi=versi or (rekaman["diubah"] if rekaman else ""), n=lembar, data_lembar=json.dumps(lembar.data_js()),
        pilihan_huruf=[(h, h) for h in lembar.LEBAR_HURUF], pilihan_ukuran=[(u, u) for u in lembar.UKURAN],
        format_label=layanan.FORMAT_LABEL, pengonversi=pdf.pengonversi_tersedia(), boleh_buka=buka_dokumen.boleh_buka(),
    ), status_kode


def _ambil_atau_404(disposisi_id):
    data = layanan.ambil(disposisi_id)
    if data is None:
        abort(404)
    return data


def _pesan_bentrok(rekaman):
    nama = akses.nama_pengguna(rekaman["diubah_oleh"]) or "pengguna lain"
    return f"Lembar ini baru saja diubah oleh {nama} saat Anda mengisi formulir."


def _catat_buat(hasil, aksi):
    folder = layanan.folder_disposisi(hasil["id"])
    log_proses.catat(ID_MODUL, aksi, detail=f"{hasil['nama']} · {layanan.FORMAT_LABEL[hasil['format_keluaran']]}",
                     lokasi=str(folder) if folder else None)


def _proses(rekaman):
    isian, galat = _baca_form()
    if galat:
        flash("Lembar belum dibuat. Periksa isian yang ditandai.", "galat")
        return _render_form(rekaman, isian=isian, galat=galat, versi=request.form.get("versi"), status_kode=400)
    if rekaman and layanan.bentrok(rekaman, request.form.get("versi", ""), g.pengguna["id"]):
        # Formulir dirender dengan versi terbaru: kiriman berikutnya = keputusan sadar untuk menimpa
        return _render_form(rekaman, isian=isian, status_kode=409, peringatan=_pesan_bentrok(rekaman))
    try:
        hasil = layanan.simpan_dan_buat(rekaman["id"] if rekaman else None, isian, g.pengguna["id"])
    except layanan.GalatBerkas as e:
        log_proses.catat(ID_MODUL, "Buat surat disposisi", status="gagal", detail=f"{lembar.nama(isian)}: {e}")
        flash(str(e), "galat")
        return _render_form(rekaman, isian=isian, versi=request.form.get("versi"), status_kode=409)
    _catat_buat(hasil, "Buat ulang surat disposisi" if rekaman else "Buat surat disposisi")
    if hasil["status"] == "sebagian":
        flash(f"Lembar dibuat sebagai Word saja. {hasil['catatan'] or ''}".strip(), "info")
    else:
        flash("Lembar dibuat ulang." if rekaman else "Lembar dibuat.", "sukses")
    return redirect(url_for(".detail", disposisi_id=hasil["id"]) + "#hasil")


# ---------- Halaman ----------
@bp.route("")
def index():
    q = request.args.get("q", "").strip()[:100]
    return render_template("protokol/surat_disposisi/index.html", daftar=layanan.daftar(q), q=q)


@bp.route("/baru")
def baru():
    salin = request.args.get("salin", "")
    if salin.isascii() and salin.isdigit():
        asal = _ambil_atau_404(int(salin))
        return _render_form(isian={k: asal[k] for k in (*layanan.ISIAN, "format_keluaran")})
    return _render_form()


@bp.route("/proses", methods=["POST"])
def proses_baru():
    return _proses(None)


@bp.route("/pratinjau", methods=["POST"])
def pratinjau():
    """Buka Pratinjau (app.js bagian 45): PDF sementara dari isian yang dikirim, TANPA menyimpan. JSON {ok, dokumen}."""
    isian, galat = _baca_form()
    if galat:
        return cetak.tolak_pratinjau([(f"{lembar.KOLOM[k][0]}: " if k in lembar.KOLOM else "") + p for k, p in galat.items()])
    return cetak.jawab_pratinjau(lambda kerja: layanan.susun_pratinjau(isian, kerja), g.pengguna["id"])


@bp.route("/<int:disposisi_id>")
def detail(disposisi_id):
    return _render_form(_ambil_atau_404(disposisi_id))


@bp.route("/<int:disposisi_id>/proses", methods=["POST"])
def proses_ulang(disposisi_id):
    return _proses(_ambil_atau_404(disposisi_id))


@bp.route("/<int:disposisi_id>/cetak", methods=["POST"])
def cetak_lembar(disposisi_id):
    """Ctrl+P (app.js bagian 29): buat ulang dari isian formulir, lalu PDF sementara. JSON {ok, pesan, url}."""
    rekaman = _ambil_atau_404(disposisi_id)
    isian, galat = _baca_form()
    if galat:
        return cetak.jawab(False, "Belum dapat dicetak. Periksa isian lalu klik Buat ulang untuk melihat kolom yang salah.", 422)
    if layanan.bentrok(rekaman, request.form.get("versi", ""), g.pengguna["id"]):
        return cetak.jawab(False, _pesan_bentrok(rekaman) + " Klik Buat ulang lembar untuk memilih.", 409)
    try:
        hasil = layanan.simpan_dan_buat(disposisi_id, isian, g.pengguna["id"])
    except layanan.GalatBerkas as e:
        log_proses.catat(ID_MODUL, "Buat ulang surat disposisi", status="gagal", detail=f"{lembar.nama(isian)}: {e}")
        return cetak.jawab(False, str(e), 409)
    _catat_buat(hasil, "Buat ulang surat disposisi (cetak)")
    return cetak.jawab_pdf(hasil["jalur_pdf"] or hasil["jalur_docx"], g.pengguna["id"], "Lembar dibuat ulang.")


@bp.route("/<int:disposisi_id>/buka/<jenis>", methods=["POST"])
def buka(disposisi_id, jenis):
    """"Buka dokumen": salinan read-only Word/PDF (folder salinan "sd<id>-<heksa>")."""
    if jenis not in buka_dokumen.JENIS_BERKAS or not buka_dokumen.boleh_buka():
        abort(404)
    data = _ambil_atau_404(disposisi_id)
    return buka_dokumen.buka(data["jalur_docx" if jenis == "docx" else "jalur_pdf"], jenis, "sd", disposisi_id, ID_MODUL,
                             url_for(".detail", disposisi_id=disposisi_id) + "#hasil", "Buat ulang lembar.")


@bp.route("/<int:disposisi_id>/unduh/<jenis>")
def unduh(disposisi_id, jenis):
    if jenis not in ("docx", "pdf"):
        abort(404)
    jalur = _ambil_atau_404(disposisi_id)["jalur_docx" if jenis == "docx" else "jalur_pdf"]
    if jalur is None:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/hapus", methods=["POST"])
def hapus():
    """Hapus satu atau beberapa lembar beserta berkasnya (centang di daftar / tombol Hapus di detail)."""
    terhapus, galat = 0, []
    for disposisi_id in sorted({int(i) for i in request.form.getlist("disposisi") if i.isdigit()}):
        data = layanan.ambil(disposisi_id)
        if data is None:
            continue
        nama = data["nama"]
        try:
            layanan.hapus(data)
        except layanan.GalatBerkas as e:
            galat.append(f"{nama}: {e}")
            continue
        terhapus += 1
        log_proses.catat(ID_MODUL, "Hapus surat disposisi", detail=nama)
    if terhapus:
        flash(f"{terhapus} lembar disposisi beserta berkasnya dihapus.", "sukses")
    for pesan in galat:
        flash(pesan, "galat")
    if not terhapus and not galat:
        flash("Pilih minimal satu lembar untuk dihapus.", "galat")
    return redirect(url_for(".index"))
