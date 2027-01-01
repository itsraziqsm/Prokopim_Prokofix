# Rencana backend Go + Python

Status: **RANCANGAN, menunggu persetujuan pengguna** (disusun 2027-01-01). Belum ada kode yang dipindah.
Titik kembali: branch `main-python` (commit `d335b16`) = keadaan terakhir saat seluruh backend masih Python.

## Keputusan pengguna
1. Tujuan: lebih cepat, efisien, siap untuk aplikasi ponsel Flutter, dan seragam dengan proyek pengguna yang sudah ada
   (proyek mana: **belum diketahui**).
2. Go memegang login, keamanan, hak akses, pengaturan, pencarian, arsip, log, dan API. Python tetap membuat dokumen.
3. Bertahap. Aplikasi harus bisa dipakai penuh di akhir setiap tahap.
4. Tampilan tidak berubah.
5. Database tetap SQLite. Prisma dipertimbangkan (lihat di bawah).
6. Berjalan di Windows (lokal) dan di server.
7. Alat baru yang menghasilkan Word/PDF/Excel dibuat dengan Python; selain itu dengan Go.

## Hasil pengukuran (data fiktif, komputer pengembangan, bukan laptop server)
| Yang diukur | Waktu |
|---|---|
| Halaman Beranda, Alat, Arsip, Log, Pengaturan, Lembur, Buat SPT; saran Cari | 5–8 ms (median 25 kali) |
| Memeriksa kata sandi (sengaja berat demi keamanan) | ±100 ms |
| Membuka + menyimpan satu Word | 15 ms |
| Word → PDF lewat LibreOffice | 1,4 detik pertama kali, lalu ±0,6 detik |

Artinya **memindahkan halaman ke Go tidak akan terasa lebih cepat**: server sudah menjawab dalam beberapa milidetik. Waktu
tunggu yang terasa berasal dari konversi PDF dan, di website, kemungkinan perjalanan jaringan lewat Cloudflare Tunnel (belum diukur).
Keduanya punya pekerjaan sendiri di Tahap 0. Manfaat Go yang nyata: API untuk ponsel, banyak permintaan serentak tanpa batas 8
thread, satu berkas program tanpa pemasangan paket, dan pemeriksaan tipe saat kode dibangun.

## Bentuk akhir
```
Browser / Flutter ──> Go (satu-satunya pintu masuk)
                       ├─ login, hak akses, keamanan, berkas statis
                       ├─ Beranda, Alat, Arsip, Cari, Log, Pengaturan, API /api/v1
                       └─ diteruskan ──> Python (hanya 127.0.0.1): 15 alat + Word/PDF/Excel
                              keduanya ──> instance/superapp.db (SQLite WAL) + instance/data/
```
- Alamat halaman tidak berubah. Alamat yang belum dipindah diteruskan Go ke Python apa adanya.
- Go yang menyalakan, memantau, dan mematikan Python. Di Windows tetap satu perintah; di server tetap satu layanan.
- Python tetap **satu proses** (progres tombol dan pekerjaan latar disimpan di memorinya).
- Kode Go di folder `inti/`, dengan nama dan komentar Bahasa Indonesia.

## Tahapan
Tiap tahap punya saklar untuk kembali ke jalur Python. Kode Python yang digantikan baru dihapus setelah tahap **berikutnya** selesai.

| Tahap | Isi | Selesai bila |
|---|---|---|
| 0. Persiapan | Rekaman acuan jawaban semua halaman per peran; uji coba templat Jinja di Go; ukur website asli; coba LibreOffice yang tetap menyala agar PDF lebih cepat | Perbandingan Go vs Python berjalan otomatis; keputusan templat diambil dari hasil uji |
| 1. Pintu masuk | Go menerima semua permintaan, melayani CSS/JS/gambar, memasang header keamanan, meneruskan sisanya ke Python, mengelola proses Python | Seluruh uji lulus lewat Go; unggah 200 MB, unduh, progres tombol, Ctrl+P berjalan di Windows dan Ubuntu |
| 2. Login & keamanan | Masuk, keluar, akun, sesi, CSRF, pembatas percobaan, peran, hak fitur | Pengguna yang sudah masuk tidak perlu masuk ulang; kata sandi lama tetap berlaku; uji keamanan yang ada punya padanan di Go |
| 3. Halaman inti | Beranda, Alat, Arsip + Direktori, Cari, Log, Panduan | HTML sama dengan rekaman acuan, mode terang & gelap |
| 4. Pengaturan & data | Pengaturan, Pengguna, daftar petugas/tokoh/penandatangan; Go menjadi pemilik skema database | Cadangan lama dan baru tetap bisa dipulihkan |
| 5. API ponsel | `/api/v1`, token per perangkat, dokumentasi OpenAPI untuk membuat klien Flutter | Masuk, lihat arsip, cari, dan unduh dari ponsel; token bisa dicabut dari Pengaturan |
| 6. Perapian | Hapus kode Python yang sudah tergantikan; putuskan per alat apakah datanya juga pindah ke Go | Tidak ada aturan yang hidup di dua tempat |

Cadangan & pemulihan tetap Python sampai Tahap 6: bagian paling berisiko, dan tidak memperoleh manfaat dari Go.
Fitur beta tetap mati di server pada setiap tahap. Setiap tahap masuk ke `Deploy` hanya bila pengguna memintanya.

