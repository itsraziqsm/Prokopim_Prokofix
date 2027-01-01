"""Cari berita (Arsip Lembur): sumber pencarian & akun Instagram Prokopim.

Tombol "Cari berita" di formulir kegiatan membuka beberapa tab browser berisi pencarian. URL dibentuk DI BROWSER
(app.js bagian 21, fungsi murni bentukUrlCari) dari templat di tabel sumber_cari; server tidak mengakses jaringan.

    isi_awal()                                 data awal, diisi SEKALI (tanda di tabel pengaturan) + migrasi versi pertama
    daftar_sumber(), akun_ig(), penanda_sumber()  dibaca formulir kegiatan
Sumber, akun, dan kata penanda diperiksa & disimpan program inti Go (Pengaturan, inti/atur.go dan nama.go).

Pola kata kunci yang terbukti berhasil: pendek, tanggal sebagai teks, ada kata penanda sumber, tanpa judul berita
(judul panjang gagal), mis. "wakil wali raker pan 29/11/2026 prokopim".
"""
import re

from ...db import ambil_db, ambil_pengaturan

# Penanda yang boleh dipakai di templat URL; nilainya dibentuk & di-URL-encode di browser (app.js: nilaiCari).
#   {tanggal_dmy} = 29/11/2026, {tanggal} = 29 November 2026, {tanggal_iso} = 2026-11-29,
#   {penanda} = Kata penanda sumber (Pengaturan), {akun_ig} = Akun Instagram Prokopim.
PENANDA = ("kata_kunci", "tokoh", "kegiatan", "judul", "tanggal_dmy", "tanggal", "tanggal_iso", "penanda", "akun_ig")

# Data awal: (nama, templat, dicentang bawaan di formulir). Instagram Prokopim di urutan teratas; yang dicentang
# bawaan hanya Google Web (sumber lain tetap tampil sebagai chip, tinggal dicentang).
# udm=50 = "AI Mode" Google: ASUMSI, belum diuji di akun pengguna.
GOOGLE_WEB = ("Google Web", "https://www.google.com/search?q={kata_kunci}+{tanggal_dmy}+{penanda}", True)
SUMBER_AWAL = (
    ("Instagram Prokopim (profil)", "https://www.instagram.com/{akun_ig}/", False),
    GOOGLE_WEB,
    ("Google AI (tanggal angka)", "https://www.google.com/search?udm=50&q={kata_kunci}+{tanggal_dmy}+{penanda}", False),
    ("Google AI (tanggal huruf)", "https://www.google.com/search?udm=50&q={kata_kunci}+{tanggal}+{penanda}", False),
    ("Google Gambar", "https://www.google.com/search?q={kata_kunci}+{penanda}&tbm=isch", False),
)

# Data awal VERSI PERTAMA fitur ini (memakai {tbs}). Saat migrasi, sumber yang templatnya persis salah satu dari ini
# diganti SUMBER_AWAL; sumber buatan pengguna dipertahankan ({tbs} dibuang dari templatnya).
TEMPLAT_AWAL_LAMA = (
    "https://www.instagram.com/{akun_ig}/",
    "https://www.google.com/search?q=site%3Ainstagram.com%2F{akun_ig}+{kata_kunci}&{tbs}",
    "https://www.google.com/search?q={kata_kunci}&{tbs}",
    "https://www.google.com/search?q={kata_kunci}&tbm=nws&{tbs}",
    "https://www.google.com/search?q={kata_kunci}&tbm=isch&{tbs}",
)

MAKS_TAB = 6            # tab per klik (URL kembar dihitung sekali)
PENANDA_BAWAAN = "prokopim"
PENGATURAN_AKUN_IG = "akun_ig_prokopim"
PENGATURAN_PENANDA = "penanda_sumber"
PENGATURAN_SUDAH_DIISI = "sumber_cari_awal_3"    # ada = data awal versi ini pernah diisi (tidak diisi ulang)
PENGATURAN_VERSI_2 = "sumber_cari_awal_2"        # tanda versi ke-2 (4 sumber, semua dicentang; hanya untuk migrasi)
PENGATURAN_LAMA = "sumber_cari_awal"             # tanda versi pertama ({tbs}; hanya untuk migrasi)


# ---------- Validasi (murni) ----------
def pakai_akun_ig(templat):
    return "{akun_ig}" in (templat or "")


