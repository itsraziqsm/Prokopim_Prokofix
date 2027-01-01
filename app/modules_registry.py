"""Daftar modul (fitur) aplikasi — SATU-SATUNYA tempat mendaftarkan modul.

Untuk menambah modul baru, cukup tambahkan satu dict ke dalam list MODUL di bawah.
Dashboard dan halaman "Under Development" akan otomatis menampilkannya.

Keterangan kolom:
    id         : kode unik (huruf kecil, tanda hubung/garis bawah). Juga dipakai di catat(id, ...).
    nama       : nama modul yang tampil di layar.
    deskripsi  : satu kalimat singkat untuk kartu di dashboard.
    tujuan     : paragraf singkat di halaman detail modul.
    ikon       : nama ikon SVG (lihat app/templates/komponen/ikon.html).
    status     : "siap", "beta", atau "pengembangan".
                 "beta" = sudah bisa dipakai di main (berlencana Beta) tetapi MATI TOTAL di server/Deploy: blueprint tidak
                 didaftarkan dan modul tidak ada di daftar mana pun (lihat tersedia()). Mencabut beta = ganti jadi "siap".
    url        : alamat tujuan bila status "siap"; None = pakai halaman /modul/<id>.
    urutan     : urutan pengerjaan (1 = dikerjakan pertama).
    rencana    : daftar rencana fitur (3-5 butir).
    induk      : id modul induk, atau None untuk modul tingkat atas. Modul yang PUNYA anak (mis. "Lembur", "Data")
                 tidak tampil sebagai kartu, melainkan sebagai KARTU KATEGORI di halaman Alat; kartu anak-anaknya
                 (mis. "Materi Podcast") tampil setelah kartu kategori itu dibuka. Fitur anak baru cukup diberi induk yang sama.
    warna      : hanya modul induk; warna ikon kategori: oranye | ungu | toska | biru | merah | kuning (--kat-* di input.css).
                 Ikonnya = ikon padat bernama "padat-<id>" di ikon.html.
"""

from flask import current_app, has_app_context

NAMA_APLIKASI = "Super App Prokopim"

# Label lencana untuk tiap status
STATUS_LABEL = {
    "siap": "Siap",
    "beta": "Beta",
    "pengembangan": "Dalam pengembangan",
}

# url_baru (opsional): tujuan pintasan Alt+Shift+N "Buat baru" saat pengguna berada di halaman alat itu.
# DIALOG_BUAT_BARU: pilihan dialog Alt+Shift+N di halaman yang bukan halaman alat (Beranda, Arsip, Pengaturan, ...).
DIALOG_BUAT_BARU = ("arsip_liputan", "materi_podcast", "seragamkan_berkas")

