"""Route (alamat halaman) aplikasi.

Blueprint = kumpulan route yang dikelompokkan, lalu didaftarkan di create_app().
"""
import io
import math
from datetime import datetime

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, session,
                   url_for)
from markupsafe import Markup, escape

from . import akses, alat_pengguna, berkas as berkas_hasil, cetak, fitur, log_proses, panduan_isi
from .alamat_lama import TAB_PENGATURAN_LAMA
from .auth import jalur_lokal_aman
from .db import ambil_db
from .modul.arsip_liputan import cari_berita, layanan as layanan_lembur, tokoh as daftar_tokoh
from .modul.buat_spt import impor_excel, pengaturan as pengaturan_spt
from .modul.kepegawaian.absensi_os import impor as impor_os, pegawai as daftar_os
from .modules_registry import DIALOG_BUAT_BARU, STATUS_LABEL, cari_modul, tersedia
from .peran import PERAN, adalah_admin, label as label_peran, tolak_bukan_admin
from .ringkasan import perlu_cadangan
from .waktu import BULAN, sapaan, tanggal_indonesia, waktu_singkat

bp = Blueprint("utama", __name__)

# Nama tampilan untuk sumber log yang bukan modul
NAMA_SUMBER_LOG = {"akun": "Akun", "sistem": "Sistem", "cadangan": "Cadangan", "masukan": "Masukan"}


def nama_sumber(modul_id):
    m = cari_modul(modul_id)
    return m["nama"] if m else NAMA_SUMBER_LOG.get(modul_id, modul_id)


@bp.app_template_filter("waktu_singkat")
def _filter_waktu(teks):
    return waktu_singkat(teks)


@bp.app_template_filter("per_baris")
def per_baris(teks):
    return str(teks or "").split("\n")


@bp.app_template_filter("inisial")
def _filter_inisial(nama):
    """'budi santoso putra' -> 'BS' (profil di sidebar)."""
    return "".join(k[0] for k in nama.split()[:2]).upper()


@bp.app_template_filter("jalur")
def _filter_jalur(teks):
    """Sisipkan titik patah baris (<wbr>) setelah \\ dan / agar lokasi panjang patah di tempat yang wajar."""
    aman = escape(teks or "")
    return Markup(aman.replace("\\", Markup("\\<wbr>")).replace("/", Markup("/<wbr>")))


# "Terakhir dipakai": dicatat setiap kali halaman alat dibuka (lihat alat_pengguna.catat_kunjungan)
bp.after_app_request(alat_pengguna.catat_kunjungan)


@bp.app_context_processor
def _konteks_sidebar():
    """Data sidebar (alat disematkan, akar Direktori). Dibungkus fungsi agar kueri hanya jalan bila dipakai templat."""
    def sematan_sidebar():
        pengguna = getattr(g, "pengguna", None)
        return alat_pengguna.disematkan(pengguna["id"]) if pengguna else []
    def buat_baru():
        """(url konteks | None, [modul pilihan dialog]) untuk pintasan Alt+Shift+N (base.html, app.js bagian 28).
        Di halaman alat yang punya url_baru: langsung ke sana; di halaman lain: dialog berisi DIALOG_BUAT_BARU."""
        modul = cari_modul(request.blueprint or "")
        return (modul or {}).get("url_baru"), [cari_modul(i) for i in DIALOG_BUAT_BARU if fitur.boleh(i)]
    return {"sematan_sidebar": sematan_sidebar, "akar_direktori": berkas_hasil.akar_pohon, "buat_baru": buat_baru,
            "di_alamat": request.path.startswith}


HISTORI_MAKS = 10


@bp.route("/")
def dashboard():
    """Beranda: alat disematkan & terakhir dipakai (baris geser, maks. 5) + Histori berkas milik pengguna (maks. 10,
    bisa dicari lewat ?berkas=). Endpoint tetap bernama "dashboard" agar tautan lama tetap jalan."""
    sekarang = datetime.now()
    uid = g.pengguna["id"]
    q = request.args.get("berkas", "").strip()[:100]
    total, daftar_berkas = berkas_hasil.daftar(uid, mode="milik", q=q, batas=HISTORI_MAKS)
    return render_template(
        "dashboard.html",
        # Server berjalan di komputer pengguna, jadi jam server = jam pengguna
        sapaan=sapaan(sekarang.hour),
        tanggal=tanggal_indonesia(sekarang),
        nama_depan=(g.pengguna["nama_lengkap"] or g.pengguna["nama_pengguna"]).split(" ")[0],
        perlu_cadangan=adalah_admin() and perlu_cadangan(sekarang),
        ada_fitur=bool(fitur.kelompok_boleh()),
        disematkan=alat_pengguna.disematkan(uid),
        terakhir=alat_pengguna.terakhir_dipakai(uid),
        maks_pratinjau=alat_pengguna.MAKS_PRATINJAU,
        q_berkas=q, berkas=daftar_berkas, total_berkas=total,
    )


def _kembali_aman(url, bawaan):
    """Alamat kembali hanya jalur lokal aplikasi; bukan "//host" maupun bentuk yang diringkas peramban jadi
    "//host" (lihat auth.jalur_lokal_aman)."""
    return url if jalur_lokal_aman(url) else bawaan


@bp.route("/alat/sematkan", methods=["POST"])
def sematkan_alat():
    """Sematkan / lepas sematan satu alat (tombol pin di halaman Alat & Beranda)."""
    modul_id = request.form.get("modul", "")
    if not alat_pengguna.bisa_disematkan(modul_id):
        abort(404)
    sematkan = request.form.get("aksi") == "sematkan"
    alat_pengguna.atur_sematan(g.pengguna["id"], modul_id, sematkan)
    nama = cari_modul(modul_id)["nama"]
    flash(f"{nama} ditambahkan ke Favorit." if sematkan else f"{nama} dihapus dari Favorit.", "sukses")
    return redirect(_kembali_aman(request.form.get("kembali"), url_for("utama.alat")))


