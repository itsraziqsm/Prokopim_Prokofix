"""Halaman web Jadwal Kegiatan (alamat diawali /protokol/jadwal). Data bersama semua akun yang diberi fitur ini.

Formulir: daftar tanggal (jk_tanggal) dan daftar kegiatan (kolom paralel jk_<kolom> + jk_hari = urutan tanggalnya,
diisi ulang oleh app.js bagian 37 saat tanggal/kegiatan ditambah, dipindah, atau dihapus). Semua kolom diketik sendiri
kecuali nomor dan nama hari."""
from itertools import zip_longest

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

from .... import akses, buka_dokumen, cetak, log_proses
from ...pemecah_spt import pdf
from . import dokumen, layanan, teks

bp = Blueprint("jadwal_kegiatan", __name__, url_prefix="/protokol/jadwal")
ID_MODUL = "jadwal_kegiatan"
MAKS_HARI = 62
MAKS_KEGIATAN = 300
BATAS_BAGIAN_FORM = MAKS_HARI + MAKS_KEGIATAN * (len(teks.KOLOM) + 1) + 50      # dipasang di create_app
BATAS_TEKS_FORM = 4 * 1024 * 1024


# ---------- Formulir ----------
def _baca_hari(form):
    """(hari, galat {"hari": {i: pesan}, "kegiatan": {(i, j): pesan}}). Kegiatan yang seluruhnya kosong dibuang; tanggal
    tanpa isi apa pun juga. Urutan ketikan dipertahankan (diurutkan nanti, bila semua benar)."""
    hari = [{"tanggal": t.strip()[:10], "kegiatan": []} for t in form.getlist("jk_tanggal")[:MAKS_HARI]]
    kolom = [form.getlist(f"jk_{k}")[:MAKS_KEGIATAN] for k in teks.KOLOM]
    for no_hari, *nilai in zip_longest(form.getlist("jk_hari")[:MAKS_KEGIATAN], *kolom, fillvalue=""):
        k = {nama: teks.rapikan(isi) for nama, isi in zip(teks.KOLOM, nilai)}
        if any(k.values()) and no_hari.isdigit() and int(no_hari) < len(hari):
            hari[int(no_hari)]["kegiatan"].append(k)
    hari = [h for h in hari if h["tanggal"] or h["kegiatan"]]
    galat = {"hari": {}, "kegiatan": {}}
    terpakai = set()
    for i, h in enumerate(hari):
        if not teks.tanggal_sah(h["tanggal"]):
            galat["hari"][i] = "Isi tanggal."
        elif h["tanggal"] in terpakai:
            galat["hari"][i] = "Tanggal ini sudah ada di atas. Gabungkan kegiatannya."
        elif not h["kegiatan"]:
            galat["hari"][i] = "Isi minimal satu kegiatan, atau hapus tanggal ini."
        terpakai.add(h["tanggal"])
        for j, k in enumerate(h["kegiatan"]):
            if not k["acara"]:
                galat["kegiatan"][(i, j)] = "Isi acara."
    return hari, galat


def _baca_form():
    """(isian, galat umum {kolom: pesan}, galat baris)."""
    f = request.form
    hari, galat_baris = _baca_hari(f)
    isian = {"judul": teks.satu_baris(f.get("judul"), 120), "hari": hari, "format_keluaran": f.get("format", "keduanya")}
    if isian["format_keluaran"] not in layanan.FORMAT_LABEL:
        isian["format_keluaran"] = "keduanya"
    galat = {}
    if not hari:
        galat["hari"] = "Isi minimal satu tanggal dan satu kegiatan."
    elif galat_baris["hari"] or galat_baris["kegiatan"]:
        galat["hari"] = "Periksa tanggal atau kegiatan yang ditandai."
    else:
        hari.sort(key=lambda h: h["tanggal"])
        isian["judul"] = isian["judul"] or teks.judul_bawaan([h["tanggal"] for h in hari])
    return isian, galat, galat_baris


