"""Halaman web Kata Sambutan (alamat diawali /protokol/kata-sambutan). Data bersama semua akun yang diberi fitur ini.

Isi naskah dikirim sebagai JSON di isian tersembunyi "isi" (diisi app.js bagian 42 dari editor) dan diperiksa naskah.urai()."""
import json

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

from .... import akses, buka_dokumen, cetak, log_proses
from ...pemecah_spt import pdf
from . import layanan, naskah

bp = Blueprint("kata_sambutan", __name__, url_prefix="/protokol/kata-sambutan")
ID_MODUL = "kata_sambutan"
BATAS_TEKS_FORM = 4 * 1024 * 1024           # dipasang di create_app (bawaan Werkzeug 500 kB)


# ---------- Formulir ----------
def _baca_form():
    """(isian, galat {kolom: pesan})."""
    f = request.form
    isian = {"judul": naskah.satu_baris(f.get("judul"), naskah.MAKS_JUDUL), "isi": [], **naskah.BAWAAN,
             "format_keluaran": f.get("format", "keduanya")}
    if isian["format_keluaran"] not in layanan.FORMAT_LABEL:
        isian["format_keluaran"] = "keduanya"
    for kunci, sah in (("huruf", naskah.HURUF), ("spasi", naskah.SPASI), ("lanjutan", naskah.LANJUTAN)):
        if f.get(kunci) in sah:
            isian[kunci] = f[kunci]
    if f.get("ukuran") in {str(u) for u in naskah.UKURAN}:
        isian["ukuran"] = int(f["ukuran"])
    galat = {}
    if not isian["judul"]:
        galat["judul"] = "Isi nama naskah."
    try:
        isian["isi"] = naskah.urai(f.get("isi"))
        if not isian["isi"]:
            galat["isi"] = "Isi naskah masih kosong."
    except naskah.GalatNaskah as e:
        galat["isi"] = str(e)
    return isian, galat


def _render_form(rekaman=None, isian=None, galat=None, peringatan=None, versi=None, status_kode=200):
    isian = dict(isian or rekaman or {"judul": "", "isi": [], **naskah.BAWAAN, "format_keluaran": "keduanya"})
    return render_template(
        "protokol/kata_sambutan/form.html", rekaman=rekaman, isian=isian, galat=galat or {}, peringatan=peringatan,
        isi_json=json.dumps(isian["isi"], ensure_ascii=False), versi=versi or (rekaman["diubah"] if rekaman else ""),
        n=naskah, pilihan_huruf=[(h, h) for h in naskah.HURUF], pilihan_ukuran=[(u, u) for u in naskah.UKURAN],
        pilihan_spasi=[(x, x.replace(".", ",")) for x in naskah.SPASI], format_label=layanan.FORMAT_LABEL, pengonversi=pdf.pengonversi_tersedia(),
        boleh_buka=buka_dokumen.boleh_buka(),
    ), status_kode


def _ambil_atau_404(naskah_id):
    data = layanan.ambil(naskah_id)
    if data is None:
        abort(404)
    return data


def _pesan_bentrok(rekaman):
    nama = akses.nama_pengguna(rekaman["diubah_oleh"]) or "pengguna lain"
    return f"Naskah ini baru saja diubah oleh {nama} saat Anda mengisi formulir."


def _catat_buat(hasil, aksi):
    folder = layanan.folder_naskah(hasil["id"])
    log_proses.catat(ID_MODUL, aksi, detail=f"{hasil['judul']} · {layanan.FORMAT_LABEL[hasil['format_keluaran']]}",
                     lokasi=str(folder) if folder else None)


def _proses(rekaman):
    isian, galat = _baca_form()
    if galat:
        flash("Naskah belum dibuat. Periksa isian yang ditandai.", "galat")
        return _render_form(rekaman, isian=isian, galat=galat, versi=request.form.get("versi"), status_kode=400)
    if rekaman and layanan.bentrok(rekaman, request.form.get("versi", ""), g.pengguna["id"]):
        # Formulir dirender dengan versi terbaru: kiriman berikutnya = keputusan sadar untuk menimpa
        return _render_form(rekaman, isian=isian, status_kode=409, peringatan=_pesan_bentrok(rekaman))
    try:
        hasil = layanan.simpan_dan_buat(rekaman["id"] if rekaman else None, isian, g.pengguna["id"])
    except layanan.GalatBerkas as e:
        log_proses.catat(ID_MODUL, "Buat kata sambutan", status="gagal", detail=f"{isian['judul']}: {e}")
        flash(str(e), "galat")
        return _render_form(rekaman, isian=isian, versi=request.form.get("versi"), status_kode=409)
    _catat_buat(hasil, "Buat ulang kata sambutan" if rekaman else "Buat kata sambutan")
    if hasil["status"] == "sebagian":
        flash(f"Naskah dibuat sebagai Word saja. {hasil['catatan'] or ''}".strip(), "info")
    else:
        flash("Naskah dibuat ulang." if rekaman else "Naskah dibuat.", "sukses")
    return redirect(url_for(".detail", naskah_id=hasil["id"]) + "#hasil")