def buang_tbs(templat):
    """Templat versi pertama: hapus {tbs} beserta '&' di depannya lalu rapikan sisa tanda sambung."""
    templat = re.sub(r"&?\{tbs\}", "", templat)
    return re.sub(r"\?&", "?", re.sub(r"&{2,}", "&", templat)).rstrip("?&")


# ---------- Database ----------
def _sisipkan(db, posisi, nama, templat, centang):
    """Sisipkan sumber di urutan `posisi` (1 = teratas); sumber di bawahnya bergeser."""
    db.execute("UPDATE sumber_cari SET urutan = urutan + 1 WHERE urutan >= ?", (posisi,))
    db.execute("INSERT INTO sumber_cari (nama, templat, aktif, urutan, centang_bawaan) VALUES (?, ?, 1, ?, ?)",
               (nama, templat, posisi, 1 if centang else 0))


def isi_awal(db=None):
    """Isi SUMBER_AWAL satu kali saja (juga setelah memulihkan cadangan lama yang belum punya tabelnya), dan
    migrasikan data versi sebelumnya:
      - versi pertama ({tbs}): sumber bawaan lama dihapus, {tbs} dibuang dari sumber buatan pengguna, SUMBER_AWAL di atas;
      - versi ke-2 (4 sumber, semua dicentang): Google Web disisipkan di urutan ke-2 dan HANYA Google Web yang
        dicentang bawaan; sumber lain (termasuk buatan pengguna) tetap ada, tidak dicentang bawaan.
    Kata penanda sumber diberi nilai bawaan bila belum pernah diatur."""
    db = db or ambil_db()
    ada = lambda nama: db.execute("SELECT 1 FROM pengaturan WHERE nama = ?", (nama,)).fetchone() is not None
    if ada(PENGATURAN_SUDAH_DIISI):
        return False
    if ada(PENGATURAN_VERSI_2):
        if not db.execute("SELECT 1 FROM sumber_cari WHERE templat = ?", (GOOGLE_WEB[1],)).fetchone():
            _sisipkan(db, 2, *GOOGLE_WEB)
        db.execute("UPDATE sumber_cari SET centang_bawaan = CASE WHEN templat = ? THEN 1 ELSE 0 END", (GOOGLE_WEB[1],))
    else:
        db.executemany("DELETE FROM sumber_cari WHERE templat = ?", [(t,) for t in TEMPLAT_AWAL_LAMA])
        for b in db.execute("SELECT id, templat FROM sumber_cari WHERE templat LIKE '%{tbs}%'").fetchall():
            db.execute("UPDATE sumber_cari SET templat = ? WHERE id = ?", (buang_tbs(b[1]), b[0]))
        for sumber in reversed(SUMBER_AWAL):         # disisipkan dari bawah agar urutannya sama dengan SUMBER_AWAL
            _sisipkan(db, 1, *sumber)
    ids = [b[0] for b in db.execute("SELECT id FROM sumber_cari ORDER BY urutan, id")]
    db.executemany("UPDATE sumber_cari SET urutan = ? WHERE id = ?", [(n, i) for n, i in enumerate(ids, 1)])
    db.execute("INSERT OR IGNORE INTO pengaturan (nama, nilai) VALUES (?, ?)", (PENGATURAN_PENANDA, PENANDA_BAWAAN))
    db.executemany("DELETE FROM pengaturan WHERE nama = ?", [(PENGATURAN_LAMA,), (PENGATURAN_VERSI_2,)])
    db.execute("INSERT OR REPLACE INTO pengaturan (nama, nilai) VALUES (?, '1')", (PENGATURAN_SUDAH_DIISI,))
    db.commit()
    return True


def daftar_sumber(hanya_aktif=False):
    sql = "SELECT * FROM sumber_cari" + (" WHERE aktif = 1" if hanya_aktif else "") + " ORDER BY urutan, id"
    return ambil_db().execute(sql).fetchall()


def akun_ig():
    return ambil_pengaturan(PENGATURAN_AKUN_IG, "")


def penanda_sumber():
    return ambil_pengaturan(PENGATURAN_PENANDA, PENANDA_BAWAAN)


def data_untuk_formulir():
    """Sumber AKTIF untuk panel Cari berita (dikirim ke halaman sebagai JSON di atribut data-)."""
    akun = akun_ig()
    return [{"id": s["id"], "nama": s["nama"], "templat": s["templat"], "centang": bool(s["centang_bawaan"]),
             "butuh_akun": pakai_akun_ig(s["templat"]), "bisa": bool(akun) or not pakai_akun_ig(s["templat"])}
            for s in daftar_sumber(hanya_aktif=True)], akun