PER_HALAMAN_ARSIP = 50


@bp.route("/arsip")
def arsip():
    """Semua berkas hasil yang boleh dilihat pengguna, lintas alat (lihat app/berkas.py)."""
    uid = g.pengguna["id"]
    q = request.args.get("q", "").strip()[:100]
    alat = request.args.get("alat", "")
    if alat not in berkas_hasil.alat_terlihat():
        alat = ""
    bulan = request.args.get("bulan", "")
    if not berkas_hasil.POLA_BULAN.match(bulan):
        bulan = ""
    halaman = max(request.args.get("hal", 1, type=int), 1)
    total, daftar_berkas = berkas_hasil.daftar(uid, q=q, alat=alat or None, bulan=bulan or None,
                                               batas=PER_HALAMAN_ARSIP, mulai=(halaman - 1) * PER_HALAMAN_ARSIP)
    return render_template(
        "arsip.html", berkas=daftar_berkas, total=total, q=q, alat=alat, halaman=halaman, bulan=bulan,
        label_bulan=f"{BULAN[int(bulan[5:]) - 1]} {bulan[:4]}" if bulan else "",
        jumlah_halaman=max(math.ceil(total / PER_HALAMAN_ARSIP), 1),
        pilihan_alat=[(a, cari_modul(a)["nama"]) for a in berkas_hasil.alat_terlihat()],
    )


@bp.route("/arsip/pohon")
def pohon_arsip():
    """Fragmen HTML satu simpul Direktori di sidebar (dimuat saat simpul dibuka)."""
    hasil = berkas_hasil.anak_pohon(g.pengguna["id"], request.args.get("simpul", ""))
    if hasil is None:
        abort(404)
    simpul, lebih = hasil
    respons = current_app.make_response(render_template("komponen/pohon.html", simpul=simpul, lebih=lebih))
    respons.headers["Cache-Control"] = "no-store"
    return respons


@bp.route("/cetak/<token>")
def cetak_pdf(token):
    """PDF sementara untuk Ctrl+P & Buka Pratinjau (app/cetak.py), ditampilkan INLINE agar bisa dicetak dari iframe. Hanya pemiliknya."""
    jalur = cetak.jalur_pdf(token, g.pengguna["id"])
    if jalur is None:
        abort(404)
    respons = send_file(jalur, mimetype="application/pdf", download_name=cetak.nama_unduhan(token))
    respons.headers["Cache-Control"] = "no-store"
    return respons


@bp.route("/panduan")
def panduan():
    """Pusat bantuan: kartu kontak, FAQ (fungsi tiap alat, disaring hak fitur), dan pintu ke Tutorial."""
    return render_template("panduan.html", kelompok=fitur.kelompok_boleh(), tutorial=panduan_isi.TUTORIAL,
                           wa=panduan_isi.wa_link(), whatsapp=panduan_isi.WHATSAPP)


@bp.route("/panduan/tutorial")
def panduan_tutorial_daftar():
    """Alamat lama (semua tutorial dalam satu halaman) -> daftar tutorial di Panduan."""
    return redirect(url_for("utama.panduan", _anchor="judul-tutorial"))


@bp.route("/panduan/tutorial/<slug>")
def panduan_tutorial(slug):
    """Satu tutorial = satu halaman: video besar + langkah + penjelasan; tutorial lain di samping."""
    t = panduan_isi.PETA_TUTORIAL.get(slug)
    if t is None:
        abort(404)
    return render_template("panduan/tutorial.html", t=t,
                           lainnya=[x for x in panduan_isi.TUTORIAL if x["slug"] != slug])


MAKS_TERAKHIR_ALAT = 6


@bp.route("/alat")
def alat():
    """Kartu kategori (modul induk, mis. Lembur, Data) berisi kartu alatnya, lalu akses cepat (terakhir dipakai, favorit, cari)."""
    kelompok = fitur.kelompok_boleh()
    daftar = [m for k in kelompok for m in k["modul"]]
    uid = g.pengguna["id"]
    terakhir = {m["id"]: m["waktu"] for m in alat_pengguna.terakhir_dipakai(uid, MAKS_TERAKHIR_ALAT)}
    favorit = {m["id"]: i for i, m in enumerate(alat_pengguna.disematkan(uid))}
    # Semua alat sekali saja: yang terakhir dipakai di depan, sisanya untuk Favorit & cari (disaring app.js bagian 46)
    cepat = [{**m, "waktu": terakhir.get(m["id"]), "kategori": k["induk"]["nama"] if k["induk"] else "Umum",
              "warna": (k["induk"] or {}).get("warna", "biru")} for k in kelompok for m in k["modul"]]
    urut = list(terakhir)
    cepat.sort(key=lambda m: urut.index(m["id"]) if m["id"] in terakhir else len(urut))
    return render_template(
        "alat.html",
        kelompok=kelompok,
        status_label=STATUS_LABEL,
        # Lencana hanya berguna bila status modul berbeda-beda
        status_campur=len({m["status"] for m in daftar}) > 1,
        disematkan=favorit.keys(),
        cepat=cepat,
        jumlah_terakhir=len(terakhir),
        urutan_favorit=favorit,
    )


PER_HALAMAN_LOG = 20


@bp.route("/log")
def log():
    """Tabel riwayat proses, termasuk lokasi simpan setiap proses."""
    uid = g.pengguna["id"]
    halaman = max(request.args.get("hal", 1, type=int), 1)
    baris, total = log_proses.per_halaman(uid, halaman, PER_HALAMAN_LOG)
    terakhir = log_proses.lokasi_terakhir(uid)
    return render_template(
        "log.html",
        log_list=baris,
        total=total,
        halaman=halaman,
        jumlah_halaman=max(math.ceil(total / PER_HALAMAN_LOG), 1),
        id_lokasi_terakhir=terakhir["id"] if terakhir else None,
        nama_sumber=nama_sumber,
    )


