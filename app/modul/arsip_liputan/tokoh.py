"""Daftar tokoh terdaftar (Arsip Lembur): sumber saran untuk isian Tokoh di formulir kegiatan.

Kolom liputan.tokoh TETAP teks biasa (bukan relasi ke tabel ini). Tabel `tokoh` hanya daftar nama yang disarankan:
  - nama unik tanpa memandang huruf besar-kecil (COLLATE NOCASE);
  - jumlah_pakai = jumlah kegiatan yang tokohnya cocok dengan nama ini (dihitung ulang setiap kegiatan disimpan/dihapus);
  - terakhir_dipakai = waktu terakhir kegiatan dengan tokoh ini disimpan.
"Cocok" memakai BENTUK NORMAL: huruf kecil, tanpa spasi dan titik ("Pj. Wali" == "pj wali" == "PJ.WALI").
Logika yang sama (normal, mirip) ada di app.js bagian 22 untuk saran di browser.
"""
import re

from ... import akses
from ...db import ambil_db
from ...nama import nama_rapi

SEBUTAN_MAKS = 200                   # "Sebutan di SPT" (Buat SPT), mis. "Wakil Walikota Medan"
NAMA_MAKS = 120                      # sama dengan batas isian Tokoh di formulir kegiatan
PENGATURAN_SUDAH_DIISI = "tokoh_awal"   # tanda di tabel pengaturan: daftar awal sudah diisi dari liputan.tokoh


class GalatTokoh(ValueError):
    """Isian tidak valid; pesannya ditampilkan ke pengguna."""


def rapikan_nama(teks):
    """Spasi ganda/tepi dirapikan, maks. NAMA_MAKS karakter; HURUF BESAR SEMUA -> Kapital Di Awal (app/nama.py)."""
    return nama_rapi(re.sub(r"\s+", " ", str(teks or "")).strip()[:NAMA_MAKS])


def normal(teks):
    """Bentuk pembanding: huruf kecil, tanpa spasi (termasuk NBSP) dan titik."""
    return re.sub(r"[\s.]+", "", str(teks or "")).lower()


def jarak_edit(a, b):
    """Jarak Levenshtein (sisip/hapus/ganti satu huruf = 1)."""
    if len(a) < len(b):
        a, b = b, a
    sebelum = list(range(len(b) + 1))
    for i, ha in enumerate(a, 1):
        kini = [i]
        for j, hb in enumerate(b, 1):
            kini.append(min(sebelum[j] + 1, kini[j - 1] + 1, sebelum[j - 1] + (ha != hb)))
        sebelum = kini
    return sebelum[-1]


def batas_mirip(n):
    """Selisih huruf maksimum agar dianggap mirip (n = panjang nama yang LEBIH PENDEK): maks. 2; nama pendek
    (< 6 huruf) hanya 1 agar nama pendek yang berbeda (mis. "Wali" & "Wakil") tidak dianggap salah ketik."""
    return 2 if n >= 6 else 1


def mirip(nama, daftar):
    """Entri `daftar` (dict berisi "nama"; sudah urut paling sering dipakai) yang paling mirip dengan `nama`
    tetapi tidak sama persis (bentuk normal), atau None."""
    n = normal(nama)
    if len(n) < 3:
        return None
    terbaik, jarak_terbaik = None, 3
    for entri in daftar:
        m = normal(entri["nama"])
        if m == n or abs(len(m) - len(n)) >= jarak_terbaik:
            continue
        jarak = jarak_edit(n, m)
        if jarak <= batas_mirip(min(len(n), len(m))) and jarak < jarak_terbaik:
            terbaik, jarak_terbaik = entri, jarak
    return terbaik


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


def data_untuk_pengaturan():
    """Entri urut abjad + entri lain yang kemungkinan kembar (untuk "Gabungkan")."""
    semua = [dict(b) for b in daftar("pakai")]
    for entri in semua:
        lain = [e for e in semua if e["id"] != entri["id"]]
        kembar = mirip(entri["nama"], lain)
        entri["kembar"] = kembar["id"] if kembar else None
        entri["kembar_nama"] = kembar["nama"] if kembar else ""
    return sorted(semua, key=lambda e: e["nama"].lower())


def ambil(tokoh_id):
    return ambil_db().execute("SELECT * FROM tokoh WHERE id = ?", (tokoh_id,)).fetchone()


# ---------- Ubah dari Pengaturan ----------
def _id_kegiatan(db, nama, kecuali_tulisan=None):
    """Id kegiatan bertokoh `nama` (bentuk normal). kecuali_tulisan: lewati yang penulisannya sudah persis itu."""
    n = normal(nama)
    return [b[0] for b in db.execute("SELECT id, tokoh FROM liputan WHERE trim(tokoh) <> ''").fetchall()
            if normal(b[1]) == n and b[1] != kecuali_tulisan]


