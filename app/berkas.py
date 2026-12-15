"""Berkas hasil lintas alat: dipakai Histori berkas (Beranda), halaman Arsip, dan pohon Direktori di sidebar.

Tidak ada tabel baru: semua berkas dibaca dari tabel modul masing-masing lewat SATU kueri UNION ALL.
Setiap baris = satu dokumen hasil (Word dan/atau PDF), dengan tautan unduh & halaman detail milik modulnya
(jadi pemeriksaan hak akses & keamanan jalur tetap di rute modul itu sendiri).

Hak lihat:
  - Arsip Lembur & Materi Podcast = arsip BERSAMA (semua pengguna melihat semua).
  - Buat SPT, Pemecah SPT, Boarding Pass, Gabungkan PDF = HANYA milik pengguna yang masuk.
  - mode "milik" (Histori berkas di Beranda) = hanya berkas yang DIBUAT pengguna ini, di semua alat.
Hasil Perkecil Berkas tidak dimasukkan (sementara, dihapus setelah 24 jam).
"""
import re
from dataclasses import dataclass

from flask import url_for

from .cari import kueri as modul_kueri
from .db import ambil_db
from .modules_registry import cari_modul
from .waktu import BULAN

# Alat yang berkasnya dibagi bersama semua pengguna
ALAT_BERSAMA = ("arsip_liputan", "materi_podcast")

# Urutan alat di pohon Direktori & filter Arsip (id modul registry)
ALAT_BERKAS = ("arsip_liputan", "buat_spt", "pemecah_spt", "materi_podcast", "boarding_pass", "gabung_dokumen")

# Satu SELECT per alat. Kolom seragam: alat, ref (id rekaman untuk rute), grup (id pengelompokan, mis. batch),
# nama (nama berkas tampilan), word/pdf (0/1), waktu (YYYY-MM-DD HH:MM:SS), tanggal (tanggal kegiatan/surat bila ada),
# pengguna_id (pembuat). Semua teks di sini TEPERCAYA (kode), bukan dari pengguna.
_SUMBER = {
    "arsip_liputan": """SELECT 'arsip_liputan' AS alat, l.id AS ref, NULL AS grup, l.berkas_ekspor AS nama,
        1 AS word, 0 AS pdf, COALESCE(l.diekspor, l.diubah) AS waktu, l.tanggal AS tanggal, l.pengguna_id AS pengguna_id
        FROM liputan l WHERE l.berkas_ekspor IS NOT NULL AND l.berkas_ekspor != ''""",
    "materi_podcast": """SELECT 'materi_podcast', m.id, NULL, m.berkas_ekspor, 1, 0, COALESCE(m.diekspor, m.diubah),
        NULL, m.pengguna_id FROM materi_podcast m WHERE m.berkas_ekspor IS NOT NULL AND m.berkas_ekspor != ''""",
    "buat_spt": """SELECT 'buat_spt', sb.id, NULL, COALESCE(s.nama_docx, s.nama_pdf), s.nama_docx IS NOT NULL,
        s.nama_pdf IS NOT NULL, sb.diubah, sb.tanggal, sb.pengguna_id
        FROM spt_buat sb JOIN spt s ON s.batch_id = sb.batch_id
        WHERE s.status != 'gagal' AND COALESCE(s.nama_docx, s.nama_pdf) IS NOT NULL""",
    "pemecah_spt": """SELECT 'pemecah_spt', s.id, b.id, COALESCE(s.nama_docx, s.nama_pdf), s.nama_docx IS NOT NULL,
        s.nama_pdf IS NOT NULL, b.dibuat, NULL, b.pengguna_id
        FROM spt s JOIN spt_batch b ON b.id = s.batch_id
        WHERE b.jenis = 'pecah' AND s.status != 'gagal' AND COALESCE(s.nama_docx, s.nama_pdf) IS NOT NULL""",
    "boarding_pass": """SELECT 'boarding_pass', bp.id, NULL, COALESCE(bp.nama_docx, bp.nama_pdf), bp.nama_docx IS NOT NULL,
        bp.nama_pdf IS NOT NULL, bp.diubah, bp.tanggal_surat, bp.pengguna_id
        FROM boarding_pass bp WHERE COALESCE(bp.nama_docx, bp.nama_pdf) IS NOT NULL""",
    "gabung_dokumen": """SELECT 'gabung_dokumen', g.id, NULL, g.nama_berkas, 0, 1, g.dibuat, NULL, g.pengguna_id
        FROM gabung_hasil g""",
}


