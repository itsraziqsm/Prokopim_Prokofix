"""KATALOG: isi halaman inti yang hanya ditulis di Python tetapi dirangkai program inti Go (inti/katalog.go) -- daftar alat, alamat semua
halaman, susunan Pengaturan, isi Panduan, dan daftar halaman untuk Cari. Dikirim saat Python menyala (app/di_belakang.py)."""
from flask import url_for

# Nama tampilan untuk sumber log yang bukan modul
NAMA_SUMBER_LOG = {"akun": "Akun", "sistem": "Sistem", "cadangan": "Cadangan", "masukan": "Masukan"}

# ---------- Pengaturan ----------
# Tab halaman depan Pengaturan (/pengaturan?tab=<id>), urut tampil.
TAB_PENGATURAN = {"umum": "Umum", "lembur": "Lembur", "daftar-nama": "Daftar Nama", "sistem": "Sistem"}
# SATU-SATUNYA pemetaan sub-halaman -> tab: kartu di halaman depan & breadcrumb "Pengaturan › <Tab> › <judul>".
TAB_SUB = {
    "tampilan": "umum", "akun": "umum", "perangkat": "umum",
    "arsip_lembur": "lembur", "cari_berita": "lembur",
    "tokoh": "daftar-nama", "petugas": "daftar-nama", "penandatangan": "daftar-nama",
    "pegawai_os": "daftar-nama",
    "log": "sistem", "pengguna": "sistem", "cadangan": "sistem", "surel": "sistem",
}
JUDUL_SUB = {"tampilan": "Tampilan", "arsip_lembur": "Arsip Lembur", "cari_berita": "Cari berita", "tokoh": "Daftar tokoh",
             "petugas": "Daftar petugas", "penandatangan": "Penandatangan SPT", "pegawai_os": "Daftar pegawai OS", "pengguna": "Pengguna"}


def remah_pengaturan(bagian):
    """Dua tingkat pertama breadcrumb sub-halaman: [("Pengaturan", url tab), (<Tab>, url tab)]."""
    tab = TAB_SUB[bagian]
    url = url_for("utama.pengaturan", tab=tab)
    return [("Pengaturan", url), (TAB_PENGATURAN[tab], url)]


# ---------- Cari ----------
# Kelompok hasil, urut tampil: (id untuk ?modul=, judul, ikon, id alat pemiliknya). Query-nya di inti/cari.go; akun yang tidak diberi alat
# itu tidak menerima kelompoknya.
PENYEDIA = [
    ("halaman", "Halaman", "kotak-empat", ""),
    ("arsip-lembur", "Arsip Lembur", "kamera", "arsip_liputan"),
    ("spt", "SPT", "dokumen-pecah", ""),
    ("materi", "Materi Podcast", "tanya-jawab", "materi_podcast"),
    ("kontak_opd", "Kontak OPD", "kontak", "kontak_opd"),
    ("boarding_pass", "Penggantian Boarding Pass", "pesawat", "boarding_pass"),
    ("jadwal_kegiatan", "Jadwal kegiatan", "kalender", "jadwal_kegiatan"),
    ("kata_sambutan", "Kata sambutan", "naskah", "kata_sambutan"),
    ("surat_disposisi", "Surat disposisi", "disposisi", "surat_disposisi"),
    ("presensi_mandiri", "Laporan Presensi Mandiri", "daftar-centang", "presensi_mandiri"),
    ("absensi_os", "Absensi OS", "kalender", "absensi_os"),
    ("gabung", "Hasil Gabungkan PDF", "gabung", "gabung_dokumen"),
    ("log", "Log", "riwayat", ""),
]
IKON_HASIL = ("kotak-empat", "kamera", "dokumen-pecah", "tanya-jawab", "mikrofon", "gabung", "riwayat", "pengaturan",
              "pengguna", "cadangan", "plus", "cari", "kontak", "kalender")   # ikon yang mungkin dipakai hasil (cetakan <template> di base.html)

