"""Memasukkan hasil urai ke Arsip Lembur di thread latar, lalu membuat ulang Word-nya dengan format seragam.

Tiap berkas terpilih -> SATU kegiatan baru (layanan Arsip Lembur yang sama dengan formulir: folder per bulan, foto
diolah olah_foto, tokoh dicatat) -> Word dibuat bila butir wajib lengkap. Satu berkas gagal tidak menghentikan yang lain.
"""
import shutil
import threading

from ... import akses, log_proses
from ...db import ambil_db
from ..arsip_liputan import layanan as layanan_arsip, tokoh as daftar_tokoh
from ..arsip_liputan.foto import GalatFoto
from ..arsip_liputan.kelengkapan import daftar_kelengkapan, wajib_belum
from . import layanan

ID_MODUL = "seragamkan_berkas"


def cari_duplikat(judul, tanggal="", kegiatan=""):
    """Kegiatan Arsip Lembur yang judulnya sama, ATAU tanggal + nama kegiatannya sama (abaikan huruf besar-kecil &
    spasi tepi), atau None."""
    syarat, p_tim = akses.syarat_tim("tim", "arsip_liputan")      # hanya arsip yang terlihat (tim sendiri)
    baris = ambil_db().execute(
        f"SELECT id, judul, tanggal FROM liputan WHERE {syarat} AND (lower(trim(judul)) = lower(trim(?)) "
        "OR (tanggal = ? AND ? <> '' AND lower(trim(kegiatan)) = lower(trim(?)))) ORDER BY id LIMIT 1",
        (*p_tim, judul or "", tanggal or "", (kegiatan or "").strip(), kegiatan or "")).fetchone()
    return dict(baris) if baris else None


def tandai_duplikat(sesi):
    """Isi kolom duplikat; berkas yang sudah ada di arsip tidak dicentang secara bawaan."""
    for b in sesi["berkas"]:
        b["duplikat"] = cari_duplikat(b["judul"], b["tanggal"], b["kegiatan"])
        if b["duplikat"]:
            b["pilih"] = False


def jalankan_latar(app, token, pengguna_id):
    """`app` = objek Flask asli (current_app._get_current_object())."""
    threading.Thread(target=_kerjakan, name=f"seragamkan-{token[:8]}", daemon=True,
                     args=(app, token, pengguna_id)).start()


def _kerjakan(app, token, pengguna_id):
    with app.app_context():
        instance = app.instance_path
        sesi = layanan.baca_sesi(instance, token, pengguna_id)
        if sesi is None:
            return
        try:
            masukkan(sesi, lambda: layanan.simpan_sesi(instance, token, sesi), instance, token, pengguna_id)
        except Exception as e:   # jaring pengaman: halaman tidak boleh menunggu selamanya
            sesi.update(status="gagal", tahap="Galat tak terduga. Periksa Arsip Lembur.")
            layanan.simpan_sesi(instance, token, sesi)
            log_proses.catat(ID_MODUL, "Seragamkan berkas", status="gagal", detail=f"Galat tak terduga: {e}"[:500],
                             pengguna_id=pengguna_id)
            return
        berhasil, sebagian, gagal = hitung(sesi)
        detail = f"{berhasil + sebagian} dari {sesi['total']} berkas masuk Arsip Lembur"
        if sebagian:
            detail += f", {sebagian} tanpa Word"
        if gagal:
            detail += f", {gagal} gagal"
        log_proses.catat(ID_MODUL, "Seragamkan berkas", status="sukses" if berhasil + sebagian else "gagal",
                         detail=detail, pengguna_id=pengguna_id)
        # Foto sementara tidak diperlukan lagi (sudah disalin ke folder kegiatan)
        folder = layanan.folder_sesi(instance, token)
        if folder is not None:
            shutil.rmtree(folder / "foto", ignore_errors=True)