@bp.route("/log/<int:log_id>/buka", methods=["POST"])
def buka_lokasi(log_id):
    """Membuka lokasi simpan sebuah log di penjelajah file komputer ini.
    Lokasi diambil dari database milik pengguna (bukan isian bebas), jadi aman.
    Mati (404) bila IZINKAN_BUKA_FOLDER False: di server, penjelajah file akan terbuka di mesin SERVER."""
    if not current_app.config.get("IZINKAN_BUKA_FOLDER", True):
        abort(404)
    baris = log_proses.ambil(g.pengguna["id"], log_id)
    if baris is None or not baris["lokasi"]:
        abort(404)
    try:
        log_proses.buka_di_penjelajah(baris["lokasi"])
        flash("Lokasi dibuka di penjelajah file.", "sukses")
    except FileNotFoundError:
        flash("Lokasi tidak ditemukan. File mungkin sudah dipindah atau dihapus.", "galat")
    except OSError:
        flash("Lokasi tidak dapat dibuka di komputer ini.", "galat")
    return redirect(url_for("utama.log", hal=request.form.get("hal", 1, type=int)))


@bp.route("/modul/<modul_id>")
def modul(modul_id):
    data = cari_modul(modul_id)
    if data is None:
        abort(404)
    # Modul yang sudah siap punya halamannya sendiri; halaman "rencana fitur" hanya untuk yang belum siap
    if data["status"] != "pengembangan" and data.get("url"):
        return redirect(data["url"])
    return render_template("modul_dev.html", modul=data, status_label=STATUS_LABEL)


# ---------- Pengaturan: halaman depan = kartu navigasi; tiap pengaturan berdaftar punya sub-halaman ----------
def _data_cari_berita():
    return {"akun_ig": cari_berita.akun_ig(), "penanda_sumber": cari_berita.penanda_sumber(),
            "sumber": cari_berita.daftar_sumber(), "penanda": cari_berita.PENANDA}


def _id_ubah():
    """?ubah=<id> yang sah (baris yang modal Ubah-nya dibuka), atau None."""
    return pengaturan_spt.angka_id(request.args.get("ubah", "")) or None


def _data_petugas():
    """Tabel Daftar petugas: tiap baris + daftar tugasnya. Kolom "Uraian Tugas" = maks. jumlah tugas, minimal 2
    (Uraian Tugas 3 dst. hanya tampil bila ada petugas yang punya lebih dari dua tugas)."""
    petugas = [dict(b, tugas=pengaturan_spt.daftar_tugas(b["uraian"])) for b in pengaturan_spt.daftar_petugas()]
    jabatan = sorted({p["jabatan"] for p in petugas if p["jabatan"]}, key=lambda j: (j.casefold(), j))
    return {"petugas": petugas, "kolom_tugas": max([2] + [len(p["tugas"]) for p in petugas]),
            "pilihan_jabatan": [(j, j) for j in jabatan],      # saring Jabatan di bilah alat
            "tugas_maks": pengaturan_spt.TUGAS_MAKS,
            "id_ubah": _id_ubah()}


# bagian -> (judul, templat, fungsi data). Judul dipakai breadcrumb & <title>.
SUB_PENGATURAN = {
    "tampilan": ("Tampilan", "pengaturan/tampilan.html", dict),
    "arsip_lembur": ("Arsip Lembur", "pengaturan/arsip_lembur.html",
                     lambda: {"simpan_otomatis": layanan_lembur.simpan_otomatis_aktif()}),
    "cari_berita": ("Cari berita", "pengaturan/cari_berita.html", _data_cari_berita),
    "tokoh": ("Daftar tokoh", "pengaturan/tokoh.html", lambda: {"tokoh": daftar_tokoh.data_untuk_pengaturan()}),
    "petugas": ("Daftar petugas", "pengaturan/petugas.html", lambda: _data_petugas()),
    "penandatangan": ("Penandatangan SPT", "pengaturan/penandatangan.html",
                      lambda: {"penandatangan": pengaturan_spt.daftar_penandatangan(),
                               "petugas_pilihan": pengaturan_spt.pilihan_petugas_ttd()}),
    "pegawai_os": ("Daftar pegawai OS", "pengaturan/pegawai_os.html", lambda: {**daftar_os.data_tabel(), "id_ubah": _id_ubah()}),
}


# Tab halaman depan Pengaturan (/pengaturan?tab=<id>), urut tampil.
TAB_PENGATURAN = {"umum": "Umum", "lembur": "Lembur", "daftar-nama": "Daftar Nama", "sistem": "Sistem"}
TAB_BAWAAN = "umum"
# SATU-SATUNYA pemetaan sub-halaman -> tab: kartu di halaman depan & breadcrumb "Pengaturan › <Tab> › <judul>".
# Kunci = bagian SUB_PENGATURAN, ditambah halaman di luar SUB_PENGATURAN (akun, log, cadangan).
TAB_SUB = {
    "tampilan": "umum", "akun": "umum", "perangkat": "umum",   # perangkat = halaman Go (inti/perangkat.go)
    "arsip_lembur": "lembur", "cari_berita": "lembur",
    "tokoh": "daftar-nama", "petugas": "daftar-nama", "penandatangan": "daftar-nama",
    "pegawai_os": "daftar-nama",
    "log": "sistem", "pengguna": "sistem", "cadangan": "sistem", "surel": "sistem",
}
KUNCI_TAB_SESI = "tab_pengaturan"   # tab terakhir yang dibuka (cookie sesi Flask; bukan data rahasia)


def url_tab_pengaturan(tab):
    return url_for("utama.pengaturan", tab=tab)


def remah_pengaturan(bagian):
    """Dua tingkat pertama breadcrumb sub-halaman: [("Pengaturan", url tab), (<Tab>, url tab)]."""
    tab = TAB_SUB[bagian]
    url = url_tab_pengaturan(tab)
    return [("Pengaturan", url), (TAB_PENGATURAN[tab], url)]