def _render_form(rekaman=None, isian=None, galat=None, galat_baris=None, peringatan=None, versi=None,
                 status_kode=200):
    isian = dict(isian or rekaman or {"judul": teks.judul_bawaan(), "hari": [], "format_keluaran": "keduanya"})
    return render_template(
        "protokol/jadwal_kegiatan/form.html",
        rekaman=rekaman, isian=isian, galat=galat or {}, galat_baris=galat_baris or {"hari": {}, "kegiatan": {}},
        peringatan=peringatan, versi=versi or (rekaman["diubah"] if rekaman else ""), kolom=teks.KOLOM, format_label=layanan.FORMAT_LABEL, maks_teks=teks.MAKS_TEKS,
        maks_hari=MAKS_HARI, maks_kegiatan=MAKS_KEGIATAN, judul_awal=teks.JUDUL_AWAL,
        pengonversi=pdf.pengonversi_tersedia(), ada_templat=layanan.jalur_templat().is_file(),
        boleh_buka=buka_dokumen.boleh_buka(),
    ), status_kode


def _ambil_atau_404(jadwal_id):
    data = layanan.ambil(jadwal_id)
    if data is None:
        abort(404)
    return data


def _pesan_bentrok(rekaman):
    nama = akses.nama_pengguna(rekaman["diubah_oleh"]) or "pengguna lain"
    return f"Jadwal ini baru saja diubah oleh {nama} saat Anda mengisi formulir."


def _catat_buat(hasil, aksi):
    folder = layanan.folder_jadwal(hasil["id"])
    log_proses.catat(ID_MODUL, aksi, detail=f"{hasil['judul']} · {hasil['rentang']} · {hasil['jumlah_kegiatan']} kegiatan · "
                                            f"{layanan.FORMAT_LABEL[hasil['format_keluaran']]}",
                     lokasi=str(folder) if folder else None)


def _proses(rekaman):
    isian, galat, galat_baris = _baca_form()
    if galat:
        flash("Jadwal belum dibuat. Periksa isian yang ditandai.", "galat")
        return _render_form(rekaman, isian=isian, galat=galat, galat_baris=galat_baris,
                            versi=request.form.get("versi"), status_kode=400)
    if rekaman and layanan.bentrok(rekaman, request.form.get("versi", ""), g.pengguna["id"]):
        # Formulir dirender dengan versi terbaru: kiriman berikutnya = keputusan sadar untuk menimpa
        return _render_form(rekaman, isian=isian, status_kode=409, peringatan=_pesan_bentrok(rekaman))
    try:
        hasil = layanan.simpan_dan_buat(rekaman["id"] if rekaman else None, isian, g.pengguna["id"])
    except (dokumen.GalatTemplat, layanan.GalatBerkas) as e:
        log_proses.catat(ID_MODUL, "Buat jadwal kegiatan", status="gagal", detail=f"{isian['judul']}: {e}")
        flash(str(e), "galat")
        return _render_form(rekaman, isian=isian, versi=request.form.get("versi"), status_kode=409)
    _catat_buat(hasil, "Buat ulang jadwal kegiatan" if rekaman else "Buat jadwal kegiatan")
    if hasil["status"] == "sebagian":
        flash(f"Jadwal dibuat sebagai Word saja. {hasil['catatan'] or ''}".strip(), "info")
    else:
        flash("Jadwal dibuat ulang." if rekaman else "Jadwal dibuat.", "sukses")
    return redirect(url_for(".detail", jadwal_id=hasil["id"]) + "#hasil")


# ---------- Halaman ----------
@bp.route("")
def index():
    q = request.args.get("q", "").strip()[:100]
    return render_template("protokol/jadwal_kegiatan/index.html", daftar=layanan.daftar(q), q=q)


@bp.route("/baru")
def baru():
    salin = request.args.get("salin", "")
    if salin.isascii() and salin.isdigit():
        asal = _ambil_atau_404(int(salin))
        return _render_form(isian={k: asal[k] for k in ("judul", "hari", "format_keluaran")})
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


