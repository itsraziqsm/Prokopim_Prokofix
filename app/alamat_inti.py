"""Alamat halaman yang dikerjakan program inti Go (inti/halaman.go, atur.go, akun.go, masuk.go, perangkat.go).

Python tidak mengerjakannya; namanya didaftarkan agar url_for(...) di templat dan kode tetap berlaku, juga di Go (dikirim lewat app/katalog.py).
Permintaan yang sampai ke sini berarti tidak ditemukan menurut Go -> 404. Halaman inti baru: daftarkan namanya di sini, kerjakan di Go.
"""
from flask import abort

ALAMAT = {
    # Masuk (GET /akun = halaman Python, app/auth.py)
    "auth.masuk": ("/masuk", "GET POST"),
    "auth.siapkan": ("/siapkan", "GET POST"),
    "auth.keluar": ("/keluar", "POST"),
    # Halaman inti
    "utama.dashboard": ("/", "GET"),
    "utama.alat": ("/alat", "GET"),
    "utama.sematkan_alat": ("/alat/sematkan", "POST"),
    "utama.arsip": ("/arsip", "GET"),
    "utama.pohon_arsip": ("/arsip/pohon", "GET"),
    "utama.panduan": ("/panduan", "GET"),
    "utama.panduan_tutorial_daftar": ("/panduan/tutorial", "GET"),
    "utama.panduan_tutorial": ("/panduan/tutorial/<slug>", "GET"),
    "utama.log": ("/log", "GET"),
    "utama.buka_lokasi": ("/log/<int:log_id>/buka", "POST"),
    "utama.modul": ("/modul/<modul_id>", "GET"),
    "cari.index": ("/cari", "GET"),
    "cari.saran": ("/cari/saran", "GET"),
    # Pengaturan (impor Excel, templat.xlsx, dan Email masukan = Python)
    "utama.pengaturan": ("/pengaturan", "GET"),
    "utama.pengaturan_tampilan": ("/pengaturan/tampilan", "GET"),
    "utama.pengaturan_arsip_lembur": ("/pengaturan/arsip-lembur", "GET"),
    "utama.simpan_pengaturan_arsip_lembur": ("/pengaturan/arsip-lembur", "POST"),
    "utama.pengaturan_cari_berita": ("/pengaturan/cari-berita", "GET"),
    "utama.simpan_pengaturan_cari": ("/pengaturan/cari-berita", "POST"),
    "utama.tambah_sumber_cari": ("/pengaturan/sumber-cari", "POST"),
    "utama.aksi_sumber_cari": ("/pengaturan/sumber-cari/<int:sumber_id>", "POST"),
    "utama.pengaturan_tokoh": ("/pengaturan/tokoh", "GET"),
    "utama.tambah_tokoh": ("/pengaturan/tokoh", "POST"),
    "utama.aksi_tokoh": ("/pengaturan/tokoh/<int:tokoh_id>", "POST"),
    "utama.pengaturan_petugas": ("/pengaturan/petugas", "GET"),
    "utama.tambah_petugas": ("/pengaturan/petugas", "POST"),
    "utama.hapus_petugas_terpilih": ("/pengaturan/petugas/hapus", "POST"),
    "utama.aksi_petugas": ("/pengaturan/petugas/<int:petugas_id>", "POST"),
    "utama.pengaturan_penandatangan": ("/pengaturan/penandatangan", "GET"),
    "utama.tambah_penandatangan": ("/pengaturan/penandatangan", "POST"),
    "utama.aksi_penandatangan": ("/pengaturan/penandatangan/<int:ttd_id>", "POST"),
    "utama.pengaturan_pegawai_os": ("/pengaturan/pegawai-os", "GET"),
    "utama.tambah_pegawai_os": ("/pengaturan/pegawai-os", "POST"),
    "utama.hapus_pegawai_os_terpilih": ("/pengaturan/pegawai-os/hapus", "POST"),
    "utama.aksi_pegawai_os": ("/pengaturan/pegawai-os/<int:pegawai_id>", "POST"),
    "utama.pengaturan_perangkat": ("/pengaturan/perangkat", "GET"),
    "utama.keluarkan_perangkat": ("/pengaturan/perangkat/<int:perangkat_id>", "POST"),
    "kelola_akun.index": ("/pengaturan/pengguna", "GET"),
    "kelola_akun.tambah": ("/pengaturan/pengguna", "POST"),
    "kelola_akun.aksi": ("/pengaturan/pengguna/<int:uid>", "POST"),
}


def pasang(app):
    for nama, (alamat, metode) in ALAMAT.items():
        app.add_url_rule(alamat, endpoint=nama, view_func=lambda **_: abort(404), methods=metode.split())
