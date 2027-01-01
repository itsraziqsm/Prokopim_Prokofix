"""Halaman web Penggantian Boarding Pass (alamat diawali /protokol/boarding-pass). Surat & berkasnya HANYA milik
pengguna yang membuatnya. Yang diisi pengguna: nomor, tanggal surat, tujuan surat, maskapai, tabel penerbangan, ukuran kertas
(A4/F4), dan format keluaran; isi surat lainnya mengikuti templat kantor."""
import re
from datetime import date
from itertools import zip_longest

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

from .... import buka_dokumen, cetak, log_proses
from ....nama import nama_rapi
from ...pemecah_spt import pdf
from . import dokumen, layanan

bp = Blueprint("boarding_pass", __name__, url_prefix="/protokol/boarding-pass")
ID_MODUL = "boarding_pass"
MAKS_BARIS = 100
TUJUAN_BAWAAN = "General Manager PT. Garuda Indonesia"
MASKAPAI_BAWAAN = "Garuda Indonesia"
KOLOM_BARIS = ("pj_nama", "pj_tanggal", "pj_rute", "pj_kelas", "pj_tiket")


def _rapikan(teks, maks):
    return re.sub(r"\s+", " ", str(teks or "")).strip()[:maks]


def _tanggal_sah(teks):
    try:
        date.fromisoformat(teks)
        return True
    except ValueError:
        return False


# ---------- Formulir ----------
def _baris_penerbangan(form):
    """(baris, galat_baris {indeks: pesan}) dari daftar paralel pj_*. Baris yang seluruhnya kosong dibuang."""
    kolom = [form.getlist(k)[:MAKS_BARIS] for k in KOLOM_BARIS]
    hasil, galat = [], {}
    for nama, tanggal, rute, kelas, tiket in zip_longest(*kolom, fillvalue=""):
        b = {"nama": nama_rapi(_rapikan(nama, 120)), "tanggal": tanggal.strip()[:10], "rute": _rapikan(rute, 60),
             "kelas": _rapikan(kelas, 20), "tiket": _rapikan(tiket, 40)}
        if not any(b.values()):
            continue
        if not b["nama"]:
            galat[len(hasil)] = "Isi nama pejabat, atau hapus baris ini."
        elif not _tanggal_sah(b["tanggal"]):
            galat[len(hasil)] = "Isi tanggal penerbangan."
        hasil.append(b)
    return hasil, galat


def _baca_form():
    f = request.form
    isian = {
        "nomor": _rapikan(f.get("nomor", ""), 150),
        "tanggal_surat": f.get("tanggal_surat", "").strip()[:10],
        "kepada": _rapikan(f.get("kepada", ""), 200),
        "maskapai": _rapikan(f.get("maskapai", ""), 100),
        "ukuran": f.get("ukuran", "f4"),
        "format_keluaran": f.get("format", "word"),
    }
    isian["penerbangan"], galat_baris = _baris_penerbangan(f)
    galat = {}
    if not isian["nomor"]:
        galat["nomor"] = "Isi nomor surat."
    if not _tanggal_sah(isian["tanggal_surat"]):
        galat["tanggal_surat"] = "Isi tanggal surat."
    if not isian["kepada"]:
        galat["kepada"] = "Isi tujuan surat."
    if not isian["maskapai"]:
        galat["maskapai"] = "Isi nama maskapai."
    if isian["ukuran"] not in layanan.UKURAN_LABEL:
        isian["ukuran"] = "f4"
    if isian["format_keluaran"] not in layanan.FORMAT_LABEL:
        isian["format_keluaran"] = "word"
    if not isian["penerbangan"]:
        galat["penerbangan"] = "Isi minimal satu baris penerbangan."
    elif galat_baris:
        galat["penerbangan"] = "Periksa baris penerbangan yang ditandai."
    return isian, galat, galat_baris


