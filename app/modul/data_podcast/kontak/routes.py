"""Halaman web Kontak OPD (alamat diawali /data-opd/kontak): daftar OPD -> dasbor OPD (pertanyaan baru, riwayat, setelan
kontak) -> kirim. Nomor/email TIDAK pernah ditulis ke Log."""
import io

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for

from .... import log_proses
from . import impor as impor_kontak
from . import layanan, teks

bp = Blueprint("kontak_opd", __name__, url_prefix="/data-opd/kontak")
ID_MODUL = "kontak_opd"
BATAS_IMPOR = 5 * 1024 * 1024
KOLOM_KONTAK = ("nama", "jabatan", "wa", "email", "catatan")
MAKS_JAWABAN = 20000


@bp.app_template_filter("nomor_wa")
def _filter_nomor(wa):
    return teks.tampil_nomor(wa)


def _opd_atau_404(opd_id):
    data = layanan.ambil_opd(opd_id)
    if data is None:
        abort(404)
    return data


def _pertanyaan_atau_404(pertanyaan_id):
    data = layanan.ambil_pertanyaan(pertanyaan_id)
    if data is None:
        abort(404)
    return data


# ---------- Daftar & impor ----------
@bp.route("")
def index():
    return render_template("data_podcast/kontak/index.html", daftar=layanan.daftar_opd())


@bp.route("/impor", methods=["POST"])
def impor():
    """Impor Excel/CSV (dibaca di memori, tidak disimpan)."""
    berkas = request.files.get("berkas")
    kembali = url_for(".index", impor=1)
    if berkas is None or not berkas.filename:
        flash("Pilih berkas Excel (.xlsx) atau CSV.", "galat")
        return redirect(kembali)
    try:
        baris = impor_kontak.baris_kontak(impor_kontak.baca_tabel(berkas.read(BATAS_IMPOR + 1), berkas.filename))
    except impor_kontak.GalatImpor as e:
        flash(str(e), "galat")
        return redirect(kembali)
    hasil = layanan.impor(baris, perbarui=request.form.get("bila_ada") == "perbarui")
    ringkas = (f"{hasil['opd']} OPD baru · {hasil['ditambah']} kontak ditambah · {hasil['diperbarui']} diperbarui · "
               f"{hasil['dilewati']} dilewati")
    log_proses.catat(ID_MODUL, "Impor kontak OPD", detail=ringkas)
    flash(f"Impor selesai: {ringkas}.", "sukses" if hasil["opd"] or hasil["ditambah"] or hasil["diperbarui"] else "info")
    if hasil["catatan"]:
        lebih = len(hasil["catatan"]) - 8
        flash("Periksa " + "; ".join(hasil["catatan"][:8]) + (f"; dan {lebih} lainnya" if lebih > 0 else "") + ".", "info")
    return redirect(url_for(".index"))


