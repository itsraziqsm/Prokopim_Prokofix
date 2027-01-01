"""Halaman web Laporan Presensi Mandiri (/kepegawaian/presensi). Alur: Paket baru (pilih periode) -> tambah pegawai ->
halaman tiap pegawai (kalender Masuk/Pulang + foto) -> Buat berkas."""
import io
import re
import zipfile
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

from .... import cetak, log_proses, progres
from ....db import ambil_db
from ....waktu import BULAN
from ...arsip_liputan.foto import UKURAN_MAKS, GalatFoto
from ...buat_spt import pengaturan
from ...pemecah_spt import pdf
from . import dokumen, foto_pdf, layanan, teks

bp = Blueprint("presensi_mandiri", __name__, url_prefix="/kepegawaian/presensi")
ID_MODUL = "presensi_mandiri"
BATAS_UNGGAH = 200 * 1024 * 1024       # satu kiriman halaman pegawai (dipasang di create_app)


def _paket_atau_404(paket_id):
    paket = layanan.ambil(paket_id, g.pengguna["id"])
    if paket is None:
        abort(404)
    return paket


def _pegawai_atau_404(paket_id, pegawai_id):
    paket = _paket_atau_404(paket_id)
    semua = layanan.daftar_pegawai(paket_id)
    orang = next((o for o in semua if o["id"] == pegawai_id), None)
    if orang is None:
        abort(404)
    return paket, semua, orang


# ---------- Paket ----------
@bp.route("")
def index():
    return render_template("kepegawaian/presensi/index.html", riwayat=layanan.daftar(g.pengguna["id"]),
                           periode_teks=teks.periode_teks)


@bp.route("/baru", methods=["GET", "POST"])
def baru():
    """Periode dipilih sekali di sini; bawaan = bulan lalu (laporan dibuat setelah bulannya selesai)."""
    hari_ini = date.today()
    tahun, bulan = (hari_ini.year, hari_ini.month - 1) if hari_ini.month > 1 else (hari_ini.year - 1, 12)
    galat = None
    if request.method == "POST":
        nilai = f"{request.form.get('tahun', '').strip()}-{request.form.get('bulan', '').strip().zfill(2)}"
        if teks.POLA_BULAN.match(nilai):
            paket_id = layanan.buat_paket(nilai, g.pengguna["id"], request.form.get("resign") == "1")
            log_proses.catat(ID_MODUL, "Buat paket presensi", detail=teks.periode_teks(nilai))
            return redirect(url_for(".detail", paket_id=paket_id))
        galat = "Pilih bulan dan isi tahun 4 angka, mis. 2026."
        tahun = request.form.get("tahun", "")[:4]
        bulan = int(request.form["bulan"]) if request.form.get("bulan", "").isdigit() else bulan
    ada = {p["bulan"] for p in layanan.daftar(g.pengguna["id"])}
    return render_template("kepegawaian/presensi/baru.html", nama_bulan_semua=BULAN, tahun=tahun, bulan=bulan, galat=galat,
                           resign=layanan.resign_sebelumnya(g.pengguna["id"]),
                           sudah_ada=[teks.periode_teks(b) for b in sorted(ada, reverse=True)][:6]), 400 if galat else 200


def _render_detail(paket, isian=None, galat=None, kode=200):
    pegawai = layanan.daftar_pegawai(paket["id"])
    ttd = [dict(b) for b in pengaturan.daftar_penandatangan()]
    return render_template(
        "kepegawaian/presensi/detail.html", paket=paket, isian=isian or paket, galat=galat or {}, pegawai=pegawai,
        pilihan=layanan.pilihan_petugas(pegawai), kekurangan=layanan.kekurangan(paket, pegawai), ttd=ttd,
        berkas=layanan.daftar_berkas(paket["id"]), awalan=teks.AWALAN_NOMOR, label=teks.JENIS, sesi_label=teks.SESI,
        format_label=layanan.FORMAT_LABEL, pengonversi=pdf.pengonversi_tersedia(), surat=layanan.SURAT, tata_letak=foto_pdf.TATA_LETAK,
        ada_foto=any(f["tanggal_id"] for o in pegawai if not o["resign"] for f in o["foto"])), kode


@bp.route("/<int:paket_id>")
def detail(paket_id):
    return _render_detail(_paket_atau_404(paket_id))


