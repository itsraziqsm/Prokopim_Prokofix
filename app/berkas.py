"""Berkas hasil lintas alat: dipakai Histori berkas (Beranda), halaman Arsip, dan pohon Direktori di sidebar.

Tidak ada tabel baru: semua berkas dibaca dari tabel modul masing-masing lewat SATU kueri UNION ALL.
Setiap baris = satu dokumen hasil (Word dan/atau PDF), dengan tautan unduh & halaman detail milik modulnya
(jadi pemeriksaan hak akses & keamanan jalur tetap di rute modul itu sendiri).

Hak lihat (app/akses.py):
  - Arsip Lembur & Materi Podcast = data TIM (anggota tim yang tercatat di kolom tim).
  - Buat SPT (+ Daftar Hadir Lembur), Pemecah SPT, Boarding Pass, Presensi Mandiri, Gabungkan PDF = HANYA milik pengguna yang masuk.
  - Jadwal Kegiatan = semua akun yang diberi alat itu.
  - Admin melihat semuanya (kecuali mode "milik").
  - Alat yang tidak diberikan ke akun (app/fitur.py) tidak pernah ikut.
  - mode "milik" (Histori berkas di Beranda) = hanya berkas yang DIBUAT pengguna ini, di semua alat.
Hasil Perkecil Berkas tidak dimasukkan (sementara, dihapus setelah 24 jam).
"""
import re
from dataclasses import dataclass

from flask import url_for

from . import akses, fitur
from .cari import kueri as modul_kueri
from .db import ambil_db
from .modules_registry import cari_modul
from .waktu import BULAN

# Alat yang berkasnya dibagi bersama satu tim (kolom tim)
ALAT_BERSAMA = ("arsip_liputan", "materi_podcast")
# Alat yang berkasnya terlihat oleh SEMUA akun yang diberi alat itu (tanpa tim; _gabungan sudah menyaring fitur)
ALAT_TERBUKA = ("jadwal_kegiatan", "kata_sambutan", "surat_disposisi", "absensi_os")

# Urutan alat di pohon Direktori & filter Arsip (id modul registry)
ALAT_BERKAS = ("arsip_liputan", "buat_spt", "daftar_hadir", "pemecah_spt", "materi_podcast", "boarding_pass",
               "jadwal_kegiatan", "kata_sambutan", "surat_disposisi", "presensi_mandiri", "absensi_os", "gabung_dokumen")


def alat_terlihat():
    """ALAT_BERKAS yang boleh dipakai akun yang masuk."""
    return [a for a in ALAT_BERKAS if fitur.boleh(a)]


