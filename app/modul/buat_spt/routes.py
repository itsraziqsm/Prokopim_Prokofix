"""Halaman web Buat SPT (alamat diawali /buat-spt). SPT & berkasnya HANYA milik pengguna yang membuatnya
(sama seperti Pemecah SPT); hasilnya tetap muncul di "SPT terkait" Arsip Lembur untuk semua pengguna."""
from datetime import date
from itertools import zip_longest

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, send_file, url_for

from ... import buka_dokumen, cetak, log_proses
from ..arsip_liputan import tokoh as daftar_tokoh
from ..arsip_liputan.tokoh import normal
from ..pemecah_spt import layanan as layanan_spt, pdf
from . import dokumen, layanan, pengaturan, teks

bp = Blueprint("buat_spt", __name__, url_prefix="/buat-spt")
ID_MODUL = "buat_spt"
MAKS_BARIS = 500          # batas baris petugas per SPT (penjaga; tabel boleh berlanjut ke halaman berikut)


# ---------- Formulir ----------
def _baris_petugas(form):
    """Baris tabel petugas dari formulir (daftar paralel petugas_id/nama/jabatan/uraian).
    Mengembalikan (baris, galat_baris {indeks: pesan}). Baris tanpa nama, jabatan, dan uraian dibuang.
    Petugas terdaftar dicocokkan lewat id baris (bila namanya masih sama) atau bentuk normal nama (petugas aktif);
    NIP selalu dari daftar petugas, jabatan/uraian kosong diisi dari daftar. Nama lain = petugas sekali pakai."""
    kolom = [form.getlist(k)[:MAKS_BARIS] for k in ("petugas_id", "petugas_nama", "petugas_jabatan", "petugas_uraian")]
    hasil, galat = [], {}
    for pid, nama, jabatan, uraian in zip_longest(*kolom, fillvalue=""):
        nama = teks.nama_rapi(teks.rapikan(nama, pengaturan.NAMA_MAKS))   # HURUF BESAR SEMUA -> Kapital Di Awal
        jabatan = teks.rapikan(jabatan, pengaturan.JABATAN_MAKS)
        uraian = teks.rapikan(uraian, pengaturan.URAIAN_MAKS)
        if not (nama or jabatan or uraian):
            continue
        baris = {"petugas_id": None, "nama": nama, "nip": "", "jabatan": jabatan, "uraian": uraian}
        if not nama:
            galat[len(hasil)] = "Isi nama, atau hapus baris ini."
            hasil.append(baris)
            continue
        terdaftar = None
        if str(pid).isdigit():
            calon = pengaturan.ambil_petugas(int(pid))
            if calon is not None and normal(calon["nama"]) == normal(nama):
                terdaftar = calon
        terdaftar = terdaftar or pengaturan.cari_petugas(nama)
        if terdaftar is not None:
            baris.update(petugas_id=terdaftar["id"], nama=terdaftar["nama"], nip=terdaftar["nip"],
                         pangkat=terdaftar["pangkat"],   # untuk Daftar Hadir Lembur (tidak dicetak di SPT)
                         jabatan=jabatan or terdaftar["jabatan"], uraian=uraian or pengaturan.tugas_bawaan(terdaftar))
        hasil.append(baris)
    return hasil, galat


