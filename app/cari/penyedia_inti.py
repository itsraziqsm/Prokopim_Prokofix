"""Penyedia pencarian bawaan aplikasi (bukan milik modul fitur): Halaman & menu, dan Log.

Halaman "Cadangan" hanya dicari sebagai TAUTAN halaman: isi cadangan, kunci, dan data sandi tidak pernah dicari.
"""
from flask import current_app, url_for

from .. import fitur
from ..db import ambil_db
from ..modules_registry import cari_modul, semua_modul, tersedia
from ..peran import adalah_admin
from ..waktu import waktu_singkat
from . import kueri as modul_kueri
from .registri import Penyedia, buat_hasil, jalankan, rangkum, url_hasil

PER_HALAMAN_LOG = 20   # sama dengan routes.PER_HALAMAN_LOG (halaman Log)
NAMA_SUMBER_LOG = {"akun": "Akun", "sistem": "Sistem", "cadangan": "Cadangan", "masukan": "Masukan"}


# ---------- Halaman & menu ----------
def _halaman_tetap():
    """(nama, keterangan, kata tambahan, endpoint/url, ikon) halaman sistem."""
    return [
        ("Dashboard", "Ringkasan kegiatan, SPT, dan log terakhir", "beranda", url_for("utama.dashboard"), "kotak-empat"),
        ("Alat", "Semua alat kerja", "modul fitur", url_for("utama.alat"), "kotak-empat"),
        ("Log", "Riwayat proses dan lokasi simpan berkas", "riwayat", url_for("utama.log"), "riwayat"),
        ("Pengaturan", "Tampilan, Arsip Lembur, Cari berita, Daftar tokoh, Daftar petugas, Penandatangan SPT", "",
         url_for("utama.pengaturan"), "pengaturan"),
        ("Pengaturan › Tampilan", "Tema terang atau gelap, pintasan pencarian", "tema gelap terang ctrl+f",
         url_for("utama.pengaturan_tampilan"), "pengaturan"),
        ("Pengaturan › Arsip Lembur", "Simpan otomatis formulir kegiatan", "autosave lembur",
         url_for("utama.pengaturan_arsip_lembur"), "pengaturan"),
        ("Pengaturan › Cari berita", "Sumber pencarian, akun Instagram, kata penanda", "google instagram",
         url_for("utama.pengaturan_cari_berita"), "pengaturan"),
        ("Pengaturan › Daftar tokoh", "Ubah nama, gabungkan, atau hapus tokoh terdaftar", "tokoh",
         url_for("utama.pengaturan_tokoh"), "pengaturan"),
        ("Pengaturan › Daftar petugas", "Petugas SPT: nama, NIP, jabatan, uraian tugas", "spt petugas nip",
         url_for("utama.pengaturan_petugas"), "pengaturan"),
        ("Pengaturan › Penandatangan SPT", "Pejabat penanda tangan SPT dan bawaannya", "spt ttd tanda tangan",
         url_for("utama.pengaturan_penandatangan"), "pengaturan"),
        ("Akun", "Nama, kata sandi, dan keluar", "profil sandi password", url_for("auth.akun"), "pengguna"),
    ] + ([
        ("Pengaturan › Daftar pegawai OS", "Nama pegawai outsourcing untuk Absensi OS", "os outsourcing alih daya absensi",
         url_for("utama.pengaturan_pegawai_os"), "pengaturan"),
    ] if tersedia("absensi_os") else []) + ([
        ("Kegiatan baru", "Arsip Lembur: tambah kegiatan", "liputan berita", url_for("arsip_liputan.baru"), "plus"),
    ] if fitur.boleh("arsip_liputan") else []) + ([   # halaman khusus Admin hanya ditawarkan kepada Admin
        ("Cadangan", "Buat dan unduh cadangan data", "backup", url_for("cadangan.index"), "cadangan"),
        ("Pengaturan › Pengguna", "Akun pegawai, peran, kata sandi sementara", "akun user role peran admin",
         url_for("kelola_akun.index"), "pengguna"),
    ] if adalah_admin() else []) + _halaman_masukan()


