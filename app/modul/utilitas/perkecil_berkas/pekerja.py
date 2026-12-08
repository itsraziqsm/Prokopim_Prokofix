"""Pemrosesan Perkecil Berkas di LATAR (thread terpisah) dengan laporan progres (pola Pemecah SPT).

Bedanya dengan Pemecah SPT: progres disimpan di sesi.json (bukan database), karena fitur ini sengaja tidak memakai
tabel apa pun. Satu berkas yang gagal tidak menghentikan berkas lain.
"""
import threading
from pathlib import Path

from .... import log_proses
from . import layanan, pengecil

ID_MODUL = "perkecil_berkas"


def jalankan_latar(app, token, pengguna_id):
    """Mulai pemrosesan di thread latar. `app` = objek Flask asli (bukan proxy current_app)."""
    thread = threading.Thread(target=_kerjakan, name=f"perkecil-{token[:8]}", daemon=True,
                              args=(app, token, pengguna_id))
    thread.start()
    return thread


def ukuran_teks(byte):
    """12345678 -> '11,8 MB'; 2048 -> '2 KB' (sama dengan filter |ukuran_berkas)."""
    if byte >= 1024 * 1024:
        return f"{byte / (1024 * 1024):.1f} MB".replace(".", ",")
    return f"{max(1, round(byte / 1024))} KB"


def _kerjakan(app, token, pengguna_id):
    # Thread tidak punya "konteks request"; buka konteks aplikasi agar log (database) bisa dipakai
    with app.app_context():
        instance = app.instance_path
        sesi = layanan.baca_sesi(instance, token, pengguna_id)
        if sesi is None:
            return
        try:
            proses(instance, token, sesi)
        except Exception as e:  # jaring pengaman: sesi ditandai gagal, thread tidak mati diam-diam
            sesi["status"], sesi["tahap"] = "gagal", "Galat tak terduga."
            layanan.simpan_sesi(instance, token, sesi)
            log_proses.catat(ID_MODUL, "Perkecil berkas", status="gagal", detail=f"Galat tak terduga: {e}"[:500],
                             pengguna_id=pengguna_id)
            return
        jumlah, asli, hasil = layanan.ringkasan(sesi)
        # Log ringkas TANPA lokasi: folder tmp akan hilang setelah 24 jam
        detail = f"{jumlah} berkas · {ukuran_teks(asli)} → {ukuran_teks(hasil)}" if jumlah else \
            f"{len(sesi['berkas'])} berkas, tidak ada yang berhasil"
        log_proses.catat(ID_MODUL, "Perkecil berkas", status="sukses" if jumlah else "gagal", detail=detail,
                         pengguna_id=pengguna_id)


def proses(instance, token, sesi):
    """Kecilkan semua berkas sesi berurutan; progres & hasil per berkas ditulis ke sesi.json setelah tiap berkas."""
    pengaturan = pengecil.Pengaturan.dari_dict(sesi["pengaturan"])
    folder = layanan.folder_sesi(instance, token)
    n = len(sesi["berkas"])
    sesi.update(status="proses", progres=0, total=n)
    for ke, berkas in enumerate(sesi["berkas"], start=1):
        sesi["tahap"] = f"Memperkecil berkas {ke} dari {n}"
        layanan.simpan_sesi(instance, token, sesi)
        sumber = layanan.jalur_sumber(instance, token, berkas)
        sementara = folder / "hasil" / f".{berkas['id']}.sementara"
        try:
            hasil = pengecil.perkecil(sumber, berkas["jenis"], sementara, pengaturan)
            if hasil.status in ("diperkecil", "optimal", "target"):
                sudah = [p.name for p in (folder / "hasil").iterdir()]
                nama = layanan.nama_hasil(berkas["nama"], hasil.ekstensi, sudah)
                sementara.replace(folder / "hasil" / nama)
                berkas.update(nama_hasil=nama, ukuran_hasil=hasil.ukuran)
            berkas["status"] = hasil.status
            berkas["keterangan"] = " ".join([hasil.keterangan, *hasil.catatan]).strip()
        except Exception:      # satu berkas gagal tidak menghentikan yang lain
            berkas.update(status="gagal", keterangan="Berkas tidak dapat diproses.")
        finally:
            sementara.unlink(missing_ok=True)
            if sumber is not None:
                Path(sumber).unlink(missing_ok=True)      # unggahan tidak diperlukan lagi
        sesi["progres"] = ke
    sesi.update(status="selesai", tahap="Selesai")
    layanan.simpan_sesi(instance, token, sesi)


def pesan_selesai(sesi):
    """(pesan, jenis) notifikasi untuk sesi yang sudah selesai."""
    if sesi["status"] == "gagal":
        return sesi.get("tahap") or "Proses gagal.", "galat"
    jumlah, asli, hasil = layanan.ringkasan(sesi)
    if not jumlah:
        return "Tidak ada berkas yang berhasil diperkecil.", "galat"
    return f"{jumlah} berkas selesai: {ukuran_teks(asli)} → {ukuran_teks(hasil)}.", "sukses"