MODUL = [
    {
        # Kelompok (judul di halaman Alat), tanpa halaman sendiri: /alat#berita
        "id": "berita",
        "warna": "oranye",
        "nama": "Lembur",
        "deskripsi": "Alat untuk lembur kegiatan: SPT dan arsip lembur.",
        "tujuan": "Kelompok alat untuk menyiapkan berita kegiatan.",
        "ikon": "kamera",
        "status": "siap",
        "url": "/alat#berita",
        "urutan": 1,
        "induk": None,
        "rencana": [],
    },
    {
        "id": "buat_spt",
        "nama": "Buat SPT",
        "deskripsi": "Membuat Surat Perintah Tugas dari isian formulir, dengan daftar petugas dan penandatangan.",
        "tujuan": (
            "Mengisi nomor, tokoh, waktu, kegiatan, dan petugas, lalu membuat SPT dalam format Word dan/atau PDF "
            "sesuai templat kantor. SPT yang dibuat bisa diedit ulang, diduplikat, dan dipilih di Arsip Lembur."
        ),
        "ikon": "dokumen-tulis",
        "status": "siap",
        "url": "/buat-spt",
        "url_baru": "/buat-spt/baru",   # Alt+Shift+N di halaman alat ini
        "urutan": 1,
        "induk": "berita",
        "rencana": [
            "Isian SPT dengan saran tokoh & petugas",
            "Daftar petugas & penandatangan di Pengaturan",
            "Keluaran Word dan/atau PDF dari templat kantor",
            "Edit ulang, duplikat, dan buat kegiatan Lembur dari SPT",
        ],
    },
    {
        "id": "daftar_hadir",
        "nama": "Daftar Hadir Lembur",
        "deskripsi": "Daftar hadir lembur untuk ditandatangani petugas, dibuat dari data SPT yang sama.",
        "tujuan": (
            "Membuat daftar hadir lembur (F4) berisi hari, jam, kegiatan, dan petugas sesuai SPT, lengkap dengan "
            "kolom tanda tangan serta tanda tangan Kepala Bagian dan Pejabat Pelaksana Teknis Kegiatan."
        ),
        "ikon": "daftar-centang",
        "status": "siap",
        "url": "/daftar-hadir",
        "url_baru": "/buat-spt/baru?daftar_hadir=1",   # Alt+Shift+N: SPT baru dengan daftar hadir
        "urutan": 1,
        "induk": "berita",
        "rencana": [
            "Data hari, jam, kegiatan, dan petugas diambil dari SPT",
            "Kolom tanda tangan bernomor bergantian",
            "Tanda tangan Kepala Bagian dan Pejabat Pelaksana Teknis",
        ],
    },
    {
        "id": "pemecah_spt",
        "nama": "Pemecah SPT",
        "deskripsi": "Memecah satu file Word berisi banyak SPT menjadi satu file per SPT.",
        "tujuan": (
            "Satu dokumen Word yang memuat banyak Surat Perintah Tugas dipecah menjadi "
            "satu berkas per SPT, diberi nama sesuai nomor suratnya, dalam format Word, PDF, atau keduanya."
        ),
        "ikon": "dokumen-pecah",
        "status": "siap",
        "url": "/spt",
        "url_baru": "/spt",   # Alt+Shift+N di halaman alat ini
        "urutan": 1,
        "induk": "berita",
        "rencana": [
            "Deteksi judul SPT bercetak tebal dan bergaris bawah",
            "Pratinjau dan pilih SPT sebelum diproses",
            "Penamaan berkas dari nomor SPT",
            "Keluaran Word dan/atau PDF, unduh per berkas atau ZIP",
        ],
    },
    {
        "id": "arsip_liputan",
        "nama": "Arsip Lembur",
        "deskripsi": "Arsip lembur kegiatan resmi: berita dan foto, diekspor ke Word F4 untuk dicetak.",
        "tujuan": (
            "Menyimpan data kegiatan, isi berita, dan foto dokumentasi dari medsos atau web, lalu membuat "
            "satu berkas Word F4 berisi berita diikuti lembar foto bergaris potong."
        ),
        "ikon": "kamera",
        "status": "siap",
        "url": "/liputan",
        "url_baru": "/liputan/baru",   # Alt+Shift+N di halaman alat ini
        "nama_baru": "Kegiatan Lembur",   # label di dialog Buat baru
        "urutan": 2,
        "induk": "berita",
        "rencana": [
            "Data kegiatan, isi berita, dan SPT terkait",
            "Foto dengan keterangan & sumber; unggah, seret, atau tempel",
            "Ekspor Word F4: berita lalu lembar foto untuk digunting",
            "Paket ZIP berisi Word dan SPT",
        ],
    },
    {
        "id": "seragamkan_berkas",
        "nama": "Seragamkan Berita",
        "deskripsi": "Masukkan berita Lembur lama dari Word ke Arsip Lembur dengan format yang seragam.",
        "tujuan": (
            "Membaca berita Lembur lama yang dulu dibuat manual di Word (judul, isi, dan foto), memasukkannya ke "
            "Arsip Lembur, lalu membuat ulang Word-nya dengan format kantor yang seragam."
        ),
        "ikon": "dokumen-rapi",
        "status": "siap",
        "url": "/seragamkan",
        "url_baru": "/seragamkan",   # Alt+Shift+N di halaman alat ini
        "urutan": 3,
        "induk": "berita",
        "rencana": [
            "Unggah banyak Word lama sekaligus",
            "Tanggal, tokoh, dan kegiatan ditebak dari nama berkas, bisa diperbaiki",
            "Foto diambil urut dan dicetak seragam 14,25 x 9,5 cm",
        ],
    },
    {
        "id": "data_podcast",
        "warna": "ungu",
        "nama": "Data",   # id tetap "data_podcast" (blueprint & perintah CLI); yang tampil hanya nama
        "jangkar": "data",   # /alat#data (bawaan jangkar = id)
        "deskripsi": "Pertanyaan, jawaban, dan kontak tiap instansi.",
        "tujuan": "Kelompok alat pengelola data. Setiap fitur anak tampil sebagai kartu di bawah judul ini.",
        "ikon": "mikrofon",
        "status": "siap",
        "url": "/data",
        "urutan": 2,
        "induk": None,
        "rencana": [
            "Materi Podcast: pertanyaan & jawaban per instansi",
            "Kontak OPD: kirim pertanyaan ke kontak tiap OPD",
        ],
    },
    {
        "id": "materi_podcast",
        "nama": "Materi Podcast",
        "deskripsi": "Pertanyaan untuk tiap instansi beserta jawabannya per tema podcast; mode baca dan ekspor Word.",
        "tujuan": (
            "Menyimpan pertanyaan yang diajukan ke tiap instansi (OPD) beserta jawabannya, memantau instansi "
            "yang sudah atau belum menjawab, membacanya dengan nyaman, dan mengekspornya sebagai dokumen Word A4."
        ),
        "ikon": "tanya-jawab",
        "status": "siap",
        "url": "/data/materi",
        "url_baru": "/data/materi/baru",   # Alt+Shift+N di halaman alat ini
        "urutan": 1,
        "induk": "data_podcast",
        "rencana": [
            "Pertanyaan & jawaban per instansi dengan format ringan (daftar, tebal, tabel)",
            "Status instansi: belum ada jawaban, dalam proses, selesai",
            "Mode baca dengan pencarian, filter status, dan cetak",
            "Ekspor Word A4 dengan ringkasan dan tautan ke tiap instansi",
        ],
    },
    {
        # Data bersama semua akun yang diberi fitur ini + Admin. BETA: tidak aktif di Deploy sampai status "siap"
        "id": "kontak_opd",
        "nama": "Kontak OPD",
        "deskripsi": "Kirim pertanyaan podcast ke kontak OPD lewat WhatsApp atau email, lengkap dengan riwayatnya.",
        "tujuan": (
            "Menyimpan kontak tiap OPD, menulis pertanyaan, membukanya di WhatsApp atau email dengan isi yang sudah "
            "terisi, lalu mencatat mana yang sudah terkirim dan sudah dijawab."
        ),
        "ikon": "kontak",
        "status": "beta",
        "url": "/data/kontak",
        "urutan": 2,
        "induk": "data_podcast",
        "rencana": [
            "Daftar OPD dan kontaknya, bisa diimpor dari Excel",
            "Pertanyaan dikirim lewat WhatsApp atau email ke kontak yang dipilih",
            "Riwayat pertanyaan beserta jawabannya",
        ],
    },
    {
        # Kelompok (judul di halaman Alat), tanpa halaman sendiri: /utilitas dialihkan ke /alat#utilitas
        "id": "utilitas",
        "warna": "biru",
        "nama": "Utilitas",
        "deskripsi": "Alat bantu umum untuk berkas.",
        "tujuan": "Kelompok alat bantu umum untuk mengolah berkas.",
        "ikon": "gabung",
        "status": "siap",
        "url": "/utilitas",
        "urutan": 4,
        "induk": None,
        "rencana": [],
    },
    {
        # Nama tampilan bisa diganti "Gabungkan Dokumen" setelah dukungan Word dibuat (cukup di sini)
        "id": "gabung_dokumen",
        "nama": "Gabungkan PDF",
        "deskripsi": "Gabungkan beberapa file PDF menjadi satu.",
        "tujuan": "Menggabungkan beberapa file PDF menjadi satu PDF dengan urutan dan rentang halaman per file.",
        "ikon": "gabung",
        "status": "siap",
        "url": "/utilitas/gabung",
        "url_baru": "/utilitas/gabung",   # Alt+Shift+N di halaman alat ini
        "urutan": 1,
        "induk": "utilitas",
        "rencana": [
            "Urutan file dan rentang halaman per file",
            "Daftar isi (bookmark) per file",
            "Riwayat hasil yang bisa diunduh dan dihapus",
        ],
    },
    {
        "id": "perkecil_berkas",
        "nama": "Perkecil Berkas",
        "deskripsi": "Kecilkan ukuran PDF, Word, dan foto.",
        "tujuan": "Mengecilkan PDF, Word (.docx), dan foto (JPG/PNG/WebP) dengan mengompres gambar di dalamnya, "
                  "tanpa mengubah berkas asli.",
        "ikon": "perkecil",
        "status": "siap",
        "url": "/utilitas/perkecil",
        "url_baru": "/utilitas/perkecil",   # Alt+Shift+N di halaman alat ini
        "urutan": 2,
        "induk": "utilitas",
        "rencana": [
            "Tingkat Ringan/Sedang/Kuat atau target ukuran per berkas",
            "PDF bertanda tangan elektronik tidak diubah",
            "Hasil sementara 24 jam, unduh per berkas atau ZIP",
        ],
    },
    {
        # Kelompok (judul di halaman Alat), tanpa halaman sendiri: /protokol dialihkan ke /alat#protokol
        "id": "protokol",
        "warna": "toska",
        "nama": "Protokol",
        "deskripsi": "Alat untuk urusan keprotokolan.",
        "tujuan": "Kelompok alat untuk urusan keprotokolan pimpinan.",
        "ikon": "bendera",
        "status": "siap",
        "url": "/protokol",
        "urutan": 3,
        "induk": None,
        "rencana": [],
    },
    {
        "id": "boarding_pass",
        "nama": "Penggantian Boarding Pass",
        "deskripsi": "Surat permohonan pengganti boarding pass yang hilang ke maskapai.",
        "tujuan": (
            "Membuat surat permohonan surat pernyataan/pengganti boarding pass ke maskapai dari templat kantor: "
            "cukup isi nomor, tanggal, tujuan surat, dan tabel penerbangan, lalu pilih kertas A4 atau F4."
        ),
        "ikon": "pesawat",
        "status": "siap",
        "url": "/protokol/boarding-pass",
        "url_baru": "/protokol/boarding-pass/baru",   # Alt+Shift+N di halaman alat ini
        "urutan": 1,
        "induk": "protokol",
        "rencana": [
            "Isian nomor, tanggal, tujuan, dan tabel penerbangan",
            "Kertas A4 atau F4; keluaran Word dan/atau PDF",
            "Riwayat surat: edit ulang, duplikat, hapus",
        ],
    },
    {
        # Data bersama semua akun yang diberi fitur ini (app/fitur.py) + Admin, bukan milik satu tim
        "id": "jadwal_kegiatan",
        "nama": "Jadwal Kegiatan",
        "deskripsi": "Tabel jadwal kegiatan pimpinan per tanggal, siap cetak di kertas F4.",
        "tujuan": (
            "Menyusun tabel jadwal kegiatan pimpinan seperti format kantor: satu jadwal memuat beberapa tanggal, "
            "nomor kegiatan dan nama hari terisi otomatis, hasilnya Word dan/atau PDF F4 mendatar."
        ),
        "ikon": "kalender",
        "status": "siap",
        "url": "/protokol/jadwal",
        "url_baru": "/protokol/jadwal/baru",   # Alt+Shift+N di halaman alat ini
        "urutan": 2,
        "induk": "protokol",
        "rencana": [
            "Beberapa tanggal dan kegiatan dalam satu jadwal",
            "Keluaran Word dan/atau PDF, F4 mendatar",
            "Daftar jadwal: edit ulang, duplikat, hapus",
        ],
    },
    {
        # Data bersama semua akun yang diberi fitur ini + Admin. BETA: tidak aktif di Deploy sampai status "siap"
        "id": "kata_sambutan",
        "nama": "Kata Sambutan",
        "deskripsi": "Naskah sambutan yang pas di kertas F5 berkop, dengan pratinjau tiap halaman.",
        "tujuan": (
            "Menulis naskah sambutan untuk dicetak di kertas F5 yang sudah berkop: teks dijaga di dalam batas kertas, "
            "pembagian halamannya terlihat sambil mengetik, hasilnya Word dan/atau PDF tanpa kop."
        ),
        "ikon": "naskah",
        "status": "beta",
        "url": "/protokol/kata-sambutan",
        "url_baru": "/protokol/kata-sambutan/baru",   # Alt+Shift+N di halaman alat ini
        "urutan": 3,
        "induk": "protokol",
        "rencana": [
            "Rata teks, tebal, miring, garis bawah, ukuran huruf, dan spasi",
            "Pratinjau per halaman di atas gambar kertas berkop",
            "Paragraf yang tidak muat pindah utuh ke halaman berikutnya",
        ],
    },
    {
        # Data bersama semua akun yang diberi fitur ini + Admin. BETA: tidak aktif di Deploy sampai status "siap"
        "id": "surat_disposisi",
        "nama": "Surat Disposisi",
        "deskripsi": "Isi kolom Lembar Disposisi F5 yang sudah tercetak, dengan pratinjau letaknya.",
        "tujuan": (
            "Mengisi Lembar Disposisi yang garis dan judul kolomnya sudah tercetak di kertas F5: tiap isian jatuh tepat di "
            "kolomnya, dan kolom yang tidak muat lagi diberi tahu sambil mengetik."
        ),
        "ikon": "disposisi",
        "status": "beta",
        "url": "/protokol/surat-disposisi",
        "url_baru": "/protokol/surat-disposisi/baru",   # Alt+Shift+N di halaman alat ini
        "urutan": 4,
        "induk": "protokol",
        "rencana": [
            "Pratinjau di atas gambar formulir kosong",
            "Sisa tempat tiap kolom terlihat sambil mengetik",
            "Keluaran Word dan/atau PDF F5, hanya isi kolom",
        ],
    },
    {
        # Kelompok (judul di halaman Alat), tanpa halaman sendiri: /alat#kepegawaian
        "id": "kepegawaian",
        "warna": "merah",
        "nama": "Kepegawaian",
        "deskripsi": "Alat untuk urusan kepegawaian.",
        "tujuan": "Kelompok alat untuk urusan kepegawaian.",
        "ikon": "pengguna",
        "status": "siap",
        "url": "/alat#kepegawaian",
        "urutan": 5,
        "induk": None,
        "rencana": [],
    },
    {
        "id": "presensi_mandiri",
        "nama": "Laporan Presensi Mandiri",
        "deskripsi": "Paket bulanan PPPK Paruh Waktu yang tidak melakukan presensi: nota dinas, surat, dan foto.",
        "tujuan": (
            "Cukup centang tanggal tiap pegawai dan pasangkan foto timestamp-nya, lalu nota dinas, surat pengantar, "
            "surat keterangan, dan lembar foto dibuat sekaligus sesuai format kantor."
        ),
        "ikon": "daftar-centang",
        "status": "siap",
        "url": "/kepegawaian/presensi",
        "url_baru": "/kepegawaian/presensi/baru",   # Alt+Shift+N di halaman alat ini
        "urutan": 1,
        "induk": "kepegawaian",
        "rencana": [
            "Kalender Masuk/Pulang per pegawai dari daftar petugas",
            "Foto timestamp dipasangkan otomatis dari nama berkas",
            "Empat berkas sekali buat, unduh satuan atau ZIP",
        ],
    },
    {
        # Data bersama semua akun yang diberi fitur ini + Admin. BETA: tidak aktif di Deploy sampai status "siap"
        "id": "absensi_os",
        "nama": "Absensi OS",
        "deskripsi": "Nota dinas, daftar hadir, dan rekap bulanan pegawai outsourcing.",
        "tujuan": (
            "Cukup pilih bulan, centang tanggal libur, dan isi yang tidak hadir, lalu nota dinas (Word A4) serta daftar "
            "hadir dan rekap (Excel F4) dibuat sekaligus beserta PDF-nya."
        ),
        "ikon": "kalender",
        "status": "beta",
        "url": "/kepegawaian/absensi-os",
        "url_baru": "/kepegawaian/absensi-os/baru",   # Alt+Shift+N di halaman alat ini
        "urutan": 2,
        "induk": "kepegawaian",
        "rencana": [
            "Tanggal libur dicentang di kalender, hari kerja dihitung otomatis",
            "Pegawai diambil dari Daftar pegawai OS di Pengaturan",
            "Nota dinas, daftar hadir, dan rekap sekali buat",
        ],
    },
]