@bp.app_context_processor
def pembantu_pengaturan():
    """remah_pengaturan() tersedia di SEMUA template (sub-halaman, Log, Cadangan)."""
    return {"remah_pengaturan": remah_pengaturan, "adalah_admin": adalah_admin,
            "pilihan_tim": list(PERAN.items())}


@bp.app_template_filter("nama_pengguna")
def _filter_nama_pengguna(pengguna_id):
    """Nama akun untuk jejak "Dibuat/Diubah oleh"; akun tak dikenal -> "akun tak dikenal"."""
    return akses.nama_pengguna(pengguna_id) or "akun tak dikenal"


@bp.app_template_filter("label_peran")
def _filter_label_peran(kunci):
    return label_peran(kunci)


# Multi akun tahap 5: PENGATURAN BERSAMA (berlaku untuk semua akun) hanya diubah Admin. Akun lain melihat
# sub-halamannya baca-saja (boleh_ubah False). Tampilan = per peramban (localStorage), tetap bebas.
BAGIAN_BEBAS = {"tampilan"}


@bp.before_app_request
def _jaga_pengaturan_bersama():
    """Semua POST /pengaturan/... milik blueprint ini (petugas, penandatangan, tokoh, sumber & akun Cari berita,
    impor petugas, toggle Arsip Lembur) = khusus Admin -> 403. Pendaftaran tokoh otomatis dari formulir kegiatan
    tetap jalan (bukan rute Pengaturan). Pengguna (kelola_akun) punya penjaganya sendiri."""
    if (request.method == "POST" and request.blueprint == bp.name and request.path.startswith("/pengaturan/")
            and getattr(g, "pengguna", None) is not None):
        tolak_bukan_admin()


def _halaman_sub(bagian, galat=None, isian=None, status_kode=200):
    """Render satu sub-halaman Pengaturan (juga dipakai ulang saat isian ditolak: galat inline, status 400)."""
    judul, templat, data = SUB_PENGATURAN[bagian]
    return render_template(templat, judul_sub=judul, bagian_sub=bagian, galat=galat or {}, isian=isian or {},
                           boleh_ubah=bagian in BAGIAN_BEBAS or adalah_admin(),
                           # ?tambah=1 / ?impor=1: modalnya dibuka server (tanpa JS)
                           kueri={k: bool(request.args.get(k)) for k in ("tambah", "impor")}, **data()), status_kode


def _ke(endpoint, fokus=None):
    """Alihkan kembali ke sub-halaman; fokus = id tombol yang difokuskan lagi (naik/turun)."""
    return redirect(url_for(endpoint, **({"fokus": fokus} if fokus else {})))


@bp.route("/pengaturan")
def pengaturan():
    # ?tab= tak dikenal/kosong -> tab terakhir yang diingat -> Umum
    tab = request.args.get("tab", "")
    if tab in TAB_PENGATURAN_LAMA:                       # alamat lama
        return redirect(url_tab_pengaturan(TAB_PENGATURAN_LAMA[tab]))
    if tab in TAB_PENGATURAN:
        session[KUNCI_TAB_SESI] = tab
    else:
        tab = session.get(KUNCI_TAB_SESI)
        tab = TAB_PENGATURAN_LAMA.get(tab, tab)          # sesi yang masih mengingat nama tab lama
        tab = tab if tab in TAB_PENGATURAN else TAB_BAWAAN
    db = ambil_db()
    hitung = lambda sql: db.execute(sql).fetchone()[0]
    return render_template(
        "pengaturan/index.html",
        tab=tab, daftar_tab=list(TAB_PENGATURAN.items()), judul_tab=TAB_PENGATURAN[tab], tab_sub=TAB_SUB,
        jumlah={"sumber": hitung("SELECT COUNT(*) FROM sumber_cari WHERE aktif = 1"),
                "tokoh": hitung("SELECT COUNT(*) FROM tokoh"),
                "petugas": hitung("SELECT COUNT(*) FROM spt_petugas WHERE aktif = 1"),
                "penandatangan": hitung("SELECT COUNT(*) FROM spt_penandatangan"),
                "pegawai_os": hitung("SELECT COUNT(*) FROM pegawai_os")},
        ada_absensi_os=tersedia("absensi_os"),
        simpan_otomatis=layanan_lembur.simpan_otomatis_aktif(),
        perlu_cadangan=adalah_admin() and perlu_cadangan(datetime.now()))


@bp.route("/pengaturan/tampilan")
def pengaturan_tampilan():
    return _halaman_sub("tampilan")


@bp.route("/pengaturan/arsip-lembur")
def pengaturan_arsip_lembur():
    return _halaman_sub("arsip_lembur")


@bp.route("/pengaturan/arsip-lembur", methods=["POST"])
def simpan_pengaturan_arsip_lembur():
    """Toggle "Simpan otomatis" formulir kegiatan (global, bawaan mati)."""
    aktif = request.form.get("simpan_otomatis") == "1"
    layanan_lembur.atur_simpan_otomatis(aktif)
    log_proses.catat("arsip_liputan", "Ubah pengaturan Arsip Lembur",
                     detail="Simpan otomatis " + ("aktif" if aktif else "mati"))
    flash("Simpan otomatis " + ("diaktifkan." if aktif else "dimatikan."), "sukses")
    # Toggle di kartu halaman depan mengirim kembali=<url tab>; hanya alamat tab Pengaturan yang diterima,
    # selain itu (URL bebas, alamat luar) kembali ke sub-halamannya seperti biasa.
    kembali = request.form.get("kembali", "")
    if kembali in {url_tab_pengaturan(t) for t in TAB_PENGATURAN}:
        return redirect(kembali)
    return _ke(".pengaturan_arsip_lembur")


@bp.route("/pengaturan/cari-berita")
def pengaturan_cari_berita():
    return _halaman_sub("cari_berita")


