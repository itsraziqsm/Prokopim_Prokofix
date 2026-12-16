"""Tombol "Buka dokumen" (Buat SPT, Boarding Pass): buka SALINAN sementara read-only Word/PDF hasil di aplikasi
bawaan komputer ini. Memakai modul Buka Word Arsip Lembur (akar instance/tmp/buka_word, sapuan & batas yang sama);
berkas asli tidak pernah dibuka. Pasangan templatnya: makro tombol_buka_dokumen() di komponen/ui.html.

- boleh_buka(): bendera IZINKAN_BUKA_FOLDER (False di branch Deploy -> rute 404 & tombol tersembunyi).
- buka(): jalur `asli` WAJIB berasal dari rekaman DB milik pengguna (bukan input). Log tanpa lokasi agar salinan
  sementara tidak menjadi "lokasi terakhir".
"""
from flask import current_app, flash, redirect

from . import log_proses
from .modul.arsip_liputan import buka_word as salinan_word

JENIS_BERKAS = {"docx": "Word", "pdf": "PDF"}


def boleh_buka():
    return bool(current_app.config.get("IZINKAN_BUKA_FOLDER", True))


def buka(asli, jenis_berkas, jenis_salinan, id_salinan, modul_id, tujuan, pesan_hilang):
    """Siapkan salinan lalu buka; selalu mengembalikan redirect ke `tujuan` dengan notifikasi."""
    nama = JENIS_BERKAS[jenis_berkas]
    if asli is None:
        flash(f"Berkas {nama} tidak ditemukan. {pesan_hilang}", "galat")
        return redirect(tujuan)
    akar = salinan_word.folder_akar(current_app.instance_path)
    salinan_word.sapu(akar)
    try:
        salinan, dipakai_ulang = salinan_word.siapkan_salinan(akar, id_salinan, asli, jenis=jenis_salinan)
        if not dipakai_ulang:
            salinan_word.jadwalkan_hapus(salinan.parent, akar)
        salinan_word.buka_berkas(salinan)
    except salinan_word.TidakAdaAplikasi:
        log_proses.catat(modul_id, f"Buka {nama}", status="gagal", detail=f"{asli.name}: tidak ada aplikasi")
        flash(f"Tidak ada aplikasi untuk membuka berkas {nama} di komputer ini. Pakai tombol unduh.", "galat")
        return redirect(tujuan)
    except (salinan_word.GagalMembuka, OSError) as e:
        log_proses.catat(modul_id, f"Buka {nama}", status="gagal", detail=f"{asli.name}: {e}")
        flash(f"{nama} gagal dibuka. Coba lagi, atau pakai tombol unduh.", "galat")
        return redirect(tujuan)
    log_proses.catat(modul_id, f"Buka {nama}", detail=asli.name)
    flash("Salinan dibuka. Ini salinan sementara; simpan hasil edit lewat Simpan Sebagai.", "sukses")
    return redirect(tujuan)