def _isian_baru():
    return {"nomor": "", "tanggal_surat": date.today().isoformat(), "kepada": TUJUAN_BAWAAN, "maskapai": MASKAPAI_BAWAAN,
            "ukuran": "f4",
            "format_keluaran": "word", "penerbangan": [{"kelas": "Y"}]}


def _render_form(rekaman=None, isian=None, galat=None, galat_baris=None, status_kode=200):
    isian = dict(isian or rekaman or _isian_baru())
    saran = layanan.terpakai(g.pengguna["id"], "kepada")
    if TUJUAN_BAWAAN not in saran:
        saran.append(TUJUAN_BAWAAN)
    saran_maskapai = layanan.terpakai(g.pengguna["id"], "maskapai")
    if MASKAPAI_BAWAAN not in saran_maskapai:
        saran_maskapai.append(MASKAPAI_BAWAAN)
    return render_template(
        "protokol/boarding_pass/form.html",
        rekaman=rekaman, isian=isian, galat=galat or {}, galat_baris=galat_baris or {},
        saran_tujuan=saran, saran_maskapai=saran_maskapai, format_label=layanan.FORMAT_LABEL, ukuran_label=layanan.UKURAN_LABEL,
        pengonversi=pdf.pengonversi_tersedia(), ada_templat=layanan.jalur_templat().is_file(),
        boleh_buka=buka_dokumen.boleh_buka(),
    ), status_kode


def _milik_atau_404(surat_id):
    data = layanan.ambil(surat_id, g.pengguna["id"])
    if data is None:
        abort(404)
    return data


def _proses(rekaman):
    isian, galat, galat_baris = _baca_form()
    if galat:
        flash("Surat belum dibuat. Periksa isian yang ditandai.", "galat")
        return _render_form(rekaman, isian=isian, galat=galat, galat_baris=galat_baris, status_kode=400)
    try:
        hasil = layanan.simpan_dan_buat(rekaman["id"] if rekaman else None, isian, g.pengguna["id"])
    except (dokumen.GalatTemplat, layanan.GalatBerkas) as e:
        log_proses.catat(ID_MODUL, "Buat surat boarding pass", status="gagal", detail=f"{isian['nomor']}: {e}")
        flash(str(e), "galat")
        return _render_form(rekaman, isian=isian, status_kode=409)
    folder = layanan.folder_surat(hasil["id"])
    log_proses.catat(ID_MODUL, "Buat ulang surat boarding pass" if rekaman else "Buat surat boarding pass",
                     detail=f"{isian['nomor']} · {len(isian['penerbangan'])} penerbangan · "
                            f"{layanan.UKURAN_LABEL[isian['ukuran']]} · {layanan.FORMAT_LABEL[isian['format_keluaran']]}",
                     lokasi=str(folder) if folder else None)
    if hasil["status"] == "sebagian":
        flash(f"Surat dibuat sebagai Word saja. {hasil['catatan'] or ''}".strip(), "info")
    else:
        flash("Surat dibuat ulang." if rekaman else "Surat dibuat.", "sukses")
    return redirect(url_for(".detail", surat_id=hasil["id"]) + "#hasil")


# ---------- Halaman ----------
@bp.route("")
def index():
    q = request.args.get("q", "").strip()[:100]
    return render_template("protokol/boarding_pass/index.html", riwayat=layanan.daftar(g.pengguna["id"], q), q=q,
                           ukuran_label=layanan.UKURAN_LABEL)


@bp.route("/baru")
def baru():
    salin = request.args.get("salin", "")
    if salin.isascii() and salin.isdigit():
        asal = _milik_atau_404(int(salin))
        return _render_form(isian=dict(asal, nomor="", tanggal_surat=date.today().isoformat()))
    return _render_form()


@bp.route("/proses", methods=["POST"])
def proses_baru():
    return _proses(None)