def _baca_paket(paket):
    f = request.form
    isian, galat = {}, {}
    for jenis in layanan.SURAT:
        if jenis in teks.AWALAN_NOMOR:
            nomor = re.sub(r"\s+", " ", f.get(f"{jenis}_nomor", "")).strip()[:100]
            isian[f"{jenis}_nomor"] = nomor.removeprefix(teks.AWALAN_NOMOR[jenis])        # nomor ditempel utuh
        tanggal = f.get(f"{jenis}_tanggal", "").strip()
        try:
            isian[f"{jenis}_tanggal"] = date.fromisoformat(tanggal).isoformat() if tanggal else ""
        except ValueError:
            isian[f"{jenis}_tanggal"], galat[f"{jenis}_tanggal"] = tanggal[:10], "Tanggal tidak valid."
    isian["keterangan_nomor"] = isian["pengantar_nomor"]                                  # lampiran surat pengantar
    ttd = f.get("penandatangan_id", "")
    isian["penandatangan_id"] = int(ttd) if ttd.isdigit() else None
    isian["format_keluaran"] = f.get("format") if f.get("format") in layanan.FORMAT_LABEL else paket["format_keluaran"]
    per = f.get("foto_per_halaman", "")
    isian["foto_per_halaman"] = int(per) if per.isdigit() and int(per) in foto_pdf.TATA_LETAK else paket["foto_per_halaman"]
    return isian, galat


@bp.route("/<int:paket_id>/simpan", methods=["POST"])
def simpan(paket_id):
    paket = _paket_atau_404(paket_id)
    isian, galat = _baca_paket(paket)
    if galat:
        flash("Belum disimpan. Periksa isian yang ditandai.", "galat")
        return _render_detail(paket, {**paket, **isian}, galat, 400)
    layanan.simpan_paket(paket, isian)
    flash("Isian surat disimpan.", "sukses")
    return redirect(url_for(".detail", paket_id=paket_id))


@bp.route("/<int:paket_id>/proses", methods=["POST"])
def proses(paket_id):
    """Simpan isian surat, lalu buat semua berkas."""
    paket = _paket_atau_404(paket_id)
    isian, galat = _baca_paket(paket)
    if galat:
        flash("Berkas belum dibuat. Periksa isian yang ditandai.", "galat")
        return _render_detail(paket, {**paket, **isian}, galat, 400)
    layanan.simpan_paket(paket, isian)
    paket, pegawai = _paket_atau_404(paket_id), layanan.daftar_pegawai(paket_id)
    kurang = layanan.kekurangan(paket, pegawai)
    if kurang:
        flash("Berkas belum dibuat: " + kurang[0][0] + (f" (+{len(kurang) - 1} lagi)" if len(kurang) > 1 else "") + ".", "galat")
        return redirect(url_for(".detail", paket_id=paket_id))
    try:
        catatan = layanan.buat_berkas(paket, pegawai)
    except (dokumen.GalatTemplat, layanan.GalatBerkas) as e:
        log_proses.catat(ID_MODUL, "Buat berkas presensi", status="gagal", detail=f"{paket['periode']}: {e}")
        flash(str(e), "galat")
        return redirect(url_for(".detail", paket_id=paket_id))
    log_proses.catat(ID_MODUL, "Buat berkas presensi", detail=f"{paket['periode']} · {len(pegawai)} pegawai",
                     lokasi=str(layanan.folder_paket(paket_id) / "hasil"))
    flash(f"Berkas dibuat, dengan catatan: {catatan}" if catatan else "Berkas paket presensi dibuat.",
          "info" if catatan else "sukses")
    return redirect(url_for(".detail", paket_id=paket_id) + "#hasil")


@bp.route("/<int:paket_id>/pratinjau", methods=["POST"])
def pratinjau(paket_id):
    """Buka Pratinjau (app.js bagian 45): keempat dokumen dari isian yang dikirim + pegawai & foto tersimpan, TANPA menyimpan.
    Foto boleh belum lengkap (yang sudah berpasangan saja yang tampil)."""
    paket = _paket_atau_404(paket_id)
    isian, galat = _baca_paket(paket)
    paket, pegawai = layanan.dengan_isian(paket, isian), layanan.daftar_pegawai(paket_id)
    kurang = list(galat.values()) or [k[0] for k in layanan.kekurangan(paket, pegawai, periksa_foto=False)]
    if kurang:
        return cetak.tolak_pratinjau(kurang)
    return cetak.jawab_pratinjau(lambda kerja: layanan.susun_pratinjau(paket, pegawai, kerja), g.pengguna["id"])


@bp.route("/<int:paket_id>/lembar-foto/<int:per_halaman>")
def lembar_foto(paket_id, per_halaman):
    """Lihat lembar foto dengan tata letak tertentu (PDF di tab baru), tanpa menyimpan atau membuat berkas paket."""
    paket = _paket_atau_404(paket_id)
    if per_halaman not in foto_pdf.TATA_LETAK:
        abort(404)
    try:
        isi = layanan.pratinjau_foto(paket, layanan.daftar_pegawai(paket_id), per_halaman)
    except layanan.GalatBerkas as e:
        flash(str(e), "galat")
        return redirect(url_for(".detail", paket_id=paket_id))
    if isi is None:
        abort(404)
    r = send_file(io.BytesIO(isi), mimetype="application/pdf", download_name=f"Lembar foto {paket['periode']}.pdf")
    r.headers["Cache-Control"] = "no-store"
    return r