# (nama, keterangan, kata tambahan, endpoint, ikon, syarat) halaman sistem. Syarat = kata dipisah spasi, semuanya harus
# terpenuhi: "admin", "beta" (tidak ada di server), "ada:<id alat>", "fitur:<id alat>" (diberikan ke akun).
HALAMAN_TETAP = [
    ("Dashboard", "Ringkasan kegiatan, SPT, dan log terakhir", "beranda",
     "utama.dashboard", "kotak-empat", None),
    ("Alat", "Semua alat kerja", "modul fitur",
     "utama.alat", "kotak-empat", None),
    ("Log", "Riwayat proses dan lokasi simpan berkas", "riwayat",
     "utama.log", "riwayat", None),
    ("Pengaturan", "Tampilan, Arsip Lembur, Cari berita, Daftar tokoh, Daftar petugas, Penandatangan SPT", "",
     "utama.pengaturan", "pengaturan", None),
    ("Pengaturan › Tampilan", "Tema terang atau gelap, pintasan pencarian", "tema gelap terang ctrl+f",
     "utama.pengaturan_tampilan", "pengaturan", None),
    ("Pengaturan › Arsip Lembur", "Simpan otomatis formulir kegiatan", "autosave lembur",
     "utama.pengaturan_arsip_lembur", "pengaturan", None),
    ("Pengaturan › Cari berita", "Sumber pencarian, akun Instagram, kata penanda", "google instagram",
     "utama.pengaturan_cari_berita", "pengaturan", None),
    ("Pengaturan › Daftar tokoh", "Ubah nama, gabungkan, atau hapus tokoh terdaftar", "tokoh",
     "utama.pengaturan_tokoh", "pengaturan", None),
    ("Pengaturan › Daftar petugas", "Petugas SPT: nama, NIP, jabatan, uraian tugas", "spt petugas nip",
     "utama.pengaturan_petugas", "pengaturan", None),
    ("Pengaturan › Penandatangan SPT", "Pejabat penanda tangan SPT dan bawaannya", "spt ttd tanda tangan",
     "utama.pengaturan_penandatangan", "pengaturan", None),
    ("Akun", "Nama, kata sandi, dan keluar", "profil sandi password",
     "auth.akun", "pengguna", None),
    ("Pengaturan › Daftar pegawai OS", "Nama pegawai outsourcing untuk Absensi OS", "os outsourcing alih daya absensi",
     "utama.pengaturan_pegawai_os", "pengaturan", "ada:absensi_os"),
    ("Kegiatan baru", "Arsip Lembur: tambah kegiatan", "liputan berita",
     "arsip_liputan.baru", "plus", "fitur:arsip_liputan"),
    ("Cadangan", "Buat dan unduh cadangan data", "backup",
     "cadangan.index", "cadangan", "admin"),
    ("Pengaturan › Pengguna", "Akun pegawai, peran, kata sandi sementara", "akun user role peran admin",
     "kelola_akun.index", "pengguna", "admin"),
    ("Laporkan Bug", "Laporkan kesalahan aplikasi", "error galat rusak",
     "masukan.bug", "tanya-jawab", "beta"),
    ("Sarankan Fitur Baru", "Usulkan fitur atau alat baru", "ide usul masukan",
     "masukan.saran", "tanya-jawab", "beta"),
    ("Kiriman saya", "Laporan dan saran yang pernah dikirim", "status laporan bug saran",
     "masukan.kiriman", "tanya-jawab", "beta"),
    ("Notifikasi", "Laporan bug dan saran fitur dari pengguna", "masukan admin",
     "masukan.notifikasi", "tanya-jawab", "beta admin"),
    ("Pengaturan › Email masukan", "Email pengirim dan tujuan laporan", "smtp gmail surel",
     "masukan.pengaturan", "pengaturan", "beta admin"),
]


# ---------- Dikirim ke Go ----------
def keterangan(app):
    """Setelan yang perlu diketahui Go. Kunci rahasia tidak ikut: Go membacanya sendiri dari instance/secret_key."""
    from . import fitur
    with app.app_context():
        kartu = set(fitur.semua_id())
    return {"instance": app.instance_path, "database": app.config["DATABASE"], "https": bool(app.config["SESSION_COOKIE_SECURE"]),
            "percaya_proxy": bool(app.config["PERCAYA_PROXY"]), "cookie": app.config["SESSION_COOKIE_NAME"],
            "umur_sesi": int(app.permanent_session_lifetime.total_seconds()),
            "alat": [{"id": n, "awalan": b.url_prefix} for n, b in app.blueprints.items() if n in kartu],
            "katalog": _katalog(app)}


def _katalog(app):
    from . import akses, berkas, fitur, modules_registry as registry, nama, panduan_isi, peran
    from .alamat_lama import KELOMPOK_CARI_LAMA, TAB_PENGATURAN_LAMA
    from .modul.arsip_liputan import cari_berita
    from .modul.protokol.surat_disposisi import lembar
    alamat = {}
    for r in app.url_map.iter_rules():
        alamat.setdefault(r.endpoint, []).append(r.rule)
    with app.test_request_context():                        # untuk url_for; tanpa akun = semua alat ikut
        return {
            "modul": registry.semua_modul(), "kelompok": registry.kelompok_alat(), "kartu": fitur.semua_id(),
            "status_label": registry.STATUS_LABEL, "buat_baru": registry.DIALOG_BUAT_BARU, "peran": peran.PERAN,
            "urutan_peran": list(peran.PERAN), "perlu": fitur.PERLU, "modul_tim": list(akses.MODUL_TIM.items()),
            "tab_pengaturan": list(TAB_PENGATURAN.items()), "tab_lama": TAB_PENGATURAN_LAMA, "tab_sub": TAB_SUB,
            "judul_sub": JUDUL_SUB,
            "penanda": cari_berita.PENANDA, "gelar": nama.GELAR, "kata_kecil": sorted(nama.KATA_KECIL), "singkatan": sorted(nama.SINGKATAN),
            "alamat": alamat, "sumber_log": NAMA_SUMBER_LOG,
            "remah": {k: remah_pengaturan(k) for k in TAB_SUB},
            "beta": bool(app.config["BETA_AKTIF"]), "buka_folder": bool(app.config.get("IZINKAN_BUKA_FOLDER", True)),
            "tutorial": panduan_isi.TUTORIAL, "wa": panduan_isi.wa_link(), "whatsapp": panduan_isi.WHATSAPP,
            "alat_berkas": berkas.ALAT_BERKAS, "alat_terbuka": berkas.ALAT_TERBUKA, "alat_tim": list(akses.MODUL_TIM),
            "rute_berkas": berkas.RUTE, "halaman_cari": HALAMAN_TETAP, "ikon_cari": IKON_HASIL,
            "penyedia": [dict(zip(("id", "label", "ikon", "modul"), p)) for p in PENYEDIA if not p[3] or registry.tersedia(p[3])],
            "kelompok_lama": KELOMPOK_CARI_LAMA,
            "kolom_disposisi": [(k, v[0]) for k, v in lembar.KOLOM.items()],
        }
