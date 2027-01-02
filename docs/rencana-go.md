# Rencana backend Go + Python

Status: **disetujui 2027-01-01; Tahap 0 sampai 6 selesai**. Pengguna menyatakan sudah menguji hasil Tahap 1 sampai 3 (2027-01-01);
Tahap 4 sampai 6 baru diperiksa di Ubuntu. Pada tanggal yang sama pengguna menyetujui Tahap 5 dan 6 dijalankan berurutan tanpa menunggu lagi.
Titik kembali: branch `main-python` (commit `d335b16`) = keadaan terakhir saat seluruh backend masih Python.

## Keputusan pengguna
1. Tujuan: lebih cepat, efisien, siap untuk aplikasi ponsel Flutter, dan seragam dengan proyek lain milik pengguna yang
   memakai Go (proyek itu tidak perlu dibuka).
2. Go memegang login, keamanan, hak akses, pengaturan, pencarian, arsip, log, dan API. Python tetap membuat dokumen.
3. Bertahap. Aplikasi harus bisa dipakai penuh di akhir setiap tahap.
4. Tampilan tidak berubah.
5. Database tetap SQLite, **tanpa Prisma**, dan sebisa mungkin **tanpa raw query** di kode Go.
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
- Selama Tahap 1 Python tetap memeriksa login sendiri. Mulai Tahap 2 Go mengirim identitas akun lewat header; header serupa dari
  luar selalu dibuang. Tanda HMAC tersendiri (rencana semula) tidak diperlukan: kunci acak di atas sudah membuktikan pengirimnya Go.
- Hak lihat data (tim, pemegang fitur) tetap diperiksa juga di Python selama alatnya ada di sana. Satu lapis yang lolos tidak membuka data.
- Cookie, CSRF, CSP, pembatas percobaan, dan kebijakan sandi yang ada tidak boleh melemah di tahap mana pun.
- API ponsel memakai token, bukan cookie: disimpan sebagai hash, berumur pendek dengan token penyegar, dapat dicabut per perangkat.
- Halaman masuk website saat ini terbuka langsung tanpa Cloudflare Access (diperiksa 2027-01-01). Bila Access dipasang, `/api/v1` perlu
  pengecualian agar aplikasi ponsel bisa masuk.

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

**Diputuskan pengguna: tanpa Prisma.** (Tabel di atas menyebut sqlc; setelah permintaan "jangan raw query" diganti go-jet, lihat di bawah.)

### Tanpa raw query: go-jet
sqlc gugur karena SQL-nya tetap ditulis tangan. **go-jet** membaca database lalu membuat kode Go untuk setiap tabel dan kolom; query disusun
dari kode itu, sehingga salah nama kolom ketahuan saat program dibangun dan isian pengguna selalu dikirim terpisah dari query.
- Diuji dengan query tersulit (Arsip: gabungan beberapa alat + hak lihat + pencarian + jumlah total): hasilnya sama dengan Python untuk 6 pencarian.
- SQL tetap dipakai hanya untuk membuat/mengubah tabel (berkas migrasi) dan pengaturan SQLite (`PRAGMA`).
- Kode tabel dibuat ulang setiap skema berubah.

## Pustaka Go
| Pustaka | Guna |
|---|---|
| `modernc.org/sqlite` | SQLite tanpa kompilator C; program Windows (±8 MB) berhasil dibangun dari Linux |
| `github.com/go-jet/jet/v2` | Menyusun query tanpa SQL mentah |
| `golang.org/x/crypto` | Membaca hash sandi yang ada (scrypt) |
| `github.com/mitsuhiko/minijinja/minijinja-go/v2` | Memakai templat Jinja yang sama dari Go |

Rute, proxy, dan JSON memakai pustaka bawaan Go.

## Hasil Tahap 0 (2027-01-01)
**Pembanding otomatis** (`alat_dev/pembanding/`): ±1.300 permintaan, 221 alamat, 4 akun + tanpa masuk, ±10 detik. Python lawan Python = sama,
juga di mode server. Empat kerusakan yang sengaja dibuat (data tim bocor, fitur tanpa izin terbuka, header keamanan hilang, CSRF mati) semuanya
tertangkap. Tidak memakai rekaman yang disimpan: kedua server dijalankan bersamaan, jadi acuannya tidak pernah basi.