@bp.route("/pengaturan/tokoh")
def pengaturan_tokoh():
    return _halaman_sub("tokoh")


@bp.route("/pengaturan/petugas")
def pengaturan_petugas():
    return _halaman_sub("petugas")


@bp.route("/pengaturan/penandatangan")
def pengaturan_penandatangan():
    return _halaman_sub("penandatangan")


def _galat_sumber(nama, templat, kunci_nama, kunci_templat):
    """Galat per kolom untuk isian sumber pencarian ({} bila valid)."""
    galat = {}
    for kunci, periksa, nilai in ((kunci_nama, cari_berita.periksa_nama, nama),
                                  (kunci_templat, cari_berita.periksa_templat, templat)):
        try:
            periksa(nilai)
        except cari_berita.GalatSumber as e:
            galat[kunci] = str(e)
    return galat


def _ke_cari_berita(fokus=None):
    return _ke(".pengaturan_cari_berita", fokus)


@bp.route("/pengaturan/cari-berita", methods=["POST"])
def simpan_pengaturan_cari():
    """Akun Instagram Prokopim + Kata penanda sumber (satu formulir; galat per kolom, tidak ada yang disimpan
    bila salah satu tidak valid)."""
    isian = {"akun_ig": request.form.get("akun_ig", "")[:300],
             "penanda_sumber": request.form.get("penanda_sumber", "")[:300]}
    galat, hasil = {}, {}
    for kunci, periksa in (("akun_ig", cari_berita.normalkan_akun_ig),
                           ("penanda_sumber", cari_berita.normalkan_penanda)):
        try:
            hasil[kunci] = periksa(isian[kunci])
        except cari_berita.GalatSumber as e:
            galat[kunci] = str(e)
    if galat:
        flash("Pengaturan Cari berita belum disimpan. Periksa isian yang ditandai.", "galat")
        return _halaman_sub("cari_berita", galat=galat, isian=isian, status_kode=400)
    cari_berita.simpan_akun_ig(hasil["akun_ig"])
    cari_berita.simpan_penanda_sumber(hasil["penanda_sumber"])
    log_proses.catat("arsip_liputan", "Ubah pengaturan Cari berita",
                     detail=f"akun: {'@' + hasil['akun_ig'] if hasil['akun_ig'] else '-'}; "
                            f"penanda: {hasil['penanda_sumber'] or '-'}")
    flash("Pengaturan Cari berita disimpan.", "sukses")
    return _ke_cari_berita()


# ---------- Pengaturan > Daftar tokoh (saran isian Tokoh di Arsip Lembur) ----------
def _ke_daftar_tokoh():
    return _ke(".pengaturan_tokoh")


@bp.route("/pengaturan/tokoh", methods=["POST"])
def tambah_tokoh():
    nama = request.form.get("tokoh_baru", "")[:300]
    try:
        nama = daftar_tokoh.tambah(nama)
    except daftar_tokoh.GalatTokoh as e:
        flash("Tokoh belum ditambahkan.", "galat")
        return _halaman_sub("tokoh", galat={"tokoh_baru": str(e)}, isian={"tokoh_baru": nama}, status_kode=400)
    log_proses.catat("arsip_liputan", "Tambah tokoh", detail=nama)
    flash(f"“{nama}” ditambahkan ke daftar tokoh.", "sukses")
    return _ke_daftar_tokoh()


@bp.route("/pengaturan/tokoh/<int:tokoh_id>", methods=["POST"])
def aksi_tokoh(tokoh_id):
    """aksi = ubah (nama_<id>, perbarui_<id>) | gabung (tujuan_<id>) | hapus. Hapus hanya dari daftar; kegiatan tetap."""
    entri = daftar_tokoh.ambil(tokoh_id)
    if entri is None:
        abort(404)
    aksi = request.form.get("aksi", "")
    try:
        if aksi == "ubah":
            nama = request.form.get(f"nama_{tokoh_id}", "")[:300]
            perbarui = request.form.get(f"perbarui_{tokoh_id}") == "1"
            # "Sebutan di SPT" ikut formulir yang sama; None bila kolomnya tidak dikirim (formulir lama)
            sebutan = request.form.get(f"sebutan_{tokoh_id}")
            sebutan = sebutan[:400] if sebutan is not None else None
            try:
                n = daftar_tokoh.ubah_nama(tokoh_id, nama, perbarui, sebutan=sebutan)
            except daftar_tokoh.GalatTokoh as e:
                flash(f"Nama “{entri['nama']}” belum diubah.", "galat")
                return _halaman_sub("tokoh", galat={f"nama_{tokoh_id}": str(e), "tokoh": tokoh_id},
                                    isian={f"nama_{tokoh_id}": nama, f"perbarui_{tokoh_id}": perbarui,
                                           f"sebutan_{tokoh_id}": sebutan or ""},
                                    status_kode=400)
            nama = daftar_tokoh.rapikan_nama(nama)
            log_proses.catat("arsip_liputan", "Ubah nama tokoh", detail=f"{entri['nama']} → {nama}; {n} kegiatan")
            if nama == entri["nama"] and not n:
                flash(f"Tokoh “{nama}” disimpan.", "sukses")
            else:
                flash(f"Nama tokoh diubah menjadi “{nama}”" + (f"; {n} kegiatan diperbarui." if n else "."), "sukses")
        elif aksi == "gabung":
            tujuan = request.form.get(f"tujuan_{tokoh_id}", "")
            asal, ke, n = daftar_tokoh.gabungkan(tokoh_id, pengaturan_spt.angka_id(tujuan))
            log_proses.catat("arsip_liputan", "Gabungkan tokoh", detail=f"{asal} → {ke}; {n} kegiatan")
            flash(f"“{asal}” digabungkan ke “{ke}”" + (f"; {n} kegiatan diperbarui." if n else "."), "sukses")
        elif aksi == "hapus":
            nama = daftar_tokoh.hapus(tokoh_id)
            log_proses.catat("arsip_liputan", "Hapus tokoh", detail=nama)
            flash(f"“{nama}” dihapus dari daftar tokoh. Kegiatan yang memakainya tidak berubah.", "sukses")
        else:
            abort(400)
    except daftar_tokoh.GalatTokoh as e:
        flash(str(e), "galat")
    return _ke_daftar_tokoh()