# Satu SELECT per alat. Kolom seragam: alat, ref (id rekaman untuk rute), grup (id pengelompokan, mis. batch),
# nama (nama berkas tampilan), word/pdf (0/1), waktu (YYYY-MM-DD HH:MM:SS), tanggal (tanggal kegiatan/surat bila ada),
# pengguna_id (pembuat), tim (data tim; NULL untuk data pribadi). Semua teks di sini TEPERCAYA (kode), bukan dari pengguna.
_SUMBER = {
    "arsip_liputan": """SELECT 'arsip_liputan' AS alat, l.id AS ref, NULL AS grup, l.berkas_ekspor AS nama,
        1 AS word, 0 AS pdf, COALESCE(l.diekspor, l.diubah) AS waktu, l.tanggal AS tanggal, l.pengguna_id AS pengguna_id,
        l.tim AS tim
        FROM liputan l WHERE l.berkas_ekspor IS NOT NULL AND l.berkas_ekspor != ''""",
    "materi_podcast": """SELECT 'materi_podcast', m.id, NULL, m.berkas_ekspor, 1, 0, COALESCE(m.diekspor, m.diubah),
        NULL, m.pengguna_id, m.tim FROM materi_podcast m WHERE m.berkas_ekspor IS NOT NULL AND m.berkas_ekspor != ''""",
    "buat_spt": """SELECT 'buat_spt', sb.id, NULL, COALESCE(s.nama_docx, s.nama_pdf), s.nama_docx IS NOT NULL,
        s.nama_pdf IS NOT NULL, sb.diubah, sb.tanggal, sb.pengguna_id, NULL
        FROM spt_buat sb JOIN spt s ON s.batch_id = sb.batch_id
        WHERE s.status != 'gagal' AND COALESCE(s.nama_docx, s.nama_pdf) IS NOT NULL""",
    "daftar_hadir": """SELECT 'daftar_hadir', sb.id, NULL, COALESCE(sb.hadir_docx, sb.hadir_pdf),
        sb.hadir_docx IS NOT NULL, sb.hadir_pdf IS NOT NULL, sb.diubah, sb.tanggal, sb.pengguna_id, NULL
        FROM spt_buat sb WHERE sb.daftar_hadir = 1 AND COALESCE(sb.hadir_docx, sb.hadir_pdf) IS NOT NULL""",
    "pemecah_spt": """SELECT 'pemecah_spt', s.id, b.id, COALESCE(s.nama_docx, s.nama_pdf), s.nama_docx IS NOT NULL,
        s.nama_pdf IS NOT NULL, b.dibuat, NULL, b.pengguna_id, NULL
        FROM spt s JOIN spt_batch b ON b.id = s.batch_id
        WHERE b.jenis = 'pecah' AND s.status != 'gagal' AND COALESCE(s.nama_docx, s.nama_pdf) IS NOT NULL""",
    "boarding_pass": """SELECT 'boarding_pass', bp.id, NULL, COALESCE(bp.nama_docx, bp.nama_pdf), bp.nama_docx IS NOT NULL,
        bp.nama_pdf IS NOT NULL, bp.diubah, bp.tanggal_surat, bp.pengguna_id, NULL
        FROM boarding_pass bp WHERE COALESCE(bp.nama_docx, bp.nama_pdf) IS NOT NULL""",
    "jadwal_kegiatan": """SELECT 'jadwal_kegiatan', jk.id, NULL, COALESCE(jk.nama_docx, jk.nama_pdf), jk.nama_docx IS NOT NULL,
        jk.nama_pdf IS NOT NULL, jk.diubah, jk.tanggal_awal, jk.pengguna_id, NULL
        FROM jadwal_kegiatan jk WHERE COALESCE(jk.nama_docx, jk.nama_pdf) IS NOT NULL""",
    "kata_sambutan": """SELECT 'kata_sambutan', ks.id, NULL, COALESCE(ks.nama_docx, ks.nama_pdf), ks.nama_docx IS NOT NULL,
        ks.nama_pdf IS NOT NULL, ks.diubah, NULL, ks.pengguna_id, NULL
        FROM kata_sambutan ks WHERE COALESCE(ks.nama_docx, ks.nama_pdf) IS NOT NULL""",
    "surat_disposisi": """SELECT 'surat_disposisi', sd.id, NULL, COALESCE(sd.nama_docx, sd.nama_pdf), sd.nama_docx IS NOT NULL,
        sd.nama_pdf IS NOT NULL, sd.diubah, NULL, sd.pengguna_id, NULL
        FROM surat_disposisi sd WHERE COALESCE(sd.nama_docx, sd.nama_pdf) IS NOT NULL""",
    "presensi_mandiri": """SELECT 'presensi_mandiri', pb.id, pk.id, COALESCE(pb.nama_docx, pb.nama_pdf),
        pb.nama_docx IS NOT NULL, pb.nama_pdf IS NOT NULL, pb.dibuat, NULL, pk.pengguna_id, NULL
        FROM presensi_berkas pb JOIN presensi_paket pk ON pk.id = pb.paket_id""",
    "absensi_os": """SELECT 'absensi_os', ab.id, ao.id, COALESCE(ab.nama_asli, ab.nama_pdf), ab.nama_asli IS NOT NULL,
        ab.nama_pdf IS NOT NULL, ab.dibuat, NULL, ao.pengguna_id, NULL
        FROM absensi_os_berkas ab JOIN absensi_os ao ON ao.id = ab.absensi_id""",
    "gabung_dokumen": """SELECT 'gabung_dokumen', g.id, NULL, g.nama_berkas, 0, 1, g.dibuat, NULL, g.pengguna_id, NULL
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
    url_word: str | None        # Word, atau Excel (lihat label_asli)
    url_pdf: str | None

    @property
    def label_asli(self):
        return "Excel" if self.nama.lower().endswith(".xlsx") else "Word"


# Rute tiap alat: (detail, parameternya, kolom pengisinya, jangkar, unduh, parameternya, jenis berkas asli).
# Jenis None = rute unduhnya tanpa pilihan jenis. Dipakai juga oleh program inti Go (app/di_belakang.py).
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


def _url(alat, ref, grup, word, pdf):
    """(detail, word, pdf) untuk satu baris. Rute modul yang memeriksa hak akses & jalur berkas."""
    detail, arg, kolom, jangkar, unduh, arg_unduh, jenis = RUTE[alat]

    def u(j):
        return url_for(unduh, **{arg_unduh: ref}, **({"jenis": j} if jenis else {}))
    return (url_for(detail, **{arg: grup if kolom == "grup" else ref}) + (f"#{jangkar.format(ref=ref)}" if jangkar else ""),
            word and u(jenis), pdf and u("pdf"))


def _ke_berkas(b):
    modul = cari_modul(b["alat"]) or {}
    detail, word, pdf = _url(b["alat"], b["ref"], b["grup"], b["word"], b["pdf"])
    return Berkas(b["alat"], modul.get("nama", b["alat"]), modul.get("ikon", "dokumen"), b["nama"], b["waktu"] or "",
                  b["tanggal"], detail, word or None, pdf or None)


# Nama kolom UNION diambil dari SELECT pertama saja; pembungkus ini memberi nama yang sama untuk SETIAP sumber,
# juga bila hanya satu alat yang dibaca (filter Arsip, pohon Direktori).
_KOLOM = "alat, ref, grup, nama, word, pdf, waktu, tanggal, pengguna_id, tim"


def _sumber(alat):
    return f"SELECT * FROM (WITH s({_KOLOM}) AS ({_SUMBER[alat]}) SELECT * FROM s)"


def _gabungan(alat=None):
    """Kosong bila tidak ada satu pun alat yang boleh dibaca."""
    daftar = [a for a in ([alat] if alat in _SUMBER else _SUMBER) if fitur.boleh(a)]
    return " UNION ALL ".join(_sumber(a) for a in daftar)


def _syarat_lihat(pengguna_id, mode):
    """Potongan WHERE hak lihat (mode "milik" | "terlihat")."""
    if mode == "milik":
        return "pengguna_id = ?", [pengguna_id]
    bersama = ", ".join(f"'{a}'" for a in ALAT_BERSAMA)
    if akses.admin_masuk():         # Admin melihat semua
        return "1 = 1", []
    bagian, param = [], []
    for a in ALAT_BERSAMA:          # tim yang terlihat bisa berbeda per alat (akses tambahan)
        s_tim, p_tim = akses.syarat_tim("tim", a)
        bagian.append(f"(alat = '{a}' AND {s_tim})")
        param += p_tim
    bagian += [f"alat = '{a}'" for a in ALAT_TERBUKA]
    return (f"({' OR '.join(bagian)} OR (alat NOT IN ({bersama}) AND pengguna_id = ?))", [*param, pengguna_id])


def daftar(pengguna_id, mode="terlihat", q="", alat=None, batas=10, mulai=0, bulan=None):
    """(total, [Berkas]) terbaru dulu. q dicari di nama berkas (kata & tanggal seperti Cari global).
    bulan = "YYYY-MM" (waktu dibuat; nilai lain diabaikan)."""
    gabungan = _gabungan(alat)
    if not gabungan:
        return 0, []
    syarat, param = _syarat_lihat(pengguna_id, mode)
    if bulan and POLA_BULAN.match(bulan):
        syarat, param = f"{syarat} AND substr(waktu, 1, 7) = ?", param + [bulan]
    kueri = modul_kueri.urai(q or "")
    if not kueri.kosong:
        s_cari, p_cari = modul_kueri.syarat_sql(kueri, "nama", ["tanggal", "waktu"])
        syarat, param = f"{syarat} AND {s_cari}", param + p_cari
    sql = (f"SELECT *, COUNT(*) OVER () AS total FROM ({gabungan}) WHERE {syarat} "
           "ORDER BY waktu DESC, alat, ref DESC LIMIT ? OFFSET ?")
    baris = ambil_db().execute(sql, [*param, batas, mulai]).fetchall()
    return (baris[0]["total"] if baris else 0), [_ke_berkas(b) for b in baris]


# ---------- Pohon Direktori (sidebar) ----------
# Direktori hanya sampai FOLDER: Alat > tahun > bulan. Folder bulan = tautan ke halaman yang menampilkan bulan itu saja
# (Arsip Lembur: /liputan?tahun=&bulan= [semua kegiatan, menurut tanggal kegiatan]; alat lain: /arsip?alat=&bulan=YYYY-MM
# [berkas hasil, menurut waktu dibuat]). Tahun dimuat saat folder alat dibuka (lazy) lewat /arsip/pohon?simpul=<kunci>.
POLA_SIMPUL = re.compile(r"^(?P<alat>[a-z_]+)(?::(?P<tahun>\d{4}))?$")
POLA_BULAN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass
class Simpul:
    label: str
    kunci: str | None = None    # None = folder bulan (tautan), bukan folder yang bisa dibuka
    jumlah: int = 0
    url: str | None = None      # folder bulan: halaman bulan itu
    ikon: str = "folder"
    judul: str = ""             # title (teks lengkap)


def akar_pohon():
    """Simpul tingkat atas: satu folder per alat yang punya berkas."""
    return [Simpul((cari_modul(a) or {}).get("nama", a), kunci=a, ikon=(cari_modul(a) or {}).get("ikon", "folder"))
            for a in alat_terlihat()]


def _url_bulan(alat, tahun, bulan):
    if alat == "arsip_liputan":
        return url_for("arsip_liputan.index", tahun=tahun, bulan=int(bulan))
    return url_for("utama.arsip", alat=alat, bulan=f"{tahun}-{bulan}")


def anak_pohon(pengguna_id, kunci):
    """(daftar Simpul, None) untuk "alat" (tahun) atau "alat:YYYY" (bulan). None bila kunci tidak sah.
    (Elemen kedua dipertahankan untuk templat: dulu tautan "Lihat semua".)"""
    cocok = POLA_SIMPUL.match(kunci or "")
    if not cocok or cocok["alat"] not in alat_terlihat():
        return None
    alat, tahun = cocok["alat"], cocok["tahun"]
    if alat == "arsip_liputan":     # semua kegiatan tim (data tim), menurut tanggal kegiatan
        s_tim, param = akses.syarat_tim("tim", alat)
        dari, kolom = f"(SELECT * FROM liputan WHERE {s_tim})", "tanggal"
    else:                           # berkas hasil yang boleh dilihat, menurut waktu dibuat
        syarat, param = _syarat_lihat(pengguna_id, "terlihat")
        dari, kolom = f"(SELECT * FROM ({_sumber(alat)}) WHERE {syarat})", "waktu"
    db = ambil_db()
    if tahun is None:
        baris = db.execute(f"SELECT substr({kolom}, 1, 4) AS t, COUNT(*) AS n FROM {dari} GROUP BY t ORDER BY t DESC",
                           param).fetchall()
        return [Simpul(r["t"], kunci=f"{alat}:{r['t']}", jumlah=r["n"]) for r in baris if (r["t"] or "").isdigit()], None
    baris = db.execute(f"SELECT substr({kolom}, 6, 2) AS m, COUNT(*) AS n FROM {dari} WHERE substr({kolom}, 1, 4) = ? "
                       "GROUP BY m ORDER BY m DESC", [*param, tahun]).fetchall()
    return [Simpul(f"{r['m']} - {BULAN[int(r['m']) - 1]}", jumlah=r["n"], url=_url_bulan(alat, tahun, r["m"]),
                   judul=f"{BULAN[int(r['m']) - 1]} {tahun}")
            for r in baris if (r["m"] or "").isdigit() and 1 <= int(r["m"]) <= 12], None