**Templat**: 54 halaman direkam dari Python (data + hasil HTML), lalu dirangkai ulang oleh Go.
| Pustaka | Terbaca | HTML sama persis |
|---|---|---|
| gonja | 77 dari 84, setelah disesuaikan | 1 dari 22 yang dicoba; salah membaca bentuk umum seperti `a if x else b` di dalam pemanggilan |
| MiniJinja | 84 dari 84 | **52 dari 54**, ±1,2 ms per halaman |

Dua sisanya: satu `select|join` pada daftar kosong, satu halaman yang meminta fungsi modul Python (tidak bisa direkam). Keputusan: **MiniJinja**.
Penyesuaian templat yang diperlukan (aman juga untuk Python, dikerjakan di Tahap 3): 77 pemanggilan metode Python (`.get`, `.split`, ...)
menjadi fungsi bersama; `|safe` untuk 3 potongan HTML yang ditangkap `set`; impor diulang di 11 templat bertingkat.
Versi Go-nya masih berlabel *alpha*: versinya dikunci dan setiap halaman dijaga pembanding.

**Kecepatan halaman**: membuat HTML di Go ±1,2 ms, tetapi SQLite versi Go justru lebih lambat per query (0,9 ms lawan 0,4 ms). Kesimpulan awal
tetap: halaman tidak akan terasa lebih cepat.

**PDF** (LibreOffice; Word di Windows tidak berubah):
| Cara | Waktu per PDF |
|---|---|
| Sekarang: profil baru setiap kali | ±0,58 detik |
| LibreOffice terus menyala | tidak berhasil: berhenti sendiri setelah konversi pertama |
| Profil siap pakai disalin setiap kali | **±0,42 detik**, pengaman profil tetap ditulis ulang, tiga konversi serentak lancar |

Cara ketiga tidak bergantung pada Go dan bisa dipasang di Python kapan saja (belum dipasang).

**Website** (diukur dari Amerika, bukan dari Medan): jawaban pertama halaman masuk 0,3-1,2 detik, sedangkan titik Cloudflare terdekat menjawab ±0,05
detik sejak sambungan siap. CSS/JS sudah disimpan Cloudflare dengan benar. Jadi waktunya habis antara Cloudflare dan laptop server. Angka dari Medan
dan lama proses di laptop perlu dilihat pengguna (`journalctl --user -u prokofix`, angka terakhir tiap baris).

## Hasil Tahap 1 (2027-01-01)
Program Go di `inti/`, hanya dengan pustaka bawaan Go. Membuat lalu menjalankannya dari folder proyek:
```bash
npm run build:inti
```
```bash
bin/prokopim
```
**Saklar kembali** (berlaku sampai Tahap 5; lihat Hasil Tahap 6): `python run.py`, tanpa mengubah apa pun. Data dan akunnya sama. Jangan menjalankan keduanya bersamaan.

| Pilihan | Guna |
|---|---|
| `8080` | Port tertentu (bawaan: mencari sendiri, sama dengan run.py) |
| `-kembang` | Muat ulang otomatis saat kode Python diubah |
| `-python`, `-instance`, `-akar` | Letak Python, folder data, dan folder proyek |
| `-perintah "... {port}"` | Server Python lain, mis. gunicorn di server (juga lewat `SUPERAPP_PERINTAH_PYTHON`) |

Cara kerjanya:
- Go menjawab `/static` sendiri dan meneruskan sisanya. Selain berkas statis, jawaban Python tidak diubah (sejak 2027-01-02 halaman HTML-nya dipadatkan gzip bila browser menerimanya).
- Python berada di port acak 127.0.0.1 dan menolak kiriman tanpa kunci dari Go. Kunci baru setiap kali aplikasi dinyalakan.
- Header yang bisa menipu Python dibuang; alamat pengirim asli tetap sampai ke pembatas percobaan masuk.
- Python mati mendadak: dinyalakan lagi otomatis, dan permintaan baru menunggu alih-alih gagal. Go mati dengan cara apa pun: Python ikut berhenti.