def masukkan(sesi, simpan, instance, token, pengguna_id):
    """Proses berkas yang dipilih berurutan; `simpan()` dipanggil setelah tiap langkah (progres)."""
    terpilih = [b for b in sesi["berkas"] if b.get("pilih")]
    n = len(terpilih)
    for ke, b in enumerate(terpilih, start=1):
        sesi["tahap"] = f"Memasukkan berkas {ke} dari {n}"
        simpan()
        b["hasil"] = _satu(b, sesi, instance, token, pengguna_id)
        sesi["progres"] = ke
    sesi.update(status="selesai", tahap="Selesai")
    simpan()


def _satu(b, sesi, instance, token, pengguna_id):
    data = {"tanggal": b["tanggal"], "tokoh": daftar_tokoh.penulisan_terdaftar(b["tokoh"]),
            "kegiatan": b["kegiatan"], "judul": b["judul"], "isi": b["isi"], "spt_id": None,
            "foto_per_lembar": 3, "status": sesi.get("status_kegiatan", "final"), "tautan_sumber": ""}
    try:
        liputan_id = layanan_arsip.simpan(None, data, pengguna_id)
    except Exception as e:
        return {"status": "gagal", "liputan_id": None, "keterangan": f"Kegiatan gagal disimpan: {e}"[:200]}
    if data["tokoh"]:
        daftar_tokoh.catat_pakai(data["tokoh"], tambah=True)
    catatan, foto_gagal = [], 0
    for n, f in enumerate(b["foto"]):
        jalur = layanan.jalur_foto(instance, token, sesi, b["id"], n)
        try:
            if jalur is None:
                raise GalatFoto("berkas sementara hilang")
            layanan_arsip.tambah_foto(liputan_id, jalur.read_bytes(), f["nama"])
        except (GalatFoto, OSError):
            foto_gagal += 1
            continue
        if f.get("keterangan"):
            baru = layanan_arsip.daftar_foto(liputan_id)[-1]
            layanan_arsip.perbarui_foto(liputan_id, baru["id"], f["keterangan"], "", False)
    if foto_gagal:
        catatan.append(f"{foto_gagal} foto tidak dapat dibaca")
    liputan = layanan_arsip.ambil(liputan_id)
    kurang = wajib_belum(daftar_kelengkapan(dict(liputan), layanan_arsip.daftar_foto(liputan_id)))
    if kurang:
        catatan.insert(0, f"Word belum dibuat — belum lengkap: {', '.join(kurang).lower()}")
        return {"status": "sebagian", "liputan_id": liputan_id, "keterangan": "; ".join(catatan) + "."}
    try:
        jalur_word, _ = layanan_arsip.ekspor(liputan)
    except Exception as e:
        catatan.insert(0, f"Word gagal dibuat: {e}"[:200])
        return {"status": "sebagian", "liputan_id": liputan_id, "keterangan": "; ".join(catatan) + "."}
    return {"status": "berhasil", "liputan_id": liputan_id,
            "keterangan": jalur_word.name + (f" ({'; '.join(catatan)})" if catatan else "")}


def hitung(sesi):
    """(berhasil, sebagian, gagal) dari berkas yang diproses."""
    status = [b["hasil"]["status"] for b in sesi["berkas"] if b.get("hasil")]
    return status.count("berhasil"), status.count("sebagian"), status.count("gagal")


def pesan_selesai(sesi):
    if sesi["status"] == "gagal":
        return sesi.get("tahap") or "Proses gagal.", "galat"
    berhasil, sebagian, gagal = hitung(sesi)
    pesan = f"{berhasil + sebagian} berkas masuk Arsip Lembur"
    if sebagian:
        pesan += f" ({sebagian} tanpa Word)"
    if gagal:
        pesan += f", {gagal} gagal"
    jenis = "sukses" if berhasil and not (sebagian or gagal) else ("info" if berhasil + sebagian else "galat")
    return pesan + ".", jenis
