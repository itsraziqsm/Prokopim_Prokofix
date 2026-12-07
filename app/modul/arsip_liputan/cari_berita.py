"""Cari berita (Arsip Lembur): sumber pencarian & akun Instagram Prokopim.

Tombol "Cari berita" di formulir kegiatan membuka beberapa tab browser berisi pencarian. URL dibentuk DI BROWSER
(app.js bagian 21, fungsi murni bentukUrlCari) dari templat di tabel sumber_cari; server tidak mengakses jaringan.

    periksa_nama() / periksa_templat()  validasi isian sumber (murni, tanpa Flask) -> GalatSumber
    normalkan_akun_ig()                 "@akun", "instagram.com/akun/?hl=id" -> "akun"
    normalkan_penanda()                 "Kata penanda sumber" (bawaan "prokopim", boleh kosong)
    isi_awal()                          data awal, diisi SEKALI (tanda di tabel pengaturan) + migrasi versi pertama
    daftar_sumber(), tambah/ubah/atur_aktif/geser/hapus_sumber(), akun_ig(), simpan_akun_ig(), penanda_sumber(),
    simpan_penanda_sumber()

Pola kata kunci yang terbukti berhasil: pendek, tanggal sebagai teks, ada kata penanda sumber, tanpa judul berita
(judul panjang gagal), mis. "wakil wali raker pan 29/11/2026 prokopim".
"""
import re

from ...db import ambil_db, ambil_pengaturan, simpan_pengaturan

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
PENANDA_MAKS = 40
NAMA_MAKS = 80
TEMPLAT_MAKS = 1000
SUMBER_MAKS = 50

PENGATURAN_AKUN_IG = "akun_ig_prokopim"
PENGATURAN_PENANDA = "penanda_sumber"
PENGATURAN_SUDAH_DIISI = "sumber_cari_awal_3"    # ada = data awal versi ini pernah diisi (tidak diisi ulang)
PENGATURAN_VERSI_2 = "sumber_cari_awal_2"        # tanda versi ke-2 (4 sumber, semua dicentang; hanya untuk migrasi)
PENGATURAN_LAMA = "sumber_cari_awal"             # tanda versi pertama ({tbs}; hanya untuk migrasi)


class GalatSumber(ValueError):
    """Isian sumber/akun tidak valid; pesan aman untuk ditampilkan."""


# ---------- Validasi (murni) ----------
def periksa_nama(nama):
    nama = " ".join((nama or "").split())
    if not nama:
        raise GalatSumber("Isi nama sumber.")
    if len(nama) > NAMA_MAKS:
        raise GalatSumber(f"Nama sumber maksimal {NAMA_MAKS} karakter.")
    return nama


def periksa_templat(templat):
    """Templat URL yang sudah dirapikan, atau GalatSumber.
    Syarat: diawali http:// atau https:// dengan nama situs tertulis (bukan penanda), tanpa spasi, dan kurung
    kurawal hanya untuk penanda yang dikenal (PENANDA)."""
    templat = (templat or "").strip()
    if not templat:
        raise GalatSumber("Isi templat URL.")
    if len(templat) > TEMPLAT_MAKS:
        raise GalatSumber(f"Templat URL maksimal {TEMPLAT_MAKS} karakter.")
    if not re.match(r"https?://[^\s/?#{}]+", templat, re.I):
        raise GalatSumber("Templat URL harus diawali http:// atau https:// lalu nama situs.")
    if re.search(r"\s", templat):
        raise GalatSumber("Templat URL tidak boleh berisi spasi. Gunakan + atau %20.")
    for nama in re.findall(r"\{([^{}]*)\}", templat):
        if nama not in PENANDA:
            raise GalatSumber(f"Penanda {{{nama}}} tidak dikenal.")
    if re.search(r"[{}]", re.sub(r"\{(?:" + "|".join(PENANDA) + r")\}", "", templat)):
        raise GalatSumber("Kurung kurawal { } hanya untuk penanda.")
    return templat


def pakai_akun_ig(templat):
    return "{akun_ig}" in (templat or "")


def normalkan_akun_ig(teks):
    """'@prokopim', 'https://www.instagram.com/prokopim/?hl=id', 'instagram.com/prokopim' -> 'prokopim'.
    Kosong = akun dihapus. GalatSumber bila bukan nama akun Instagram yang sah."""
    teks = (teks or "").strip()
    if not teks:
        return ""
    cocok = re.match(r"^(?:https?://)?(?:www\.|m\.)?instagram\.com/+([^/?#\s]+)", teks, re.I)
    if cocok:
        teks = cocok.group(1)
    teks = teks.strip().lstrip("@").strip("/")
    if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", teks):
        raise GalatSumber("Akun Instagram hanya berisi huruf, angka, titik, dan garis bawah (maks. 30), "
                          "mis. @akun atau tautan profilnya.")
    return teks.lower()