# ---------- Pengaturan > Daftar petugas & Penandatangan (Buat SPT) ----------
def _galat_berakhiran(galat, akhiran):
    return {f"{k}{akhiran}": v for k, v in galat.items()}


@bp.route("/pengaturan/petugas", methods=["POST"])
def tambah_petugas():
    data = pengaturan_spt.baca_petugas(request.form, "_pt_baru")
    try:
        pengaturan_spt.tambah_petugas(data)
    except pengaturan_spt.GalatIsian as e:
        flash("Petugas belum ditambahkan. Periksa isian yang ditandai.", "galat")
        isian = {f"{k}_pt_baru": v for k, v in data.items()}
        return _halaman_sub("petugas", galat=_galat_berakhiran(e.galat, "_pt_baru"), isian=isian, status_kode=400)
    log_proses.catat("buat_spt", "Tambah petugas", detail=data["nama"])
    flash(f"“{data['nama']}” ditambahkan ke daftar petugas.", "sukses")
    return _ke(".pengaturan_petugas")


BATAS_IMPOR_PETUGAS = 5 * 1024 * 1024       # berkas Excel/CSV daftar petugas (dipasang di create_app: batas_khusus)
RINCIAN_IMPOR_MAKS = 5                       # baris dilewati/catatan yang disebut di notifikasi


def _rincian(daftar):
    """[(no baris, alasan)] -> "baris 5 (jabatan kosong); baris 9 (...) dan 3 lainnya"."""
    teks = "; ".join(f"baris {no} ({alasan})" for no, alasan in daftar[:RINCIAN_IMPOR_MAKS])
    sisa = len(daftar) - RINCIAN_IMPOR_MAKS
    return teks + (f" dan {sisa} lainnya" if sisa > 0 else "")


@bp.route("/pengaturan/petugas/impor", methods=["POST"])
def impor_petugas():
    """Impor Daftar petugas dari Excel (.xlsx) / CSV (lembar pertama). Nama yang sudah ada dilewati, atau diperbarui
    bila bila_ada=perbarui. Berkas tidak disimpan (dibaca di memori)."""
    berkas = request.files.get("berkas")
    kembali = url_for(".pengaturan_petugas", impor=1)
    if berkas is None or not berkas.filename:
        flash("Pilih berkas Excel (.xlsx) atau CSV.", "galat")
        return redirect(kembali)
    try:
        tabel = impor_excel.baca_tabel(berkas.read(BATAS_IMPOR_PETUGAS + 1), berkas.filename)
        baris = impor_excel.baris_petugas(tabel)
    except impor_excel.GalatImpor as e:
        flash(str(e), "galat")
        return redirect(kembali)
    hasil = pengaturan_spt.impor_petugas(baris, perbarui=request.form.get("bila_ada") == "perbarui")
    ringkas = f"{len(hasil['ditambah'])} ditambah · {len(hasil['diperbarui'])} diperbarui · {len(hasil['dilewati'])} dilewati"
    log_proses.catat("buat_spt", "Impor petugas", detail=ringkas)
    berubah = hasil["ditambah"] or hasil["diperbarui"]
    flash(("Impor selesai: " if berubah else "Tidak ada petugas yang berubah: ") + ringkas + ".",
          "sukses" if berubah else "info")
    if hasil["dilewati"]:
        flash("Dilewati: " + _rincian(hasil["dilewati"]) + ".", "info")
    if hasil["catatan"]:
        flash("Periksa NIP: " + _rincian(hasil["catatan"]), "info")
    return _ke(".pengaturan_petugas")