@bp.route("/hapus", methods=["POST"])
def hapus():
    terhapus = 0
    for paket_id in sorted({int(i) for i in request.form.getlist("paket") if i.isdigit()}):
        paket = layanan.ambil(paket_id, g.pengguna["id"])
        if paket is None:
            continue
        try:
            layanan.hapus_paket(paket)
        except layanan.GalatBerkas as e:
            flash(f"{paket['periode']}: {e}", "galat")
            continue
        terhapus += 1
        log_proses.catat(ID_MODUL, "Hapus paket presensi", detail=paket["periode"])
    if terhapus:
        flash(f"{terhapus} paket beserta foto dan berkasnya dihapus.", "sukses")
    return redirect(url_for(".index"))


# ---------- Unduh ----------
@bp.route("/unduh/<int:berkas_id>/<jenis>")
def unduh(berkas_id, jenis):
    berkas = layanan.ambil_berkas(berkas_id, g.pengguna["id"]) if jenis in ("docx", "pdf") else None
    jalur = berkas and berkas[f"jalur_{jenis}"]
    if not jalur:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/<int:paket_id>/zip")
def unduh_zip(paket_id):
    """Semua berkas paket; ?jenis=pdf = PDF-nya saja."""
    paket = _paket_atau_404(paket_id)
    hanya_pdf = request.args.get("jenis") == "pdf"
    kolom = ("jalur_pdf",) if hanya_pdf else ("jalur_docx", "jalur_pdf")
    jalur = [b[k] for b in layanan.daftar_berkas(paket_id) for k in kolom if b[k]]
    if not jalur:
        abort(404)
    penyangga = io.BytesIO()
    with zipfile.ZipFile(penyangga, "w", zipfile.ZIP_STORED) as z:
        for j in progres.tiap(jalur, "Menyiapkan ZIP…", 40):
            z.write(j, j.name)
    penyangga.seek(0)
    return send_file(penyangga, mimetype="application/zip", as_attachment=True,
                     download_name=f"Presensi PPPK PW {paket['periode']}{' (PDF)' if hanya_pdf else ''}.zip")


# ---------- Pegawai ----------
@bp.route("/<int:paket_id>/pegawai", methods=["POST"])
def tambah_pegawai(paket_id):
    _paket_atau_404(paket_id)
    manual = layanan.baca_manual(request.form)
    ids = [int(i) for i in request.form.getlist("petugas") if i.isdigit()]
    if not ids and manual is None:
        flash("Pilih minimal satu pegawai.", "galat")
        return redirect(url_for(".detail", paket_id=paket_id, tambah=1))
    baru, kembar = layanan.tambah_pegawai(paket_id, ids, manual)
    for nama in kembar:
        flash(f"{nama} sudah ada di paket ini.", "info")
    if len(baru) == 1:                                   # satu orang: langsung isi tanggalnya
        return redirect(url_for(".pegawai", paket_id=paket_id, pegawai_id=baru[0]))
    if baru:
        flash(f"{len(baru)} pegawai ditambahkan.", "sukses")
    return redirect(url_for(".detail", paket_id=paket_id) + "#pegawai")


@bp.route("/<int:paket_id>/pegawai/<int:pegawai_id>")
def pegawai(paket_id, pegawai_id):
    paket, semua, orang = _pegawai_atau_404(paket_id, pegawai_id)
    i = semua.index(orang)
    return render_template(
        "kepegawaian/presensi/pegawai.html", paket=paket, orang=orang, nomor=i + 1, total=len(semua),
        sebelum=semua[i - 1] if i else None, berikut=semua[i + 1] if i + 1 < len(semua) else None,
        selisih=layanan.teks_selisih(orang), minggu=teks.minggu_kalender(paket["bulan"]), hari_judul=teks.HARI_SURAT, sesi_label=teks.SESI,
        terpilih={f"{t['tanggal']}:{t['sesi']}" for t in orang["tanggal"]},
        tanggal_pendek=teks.tanggal_pendek, foto_maks=layanan.FOTO_MAKS, ukuran_maks=UKURAN_MAKS)


def _pasangan_foto(orang):
    """{foto_id: (tanggal, sesi) | None} dari isian tersembunyi foto_<id> (dipilih di modal)."""
    hasil = {}
    for f in orang["foto"]:
        if f"foto_{f['id']}" in request.form:
            tanggal, _, sesi = request.form[f"foto_{f['id']}"].partition(":")
            hasil[f["id"]] = (tanggal, sesi) if sesi else None
    return hasil