@dataclass
class Berkas:
    alat: str
    nama_alat: str
    ikon: str
    nama: str
    waktu: str
    tanggal: str | None
    url_detail: str
    url_word: str | None
    url_pdf: str | None


def _url(alat, ref, grup, word, pdf):
    """(detail, word, pdf) untuk satu baris. Rute modul yang memeriksa hak akses & jalur berkas."""
    if alat == "arsip_liputan":
        return url_for("arsip_liputan.detail", liputan_id=ref), url_for("arsip_liputan.unduh", liputan_id=ref), None
    if alat == "materi_podcast":
        return url_for("materi_podcast.detail", materi_id=ref), url_for("materi_podcast.unduh", materi_id=ref), None
    if alat == "buat_spt":
        u = lambda j: url_for("buat_spt.unduh", spt_buat_id=ref, jenis=j)  # noqa: E731
        return url_for("buat_spt.detail", spt_buat_id=ref) + "#hasil", word and u("docx"), pdf and u("pdf")
    if alat == "pemecah_spt":
        u = lambda j: url_for("pemecah_spt.unduh", spt_id=ref, jenis=j)  # noqa: E731
        return url_for("pemecah_spt.batch", batch_id=grup) + f"#spt-{ref}", word and u("docx"), pdf and u("pdf")
    if alat == "boarding_pass":
        u = lambda j: url_for("boarding_pass.unduh", surat_id=ref, jenis=j)  # noqa: E731
        return url_for("boarding_pass.detail", surat_id=ref) + "#hasil", word and u("docx"), pdf and u("pdf")
    # gabung_dokumen
    return url_for("gabung_dokumen.hasil", hasil_id=ref), None, url_for("gabung_dokumen.unduh", hasil_id=ref)


def _ke_berkas(b):
    modul = cari_modul(b["alat"]) or {}
    detail, word, pdf = _url(b["alat"], b["ref"], b["grup"], b["word"], b["pdf"])
    return Berkas(b["alat"], modul.get("nama", b["alat"]), modul.get("ikon", "dokumen"), b["nama"], b["waktu"] or "",
                  b["tanggal"], detail, word or None, pdf or None)


# Nama kolom UNION diambil dari SELECT pertama saja; pembungkus ini memberi nama yang sama untuk SETIAP sumber,
# juga bila hanya satu alat yang dibaca (filter Arsip, pohon Direktori).
_KOLOM = "alat, ref, grup, nama, word, pdf, waktu, tanggal, pengguna_id"


def _sumber(alat):
    return f"SELECT * FROM (WITH s({_KOLOM}) AS ({_SUMBER[alat]}) SELECT * FROM s)"


def _gabungan(alat=None):
    daftar = [alat] if alat in _SUMBER else list(_SUMBER)
    return " UNION ALL ".join(_sumber(a) for a in daftar)


def _syarat_lihat(pengguna_id, mode):
    """Potongan WHERE hak lihat (mode "milik" | "terlihat")."""
    if mode == "milik":
        return "pengguna_id = ?", [pengguna_id]
    bersama = ", ".join(f"'{a}'" for a in ALAT_BERSAMA)
    return f"(alat IN ({bersama}) OR pengguna_id = ?)", [pengguna_id]


def daftar(pengguna_id, mode="terlihat", q="", alat=None, batas=10, mulai=0):
    """(total, [Berkas]) terbaru dulu. q dicari di nama berkas (kata & tanggal seperti Cari global)."""
    syarat, param = _syarat_lihat(pengguna_id, mode)
    kueri = modul_kueri.urai(q or "")
    if not kueri.kosong:
        s_cari, p_cari = modul_kueri.syarat_sql(kueri, "nama", ["tanggal", "waktu"])
        syarat, param = f"{syarat} AND {s_cari}", param + p_cari
    sql = (f"SELECT *, COUNT(*) OVER () AS total FROM ({_gabungan(alat)}) WHERE {syarat} "
           "ORDER BY waktu DESC, alat, ref DESC LIMIT ? OFFSET ?")
    baris = ambil_db().execute(sql, [*param, batas, mulai]).fetchall()
    return (baris[0]["total"] if baris else 0), [_ke_berkas(b) for b in baris]