def tersedia(modul_id):
    """False hanya untuk modul BETA di aplikasi yang mematikan beta (config BETA_AKTIF=False, bawaan di server)."""
    if not has_app_context() or current_app.config.get("BETA_AKTIF", True):
        return True
    return not any(m["id"] == modul_id and m["status"] == "beta" for m in MODUL)


def semua_modul():
    """Semua modul yang tersedia (tanpa beta bila dimatikan), diurutkan berdasarkan kolom 'urutan'."""
    return sorted((m for m in MODUL if tersedia(m["id"])), key=lambda m: m["urutan"])


def modul_utama():
    """Modul tingkat atas (tanpa induk) untuk halaman Alat."""
    return [m for m in semua_modul() if not m.get("induk")]


def anak_dari(induk_id):
    """Fitur anak dari sebuah modul induk, urut sesuai 'urutan'."""
    return [m for m in semua_modul() if m.get("induk") == induk_id]


def kelompok_alat():
    """Susunan halaman Alat: [{"induk": None | modul induk, "modul": [kartu...]}, ...].
    Kelompok pertama = modul tingkat atas tanpa anak (tanpa judul); lalu satu kelompok per modul induk."""
    tanpa_anak, kelompok = [], []
    for m in modul_utama():
        anak = anak_dari(m["id"])
        if anak:
            kelompok.append({"induk": m, "modul": anak})
        else:
            tanpa_anak.append(m)
    return ([{"induk": None, "modul": tanpa_anak}] if tanpa_anak else []) + kelompok


def cari_modul(modul_id):
    """Mencari modul berdasarkan id. Mengembalikan None jika tidak ada."""
    return next((m for m in MODUL if m["id"] == modul_id and tersedia(modul_id)), None)