def _tanggal_dicentang():
    hasil = set()
    for nilai in request.form.getlist("hari"):
        tanggal, _, sesi = nilai.partition(":")
        try:
            hasil.add((date.fromisoformat(tanggal).isoformat(), sesi))
        except ValueError:
            continue
    return hasil


@bp.route("/<int:paket_id>/pegawai/<int:pegawai_id>", methods=["POST"])
def simpan_pegawai(paket_id, pegawai_id):
    """Satu formulir untuk semuanya: tanggal, pasangan foto, dan foto baru SELALU disimpan, tombol apa pun yang ditekan.
    aksi: simpan | berikut | unggah | hapus-foto:<id>."""
    paket, semua, orang = _pegawai_atau_404(paket_id, pegawai_id)
    aksi = request.form.get("aksi", "simpan")
    layanan.simpan_pegawai(orang, paket["bulan"], _tanggal_dicentang(), request.form.get("resign") == "1",
                           _pasangan_foto(orang), layanan.baca_manual(request.form))
    ditolak, masuk, berpasangan = [], 0, 0
    for i, b in enumerate(progres.tiap([b for b in request.files.getlist("foto") if b and b.filename], "Mengolah foto…", 95)):
        nama = b.filename.replace("\\", "/").rsplit("/", 1)[-1][:200] or "foto"
        if len(orang["foto"]) + i >= layanan.FOTO_MAKS:
            ditolak.append(f"{nama}: melebihi batas {layanan.FOTO_MAKS} foto per pegawai")
            continue
        try:
            berpasangan += layanan.tambah_foto(orang, b.stream.read(UKURAN_MAKS + 1), nama)
            masuk += 1
        except GalatFoto as e:
            ditolak.append(f"{nama}: {e}")
    ambil_db().commit()
    if aksi.startswith("hapus-foto:"):
        foto = next((f for f in orang["foto"] if str(f["id"]) == aksi.partition(":")[2]), None)
        if foto:
            layanan.hapus_foto(foto)
            flash("Foto dihapus.", "sukses")
    if masuk:
        flash(f"{masuk} foto diunggah" + (f", {berpasangan} dipasangkan otomatis. Periksa kembali pasangannya."
                                         if berpasangan else ". Pilih tanggalnya di tiap foto."), "sukses")
    for pesan in ditolak[:5]:
        flash(f"Ditolak: {pesan}", "galat")
    # Jumlah foto harus sama dengan jumlah presensi. Hanya PERINGATAN: isian tetap tersimpan, layanan.kekurangan() yang
    # menahan pembuatan berkas.
    kini = next(o for o in layanan.daftar_pegawai(paket_id) if o["id"] == pegawai_id)
    if layanan.selisih_foto(kini):
        flash(f"{kini['nama']}: {layanan.teks_selisih(kini)}. Berkas belum bisa dibuat.", "info")
    sini = url_for(".pegawai", paket_id=paket_id, pegawai_id=pegawai_id)
    if masuk or ditolak or aksi == "unggah" or aksi.startswith("hapus-foto:"):
        return redirect(sini + "#foto")                  # foto baru perlu dilihat dulu sebelum pindah halaman
    if aksi == "berikut":
        i = [o["id"] for o in semua].index(pegawai_id)
        flash(f"{orang['nama']} disimpan.", "sukses")
        if i + 1 < len(semua):
            return redirect(url_for(".pegawai", paket_id=paket_id, pegawai_id=semua[i + 1]["id"]))
        return redirect(url_for(".detail", paket_id=paket_id) + "#pegawai")
    flash("Disimpan.", "sukses")
    return redirect(sini)


@bp.route("/<int:paket_id>/pegawai/<int:pegawai_id>/hapus", methods=["POST"])
def hapus_pegawai(paket_id, pegawai_id):
    _paket, _semua, orang = _pegawai_atau_404(paket_id, pegawai_id)
    layanan.hapus_pegawai(orang)
    flash(f"{orang['nama']} dikeluarkan dari paket.", "sukses")
    return redirect(url_for(".detail", paket_id=paket_id) + "#pegawai")


@bp.route("/<int:paket_id>/foto/<int:foto_id>")
def tampil_foto(paket_id, foto_id):
    _paket_atau_404(paket_id)
    foto = next((f for o in layanan.daftar_pegawai(paket_id) for f in o["foto"] if f["id"] == foto_id), None)
    jalur = foto and layanan.jalur_foto(foto)
    if not jalur:
        abort(404)
    return send_file(jalur, max_age=3600)