@bp.route("/<int:jadwal_id>")
def detail(jadwal_id):
    return _render_form(_ambil_atau_404(jadwal_id))


@bp.route("/<int:jadwal_id>/proses", methods=["POST"])
def proses_ulang(jadwal_id):
    return _proses(_ambil_atau_404(jadwal_id))


@bp.route("/<int:jadwal_id>/cetak", methods=["POST"])
def cetak_jadwal(jadwal_id):
    """Ctrl+P (app.js bagian 29): buat ulang dari isian formulir, lalu PDF sementara. JSON {ok, pesan, url}."""
    rekaman = _ambil_atau_404(jadwal_id)
    isian, galat, _galat_baris = _baca_form()
    if galat:
        return cetak.jawab(False, "Belum dapat dicetak. Periksa isian lalu klik Buat ulang untuk melihat kolom yang salah.", 422)
    if layanan.bentrok(rekaman, request.form.get("versi", ""), g.pengguna["id"]):
        return cetak.jawab(False, _pesan_bentrok(rekaman) + " Klik Buat ulang jadwal untuk memilih.", 409)
    try:
        hasil = layanan.simpan_dan_buat(jadwal_id, isian, g.pengguna["id"])
    except (dokumen.GalatTemplat, layanan.GalatBerkas) as e:
        log_proses.catat(ID_MODUL, "Buat ulang jadwal kegiatan", status="gagal", detail=f"{isian['judul']}: {e}")
        return cetak.jawab(False, str(e), 409)
    _catat_buat(hasil, "Buat ulang jadwal kegiatan (cetak)")
    return cetak.jawab_pdf(hasil["jalur_pdf"] or hasil["jalur_docx"], g.pengguna["id"], "Jadwal dibuat ulang.")


@bp.route("/<int:jadwal_id>/buka/<jenis>", methods=["POST"])
def buka(jadwal_id, jenis):
    """"Buka dokumen": salinan read-only Word/PDF (folder salinan "jk<id>-<heksa>")."""
    if jenis not in buka_dokumen.JENIS_BERKAS or not buka_dokumen.boleh_buka():
        abort(404)
    data = _ambil_atau_404(jadwal_id)
    return buka_dokumen.buka(data["jalur_docx" if jenis == "docx" else "jalur_pdf"], jenis, "jk", jadwal_id, ID_MODUL,
                             url_for(".detail", jadwal_id=jadwal_id) + "#hasil", "Buat ulang jadwal.")


@bp.route("/<int:jadwal_id>/unduh/<jenis>")
def unduh(jadwal_id, jenis):
    if jenis not in ("docx", "pdf"):
        abort(404)
    jalur = _ambil_atau_404(jadwal_id)["jalur_docx" if jenis == "docx" else "jalur_pdf"]
    if jalur is None:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/hapus", methods=["POST"])
def hapus():
    """Hapus satu atau beberapa jadwal beserta berkasnya (centang di daftar / tombol Hapus di detail)."""
    terhapus, galat = 0, []
    for jadwal_id in sorted({int(i) for i in request.form.getlist("jadwal") if i.isdigit()}):
        data = layanan.ambil(jadwal_id)
        if data is None:
            continue
        nama = f"{data['judul']} · {data['rentang']}"
        try:
            layanan.hapus(data)
        except layanan.GalatBerkas as e:
            galat.append(f"{nama}: {e}")
            continue
        terhapus += 1
        log_proses.catat(ID_MODUL, "Hapus jadwal kegiatan", detail=nama)
    if terhapus:
        flash(f"{terhapus} jadwal beserta berkasnya dihapus.", "sukses")
    for pesan in galat:
        flash(pesan, "galat")
    if not terhapus and not galat:
        flash("Pilih minimal satu jadwal untuk dihapus.", "galat")
    return redirect(url_for(".index"))
