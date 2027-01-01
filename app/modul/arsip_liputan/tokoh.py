"""Daftar tokoh terdaftar (Arsip Lembur): sumber saran untuk isian Tokoh di formulir kegiatan.

Kolom liputan.tokoh TETAP teks biasa (bukan relasi ke tabel ini). Tabel `tokoh` hanya daftar nama yang disarankan:
  - nama unik tanpa memandang huruf besar-kecil (COLLATE NOCASE);
  - jumlah_pakai = jumlah kegiatan yang tokohnya cocok dengan nama ini (dihitung ulang setiap kegiatan disimpan/dihapus);
  - terakhir_dipakai = waktu terakhir kegiatan dengan tokoh ini disimpan.
"Cocok" memakai BENTUK NORMAL: huruf kecil, tanpa spasi dan titik ("Pj. Wali" == "pj wali" == "PJ.WALI").
normal() juga ada di app.js bagian 22 (saran di browser) dan inti/nama.go (Pengaturan > Daftar tokoh, di sana juga pencarian nama yang mirip).
"""
import re

from ... import akses
from ...db import ambil_db
from ...nama import nama_rapi

SEBUTAN_MAKS = 200                   # "Sebutan di SPT" (Buat SPT), mis. "Wakil Walikota Medan"
NAMA_MAKS = 120                      # sama dengan batas isian Tokoh di formulir kegiatan
PENGATURAN_SUDAH_DIISI = "tokoh_awal"   # tanda di tabel pengaturan: daftar awal sudah diisi dari liputan.tokoh


def rapikan_nama(teks):
    """Spasi ganda/tepi dirapikan, maks. NAMA_MAKS karakter; HURUF BESAR SEMUA -> Kapital Di Awal (app/nama.py)."""
    return nama_rapi(re.sub(r"\s+", " ", str(teks or "")).strip()[:NAMA_MAKS])


def normal(teks):
    """Bentuk pembanding: huruf kecil, tanpa spasi (termasuk NBSP) dan titik."""
    return re.sub(r"[\s.]+", "", str(teks or "")).lower()


# ---------- Data awal & hitungan ----------
def isi_awal(db=None):
    """Isi daftar dari nilai berbeda liputan.tokoh SATU KALI (tanda PENGATURAN_SUDAH_DIISI). Idempoten: dijalankan
    setiap aplikasi dinyalakan, tetapi entri yang sengaja dihapus pengguna tidak dimunculkan lagi. Setelah memulihkan
    cadangan versi lama (belum punya tabel tokoh & tandanya) daftar diisi ulang dari data cadangan itu.
    Nama yang sama dalam bentuk normal digabung; penulisan yang paling sering dipakai yang didaftarkan."""
    db = db or ambil_db()
    if db.execute("SELECT 1 FROM pengaturan WHERE nama = ?", (PENGATURAN_SUDAH_DIISI,)).fetchone():
        return False
    kelompok = {}   # normal -> {penulisan: [jumlah, terakhir]}
    for baris in db.execute("SELECT tokoh, diubah FROM liputan"):
        nama = rapikan_nama(baris[0])
        if not nama:
            continue
        tulis = kelompok.setdefault(normal(nama), {}).setdefault(nama, [0, ""])
        tulis[0] += 1
        tulis[1] = max(tulis[1], baris[1] or "")
    for varian in kelompok.values():
        nama = max(varian, key=lambda tulis: varian[tulis])   # paling sering, lalu paling baru
        terakhir = max(v[1] for v in varian.values()) or None
        if not _cari_normal(db, nama):
            db.execute("INSERT OR IGNORE INTO tokoh (nama, terakhir_dipakai) VALUES (?, ?)", (nama, terakhir))
    hitung_ulang(db)
    db.execute("INSERT OR REPLACE INTO pengaturan (nama, nilai) VALUES (?, '1')", (PENGATURAN_SUDAH_DIISI,))
    db.commit()
    return True


def rapikan_tersimpan(db=None):
    """Data lama yang tersimpan HURUF BESAR SEMUA (daftar tokoh, sebutan, liputan.tokoh) ditulis ulang dengan
    rapikan_nama(). Idempoten & murah (dijalankan setiap aplikasi dinyalakan; juga merapikan cadangan lama yang
    dipulihkan). Kegiatan yang tokohnya berubah ditandai diubah (nama berkas Word memuat tokoh). Mengembalikan
    jumlah kegiatan yang diperbarui."""
    db = db or ambil_db()
    for tid, nama, sebutan in db.execute("SELECT id, nama, sebutan FROM tokoh").fetchall():
        baru, sebutan_baru = rapikan_nama(nama), rapikan_sebutan(sebutan) if sebutan else sebutan
        if baru and (baru, sebutan_baru) != (nama, sebutan):
            db.execute("UPDATE tokoh SET nama = ?, sebutan = ? WHERE id = ?", (baru, sebutan_baru, tid))
    ubah = [(rapikan_nama(t), i) for i, t in db.execute("SELECT id, tokoh FROM liputan WHERE trim(tokoh) <> ''")
            if rapikan_nama(t) != t and rapikan_nama(t) != re.sub(r"\s+", " ", t).strip()]
    for baru, i in ubah:
        _ganti_di_kegiatan(db, [i], baru)
    db.commit()
    return len(ubah)


