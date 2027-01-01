"""Isi halaman Panduan: daftar Tutorial (video + langkah + penjelasan detail).

Video & poster ada di app/static/panduan/umum/<slug>.mp4 / .jpg (dibuat alat_dev/panduan).
FAQ "penjelasan fungsi tiap alat" TIDAK di sini — dibangun dari registry (app/fitur.kelompok_boleh)
di routes agar selalu sinkron dengan daftar alat & hak fitur.

Kontak: nomor WhatsApp "Hubungi" dipakai routes untuk membuat tautan wa.me.
"""

# Nomor WhatsApp untuk kartu "Hubungi" (format lokal; diubah ke 62… saat membuat tautan wa.me).
WHATSAPP = "08176056476"


def wa_link(nomor=WHATSAPP, pesan="Halo, saya butuh bantuan Super App Prokopim."):
    """Tautan wa.me: 0xxxx -> 62xxxx, spasi/tanda dibuang."""
    from urllib.parse import quote
    digit = "".join(c for c in nomor if c.isdigit())
    if digit.startswith("0"):
        digit = "62" + digit[1:]
    return f"https://wa.me/{digit}?text={quote(pesan)}"


# Tiap tutorial: slug (= nama berkas video/poster), judul, ringkas (untuk daftar),
# langkah (urutan singkat yang terlihat di video), detail (info TAMBAHAN yang tidak dimuat video).
TUTORIAL = [
    {
        "slug": "buka-halaman",
        "judul": "Membuka halaman & alat",
        "ringkas": "Berpindah antar halaman lewat menu samping dan membuka alat dari halaman Alat.",
        "langkah": [
            "Lihat menu di sisi kiri: Beranda, Alat, Arsip, dan Panduan.",
            "Klik Alat, lalu pilih kategorinya (Lembur, Data, Protokol, ...) untuk melihat alat di dalamnya.",
            "Klik kartu alat yang diinginkan untuk membukanya.",
        ],
        "detail": [
            "Alat yang muncul mengikuti hak akses akun Anda — bila sebuah alat belum diberikan Admin, "
            "kartunya tidak tampil.",
            "Alat yang sering dipakai bisa dijadikan favorit lewat ikon pin di halaman Alat; alat "
            "favorit muncul di Beranda dan di menu samping saat menu dilebarkan.",
            "Di halaman Alat, tombol panah kiri dan kanan di keyboard berpindah ke kategori sebelum atau sesudahnya.",
        ],
    },
    {
        "slug": "ubah-dokumen",
        "judul": "Mengubah dokumen yang sudah dibuat",
        "ringkas": "Membuka kembali dokumen dari Arsip, mengubah isiannya, lalu membuat ulang Word-nya.",
        "langkah": [
            "Buka Arsip (atau Histori berkas di Beranda), lalu klik nama dokumen.",
            "Ubah isian yang perlu diperbaiki, misalnya judul.",
            "Klik Buat ulang Word untuk membuat berkas versi terbaru.",
            "Unduh Word hasilnya, atau buka langsung bila di komputer sendiri.",
        ],
        "detail": [
            "Setiap kali isian diubah, panel Word menandai bahwa dokumen perlu dibuat ulang agar isi berkas "
            "sesuai dengan data terbaru.",
            "Dokumen lama tidak hilang: aplikasi hanya menyimpan satu Word terbaru per dokumen, dan jejak "
            "\"Diubah terakhir oleh\" tercatat otomatis.",
        ],
    },
    {
        "slug": "pencarian",
        "judul": "Mencari cepat dengan panel pencarian",
        "ringkas": "Membuka panel pencarian dan menemukan dokumen, halaman, atau catatan dalam sekejap.",
        "langkah": [
            "Tekan Ctrl+K (atau klik Cari di menu samping) untuk membuka panel.",
            "Ketik kata kunci — misalnya nama kegiatan, nomor surat, atau tokoh.",
            "Pilih salah satu hasil untuk langsung membukanya.",
        ],
        "detail": [
            "Pencarian mencakup banyak alat sekaligus dan menandai bagian yang cocok. Hasil disaring menurut "
            "hak akses Anda.",
            "Tekan Ctrl+F atau tombol \"/\" juga membuka panel ini (bisa diatur di Pengaturan › Tampilan). "
            "Tekan Enter untuk membuka hasil teratas.",
        ],
    },
    {
        "slug": "lebarkan-sidebar",
        "judul": "Melebarkan menu samping",
        "ringkas": "Menampilkan label menu dan Direktori berkas per bulan di sisi kiri.",
        "langkah": [
            "Klik tombol panah di bagian bawah menu samping untuk melebarkannya.",
            "Setelah lebar, muncul label menu, daftar alat Favorit, dan Direktori berkas.",
            "Klik tombol yang sama untuk menciutkannya kembali.",
        ],
        "detail": [
            "Pilihan lebar/ciut diingat peramban, jadi menu tetap sesuai pilihan Anda saat membuka aplikasi lagi.",
            "Direktori menampilkan berkas per alat lalu per bulan, mirip penjelajah berkas, untuk menelusuri "
            "arsip dengan cepat.",
        ],
    },
    {
        "slug": "ganti-sandi",
        "judul": "Mengganti kata sandi",
        "ringkas": "Mengubah kata sandi akun Anda sendiri dari halaman Akun.",
        "langkah": [
            "Buka halaman Akun lewat profil di pojok atas menu samping.",
            "Isi kata sandi saat ini, lalu kata sandi baru dua kali.",
            "Klik Simpan kata sandi.",
        ],
        "detail": [
            "Kata sandi baru minimal 8 karakter dan tidak boleh kata sandi yang terlalu mudah ditebak.",
            "Setelah diganti, sesi di peramban atau perangkat lain otomatis keluar demi keamanan — Anda tetap "
            "masuk di peramban ini.",
        ],
    },
]

PETA_TUTORIAL = {t["slug"]: t for t in TUTORIAL}