def _halaman_masukan():
    """Laporkan Bug & Sarankan Fitur (beta; alamatnya tidak ada di server)."""
    if not current_app.config["BETA_AKTIF"]:
        return []
    return [
        ("Laporkan Bug", "Laporkan kesalahan aplikasi", "error galat rusak", url_for("masukan.bug"), "tanya-jawab"),
        ("Sarankan Fitur Baru", "Usulkan fitur atau alat baru", "ide usul masukan", url_for("masukan.saran"), "tanya-jawab"),
        ("Kiriman saya", "Laporan dan saran yang pernah dikirim", "status laporan bug saran", url_for("masukan.kiriman"), "tanya-jawab"),
    ] + ([
        ("Notifikasi", "Laporan bug dan saran fitur dari pengguna", "masukan admin", url_for("masukan.notifikasi"), "tanya-jawab"),
        ("Pengaturan › Email masukan", "Email pengirim dan tujuan laporan", "smtp gmail surel", url_for("masukan.pengaturan"), "pengaturan"),
    ] if adalah_admin() else [])


def _cari_halaman(kueri, pengguna_id, batas, mulai=0):
    calon = []
    terlihat = {m["id"] for k in fitur.kelompok_boleh() for m in [k["induk"], *k["modul"]] if m}
    for m in semua_modul():
        if m["id"] not in terlihat:
            continue
        url = m["url"] or url_for("utama.modul", modul_id=m["id"])
        calon.append((m["nama"], m["deskripsi"], m["id"].replace("_", " "), url, m["ikon"]))
    calon += _halaman_tetap()
    hasil = []
    for nama, keterangan, tambahan, url, ikon in calon:
        teks = f"{nama}\n{keterangan}\n{tambahan}"
        if modul_kueri.cocok_semua(teks, kueri):
            skor = modul_kueri.jumlah_cocok(nama, kueri)
            hasil.append((skor, buat_hasil(kueri, nama, keterangan, url, ikon=ikon)))
    hasil.sort(key=lambda h: -h[0])                      # stabil: urutan asal dipertahankan untuk skor sama
    return len(hasil), [h for _, h in hasil[mulai:mulai + batas]]


def penyedia_halaman():
    return Penyedia("halaman", "Halaman", "kotak-empat", _cari_halaman)


# ---------- Log (hanya milik pengguna, sama seperti halaman Log) ----------
def _nama_sumber(modul_id):
    m = cari_modul(modul_id)
    return m["nama"] if m else NAMA_SUMBER_LOG.get(modul_id, modul_id)


def _cari_log(kueri, pengguna_id, batas, mulai=0):
    # Nama modul (dari registri, bukan dari pengguna) ikut dicari lewat CASE ber-binding
    nama = [(m["id"], m["nama"]) for m in semua_modul()] + list(NAMA_SUMBER_LOG.items())
    kasus = "CASE l.modul " + " ".join("WHEN ? THEN ?" for _ in nama) + " ELSE l.modul END"
    param_kasus = [x for pasangan in nama for x in pasangan]
    syarat, p_syarat = modul_kueri.syarat_sql(kueri, "q.teks_cari", ["q.waktu"])
    skor, p_skor = modul_kueri.skor_sql(kueri, "q.aksi")
    sql = f"""
        SELECT q.*, {skor} AS skor, COUNT(*) OVER () AS total_cocok FROM (
            SELECT l.id, l.waktu, l.modul, l.aksi, l.status, l.detail, l.lokasi,
                   l.modul || char(10) || ({kasus}) || char(10) || l.aksi || char(10) ||
                   coalesce(l.detail, '') || char(10) || coalesce(l.lokasi, '') AS teks_cari,
                   (SELECT COUNT(*) FROM log_proses x WHERE x.pengguna_id = l.pengguna_id AND x.id > l.id) AS lebih_baru
            FROM log_proses l WHERE l.pengguna_id = ?
        ) q WHERE {syarat} ORDER BY skor DESC, q.id DESC"""
    total, baris = jalankan(ambil_db(), sql, [*p_skor, *param_kasus, pengguna_id, *p_syarat], batas, mulai)
    hasil = []
    for b in baris:
        ditemukan, seg = rangkum(kueri, b["aksi"], [("Detail", b["detail"], True), ("Lokasi", b["lokasi"], True),
                                                    ("Modul", _nama_sumber(b["modul"]), True)])
        meta = " · ".join(x for x in (waktu_singkat(b["waktu"]), _nama_sumber(b["modul"]),
                                       "Gagal" if b["status"] == "gagal" else "") if x)
        hal = b["lebih_baru"] // PER_HALAMAN_LOG + 1
        hasil.append(buat_hasil(kueri, b["aksi"], meta, url_hasil(url_for("utama.log"), kueri, f"log-{b['id']}", hal=hal),
                                ditemukan, seg))
    return total, hasil


def penyedia_log():
    return Penyedia("log", "Log", "riwayat", _cari_log)