Pemeriksaan di Ubuntu: pembanding `SAMA` untuk 1.338 permintaan (mode server 1.248), sekarang termasuk simpan, unggah foto dengan progres, Word, unduh,
cetak PDF, gabung PDF, unggahan 188 MB, dan penolakan 260 MB. Di browser: video, unggah, Ctrl+P, dan unduhan berjalan, juga dengan gunicorn.
Satu-satunya perbedaan disengaja: CSS/JS/gambar tidak lagi membawa cookie. Kecepatan halaman tidak berubah.

**Belum terbukti**: Windows. Programnya bisa dibangun untuk Windows, tetapi belum pernah dijalankan di sana (Ctrl+C, Word, antivirus).
**Untuk Deploy nanti** (hanya bila diminta): layanan systemd menjalankan `bin/prokopim -port 8000` dengan `-perintah` gunicorn, dan Go perlu dipasang
atau programnya disalin ke laptop server.

## Hasil Tahap 2 (2027-01-01)
**Dikerjakan Go sendiri**: halaman dan formulir Masuk, Buat akun pertama, Keluar, dan ganti kata sandi, termasuk CSRF, pembatas percobaan, dan catatan Log-nya.
Templatnya sama (`app/templates/auth`, lewat MiniJinja); query-nya seluruhnya go-jet, tanpa SQL mentah.

**Gerbang untuk semua halaman lain**: Go memeriksa sesi, akun nonaktif, wajib ganti sandi, hak fitur, dan halaman khusus Admin **sebelum** Python
dihubungi. Python tetap memeriksa hal yang sama untuk halamannya, jadi yang terbuka hanya yang diizinkan keduanya.

Yang masih di Python, dengan alasannya:
- Halaman Akun (tampilan) dan foto profil: memakai sidebar (Tahap 3) dan pengolah gambar.
- Token CSRF formulir lain: ada di dalam kiriman yang bisa berisi berkas ratusan MB, jadi dibaca oleh yang mengerjakannya.
- Mengelola akun dan hak fitur (Pengaturan › Pengguna): Tahap 4.

**Saklar kembali** (berlaku sampai Tahap 5) tetap `python run.py`. Cookie dan hash sandi memakai format yang sama, jadi berpindah arah mana pun tidak perlu masuk ulang.
Konsekuensinya, selama peralihan aturan login ada di dua tempat: mengubahnya harus di `inti/` **dan** `app/auth.py`/`app/keamanan.py`.

Pemeriksaan di Ubuntu: pembanding `SAMA` untuk 1.378 permintaan (mode server 1.255), sekarang termasuk sandi sementara, ganti sandi, keluar, cookie lama,
dan akun nonaktif. Uji keamanan punya padanan di `inti/masuk_test.go` dan `tests/test_inti.py`, ditambah kiriman serentak: 30 tebakan
sandi bersamaan tetap tertahan pembatas, dan 6 pembuatan akun pertama bersamaan menghasilkan satu Admin. Bila database gagal dibaca, akses ditolak.

Kecepatan halaman tidak membaik (median 4,9 lawan 4,3 milidetik): akun kini diperiksa dua kali. Selisihnya tidak terasa, dan hilang untuk halaman yang
pindah ke Go di Tahap 3. Program Go menjadi ±20 MB karena SQLite dan pembaca templat ikut di dalamnya; membangunnya perlu Go 1.26 ke atas dan, pertama
kali, internet untuk mengunduh pustaka.

**Belum terbukti**: Windows (sama seperti Tahap 1).

## Hasil Tahap 3 (2027-01-01)
**Dikerjakan Go sendiri**: Beranda, Alat (termasuk tombol pin), Arsip dan isi Direktori di sidebar, Cari (panel dan halaman), Log (termasuk "buka folder"),
Panduan dan tutorial. Semua query go-jet, tanpa SQL mentah. Python tidak dihubungi sama sekali untuk halaman ini; ujinya membekukan Python selama halaman dibuka.

**Katalog.** Daftar alat, pola alamat, halaman tetap, tutorial, dan letak berkas TIDAK disalin ke Go: Python mengirimnya sekali saat menyala
(`app/di_belakang.py` `_katalog()` -> `inti/katalog.go`), jadi kartu alat baru langsung muncul. Mode `-kembang` mengambilnya ulang setiap permintaan.