@bp.route("/pratinjau", methods=["POST"])
def pratinjau():
    """Buka Pratinjau (app.js bagian 45): PDF sementara dari isian yang dikirim, TANPA menyimpan. JSON {ok, dokumen}."""
    isian, galat, _galat_baris = _baca_form()
    if galat:
        return cetak.tolak_pratinjau(galat)
    return cetak.jawab_pratinjau(lambda kerja: layanan.susun_pratinjau(isian, kerja), g.pengguna["id"])


@bp.route("/<int:surat_id>")
def detail(surat_id):
    return _render_form(_milik_atau_404(surat_id))


@bp.route("/<int:surat_id>/proses", methods=["POST"])
def proses_ulang(surat_id):
    return _proses(_milik_atau_404(surat_id))


@bp.route("/<int:surat_id>/cetak", methods=["POST"])
def cetak_surat(surat_id):
    """Ctrl+P (app.js bagian 29): buat ulang surat dari isian formulir yang dikirim, lalu PDF sementara untuk
    pratinjau cetak. JSON {ok, pesan, url}."""
    rekaman = _milik_atau_404(surat_id)
    isian, galat, galat_baris = _baca_form()
    if galat or galat_baris:
        return cetak.jawab(False, "Belum dapat dicetak. Periksa isian lalu klik Buat ulang untuk melihat kolom yang salah.", 422)
    try:
        hasil = layanan.simpan_dan_buat(rekaman["id"], isian, g.pengguna["id"])
    except (dokumen.GalatTemplat, layanan.GalatBerkas) as e:
        log_proses.catat(ID_MODUL, "Buat ulang surat boarding pass", status="gagal", detail=f"{isian['nomor']}: {e}")
        return cetak.jawab(False, str(e), 409)
    folder = layanan.folder_surat(hasil["id"])
    log_proses.catat(ID_MODUL, "Buat ulang surat boarding pass (cetak)", detail=isian["nomor"],
                     lokasi=str(folder) if folder else None)
    return cetak.jawab_pdf(hasil["jalur_pdf"] or hasil["jalur_docx"], g.pengguna["id"], "Surat dibuat ulang.")


@bp.route("/<int:surat_id>/buka/<jenis>", methods=["POST"])
def buka(surat_id, jenis):
    """"Buka dokumen": salinan read-only Word/PDF surat (folder salinan "bp<id>-<heksa>")."""
    if jenis not in buka_dokumen.JENIS_BERKAS or not buka_dokumen.boleh_buka():
        abort(404)
    data = _milik_atau_404(surat_id)
    return buka_dokumen.buka(data["jalur_docx" if jenis == "docx" else "jalur_pdf"], jenis, "bp", surat_id, ID_MODUL,
                             url_for(".detail", surat_id=surat_id) + "#hasil", "Buat ulang surat.")


@bp.route("/<int:surat_id>/unduh/<jenis>")
def unduh(surat_id, jenis):
    if jenis not in ("docx", "pdf"):
        abort(404)
    jalur = _milik_atau_404(surat_id)["jalur_docx" if jenis == "docx" else "jalur_pdf"]
    if jalur is None:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/hapus", methods=["POST"])
def hapus():
    """Hapus satu atau beberapa surat beserta berkasnya (centang di riwayat / tombol Hapus di detail)."""
    ids = sorted({int(i) for i in request.form.getlist("surat") if i.isdigit()})
    terhapus, galat = 0, []
    for surat_id in ids:
        data = layanan.ambil(surat_id, g.pengguna["id"])
        if data is None:
            continue
        try:
            layanan.hapus(data)
        except layanan.GalatBerkas as e:
            galat.append(f"{data['nomor']}: {e}")
            continue
        terhapus += 1
        log_proses.catat(ID_MODUL, "Hapus surat boarding pass", detail=data["nomor"])
    if terhapus:
        flash(f"{terhapus} surat beserta berkasnya dihapus.", "sukses")
    for pesan in galat:
        flash(pesan, "galat")
    if not terhapus and not galat:
        flash("Pilih minimal satu surat untuk dihapus.", "galat")
    return redirect(url_for(".index"))