@bp.route("/templat.xlsx")
def templat():
    return send_file(io.BytesIO(impor_kontak.templat()), as_attachment=True, download_name="Templat kontak OPD.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---------- Dasbor & setelan ----------
@bp.route("/<int:opd_id>")
def dasbor(opd_id):
    return render_template("data_podcast/kontak/dasbor.html", opd=_opd_atau_404(opd_id), status=layanan.STATUS,
                           kontak=layanan.kontak_opd(opd_id), riwayat=layanan.riwayat(opd_id))


def _baca_setelan(opd_id):
    """(isian {nama, pj, kontak: [...]}, galat {nama isian: pesan}). Kontak baru yang seluruhnya kosong diabaikan."""
    f = request.form
    isian = {"nama": teks.satu_baris(f.get("nama_opd")), "pj": teks.satu_baris(f.get("pj"), 80), "kontak": []}
    galat = {} if teks.normal(isian["nama"]) else {"nama_opd": "Isi nama OPD."}
    for kid in [*(k["id"] for k in (layanan.kontak_opd(opd_id) if opd_id else [])), None]:
        akhiran = f"_{kid or 'baru'}"
        if f"nama{akhiran}" not in f:
            continue
        k = {"id": kid, **{kol: teks.satu_baris(f.get(kol + akhiran)) for kol in KOLOM_KONTAK}}
        if kid is None and not any(k[kol] for kol in KOLOM_KONTAK):
            continue
        if not k["nama"]:
            galat["nama" + akhiran] = "Isi nama kontak."
        nomor = teks.nomor_wa(k["wa"])
        if nomor is None:
            galat["wa" + akhiran] = "Nomor tidak dikenali. Contoh: 0812-3456-7890."
        if k["email"] and not teks.email_sah(k["email"]):
            galat["email" + akhiran] = "Alamat email tidak sah."
        isian["kontak"].append({**k, "wa": k["wa"] if nomor is None else nomor})
    return isian, galat


def _render_setelan(opd, isian=None, galat=None, kode=200):
    if isian is None:
        isian = {"nama": opd["nama"] if opd else "", "pj": opd["pj"] if opd else "",
                 "kontak": [dict(k) for k in layanan.kontak_opd(opd["id"])] if opd else []}
    return render_template("data_podcast/kontak/setelan.html", opd=opd, isian=isian, galat=galat or {}), kode


def _proses_setelan(opd):
    isian, galat = _baca_setelan(opd["id"] if opd else None)
    if not galat:
        try:
            opd_id = layanan.simpan_opd(opd["id"] if opd else None, isian["nama"], isian["pj"], isian["kontak"])
        except layanan.NamaDipakai:
            galat["nama_opd"] = "OPD ini sudah terdaftar."
    if galat:
        flash("Belum disimpan. Periksa isian yang ditandai.", "galat")
        return _render_setelan(opd, isian, galat, 400)
    log_proses.catat(ID_MODUL, "Ubah kontak OPD" if opd else "Tambah OPD", detail=isian["nama"])
    aksi, _, kid = request.form.get("aksi", "").partition(":")
    if aksi == "tambah":
        return redirect(url_for(".setelan", opd_id=opd_id, tambah=1) + "#kontak-baru")
    if aksi == "hapus" and kid.isdigit():
        nama = layanan.hapus_kontak(opd_id, int(kid))
        if nama:
            log_proses.catat(ID_MODUL, "Hapus kontak OPD", detail=f"{nama} · {isian['nama']}")
            flash(f"Kontak “{nama}” dihapus.", "sukses")
        return redirect(url_for(".setelan", opd_id=opd_id))
    flash("Kontak OPD disimpan." if opd else "OPD ditambahkan.", "sukses")
    return redirect(url_for(".dasbor", opd_id=opd_id))


@bp.route("/baru", methods=["GET", "POST"])
def baru():
    return _proses_setelan(None) if request.method == "POST" else _render_setelan(None)


@bp.route("/<int:opd_id>/setelan", methods=["GET", "POST"])
def setelan(opd_id):
    opd = _opd_atau_404(opd_id)
    return _proses_setelan(opd) if request.method == "POST" else _render_setelan(opd)


@bp.route("/<int:opd_id>/hapus", methods=["POST"])
def hapus_opd(opd_id):
    opd = _opd_atau_404(opd_id)
    layanan.hapus_opd(opd_id)
    log_proses.catat(ID_MODUL, "Hapus OPD", detail=opd["nama"])
    flash(f"“{opd['nama']}” beserta kontak dan riwayatnya dihapus.", "sukses")
    return redirect(url_for(".index"))


# ---------- Pertanyaan ----------
def _render_pertanyaan(opd, rekaman=None, isian=None, pilihan=None, galat=None, kode=200):
    kontak = layanan.kontak_opd(opd["id"])
    penerima = layanan.penerima(rekaman["id"]) if rekaman else []
    if pilihan is None:
        pilihan = {(r["saluran"], r["kontak_id"]) for r in penerima}
        if rekaman is None and len(kontak) == 1 and kontak[0]["wa"]:
            pilihan = {("wa", kontak[0]["id"])}
    terkirim = {(r["saluran"], r["kontak_id"]) for r in penerima if r["dikirim"]}
    return render_template("data_podcast/kontak/pertanyaan_form.html", opd=opd, rekaman=rekaman, isian=isian or rekaman,
                           kontak=kontak, pilihan=pilihan | terkirim, terkirim=terkirim, galat=galat or {},
                           terkunci=any(r["dikirim"] for r in penerima),
                           saluran=layanan.SALURAN, maks=teks.MAKS_PERTANYAAN, maks_kalimat=teks.MAKS_KALIMAT), kode


def _proses_pertanyaan(opd, rekaman=None):
    f = request.form
    isian = {"perihal": teks.satu_baris(f.get("perihal"), 150) or teks.PERIHAL_BAWAAN,
             "pembuka": teks.paragraf(f.get("pembuka"), teks.MAKS_KALIMAT),
             "pertanyaan": f.get("pertanyaan", "").replace("\r\n", "\n").strip(),
             "penutup": teks.paragraf(f.get("penutup"), teks.MAKS_KALIMAT)}
    pilihan = {(s, int(k)) for s, _, k in (n.partition(":") for n in f.getlist("kirim"))
               if s in layanan.SALURAN and k.isascii() and k.isdigit()}
    terkunci = rekaman is not None and any(r["dikirim"] for r in layanan.penerima(rekaman["id"]))
    galat = {}
    if terkunci:                                       # isi sudah terkirim: hanya penerima yang bisa ditambah
        isian = {k: rekaman[k] for k in isian}
    elif not isian["pertanyaan"]:
        galat["pertanyaan"] = "Tulis pertanyaannya."
    elif len(isian["pertanyaan"]) > teks.MAKS_PERTANYAAN:
        galat["pertanyaan"] = f"Maksimal {teks.MAKS_PERTANYAAN} karakter (sekarang {len(isian['pertanyaan'])})."
    bisa = {(s, k["id"]) for k in layanan.kontak_opd(opd["id"]) for s in layanan.SALURAN if k[s]}
    if bisa and not terkunci and not pilihan & bisa:
        galat["kirim"] = "Pilih minimal satu kontak."
    if galat:
        flash("Belum disimpan. Periksa isian yang ditandai.", "galat")
        return _render_pertanyaan(opd, rekaman, isian, pilihan, galat, 400)
    pid = layanan.simpan_pertanyaan(rekaman["id"] if rekaman else None, opd["id"], isian, pilihan)
    log_proses.catat(ID_MODUL, "Ubah pertanyaan OPD" if rekaman else "Buat pertanyaan OPD", detail=f"{isian['perihal']} · {opd['nama']}")
    return redirect(url_for(".pertanyaan", pertanyaan_id=pid) + "#kirim")


@bp.route("/<int:opd_id>/pertanyaan/baru", methods=["GET", "POST"])
def pertanyaan_baru(opd_id):
    opd = _opd_atau_404(opd_id)
    if request.method == "POST":
        return _proses_pertanyaan(opd)
    salin = request.args.get("salin", "")
    if salin.isascii() and salin.isdigit():            # "Pakai lagi"
        asal = _pertanyaan_atau_404(int(salin))
        return _render_pertanyaan(opd, isian={k: asal[k] for k in ("perihal", "pembuka", "pertanyaan", "penutup")})
    pembuka, penutup = layanan.kalimat_terakhir()
    return _render_pertanyaan(opd, isian={"perihal": "", "pembuka": pembuka, "pertanyaan": "", "penutup": penutup})


@bp.route("/pertanyaan/<int:pertanyaan_id>")
def pertanyaan(pertanyaan_id):
    p = _pertanyaan_atau_404(pertanyaan_id)
    opd = _opd_atau_404(p["opd_id"])
    penerima = []
    for r in layanan.penerima(pertanyaan_id):
        jabatan = teks.sebutan(r["jabatan"], opd["nama"])
        pesan = teks.susun_pesan(p["pembuka"], p["pertanyaan"], p["penutup"], r["nama"], jabatan)
        data = {**dict(r), "sebutan": jabatan, "pesan": pesan}
        if r["saluran"] == "wa":
            data["tautan"] = [("Buka WhatsApp", teks.tautan_wa(r["tujuan"], pesan))]
        else:
            mailto = teks.tautan_mailto(r["tujuan"], p["perihal"], pesan)
            data["tautan"] = [("Buka Gmail", teks.tautan_gmail(r["tujuan"], p["perihal"], pesan)), ("Aplikasi email", mailto)]
            data["panjang"] = len(mailto) > teks.PANJANG_MAILTO
        penerima.append(data)
    return render_template("data_podcast/kontak/pertanyaan.html", p=p, opd=opd, penerima=penerima, status=layanan.STATUS,
                           saluran=layanan.SALURAN, maks_jawaban=MAKS_JAWABAN)


@bp.route("/pertanyaan/<int:pertanyaan_id>/ubah", methods=["GET", "POST"])
def ubah_pertanyaan(pertanyaan_id):
    p = _pertanyaan_atau_404(pertanyaan_id)
    opd = _opd_atau_404(p["opd_id"])
    return _proses_pertanyaan(opd, p) if request.method == "POST" else _render_pertanyaan(opd, p)


@bp.route("/pertanyaan/<int:pertanyaan_id>/tandai", methods=["POST"])
def tandai(pertanyaan_id):
    """Tandai terkirim (nilai=1) atau lepas tandanya (nilai=0) untuk satu penerima."""
    p = _pertanyaan_atau_404(pertanyaan_id)
    terkirim = request.form.get("nilai") == "1"
    r = layanan.tandai_kirim(pertanyaan_id, request.form.get("penerima", 0, type=int), terkirim)
    if r is None:
        abort(404)
    log_proses.catat(ID_MODUL, "Tandai terkirim" if terkirim else "Batalkan tanda terkirim",
                     detail=f"{p['perihal']} · {r['nama']} ({layanan.SALURAN[r['saluran']]})")
    return redirect(url_for(".pertanyaan", pertanyaan_id=pertanyaan_id, fokus=f"tandai-{r['id']}") + "#kirim")


@bp.route("/pertanyaan/<int:pertanyaan_id>/jawaban", methods=["POST"])
def jawaban(pertanyaan_id):
    """Jawaban ditempel manual; ada isinya = sudah dijawab, atau cukup centang (dijawab lisan)."""
    p = _pertanyaan_atau_404(pertanyaan_id)
    isi = request.form.get("jawaban", "").replace("\r\n", "\n").strip()[:MAKS_JAWABAN]
    dijawab = bool(isi) or request.form.get("dijawab") == "1"
    layanan.simpan_jawaban(pertanyaan_id, isi, dijawab)
    log_proses.catat(ID_MODUL, "Simpan jawaban OPD", detail=p["perihal"])
    flash("Jawaban disimpan. Pertanyaan ditandai sudah dijawab." if dijawab else "Tanda sudah dijawab dilepas.", "sukses")
    return redirect(url_for(".pertanyaan", pertanyaan_id=pertanyaan_id) + "#jawaban")


@bp.route("/pertanyaan/<int:pertanyaan_id>/hapus", methods=["POST"])
def hapus_pertanyaan(pertanyaan_id):
    p = _pertanyaan_atau_404(pertanyaan_id)
    layanan.hapus_pertanyaan(pertanyaan_id)
    log_proses.catat(ID_MODUL, "Hapus pertanyaan OPD", detail=p["perihal"])
    flash("Pertanyaan dihapus dari riwayat.", "sukses")
    return redirect(url_for(".dasbor", opd_id=p["opd_id"]))