**Yang ada di dua tempat** (berakhir di Tahap 6): pengurai kueri Cari, query Cari tiap alat, query berkas Arsip, dan hak lihat data. Bila Go tidak sanggup merangkai
sebuah halaman (mis. alat baru yang pencariannya belum ada di Go), halaman itu dikerjakan Python dan alasannya dicatat: `halaman inti ...; dikerjakan Python`.
Pembanding menganggap catatan itu sebagai kegagalan. Halaman galat 403/404 tetap dirangkai Python.

**Pemeriksaan di Ubuntu**: pembanding diperluas dari 1.378 menjadi ±3.500 permintaan (mode server ±3.100): 86 kueri Cari yang sulit untuk 5 akun, kombinasi Arsip,
Direktori, pin dengan alamat kembali berbahaya; semuanya `SAMA`. Program baru juga dibandingkan dengan kode SEBELUM Tahap 3. Fungsi yang ada di dua bahasa diuji
dengan ±27.000 masukan acak. Satu galat lama ikut ketahuan dan diperbaiki di kedua sisi: kueri Cari berisi karakter NUL tertentu menghasilkan galat 500.

**Kecepatan** (median, milidetik, Python -> Go, data uji kecil): Beranda 6,8 -> 4,2; Alat 7,3 -> 4,7; Arsip 7,6 -> 5,4; Log 4,7 -> 2,9; Panduan 4,6 -> 3,2.
**Cari justru sedikit lebih lambat**: panel 7,0 -> 9,4, dan 26 -> 37 pada 3.000 kegiatan + 10.000 log, karena SQLite versi Go murni lebih lambat daripada versi C. Selisihnya
tidak terasa. Dengan data sebanyak itu Beranda dan Arsip kira-kira sama cepat di kedua sisi.

**Belum terbukti**: Windows (sama seperti Tahap 1 dan 2).

## Hasil Tahap 4 (2027-01-01)
**Skema database milik Go**: berkas bernomor di `inti/skema/`, diterapkan sebelum Python dinyalakan, masing-masing dalam satu transaksi. Mengubah skema =
menambah `0002_....sql`, lalu membuat ulang kode tabel (`go -C inti run ./alat/tabel`).
- **Berubah dari rencana: tanpa goose.** Nomor versi dicatat SQLite sendiri (`PRAGMA user_version`). goose menambah tabel ke database, sehingga cadangan baru akan
  ditolak versi aplikasi sebelumnya, dan Python tidak bisa menjalankannya sendiri saat dipakai tanpa Go.
- `app/skema.py` menerapkan berkas yang SAMA untuk perintah terminal, uji, dan `python run.py`. Isinya ada di satu tempat; hanya cara menerapkannya yang ada di dua bahasa.
- Database dan cadangan lama (versi 0) dilengkapi otomatis. Database dari aplikasi yang lebih baru ditolak tanpa diubah.

**Dikerjakan Go sendiri**: seluruh halaman dan formulir Pengaturan (Arsip Lembur, Cari berita, tokoh, petugas, penandatangan, pegawai OS) dan Pengguna. Setiap kiriman adalah
satu transaksi: pemeriksaan, perubahan, dan catatan Log tersimpan bersama atau tidak sama sekali. Dua Admin yang saling menurunkan pada saat yang sama selalu menyisakan satu.

**Tetap di Python**: impor Excel petugas & pegawai OS beserta templatnya (pembaca Excel), Email masukan (bagian dari fitur beta), halaman Akun dan foto profil (pengolah gambar),
Cadangan (sesuai rencana).

**Pemeriksaan di Ubuntu**: pembanding mendapat bagian `atur`: ±440 kiriman formulir (benar, salah, tanpa hak, tanpa token, isian acak dan berbahaya), dan **isi 11 tabel dibandingkan
setelah setiap kiriman**. Semuanya `SAMA`, juga di mode server. Pembakuan nama, pencocokan nama mirip, tugas, templat URL, dan akun Instagram diuji dengan 4.000 masukan acak masing-masing.
Yang sengaja diubah di kedua sisi: id dengan angka aksara lain tidak lagi dikenali, dan halaman 400 tanpa keterangan kini berbahasa Indonesia.

**Belum terbukti**: Windows untuk Tahap 4.