def normalkan_penanda(teks):
    """Kata penanda sumber (mis. "prokopim"): spasi dirapikan; kosong = tanpa penanda."""
    teks = " ".join((teks or "").split())
    if len(teks) > PENANDA_MAKS:
        raise GalatSumber(f"Kata penanda maksimal {PENANDA_MAKS} karakter.")
    if re.search(r"[{}]", teks):
        raise GalatSumber("Kata penanda tidak boleh berisi kurung kurawal.")
    return teks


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


def ambil_sumber(sumber_id):
    return ambil_db().execute("SELECT * FROM sumber_cari WHERE id = ?", (sumber_id,)).fetchone()


def tambah_sumber(nama, templat, centang=False):
    """Validasi lalu simpan di urutan paling bawah. centang = dicentang bawaan di formulir kegiatan.
    Mengembalikan id; GalatSumber bila tidak valid."""
    nama, templat = periksa_nama(nama), periksa_templat(templat)
    db = ambil_db()
    if db.execute("SELECT COUNT(*) FROM sumber_cari").fetchone()[0] >= SUMBER_MAKS:
        raise GalatSumber(f"Maksimal {SUMBER_MAKS} sumber.")
    urutan = db.execute("SELECT COALESCE(MAX(urutan), 0) + 1 FROM sumber_cari").fetchone()[0]
    cur = db.execute("INSERT INTO sumber_cari (nama, templat, aktif, urutan, centang_bawaan) VALUES (?, ?, 1, ?, ?)",
                     (nama, templat, urutan, 1 if centang else 0))
    db.commit()
    return cur.lastrowid


def ubah_sumber(sumber_id, nama, templat, centang=False):
    nama, templat = periksa_nama(nama), periksa_templat(templat)
    db = ambil_db()
    db.execute("UPDATE sumber_cari SET nama = ?, templat = ?, centang_bawaan = ? WHERE id = ?",
               (nama, templat, 1 if centang else 0, sumber_id))
    db.commit()


def atur_aktif(sumber_id, aktif):
    db = ambil_db()
    db.execute("UPDATE sumber_cari SET aktif = ? WHERE id = ?", (1 if aktif else 0, sumber_id))
    db.commit()


def geser_sumber(sumber_id, arah):
    """Tukar urutan dengan tetangganya ('naik' / 'turun'); urutan dirapikan jadi 1..n."""
    ids = [b["id"] for b in daftar_sumber()]
    if sumber_id not in ids:
        return False
    i = ids.index(sumber_id)
    j = i - 1 if arah == "naik" else i + 1
    if not 0 <= j < len(ids):
        return False
    ids[i], ids[j] = ids[j], ids[i]
    db = ambil_db()
    db.executemany("UPDATE sumber_cari SET urutan = ? WHERE id = ?", [(n, sid) for n, sid in enumerate(ids, 1)])
    db.commit()
    return True


def hapus_sumber(sumber_id):
    db = ambil_db()
    db.execute("DELETE FROM sumber_cari WHERE id = ?", (sumber_id,))
    db.commit()


def akun_ig():
    return ambil_pengaturan(PENGATURAN_AKUN_IG, "")


def simpan_akun_ig(teks):
    """Normalisasi lalu simpan; mengembalikan nama akun ('' = dihapus). GalatSumber bila tidak valid."""
    akun = normalkan_akun_ig(teks)
    simpan_pengaturan(PENGATURAN_AKUN_IG, akun)
    return akun


def penanda_sumber():
    return ambil_pengaturan(PENGATURAN_PENANDA, PENANDA_BAWAAN)


def simpan_penanda_sumber(teks):
    """Normalisasi lalu simpan; mengembalikan kata penanda ('' = tanpa penanda). GalatSumber bila tidak valid."""
    penanda = normalkan_penanda(teks)
    simpan_pengaturan(PENGATURAN_PENANDA, penanda)
    return penanda


def data_untuk_formulir():
    """Sumber AKTIF untuk panel Cari berita (dikirim ke halaman sebagai JSON di atribut data-)."""
    akun = akun_ig()
    return [{"id": s["id"], "nama": s["nama"], "templat": s["templat"], "centang": bool(s["centang_bawaan"]),
             "butuh_akun": pakai_akun_ig(s["templat"]), "bisa": bool(akun) or not pakai_akun_ig(s["templat"])}
            for s in daftar_sumber(hanya_aktif=True)], akun