def hitung_ulang(db=None):
    """jumlah_pakai semua entri = jumlah kegiatan yang tokohnya cocok (bentuk normal). Tidak commit."""
    db = db or ambil_db()
    jumlah = {}
    for (nama,) in db.execute("SELECT tokoh FROM liputan WHERE trim(tokoh) <> ''"):
        jumlah[normal(nama)] = jumlah.get(normal(nama), 0) + 1
    db.executemany("UPDATE tokoh SET jumlah_pakai = ? WHERE id = ?",
                   [(jumlah.get(normal(b[1]), 0), b[0]) for b in db.execute("SELECT id, nama FROM tokoh").fetchall()])


def _cari_normal(db, nama):
    n = normal(nama)
    if not n:
        return None
    for baris in db.execute("SELECT id, nama, jumlah_pakai, terakhir_dipakai, sebutan FROM tokoh").fetchall():
        if normal(baris[1]) == n:
            return dict(zip(("id", "nama", "jumlah_pakai", "terakhir_dipakai", "sebutan"), baris))
    return None


def cari_terdaftar(nama):
    """Entri yang cocok dengan `nama` (bentuk normal), atau None."""
    return _cari_normal(ambil_db(), nama)


def penulisan_terdaftar(nama):
    """Nama kegiatan yang akan disimpan: bila cocok dengan entri terdaftar, pakai penulisan terdaftar."""
    entri = cari_terdaftar(nama)
    return entri["nama"] if entri else rapikan_nama(nama)


def sebutan_untuk(nama):
    """Teks tokoh yang dicetak di SPT (Buat SPT): "Sebutan di SPT" entri terdaftar, atau nama itu sendiri."""
    entri = cari_terdaftar(nama)
    if entri and (entri.get("sebutan") or "").strip():
        return rapikan_sebutan(entri["sebutan"])
    return entri["nama"] if entri else rapikan_nama(nama)


def rapikan_sebutan(teks):
    return nama_rapi(re.sub(r"\s+", " ", str(teks or "")).strip()[:SEBUTAN_MAKS])


def catat_pakai(nama, tambah=False):
    """Dipanggil SETELAH kegiatan disimpan. tambah=True (pengguna memilih "Tambah ke daftar") mendaftarkan nama yang
    belum ada. terakhir_dipakai entri ini = sekarang; jumlah_pakai semua entri dihitung ulang."""
    db = ambil_db()
    nama = rapikan_nama(nama)
    if nama:
        entri = _cari_normal(db, nama)
        if entri is None and tambah:
            db.execute("INSERT OR IGNORE INTO tokoh (nama) VALUES (?)", (nama,))
            entri = _cari_normal(db, nama)
        if entri is not None:
            db.execute("UPDATE tokoh SET terakhir_dipakai = datetime('now', 'localtime') WHERE id = ?", (entri["id"],))
    hitung_ulang(db)
    db.commit()


def segarkan_hitungan():
    """Setelah kegiatan dihapus."""
    db = ambil_db()
    hitung_ulang(db)
    db.commit()


# ---------- Daftar ----------
def daftar(urut="pakai"):
    """urut "pakai": paling sering dipakai lalu terbaru (urutan saran); "nama": abjad (Pengaturan, filter arsip)."""
    sql = ("ORDER BY jumlah_pakai DESC, COALESCE(terakhir_dipakai, '') DESC, nama COLLATE NOCASE"
           if urut == "pakai" else "ORDER BY nama COLLATE NOCASE")
    return ambil_db().execute("SELECT * FROM tokoh " + sql).fetchall()


def data_untuk_formulir():
    """[{nama, jumlah, sebutan}] urut saran terbaik, untuk combobox Tokoh (JSON di atribut data-)."""
    return [{"nama": b["nama"], "jumlah": b["jumlah_pakai"], "sebutan": b["sebutan"]} for b in daftar()]


# ---------- Ubah dari Pengaturan ----------
def _ganti_di_kegiatan(db, ids, nama_baru):
    """Tokoh kegiatan diganti; diubah diperbarui agar Word lama ditandai perlu dibuat ulang (nama berkasnya memuat tokoh)."""
    oleh = akses.pengubah()
    db.executemany("UPDATE liputan SET tokoh = ?, diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?",
                   [(nama_baru, oleh, i) for i in ids])