## Hasil Tahap 5 (2027-01-01)
**API `/api/v1`** dikerjakan Go (`inti/api.go`, `inti/perangkat.go`): masuk, segarkan, keluar, akun + alatnya, arsip, cari, dan unduh. Kontraknya `docs/openapi.json` (OpenAPI 3.0,
bisa dipakai pembuat klien Dart/Flutter); uji memeriksa setiap jawaban terhadap berkas itu. Aplikasi Flutter-nya sendiri belum dibuat.

**Token per perangkat**: token akses 15 menit, token penyegar 60 hari sejak terakhir dipakai dan berganti setiap dipakai. Database hanya menyimpan SHA-256-nya. Token penyegar
lama yang dipakai lagi setelah satu menit dianggap bocor: perangkatnya dikeluarkan dan dicatat di Log. Token mati bila perangkat dicabut, akun dinonaktifkan, sandi berubah dengan cara
apa pun, atau cadangan dipulihkan. **Keluar di website tidak mengeluarkan ponsel**, dan sebaliknya. Akun bersandi sementara harus menggantinya dulu di website.

**Pencabutan**: Pengaturan › Umum › Perangkat ponsel, setiap akun hanya untuk miliknya. Kartunya baru muncul setelah ada ponsel yang masuk.

**Hak**: arsip, cari, dan unduhan memakai kode yang sama dengan website. Unduhan diperiksa Go, lalu sekali lagi oleh alatnya di Python. API tidak pernah membaca cookie, dan website tidak
menerima token, jadi tidak ada celah CSRF. Percobaan masuk memakai pembatas yang sama dengan halaman Masuk; hitungannya kini juga tepat untuk kiriman serentak (sebelumnya bisa lebih 3).

**Belum terbukti**: ponsel sungguhan dan Windows. API ini ikut `Deploy` sejak 2027-01-01.

## Hasil Tahap 6 (2027-01-01)
**Kode Python yang sudah digantikan Go dihapus**: masuk, sesi, sandi, pembatas percobaan, hak fitur, header keamanan, Beranda, Alat, Arsip, Cari, Log, Panduan, Pengaturan, dan Pengguna
kini hanya ada di `inti/`. Go mengirim akun beserta fitur dan timnya ke Python; Python menerapkannya tanpa menghitung ulang. Python yang dijalankan tanpa Go menjawab 403 untuk semua permintaan.

**Saklar kembali ke Python tidak ada lagi.** `python run.py` kini membangun lalu menjalankan program Go, jadi perintah sehari-hari tetap sama tetapi komputernya butuh Go 1.26 ke atas (atau `bin/prokopim` yang
sudah jadi). Untuk mundur, pakai commit Tahap 5 (`92c612f`) atau branch `main-python`. Lupa sandi: `python run.py reset-sandi <nama_pengguna>`.

**Keputusan per alat: datanya tetap di Python, untuk semua 15 alat.** Setiap alat menulis datanya bersamaan dengan membuat dokumennya, sehingga memindahkan datanya saja akan memecah satu aturan ke dua bahasa,
sedangkan halamannya sudah dijawab dalam beberapa milidetik. Go membaca tabelnya untuk Arsip, Cari, dan API. Cadangan & pemulihan tetap Python. Alat baru yang tidak membuat dokumen ditulis di Go.

**Yang masih ada di dua bahasa, dengan sengaja**, karena dipakai kedua sisi saat menyimpan atau menampilkan: pembakuan nama dan tugas, pengurai kata/tanggal pencarian, teks polos jawaban, batas panjang isian,
tanda versi CSS/JS, serta format tanggal dan filter templat. Uji mengirim masukan acak yang sama ke keduanya. Jadi sasaran "tidak ada aturan di dua tempat" tercapai untuk login, hak akses, dan halaman, tidak untuk pembantu kecil ini.

**Pemeriksaan di Ubuntu**: seluruh uji kini berjalan lewat program Go yang sungguhan. Pembanding terhadap Python versi Tahap 5, juga dalam mode server: telusur, Cari, login, dan alur unggah/Word/cetak sama. Perbedaan yang tersisa kecil dan disengaja:
nomor halaman yang ditulis aneh di alamat (`?hal=1_0`), alamat bulan yang berakhiran baris baru kini ditolak, formulir tanpa masuk dialihkan ke halaman Masuk (sebelumnya galat 400), dan halaman galat untuk metode yang salah kini `no-store`.