def _baca_form():
    """(isian, galat, galat_baris) dari formulir SPT."""
    f = request.form
    tokoh = daftar_tokoh.penulisan_terdaftar(f.get("tokoh", ""))
    isian = {
        "nomor": teks.rapikan(f.get("nomor", ""), 150),
        "tokoh": tokoh,
        "_tokoh_tambah": f.get("tokoh_tambah", "")[:200],
        "sebutan": "",
        "tanggal": f.get("tanggal", "").strip(),
        "jam_mulai": f.get("jam_mulai", "").strip()[:5],
        "jam_selesai": f.get("jam_selesai", "").strip()[:5],
        "kegiatan": teks.rapikan(f.get("kegiatan", ""), 300),
        "tempat": teks.rapikan(f.get("tempat", ""), 300),
        "tanggal_penetapan": f.get("tanggal_penetapan", "").strip(),
        "penandatangan_id": int(f["penandatangan_id"]) if f.get("penandatangan_id", "").isdigit() else None,
        "penandatangan": {},
        "format_keluaran": f.get("format", "word"),
        "daftar_hadir": f.get("daftar_hadir") == "1",
        "pptk_id": int(f["pptk_id"]) if f.get("pptk_id", "").isdigit() else None,
        "pptk": {},
    }
    isian["petugas"], galat_baris = _baris_petugas(f)
    galat = {}
    if not isian["nomor"]:
        galat["nomor"] = "Isi nomor surat."
    if not tokoh:
        galat["tokoh"] = "Isi tokoh."
    if teks.baca_tanggal(isian["tanggal"]) is None:
        galat["tanggal"] = "Isi tanggal kegiatan."
    for kunci, wajib in (("jam_mulai", True), ("jam_selesai", False)):
        jam = teks.baca_jam(isian[kunci])
        if jam is None or (wajib and not jam):
            galat[kunci] = "Isi jam mulai, mis. 14.30." if wajib else "Jam tidak valid; kosongkan bila sampai selesai."
        else:
            isian[kunci] = jam
    if not isian["kegiatan"]:
        galat["kegiatan"] = "Isi nama kegiatan."
    if teks.baca_tanggal(isian["tanggal_penetapan"]) is None:
        galat["tanggal_penetapan"] = "Isi tanggal penetapan."
    ttd = pengaturan.ambil_penandatangan(isian["penandatangan_id"]) if isian["penandatangan_id"] else None
    if ttd is None:
        galat["penandatangan_id"] = ("Pilih penandatangan." if pengaturan.daftar_penandatangan()
                                     else "Belum ada penandatangan. Tambahkan di Pengaturan.")
    else:
        isian["penandatangan"] = pengaturan.salinan_penandatangan(ttd)
    pptk = pengaturan.ambil_penandatangan(isian["pptk_id"]) if isian["pptk_id"] else None
    if pptk is not None:
        isian["pptk"] = pengaturan.salinan_penandatangan(pptk)
    else:
        isian["pptk_id"] = None
        if isian["daftar_hadir"]:
            galat["pptk_id"] = ("Pilih pejabat pelaksana teknis untuk daftar hadir." if pengaturan.daftar_penandatangan()
                                else "Belum ada penandatangan. Tambahkan di Pengaturan.")
    if isian["format_keluaran"] not in layanan.FORMAT_LABEL:
        isian["format_keluaran"] = "word"
    if not any(b["nama"] for b in isian["petugas"]):
        galat["petugas"] = "Isi minimal satu petugas."
    elif galat_baris:
        galat["petugas"] = "Periksa baris petugas yang ditandai."
    if tokoh:
        isian["sebutan"] = daftar_tokoh.sebutan_untuk(tokoh)
    return isian, galat, galat_baris


def _isian_baru():
    ttd = pengaturan.penandatangan_bawaan()
    return {"nomor": "", "tokoh": "", "tanggal": "", "jam_mulai": "", "jam_selesai": "", "kegiatan": "", "tempat": "",
            "tanggal_penetapan": date.today().isoformat(), "penandatangan_id": ttd["id"] if ttd else None,
            "format_keluaran": "word", "petugas": pengaturan.petugas_selalu_ikut(),
            "daftar_hadir": request.args.get("daftar_hadir") == "1", "pptk_id": layanan.pptk_terakhir(g.pengguna["id"])}


def _render_form(rekaman=None, isian=None, galat=None, galat_baris=None, status_kode=200):
    isian = dict(isian or rekaman or _isian_baru())
    if rekaman and not galat and request.args.get("daftar_hadir") == "1":   # dari halaman Daftar Hadir Lembur
        isian["daftar_hadir"] = True
        isian["pptk_id"] = isian.get("pptk_id") or layanan.pptk_terakhir(g.pengguna["id"])
    nomor_sama = []
    if rekaman and not galat:
        nomor_sama = layanan.nomor_terpakai(rekaman["nomor"], kecuali_batch=rekaman["batch_id"])
    return render_template(
        "buat_spt/form.html",
        rekaman=rekaman,
        isian=isian,
        galat=galat or {},
        galat_baris=galat_baris or {},
        daftar_tokoh=daftar_tokoh.data_untuk_formulir(),
        petugas_terdaftar=pengaturan.data_untuk_formulir(),
        penandatangan=pengaturan.daftar_penandatangan(),
        format_label=layanan.FORMAT_LABEL,
        pengonversi=pdf.pengonversi_tersedia(),
        ada_templat=layanan.jalur_templat().is_file(),
        nomor_sama=nomor_sama,
        boleh_buka=buka_dokumen.boleh_buka(),
    ), status_kode


def _milik_atau_404(spt_buat_id):
    data = layanan.ambil(spt_buat_id, g.pengguna["id"])
    if data is None:
        abort(404)
    return data