def _ganti_di_kegiatan(db, ids, nama_baru):
    """Tokoh kegiatan diganti; diubah diperbarui agar Word lama ditandai perlu dibuat ulang (nama berkasnya memuat tokoh)."""
    oleh = akses.pengubah()
    db.executemany("UPDATE liputan SET tokoh = ?, diubah = datetime('now', 'localtime'), diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?",
                   [(nama_baru, oleh, i) for i in ids])


def tambah(nama):
    db = ambil_db()
    nama = rapikan_nama(nama)
    if not nama:
        raise GalatTokoh("Isi nama tokoh.")
    ada = _cari_normal(db, nama)
    if ada:
        raise GalatTokoh(f"“{ada['nama']}” sudah ada di daftar.")
    db.execute("INSERT INTO tokoh (nama) VALUES (?)", (nama,))
    hitung_ulang(db)
    db.commit()
    return nama


def jumlah_kegiatan(nama):
    return len(_id_kegiatan(ambil_db(), nama))


def ubah_nama(tokoh_id, nama_baru, perbarui_kegiatan, sebutan=None):
    """Ganti penulisan nama. perbarui_kegiatan=True: kegiatan bertokoh nama lama ikut diganti. Mengembalikan jumlah
    kegiatan yang diganti. Nama yang sudah dipakai entri lain ditolak (gunakan Gabungkan).
    sebutan (bila tidak None) = "Sebutan di SPT" baru (kosong = memakai nama)."""
    db = ambil_db()
    entri = ambil(tokoh_id)
    if entri is None:
        raise GalatTokoh("Tokoh tidak ditemukan.")
    nama_baru = rapikan_nama(nama_baru)
    if not nama_baru:
        raise GalatTokoh("Isi nama tokoh.")
    lain = _cari_normal(db, nama_baru)
    if lain is not None and lain["id"] != tokoh_id:
        raise GalatTokoh(f"“{lain['nama']}” sudah ada di daftar. Gunakan Gabungkan untuk menyatukan keduanya.")
    ids = _id_kegiatan(db, entri["nama"], kecuali_tulisan=nama_baru) if perbarui_kegiatan else []
    db.execute("UPDATE tokoh SET nama = ? WHERE id = ?", (nama_baru, tokoh_id))
    if sebutan is not None:
        db.execute("UPDATE tokoh SET sebutan = ? WHERE id = ?", (rapikan_sebutan(sebutan), tokoh_id))
    _ganti_di_kegiatan(db, ids, nama_baru)
    hitung_ulang(db)
    db.commit()
    return len(ids)


def gabungkan(asal_id, tujuan_id):
    """Entri asal dihapus dan kegiatan bertokoh nama asal diganti ke nama tujuan. Mengembalikan (asal, tujuan, n)."""
    db = ambil_db()
    asal, tujuan = ambil(asal_id), ambil(tujuan_id)
    if asal is None or tujuan is None or asal_id == tujuan_id:
        raise GalatTokoh("Pilih tokoh lain sebagai tujuan penggabungan.")
    ids = _id_kegiatan(db, asal["nama"])
    _ganti_di_kegiatan(db, ids, tujuan["nama"])
    db.execute("UPDATE tokoh SET terakhir_dipakai = MAX(COALESCE(terakhir_dipakai, ''), COALESCE(?, '')) WHERE id = ?",
               (asal["terakhir_dipakai"], tujuan_id))
    db.execute("UPDATE tokoh SET terakhir_dipakai = NULL WHERE id = ? AND terakhir_dipakai = ''", (tujuan_id,))
    # Sebutan di SPT: tujuan tanpa sebutan mewarisi sebutan asal
    db.execute("UPDATE tokoh SET sebutan = ? WHERE id = ? AND trim(sebutan) = ''", (asal["sebutan"], tujuan_id))
    db.execute("DELETE FROM tokoh WHERE id = ?", (asal_id,))
    hitung_ulang(db)
    db.commit()
    return asal["nama"], tujuan["nama"], len(ids)


def hapus(tokoh_id):
    """Hapus dari daftar saja; kegiatan tidak berubah. Mengembalikan nama, atau None."""
    db = ambil_db()
    entri = ambil(tokoh_id)
    if entri is None:
        return None
    db.execute("DELETE FROM tokoh WHERE id = ?", (tokoh_id,))
    db.commit()
    return entri["nama"]