# ---------- Pohon Direktori (sidebar) ----------
# Simpul dimuat saat dibuka (lazy) lewat /arsip/pohon?simpul=<kunci>. Kunci divalidasi dengan pola di bawah.
POLA_SIMPUL = re.compile(r"^(?P<alat>[a-z_]+)(?::(?P<a>\d{1,9})(?:-(?P<b>\d{2}))?)?$")
MAKS_DAUN = 100     # berkas per simpul; sisanya lewat "Lihat semua" (halaman Arsip)


@dataclass
class Simpul:
    label: str
    kunci: str | None = None    # None = daun (berkas)
    jumlah: int = 0
    url: str | None = None      # daun: halaman detail
    ikon: str = "folder"
    judul: str = ""             # title (teks lengkap)


def akar_pohon():
    """Simpul tingkat atas: satu folder per alat yang punya berkas."""
    return [Simpul((cari_modul(a) or {}).get("nama", a), kunci=a, ikon=(cari_modul(a) or {}).get("ikon", "folder"))
            for a in ALAT_BERKAS]


def anak_pohon(pengguna_id, kunci):
    """(daftar Simpul, url "Lihat semua" | None). None bila kunci tidak sah."""
    cocok = POLA_SIMPUL.match(kunci or "")
    if not cocok or cocok["alat"] not in _SUMBER:
        return None
    alat, a, b = cocok["alat"], cocok["a"], cocok["b"]
    syarat, param = _syarat_lihat(pengguna_id, "terlihat")
    dari = f"(SELECT * FROM ({_sumber(alat)}) WHERE {syarat}) x"
    db = ambil_db()
    if alat == "arsip_liputan" and a is None:            # tahun kegiatan
        baris = db.execute(f"SELECT substr(tanggal, 1, 4) AS t, COUNT(*) AS n FROM {dari} GROUP BY t ORDER BY t DESC",
                           param).fetchall()
        return [Simpul(r["t"], kunci=f"{alat}:{r['t']}", jumlah=r["n"]) for r in baris], None
    if alat == "arsip_liputan" and b is None:            # bulan dalam tahun
        baris = db.execute(f"SELECT substr(tanggal, 6, 2) AS m, COUNT(*) AS n FROM {dari} WHERE substr(tanggal, 1, 4) = ? "
                           "GROUP BY m ORDER BY m DESC", [*param, a]).fetchall()
        return [Simpul(f"{r['m']}-{BULAN[int(r['m']) - 1]}", kunci=f"{alat}:{a}-{r['m']}", jumlah=r["n"])
                for r in baris if r["m"] and r["m"].isdigit() and 1 <= int(r["m"]) <= 12], None
    if alat == "pemecah_spt" and a is None:              # satu folder per batch
        baris = db.execute(
            f"""SELECT x.grup, COUNT(*) AS n, b.nama_berkas_asli FROM {dari}
                JOIN spt_batch b ON b.id = x.grup GROUP BY x.grup ORDER BY x.grup DESC LIMIT ?""",
            [*param, MAKS_DAUN]).fetchall()
        return [Simpul(r["nama_berkas_asli"], kunci=f"{alat}:{r['grup']}", jumlah=r["n"], judul=r["nama_berkas_asli"])
                for r in baris], None
    # Daun (berkas)
    tambahan, p_tambah = "", []
    if alat == "arsip_liputan":
        tambahan, p_tambah = " WHERE substr(tanggal, 1, 7) = ?", [f"{a}-{b}"]
    elif alat == "pemecah_spt":
        tambahan, p_tambah = " WHERE grup = ?", [int(a)]
    elif a is not None:
        return None
    urut = "tanggal DESC, ref DESC" if alat == "arsip_liputan" else ("ref ASC" if alat == "pemecah_spt" else "waktu DESC, ref DESC")
    baris = db.execute(f"SELECT *, COUNT(*) OVER () AS total FROM {dari}{tambahan} ORDER BY {urut} LIMIT ?",
                       [*param, *p_tambah, MAKS_DAUN]).fetchall()
    total = baris[0]["total"] if baris else 0
    daun = []
    for r in baris:
        berkas = _ke_berkas(r)
        daun.append(Simpul(r["nama"], url=berkas.url_detail, ikon="dokumen", judul=r["nama"]))
    lebih = url_for("utama.arsip", alat=alat) if total > len(baris) else None
    return daun, lebih