@bp.route("/pengaturan/petugas/templat.xlsx")
def templat_petugas():
    """Templat Excel kosong untuk impor (kolom NIP berformat Teks)."""
    return send_file(io.BytesIO(impor_excel.templat_xlsx()), as_attachment=True,
                     download_name="Templat daftar petugas.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.route("/pengaturan/petugas/hapus", methods=["POST"])
def hapus_petugas_terpilih():
    """Hapus beberapa petugas sekaligus (kolom centang tabel Daftar petugas). SPT yang sudah dibuat tidak berubah."""
    ids = sorted({pengaturan_spt.angka_id(i) for i in request.form.getlist("petugas")})
    nama = pengaturan_spt.hapus_petugas(*ids)
    if nama:
        log_proses.catat("buat_spt", "Hapus petugas", detail=", ".join(nama)[:300])
        flash(f"{len(nama)} petugas dihapus dari daftar. SPT yang sudah dibuat tidak berubah.", "sukses")
    else:
        flash("Tidak ada petugas yang dipilih.", "info")
    return _ke(".pengaturan_petugas")


@bp.route("/pengaturan/petugas/<int:petugas_id>", methods=["POST"])
def aksi_petugas(petugas_id):
    """aksi = simpan (kolom berakhiran _<id>) | naik | turun | hapus. SPT yang sudah dibuat tidak berubah."""
    entri = pengaturan_spt.ambil_petugas(petugas_id)
    if entri is None:
        abort(404)
    aksi = request.form.get("aksi", "")
    if aksi == "simpan":
        akhiran = f"_pt_{petugas_id}"
        data = pengaturan_spt.baca_petugas(request.form, akhiran)
        try:
            pengaturan_spt.ubah_petugas(petugas_id, data)
        except pengaturan_spt.GalatIsian as e:
            flash(f"Petugas “{entri['nama']}” belum disimpan.", "galat")
            isian = {f"{k}{akhiran}": v for k, v in data.items()}
            return _halaman_sub("petugas", galat={**_galat_berakhiran(e.galat, akhiran), "petugas": petugas_id},
                                isian=isian, status_kode=400)   # formulir Ubah tetap terbuka (galat.petugas)
        log_proses.catat("buat_spt", "Ubah petugas", detail=data["nama"])
        flash(f"Petugas “{data['nama']}” disimpan.", "sukses")
    elif aksi in ("naik", "turun"):
        pengaturan_spt.geser_petugas(petugas_id, -1 if aksi == "naik" else 1)
        return _ke(".pengaturan_petugas", f"{aksi}-petugas-{petugas_id}")
    elif aksi == "hapus":
        pengaturan_spt.hapus_petugas(petugas_id)
        log_proses.catat("buat_spt", "Hapus petugas", detail=entri["nama"])
        flash(f"“{entri['nama']}” dihapus dari daftar petugas. SPT yang sudah dibuat tidak berubah.", "sukses")
    else:
        abort(400)
    return _ke(".pengaturan_petugas")


# ---------- Daftar pegawai OS (dipakai alat Absensi OS; ikut mati bersama alatnya selama masih beta) ----------
def _pegawai_os_tersedia():
    if not tersedia("absensi_os"):
        abort(404)


@bp.route("/pengaturan/pegawai-os")
def pengaturan_pegawai_os():
    _pegawai_os_tersedia()
    return _halaman_sub("pegawai_os")


def _simpan_pegawai_os(akhiran, pegawai_id=None):
    """Tambah/ubah. Isian ditolak -> halaman yang sama dengan modalnya tetap terbuka (galat.pegawai_os = yang diubah)."""
    data = daftar_os.baca(request.form, akhiran)
    try:
        daftar_os.simpan(data, pegawai_id)
    except pengaturan_spt.GalatIsian as e:
        flash("Pegawai OS belum disimpan. Periksa isian yang ditandai.", "galat")
        return _halaman_sub("pegawai_os", galat={**_galat_berakhiran(e.galat, akhiran), "pegawai_os": pegawai_id},
                            isian={f"{k}{akhiran}": v for k, v in data.items()}, status_kode=400)
    log_proses.catat("absensi_os", "Ubah pegawai OS" if pegawai_id else "Tambah pegawai OS", detail=data["nama"])
    flash(f"“{data['nama']}” " + ("disimpan." if pegawai_id else "ditambahkan."), "sukses")
    return _ke(".pengaturan_pegawai_os")


def _hapus_pegawai_os(*ids):
    nama = daftar_os.hapus(*ids)
    if nama:
        log_proses.catat("absensi_os", "Hapus pegawai OS", detail=", ".join(nama)[:300])
        flash((f"“{nama[0]}”" if len(nama) == 1 else f"{len(nama)} pegawai OS")
              + " dihapus dari daftar. Absensi yang sudah dibuat tidak berubah.", "sukses")
    else:
        flash("Tidak ada pegawai yang dipilih.", "info")
    return _ke(".pengaturan_pegawai_os")


@bp.route("/pengaturan/pegawai-os", methods=["POST"])
def tambah_pegawai_os():
    _pegawai_os_tersedia()
    return _simpan_pegawai_os("_os_baru")


@bp.route("/pengaturan/pegawai-os/impor", methods=["POST"])
def impor_pegawai_os():
    """Impor dari Excel (.xlsx)/CSV (lembar pertama), pola sama dengan impor petugas. Berkas tidak disimpan."""
    _pegawai_os_tersedia()
    berkas = request.files.get("berkas")
    kembali = url_for(".pengaturan_pegawai_os", impor=1)
    if berkas is None or not berkas.filename:
        flash("Pilih berkas Excel (.xlsx) atau CSV.", "galat")
        return redirect(kembali)
    try:
        baris, dilewati = impor_os.baris_pegawai(impor_os.baca_tabel(berkas.read(BATAS_IMPOR_PETUGAS + 1), berkas.filename))
    except impor_os.GalatImpor as e:
        flash(str(e), "galat")
        return redirect(kembali)
    hasil = daftar_os.impor(baris, perbarui=request.form.get("bila_ada") == "perbarui")
    dilewati = sorted(dilewati + hasil["dilewati"])
    ringkas = f"{len(hasil['ditambah'])} ditambah · {len(hasil['diperbarui'])} diperbarui · {len(dilewati)} dilewati"
    log_proses.catat("absensi_os", "Impor pegawai OS", detail=ringkas)
    berubah = hasil["ditambah"] or hasil["diperbarui"]
    flash(("Impor selesai: " if berubah else "Tidak ada pegawai yang berubah: ") + ringkas + ".", "sukses" if berubah else "info")
    if dilewati:
        flash("Dilewati: " + _rincian(dilewati) + ".", "info")
    return _ke(".pengaturan_pegawai_os")


@bp.route("/pengaturan/pegawai-os/templat.xlsx")
def templat_pegawai_os():
    _pegawai_os_tersedia()
    return send_file(io.BytesIO(impor_os.templat()), as_attachment=True, download_name="Templat daftar pegawai OS.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.route("/pengaturan/pegawai-os/hapus", methods=["POST"])
def hapus_pegawai_os_terpilih():
    _pegawai_os_tersedia()
    return _hapus_pegawai_os(*sorted({pengaturan_spt.angka_id(i) for i in request.form.getlist("pegawai")}))


@bp.route("/pengaturan/pegawai-os/<int:pegawai_id>", methods=["POST"])
def aksi_pegawai_os(pegawai_id):
    """aksi = simpan (kolom berakhiran _os_<id>) | hapus."""
    _pegawai_os_tersedia()
    if daftar_os.ambil(pegawai_id) is None:
        abort(404)
    aksi = request.form.get("aksi", "")
    if aksi == "simpan":
        return _simpan_pegawai_os(f"_os_{pegawai_id}", pegawai_id)
    if aksi == "hapus":
        return _hapus_pegawai_os(pegawai_id)
    abort(400)


@bp.route("/pengaturan/penandatangan", methods=["POST"])
def tambah_penandatangan():
    data = pengaturan_spt.baca_penandatangan(request.form, "_ttd_baru")
    try:
        pengaturan_spt.tambah_penandatangan(data)
    except pengaturan_spt.GalatIsian as e:
        flash("Penandatangan belum ditambahkan. Periksa isian yang ditandai.", "galat")
        isian = {f"{k}_ttd_baru": v for k, v in data.items()}
        return _halaman_sub("penandatangan", galat=_galat_berakhiran(e.galat, "_ttd_baru"), isian=isian, status_kode=400)
    log_proses.catat("buat_spt", "Tambah penandatangan", detail=data["nama"])
    flash(f"“{data['nama']}” ditambahkan sebagai penandatangan.", "sukses")
    return _ke(".pengaturan_penandatangan")


@bp.route("/pengaturan/penandatangan/<int:ttd_id>", methods=["POST"])
def aksi_penandatangan(ttd_id):
    """aksi = simpan (kolom berakhiran _<id>) | bawaan | hapus."""
    entri = pengaturan_spt.ambil_penandatangan(ttd_id)
    if entri is None:
        abort(404)
    aksi = request.form.get("aksi", "")
    if aksi == "simpan":
        akhiran = f"_ttd_{ttd_id}"
        data = pengaturan_spt.baca_penandatangan(request.form, akhiran)
        try:
            pengaturan_spt.ubah_penandatangan(ttd_id, data)
        except pengaturan_spt.GalatIsian as e:
            flash(f"Penandatangan “{entri['nama']}” belum disimpan.", "galat")
            isian = {f"{k}{akhiran}": v for k, v in data.items()}
            return _halaman_sub("penandatangan", galat={**_galat_berakhiran(e.galat, akhiran), "ttd": ttd_id},
                                isian=isian, status_kode=400)
        log_proses.catat("buat_spt", "Ubah penandatangan", detail=data["nama"])
        flash(f"Penandatangan “{data['nama']}” disimpan.", "sukses")
    elif aksi == "bawaan":
        pengaturan_spt.jadikan_bawaan(ttd_id)
        flash(f"“{entri['nama']}” menjadi penandatangan bawaan.", "sukses")
    elif aksi == "hapus":
        pengaturan_spt.hapus_penandatangan(ttd_id)
        log_proses.catat("buat_spt", "Hapus penandatangan", detail=entri["nama"])
        flash(f"“{entri['nama']}” dihapus dari daftar penandatangan. SPT yang sudah dibuat tidak berubah.", "sukses")
    else:
        abort(400)
    return _ke(".pengaturan_penandatangan")


@bp.route("/pengaturan/sumber-cari", methods=["POST"])
def tambah_sumber_cari():
    nama, templat = request.form.get("nama_baru", "")[:300], request.form.get("templat_baru", "")[:2000]
    centang = request.form.get("centang_baru") == "1"
    galat = _galat_sumber(nama, templat, "nama_baru", "templat_baru")
    if not galat:
        try:
            cari_berita.tambah_sumber(nama, templat, centang)
        except cari_berita.GalatSumber as e:      # mis. batas jumlah sumber
            galat = {"nama_baru": str(e)}
    if galat:
        flash("Sumber belum ditambahkan. Periksa isian yang ditandai.", "galat")
        isian = {"nama_baru": nama, "templat_baru": templat, "centang_baru": centang}
        return _halaman_sub("cari_berita", galat=galat, isian=isian, status_kode=400)
    log_proses.catat("arsip_liputan", "Tambah sumber pencarian", detail=" ".join(nama.split())[:80])
    flash("Sumber pencarian ditambahkan.", "sukses")
    return _ke_cari_berita()


@bp.route("/pengaturan/sumber-cari/<int:sumber_id>", methods=["POST"])
def aksi_sumber_cari(sumber_id):
    """aksi = simpan | aktif | nonaktif | naik | turun | hapus (satu rute untuk semua tombol baris sumber)."""
    sumber = cari_berita.ambil_sumber(sumber_id)
    if sumber is None:
        abort(404)
    aksi = request.form.get("aksi", "")
    if aksi == "simpan":
        nama = request.form.get(f"nama_{sumber_id}", "")[:300]
        templat = request.form.get(f"templat_{sumber_id}", "")[:2000]
        centang = request.form.get(f"centang_{sumber_id}") == "1"
        galat = _galat_sumber(nama, templat, f"nama_{sumber_id}", f"templat_{sumber_id}")
        if galat:
            flash(f"Perubahan sumber \"{sumber['nama']}\" belum disimpan.", "galat")
            return _halaman_sub("cari_berita", galat={**galat, "baris": sumber_id},
                                isian={f"nama_{sumber_id}": nama, f"templat_{sumber_id}": templat,
                                       f"centang_{sumber_id}": centang},
                                status_kode=400)
        cari_berita.ubah_sumber(sumber_id, nama, templat, centang)
        log_proses.catat("arsip_liputan", "Ubah sumber pencarian", detail=" ".join(nama.split())[:80])
        flash("Sumber pencarian disimpan.", "sukses")
    elif aksi in ("aktif", "nonaktif"):
        cari_berita.atur_aktif(sumber_id, aksi == "aktif")
        flash(f"Sumber \"{sumber['nama']}\" " + ("diaktifkan." if aksi == "aktif" else "dinonaktifkan."), "sukses")
    elif aksi in ("naik", "turun"):
        cari_berita.geser_sumber(sumber_id, aksi)
        return _ke_cari_berita(fokus=f"{aksi}-sumber-{sumber_id}")
    elif aksi == "hapus":
        cari_berita.hapus_sumber(sumber_id)
        log_proses.catat("arsip_liputan", "Hapus sumber pencarian", detail=sumber["nama"])
        flash(f"Sumber \"{sumber['nama']}\" dihapus.", "sukses")
    else:
        abort(400)
    return _ke_cari_berita()