def _catat_tokoh(isian):
    """Sama seperti Arsip Lembur: tokoh yang dipilih "Tambah ke daftar" didaftarkan, terakhir dipakai diperbarui."""
    tambah = bool(isian["tokoh"]) and normal(isian["_tokoh_tambah"]) == normal(isian["tokoh"])
    baru = tambah and daftar_tokoh.cari_terdaftar(isian["tokoh"]) is None
    daftar_tokoh.catat_pakai(isian["tokoh"], tambah=tambah)
    if baru:
        flash(f"“{isian['tokoh']}” ditambahkan ke daftar tokoh.", "info")
        isian["sebutan"] = daftar_tokoh.sebutan_untuk(isian["tokoh"])


def _proses(rekaman):
    isian, galat, galat_baris = _baca_form()
    if galat:
        flash("SPT belum dibuat. Periksa isian yang ditandai.", "galat")
        return _render_form(rekaman, isian=isian, galat=galat, galat_baris=galat_baris, status_kode=400)
    try:
        spt_buat_id, hasil = layanan.simpan_dan_buat(rekaman["id"] if rekaman else None, isian, g.pengguna["id"])
    except (dokumen.GalatTemplat, layanan.GalatBerkas) as e:
        log_proses.catat(ID_MODUL, "Buat SPT", status="gagal", detail=f"{isian['nomor']}: {e}")
        flash(str(e), "galat")
        return _render_form(rekaman, isian=isian, status_kode=409)
    _catat_tokoh(isian)
    folder = layanan_spt.folder_batch_aman({"id": hasil["batch_id"], "folder": hasil["folder"]})
    log_proses.catat(ID_MODUL, "Buat ulang SPT" if rekaman else "Buat SPT",
                     status="gagal" if hasil["status_batch"] == "gagal" else "sukses",
                     detail=f"{isian['nomor']} · {len(isian['petugas'])} petugas · "
                            f"{layanan.FORMAT_LABEL[isian['format_keluaran']]}"
                            + (" · dengan daftar hadir" if isian["daftar_hadir"] else ""),
                     lokasi=str(folder) if folder else None)
    if hasil["status_batch"] == "sebagian":
        flash(f"SPT dibuat sebagai Word saja. {hasil['catatan'] or ''}".strip(), "info")
    else:
        dh = " dan daftar hadir" if isian["daftar_hadir"] else ""
        flash(f"SPT{dh} dibuat ulang." if rekaman else f"SPT{dh} dibuat.", "sukses")
    if layanan.nomor_terpakai(isian["nomor"], kecuali_batch=hasil["batch_id"]):
        flash("Nomor ini sudah dipakai SPT lain; periksa kembali nomornya.", "info")
    return redirect(url_for(".detail", spt_buat_id=spt_buat_id) + "#hasil")


# ---------- Halaman ----------
@bp.route("")
def index():
    q = request.args.get("q", "").strip()[:100]
    return render_template("buat_spt/index.html", riwayat=layanan.daftar(g.pengguna["id"], q), q=q,
                           format_label=layanan.FORMAT_LABEL)


@bp.route("/baru")
def baru():
    salin = request.args.get("salin", "")
    if salin.isascii() and salin.isdigit():
        asal = _milik_atau_404(int(salin))
        isian = dict(asal, nomor="", tanggal_penetapan=date.today().isoformat())
        return _render_form(isian=isian)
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


@bp.route("/<int:spt_buat_id>")
def detail(spt_buat_id):
    return _render_form(_milik_atau_404(spt_buat_id))


@bp.route("/<int:spt_buat_id>/proses", methods=["POST"])
def proses_ulang(spt_buat_id):
    return _proses(_milik_atau_404(spt_buat_id))


@bp.route("/<int:spt_buat_id>/cetak", methods=["POST"])
def cetak_spt(spt_buat_id):
    """Ctrl+P (app.js bagian 29): buat ulang SPT dari isian formulir yang dikirim, lalu PDF sementara untuk
    pratinjau cetak (PDF hasil dipakai bila ada; bila tidak, Word dikonversi). JSON {ok, pesan, url}."""
    rekaman = _milik_atau_404(spt_buat_id)
    isian, galat, galat_baris = _baca_form()
    if galat or galat_baris:
        return cetak.jawab(False, "Belum dapat dicetak. Periksa isian lalu klik Buat ulang untuk melihat kolom yang salah.", 422)
    try:
        _, hasil = layanan.simpan_dan_buat(rekaman["id"], isian, g.pengguna["id"])
    except (dokumen.GalatTemplat, layanan.GalatBerkas) as e:
        log_proses.catat(ID_MODUL, "Buat ulang SPT", status="gagal", detail=f"{isian['nomor']}: {e}")
        return cetak.jawab(False, str(e), 409)
    _catat_tokoh(isian)
    folder = layanan_spt.folder_batch_aman({"id": hasil["batch_id"], "folder": hasil["folder"]})
    log_proses.catat(ID_MODUL, "Buat ulang SPT (cetak)", detail=isian["nomor"], lokasi=str(folder) if folder else None)
    return cetak.jawab_pdf(hasil["jalur_pdf"] or hasil["jalur_docx"], g.pengguna["id"], "SPT dibuat ulang.")