# ---------- Halaman ----------
@bp.route("")
def index():
    q = request.args.get("q", "").strip()[:100]
    return render_template("protokol/kata_sambutan/index.html", daftar=layanan.daftar(q), q=q)


@bp.route("/baru")
def baru():
    salin = request.args.get("salin", "")
    if salin.isascii() and salin.isdigit():
        asal = _ambil_atau_404(int(salin))
        return _render_form(isian={k: asal[k] for k in ("judul", "isi", "format_keluaran", *layanan.PENGATURAN)})
    return _render_form()


@bp.route("/proses", methods=["POST"])
def proses_baru():
    return _proses(None)


@bp.route("/pratinjau", methods=["POST"])
def pratinjau():
    """Buka Pratinjau (app.js bagian 45): PDF sementara dari isian yang dikirim, TANPA menyimpan. JSON {ok, dokumen}."""
    isian, galat = _baca_form()
    if galat:
        return cetak.tolak_pratinjau(galat)
    return cetak.jawab_pratinjau(lambda kerja: layanan.susun_pratinjau(isian, kerja), g.pengguna["id"])


@bp.route("/<int:naskah_id>")
def detail(naskah_id):
    return _render_form(_ambil_atau_404(naskah_id))


@bp.route("/<int:naskah_id>/proses", methods=["POST"])
def proses_ulang(naskah_id):
    return _proses(_ambil_atau_404(naskah_id))


@bp.route("/<int:naskah_id>/cetak", methods=["POST"])
def cetak_naskah(naskah_id):
    """Ctrl+P (app.js bagian 29): buat ulang dari isian formulir, lalu PDF sementara. JSON {ok, pesan, url}."""
    rekaman = _ambil_atau_404(naskah_id)
    isian, galat = _baca_form()
    if galat:
        return cetak.jawab(False, "Belum dapat dicetak. Periksa isian lalu klik Buat ulang untuk melihat kolom yang salah.", 422)
    if layanan.bentrok(rekaman, request.form.get("versi", ""), g.pengguna["id"]):
        return cetak.jawab(False, _pesan_bentrok(rekaman) + " Klik Buat ulang naskah untuk memilih.", 409)
    try:
        hasil = layanan.simpan_dan_buat(naskah_id, isian, g.pengguna["id"])
    except layanan.GalatBerkas as e:
        log_proses.catat(ID_MODUL, "Buat ulang kata sambutan", status="gagal", detail=f"{isian['judul']}: {e}")
        return cetak.jawab(False, str(e), 409)
    _catat_buat(hasil, "Buat ulang kata sambutan (cetak)")
    return cetak.jawab_pdf(hasil["jalur_pdf"] or hasil["jalur_docx"], g.pengguna["id"], "Naskah dibuat ulang.")


@bp.route("/<int:naskah_id>/buka/<jenis>", methods=["POST"])
def buka(naskah_id, jenis):
    """"Buka dokumen": salinan read-only Word/PDF (folder salinan "ks<id>-<heksa>")."""
    if jenis not in buka_dokumen.JENIS_BERKAS or not buka_dokumen.boleh_buka():
        abort(404)
    data = _ambil_atau_404(naskah_id)
    return buka_dokumen.buka(data["jalur_docx" if jenis == "docx" else "jalur_pdf"], jenis, "ks", naskah_id, ID_MODUL,
                             url_for(".detail", naskah_id=naskah_id) + "#hasil", "Buat ulang naskah.")


@bp.route("/<int:naskah_id>/unduh/<jenis>")
def unduh(naskah_id, jenis):
    if jenis not in ("docx", "pdf"):
        abort(404)
    jalur = _ambil_atau_404(naskah_id)["jalur_docx" if jenis == "docx" else "jalur_pdf"]
    if jalur is None:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/hapus", methods=["POST"])
def hapus():
    """Hapus satu atau beberapa naskah beserta berkasnya (centang di daftar / tombol Hapus di detail)."""
    terhapus, galat = 0, []
    for naskah_id in sorted({int(i) for i in request.form.getlist("naskah") if i.isdigit()}):
        data = layanan.ambil(naskah_id)
        if data is None:
            continue
        nama = data["judul"]
        try:
            layanan.hapus(data)
        except layanan.GalatBerkas as e:
            galat.append(f"{nama}: {e}")
            continue
        terhapus += 1
        log_proses.catat(ID_MODUL, "Hapus kata sambutan", detail=nama)
    if terhapus:
        flash(f"{terhapus} naskah beserta berkasnya dihapus.", "sukses")
    for pesan in galat:
        flash(pesan, "galat")
    if not terhapus and not galat:
        flash("Pilih minimal satu naskah untuk dihapus.", "galat")
    return redirect(url_for(".index"))
