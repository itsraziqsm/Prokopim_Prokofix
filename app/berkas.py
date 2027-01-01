"""Berkas hasil lintas alat: daftar alatnya dan rute tiap alat. Histori berkas (Beranda), halaman Arsip, dan isi Direktori dirangkai program
inti Go (inti/berkas.go) dari tabel modul masing-masing; unduh & detail tetap rute modul itu, jadi hak akses & jalur berkas diperiksa di sana.

Alat baru penghasil berkas: tambahkan di ALAT_BERKAS dan RUTE di sini, lalu sumber datanya di inti/berkas.go.
Data tim = akses.MODUL_TIM; selain itu dan ALAT_TERBUKA = hanya pembuatnya + Admin. Hasil Perkecil Berkas tidak dimasukkan (sementara).
"""
from . import fitur
from .modules_registry import cari_modul

# Alat yang berkasnya terlihat oleh SEMUA akun yang diberi alat itu
ALAT_TERBUKA = ("jadwal_kegiatan", "kata_sambutan", "surat_disposisi", "absensi_os")

# Urutan alat di pohon Direktori & filter Arsip (id modul registry)
ALAT_BERKAS = ("arsip_liputan", "buat_spt", "daftar_hadir", "pemecah_spt", "materi_podcast", "boarding_pass",
               "jadwal_kegiatan", "kata_sambutan", "surat_disposisi", "presensi_mandiri", "absensi_os", "gabung_dokumen")

# Rute tiap alat: (detail, parameternya, kolom pengisinya, jangkar, unduh, parameternya, jenis berkas asli).
# Jenis None = rute unduhnya tanpa pilihan jenis.
RUTE = {
    "arsip_liputan": ("arsip_liputan.detail", "liputan_id", "ref", "", "arsip_liputan.unduh", "liputan_id", None),
    "materi_podcast": ("materi_podcast.detail", "materi_id", "ref", "", "materi_podcast.unduh", "materi_id", None),
    "buat_spt": ("buat_spt.detail", "spt_buat_id", "ref", "hasil", "buat_spt.unduh", "spt_buat_id", "docx"),
    "daftar_hadir": ("buat_spt.detail", "spt_buat_id", "ref", "hasil-hadir", "buat_spt.unduh_hadir", "spt_buat_id", "docx"),
    "pemecah_spt": ("pemecah_spt.batch", "batch_id", "grup", "spt-{ref}", "pemecah_spt.unduh", "spt_id", "docx"),
    "boarding_pass": ("boarding_pass.detail", "surat_id", "ref", "hasil", "boarding_pass.unduh", "surat_id", "docx"),
    "jadwal_kegiatan": ("jadwal_kegiatan.detail", "jadwal_id", "ref", "hasil", "jadwal_kegiatan.unduh", "jadwal_id", "docx"),
    "kata_sambutan": ("kata_sambutan.detail", "naskah_id", "ref", "hasil", "kata_sambutan.unduh", "naskah_id", "docx"),
    "surat_disposisi": ("surat_disposisi.detail", "disposisi_id", "ref", "hasil", "surat_disposisi.unduh", "disposisi_id", "docx"),
    "presensi_mandiri": ("presensi_mandiri.detail", "paket_id", "grup", "hasil", "presensi_mandiri.unduh", "berkas_id", "docx"),
    "absensi_os": ("absensi_os.detail", "absensi_id", "grup", "hasil", "absensi_os.unduh", "berkas_id", "asli"),
    "gabung_dokumen": ("gabung_dokumen.hasil", "hasil_id", "ref", "", "gabung_dokumen.unduh", "hasil_id", None),
}


def akar_direktori():
    """Simpul tingkat atas Direktori di sidebar: satu folder per alat yang punya berkas. Isinya dimuat saat dibuka (/arsip/pohon, Go)."""
    return [{"label": m["nama"], "kunci": a, "ikon": m.get("ikon", "folder"), "jumlah": 0, "url": None, "judul": ""}
            for a in ALAT_BERKAS if fitur.boleh(a) and (m := cari_modul(a))]