**Untuk Deploy nanti** (hanya bila diminta; menggantikan catatan Tahap 1): layanan yang menjalankan gunicorn langsung akan menjawab 403. Yang harus dijalankan `bin/prokopim -port 8000 -perintah "gunicorn ... --bind 127.0.0.1:{port} run:app"`, satu worker.
Laptop server perlu Go, atau `bin/prokopim` disalin ke sana. Buat cadangan dulu: database dilengkapi otomatis saat pertama menyala.

**Belum terbukti**: Windows untuk Tahap 4 sampai 6.

## Risiko yang sudah terlihat
- **Templat.** MiniJinja untuk Go masih alpha. Bila ada halaman yang tidak bisa disamakan, halaman itu tetap dirangkai Python.
- **Dua proses menulis satu SQLite.** Aman dengan WAL, tetapi hanya satu penulis pada satu waktu: transaksi pendek dan batas tunggu wajib di
  kedua sisi, dan hanya satu pihak yang mengubah skema.
- **Aturan di dua tempat** selama peralihan (berakhir di Tahap 6). Karena itu pemindahan dilakukan per bagian utuh, dan uji yang sama dijalankan terhadap keduanya.
- **Antivirus Windows** bisa mencurigai program .exe yang tidak bertanda tangan. Belum diuji.

## Menjaga rencana ini
- Berkas ini acuan tunggal. Perubahan arah dicatat di bawah, bukan hanya dibicarakan.
- Satu tahap selesai dan dilaporkan dulu, baru tahap berikutnya dimulai atas persetujuan pengguna.
- Di luar tahap yang sedang berjalan, tidak ada kode yang dipindah "sekalian".

### Catatan kemajuan
| Tanggal | Catatan |
|---|---|
| 2027-01-01 | Branch `main-python` dibuat; rancangan ditulis |
| 2027-01-01 | Rancangan disetujui: tanpa Prisma, usahakan tanpa raw query |
| 2027-01-01 | Tahap 0 selesai: pembanding otomatis, MiniJinja + go-jet dipilih lewat uji |
| 2027-01-01 | Tahap 1: program `inti/` selesai dan lulus di Ubuntu; menunggu percobaan di Windows |
| 2027-01-01 | Tahap 2: login, keamanan, dan hak akses di Go selesai dan lulus di Ubuntu; Windows belum dicoba |
| 2027-01-01 | Tahap 3: halaman inti (Beranda, Alat, Arsip, Cari, Log, Panduan) di Go selesai dan lulus di Ubuntu; Windows belum dicoba |
| 2027-01-01 | Pengguna menyatakan sudah menguji Tahap 1 sampai 3; Tahap 4 (skema, Pengaturan, Pengguna) selesai dan lulus di Ubuntu |
| 2027-01-01 | Pengguna menyetujui Tahap 5 dan 6 dijalankan berurutan |
| 2027-01-01 | Tahap 5: API ponsel + pencabutan perangkat selesai dan lulus di Ubuntu; Windows dan ponsel sungguhan belum dicoba |
| 2027-01-01 | Tahap 6: kode Python yang tergantikan dihapus, saklar kembali berakhir; lulus di Ubuntu, Windows belum dicoba |
| 2027-01-01 | Tahap 1 sampai 6 digabung ke `Deploy` (`5ad9a9a`) tanpa fitur beta; naik versi & kembali ke versi lama dicoba di Ubuntu dengan data fiktif, belum di laptop server |
| 2027-01-01 | Pengguna menyatakan versi Go sudah berjalan di laptop server. Berikutnya: aplikasi Flutter, dikerjakan di percakapan tersendiri |
| 2027-01-02 | app.js dipecah per bagian (`app/static/src/js/`, hasil gabungannya tetap satu berkas) dan Go memadatkan CSS, JS, dan HTML dengan gzip; digabung ke `Deploy` (`8dea6ed`) tanpa fitur beta |
| 2027-01-02 | Halaman diambil lebih dulu oleh browser (`inti/dulu.go`); pencatatan "Terakhir dipakai" pindah dari Python ke Go; digabung ke `Deploy` (`9906db9`), belum dicoba lewat Cloudflare |