## Keamanan
- Python hanya mendengarkan di 127.0.0.1, dan menolak permintaan yang tidak membawa kunci rahasia acak dari Go (baru setiap kali aplikasi dinyalakan).
- Selama Tahap 1 Python tetap memeriksa login sendiri. Mulai Tahap 2 Go mengirim identitas bertanda HMAC; header serupa dari luar selalu dibuang.
- Hak lihat data (tim, pemegang fitur) tetap diperiksa juga di Python selama alatnya ada di sana. Satu lapis yang lolos tidak membuka data.
- Cookie, CSRF, CSP, pembatas percobaan, dan kebijakan sandi yang ada tidak boleh melemah di tahap mana pun.
- API ponsel memakai token, bukan cookie: disimpan sebagai hash, berumur pendek dengan token penyegar, dapat dicabut per perangkat.
- Cloudflare Access di depan website akan menahan aplikasi ponsel. Cara membukanya khusus untuk `/api/v1` diputuskan di Tahap 5.

## Database: dengan atau tanpa Prisma
Diperiksa 2027-01-01 di repositori resmi masing-masing:
- Prisma sendiri aktif (versi 8.0.2), tetapi untuk JavaScript/TypeScript.
- [Prisma Client Go](https://github.com/steebchen/prisma-client-go): menyatakan akan dihentikan dan tidak mendukung Prisma 7 ke atas; rilis terakhir Februari 2025.
- [Prisma Client Python](https://github.com/RobertCraigie/prisma-client-py): menyatakan tidak lagi dipelihara; rilis terakhir Agustus 2024.

| | Dengan Prisma | Tanpa Prisma (sqlc + goose) |
|---|---|---|
| Skema | Satu berkas `schema.prisma` yang mudah dibaca | Berkas SQL biasa |
| Migrasi | Dibuat otomatis dari perubahan skema | Ditulis sendiri, dijalankan goose dari dalam program Go |
| Kode query | Ditulis seperti objek, tanpa SQL | SQL ditulis sendiri, sqlc membuat fungsi Go bertipe |
| Lihat data | Prisma Studio | Aplikasi lain, mis. DB Browser for SQLite |
| Pindah ke PostgreSQL | Lebih sedikit perubahan | Sebagian query perlu disesuaikan |
| Go | Klien yang akan dihentikan, terkunci di Prisma lama | Aktif dipelihara (rilis November & Desember 2026) |
| Python | Klien tidak dipelihara; query `sqlite3` tetap ditulis tangan | Query yang ada tetap dipakai |
| Tambahan di Windows & server | Mesin Prisma atau Node | Tidak ada |
| Query rumit yang sudah ada (Arsip gabungan, Cari) | Banyak yang tetap harus SQL mentah | SQL yang ada bisa dipindah hampir apa adanya |

**Saran: tanpa Prisma.** Kelebihannya paling terasa pada backend TypeScript; di sini kedua bahasa justru memakai klien yang ditinggalkan.
Bila kelak ada backend TypeScript, Prisma bisa membaca skema dari database SQLite yang sama.

## Pustaka Go yang diusulkan (perlu persetujuan)
| Pustaka | Guna |
|---|---|
| `modernc.org/sqlite` | SQLite tanpa kompilator C, sehingga program Windows bisa dibangun dari Linux |
| `golang.org/x/crypto` | Membaca hash sandi yang ada (scrypt) |
| `github.com/pressly/goose/v3` | Migrasi database (Tahap 4) |
| `github.com/nikolalohinski/gonja/v2` | Memakai templat Jinja yang sama dari Go (bila lulus Tahap 0) |
| `sqlc` | Hanya alat saat mengembangkan, tidak ikut program |

Rute, proxy, dan JSON memakai pustaka bawaan Go.

## Risiko yang sudah terlihat
- **Templat.** Agar tampilan tetap dan tidak ada dua salinan, Go sebaiknya memakai 84 templat Jinja yang sekarang. Uji awal: 9 dari 84
  terbaca langsung; setelah 6 baris `{% set a, b = ... %}` diubah (di salinan), 77 dari 84 terbaca. Ini baru *terbaca*, belum tentu
  hasilnya sama. Bila Tahap 0 gagal: Go memegang data dan aturan, Python tetap merangkai HTML-nya.
- **Dua proses menulis satu SQLite.** Aman dengan WAL, tetapi hanya satu penulis pada satu waktu: transaksi pendek dan batas tunggu wajib di
  kedua sisi, dan hanya satu pihak yang mengubah skema.
- **Aturan di dua tempat** selama peralihan. Karena itu pemindahan dilakukan per bagian utuh, dan uji yang sama dijalankan terhadap keduanya.
- **Antivirus Windows** bisa mencurigai program .exe yang tidak bertanda tangan. Diuji di Tahap 1.

## Menjaga rencana ini
- Berkas ini acuan tunggal. Perubahan arah dicatat di bawah, bukan hanya dibicarakan.
- Satu tahap selesai dan dilaporkan dulu, baru tahap berikutnya dimulai atas persetujuan pengguna.
- Di luar tahap yang sedang berjalan, tidak ada kode yang dipindah "sekalian".

### Catatan kemajuan
| Tanggal | Catatan |
|---|---|
| 2027-01-01 | Branch `main-python` dibuat; rancangan ditulis; menunggu persetujuan |