@bp.route("/<int:spt_buat_id>/unduh/<jenis>")
def unduh(spt_buat_id, jenis):
    if jenis not in ("docx", "pdf"):
        abort(404)
    data = _milik_atau_404(spt_buat_id)
    jalur = data["jalur_docx" if jenis == "docx" else "jalur_pdf"]
    if jalur is None:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/<int:spt_buat_id>/buka/<jenis>", methods=["POST"])
def buka(spt_buat_id, jenis):
    """"Buka dokumen": salinan read-only Word/PDF SPT (folder salinan "spt<spt.id>-<heksa>", sama dengan Pemecah SPT)."""
    if jenis not in buka_dokumen.JENIS_BERKAS or not buka_dokumen.boleh_buka():
        abort(404)
    data = _milik_atau_404(spt_buat_id)
    asli = data["jalur_docx" if jenis == "docx" else "jalur_pdf"] if data["spt_id"] else None
    return buka_dokumen.buka(asli, jenis, "spt", data["spt_id"], ID_MODUL,
                             url_for(".detail", spt_buat_id=spt_buat_id) + "#hasil", "Buat ulang SPT.")


# ---------- Daftar Hadir Lembur (dokumen kedua dari SPT yang sama) ----------
@bp.route("/<int:spt_buat_id>/daftar-hadir/unduh/<jenis>")
def unduh_hadir(spt_buat_id, jenis):
    if jenis not in ("docx", "pdf"):
        abort(404)
    jalur = _milik_atau_404(spt_buat_id)["jalur_hadir_docx" if jenis == "docx" else "jalur_hadir_pdf"]
    if jalur is None:
        abort(404)
    return send_file(jalur, as_attachment=True, download_name=jalur.name)


@bp.route("/<int:spt_buat_id>/daftar-hadir/buka/<jenis>", methods=["POST"])
def buka_hadir(spt_buat_id, jenis):
    """Salinan read-only Daftar Hadir (folder salinan "dh<id spt_buat>-<heksa>")."""
    if jenis not in buka_dokumen.JENIS_BERKAS or not buka_dokumen.boleh_buka():
        abort(404)
    data = _milik_atau_404(spt_buat_id)
    return buka_dokumen.buka(data["jalur_hadir_docx" if jenis == "docx" else "jalur_hadir_pdf"], jenis, "dh",
                             data["id"], "daftar_hadir", url_for(".detail", spt_buat_id=spt_buat_id) + "#hasil-hadir",
                             "Buat ulang SPT dengan daftar hadir.")


@bp.route("/cek-nomor")
def cek_nomor():
    """Peringatan nomor kembar untuk formulir (JSON). kecuali = id SPT yang sedang diedit."""
    kecuali = request.args.get("kecuali", "")
    batch = None
    if kecuali.isascii() and kecuali.isdigit():
        rekaman = layanan.ambil(int(kecuali), g.pengguna["id"])
        batch = rekaman["batch_id"] if rekaman else None
    sama = layanan.nomor_terpakai(request.args.get("nomor", "")[:150], kecuali_batch=batch)
    respons = jsonify({"jumlah": len(sama), "nomor": [s["nomor"] for s in sama[:3]]})
    respons.headers["Cache-Control"] = "no-store"
    return respons


@bp.route("/hapus", methods=["POST"])
def hapus():
    """Hapus satu atau beberapa SPT buatan beserta berkasnya (kolom centang di riwayat / tombol Hapus di detail)."""
    ids = sorted({int(i) for i in request.form.getlist("spt") if i.isdigit()})
    terhapus, galat = 0, []
    for spt_buat_id in ids:
        data = layanan.ambil(spt_buat_id, g.pengguna["id"])
        if data is None:
            continue
        try:
            layanan.hapus(data)
        except layanan_spt.GalatHapus as e:
            galat.append(f"{data['nomor']}: {e}")
            continue
        terhapus += 1
        log_proses.catat(ID_MODUL, "Hapus SPT", detail=data["nomor"])
    if terhapus:
        flash(f"{terhapus} SPT beserta berkasnya dihapus.", "sukses")
    for pesan in galat:
        flash(pesan, "galat")
    if not terhapus and not galat:
        flash("Pilih minimal satu SPT untuk dihapus.", "galat")
    return redirect(url_for(".index"))
