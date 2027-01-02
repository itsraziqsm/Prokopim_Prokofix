# Super App Prokopim

Kumpulan tools kerja pribadi yang berjalan **lokal** di komputer sendiri (tanpa internet).
Go (pintu masuk, login, halaman inti, API) + Python/Flask (alat & pembuat dokumen), SQLite, templat Jinja, tampilan dengan **Tailwind CSS v4** (paket npm), JS biasa.

> Status: **Lembur › Buat SPT**, **Lembur › Daftar Hadir Lembur**, **Fitur 1 Pemecah SPT**, **Fitur 2 Arsip Lembur**, **Lembur › Seragamkan Berita**, **Fitur 3 Data › Materi Podcast**,
> **Protokol › Penggantian Boarding Pass**, dan **Fitur 4 Utilitas › Gabungkan PDF & Perkecil Berkas** siap.
> **Kepegawaian › Laporan Presensi Mandiri** masih dalam pengembangan.

## Cadangan
Halaman **Cadangan** (Pengaturan › Cadangan; dilindungi kata sandi cadangan tersendiri): buat cadangan "Semua data dan hasil" atau
"Database saja", unduh, dan uji keutuhannya. Pemulihan hanya lewat terminal saat aplikasi dimatikan:
```bash
flask --app run cadangan periksa instance/cadangan/berkas/<berkas>.zip
flask --app run cadangan pulihkan instance/cadangan/berkas/<berkas>.zip
```
ZIP cadangan berisi data rahasia; simpan di tempat aman. Lupa sandi cadangan: `flask --app run cadangan reset-sandi`.

## Protokol › Penggantian Boarding Pass
Surat "Mohon Surat Pernyataan/Pengganti Boardingpass" dari templat kantor (`app/templat_docx/boarding_pass.docx`).
1. **Alat → (kelompok Protokol) Penggantian Boarding Pass → Surat baru**.
2. Isi nomor, tanggal, tujuan surat, maskapai, dan baris penerbangan (nama pejabat, tanggal, rute/flight, kelas, nomor tiket).
3. Pilih ukuran kertas **F4/A4** dan format (Word, PDF, atau keduanya), klik **Buat surat**. Di panel Hasil: **Buka dokumen**
   (salinan sementara Word; panah memilih Word/PDF bila keduanya ada), **Cetak dokumen** (sama dengan Ctrl+P), atau **Unduh**.
   Riwayat surat bisa dicari, diduplikat, dibuat ulang, dan dihapus.

## Utilitas › Gabungkan PDF
Menggabungkan beberapa PDF menjadi satu, dengan urutan dan rentang halaman per file.
1. **Alat → (kelompok Utilitas) Gabungkan PDF**: pilih atau seret beberapa PDF, klik **Unggah**.
2. Atur urutan (Naik/Turun/Hapus), isi kolom **Halaman** bila perlu (mis. `1-3,5,8-`; kosong = semua halaman),
   ubah nama berkas hasil, lalu **Gabungkan** → **Unduh**. Daftar isi (bookmark) per file bisa dimatikan.
3. PDF bersandi atau rusak ditolak per file. Batas: 50 MB per file, 200 MB dan 30 file per penggabungan.

## Utilitas › Perkecil Berkas
Mengecilkan ukuran PDF, Word (.docx), dan foto (JPG/PNG/WebP) dengan mengompres gambar di dalamnya. Berkas asli tidak diubah.
1. **Alat → (kelompok Utilitas) Perkecil Berkas**: pilih atau seret berkas (maks. 20 berkas, 50 MB per berkas, 200 MB sekali proses).
2. Pilih **Tingkat** (Ringan / Sedang / Kuat) atau **Target ukuran** per berkas (500 KB, 1 MB, 2 MB, atau angka sendiri),
   dan format foto (sama seperti asli atau ubah ke JPG; foto transparan tetap PNG). Klik **Perkecil**.
3. Halaman hasil menampilkan ukuran asli → hasil per berkas; **Unduh** satu per satu atau **Unduh semua (ZIP)**.
   Hasil hanya disimpan sementara (24 jam) dan tidak masuk cadangan.
4. PDF bertanda tangan elektronik (TTE) dan PDF bersandi **dilewati** agar tanda tangan/perlindungannya tetap sah.
   File .doc dan .docm ditolak (simpan ulang sebagai .docx).

## Data › Materi Podcast
Menyimpan pertanyaan untuk tiap instansi (OPD) beserta jawabannya per tema podcast.
1. **Alat → (kelompok Data) Materi Podcast → Materi baru**: isi judul (mis. "Rekap Jawaban Podcast ... 2026") dan keterangan ("Per 11 November").
2. **Tambah instansi**, lalu buka instansinya: tulis pertanyaan & jawaban (pratinjau tampil langsung), klik **Simpan**.
   Format jawaban: `1. ` daftar bernomor, `- ` poin, indentasi 2 spasi = bersarang, `**tebal**`, `*miring*`,
   baris `**judul**` = judul kecil, baris `| a | b |` = tabel (`|---|---|` menandai header).
3. **Tandai selesai** bila semua pertanyaan sudah berjawaban. **Mode baca** untuk membaca/mencari/mencetak,
   **Ekspor Word** (A4) lalu **Unduh Word**. **Duplikat materi** untuk rekap versi berikutnya.

Data contoh fiktif untuk mencoba: `flask --app run podcast contoh`.

## Arsip Lembur
Menyimpan liputan kegiatan resmi (data kegiatan, isi berita, foto) lalu membuat satu Word F4:
berita (format penulisan sesuai dokumen yang disetujui: judul 20 pt, baris "Medan ( )", isi 14 pt),
kemudian lembar foto (1–3 foto per halaman, tiap foto seragam 14,25 × 9,5 cm, berjarak 0,5 cm dengan garis
potong putus-putus di tepinya; foto yang proporsinya berbeda dipotong di tengah agar penuh; keterangan & sumber
foto tidak dicetak) untuk dicetak dan digunting.
1. **Arsip Lembur → Kegiatan baru**: isi tanggal, tokoh, kegiatan, judul, SPT terkait (opsional), isi berita.
2. **Foto**: pilih, seret, atau tempel (Ctrl+V). Foto di atas 800 KB dikompres otomatis. Isi keterangan & sumber,
   atur urutan dengan Naik/Turun, centang "Mulai lembar baru" bila perlu.
3. **Buat Word** → **Unduh Word** (`13 Oktober Wali - Zoom Meeting.docx`) atau **Unduh paket ZIP** (Word + SPT).
4. **Unduh banyak sekaligus**: di daftar Arsip Lembur centang beberapa kegiatan (atau "Pilih semua di halaman ini"),
   klik **Unduh terpilih (ZIP)** → `Arsip Lembur <tanggal>.zip` berisi satu folder per kegiatan (Word terbaru + SPT).
   Kegiatan yang belum punya Word tidak bisa dicentang.
   **Buat ulang Word terpilih** membuat ulang Word kegiatan yang dicentang (mis. setelah format berubah) dengan bilah
   progres; kegiatan yang belum lengkap dilewati, Word yang sedang terbuka di Word gagal (tutup lalu ulangi).

**Isi berita** (kartu editor, tetap teks polos: satu baris = satu paragraf): ikon **Salin**, **Potong**, **Hapus**
(merah), dan **Perbesar** di kanan atas. Salin/Potong/Hapus memakai teks yang dipilih, atau seluruh isi bila tidak ada yang dipilih. Potong hanya
menghapus setelah teks masuk clipboard; Hapus tanpa menyalin. Keduanya bisa dibatalkan lewat tombol **Batalkan** atau Ctrl+Z. **Perbesar** membuka isi layar
penuh (Esc/Tutup untuk kembali).

**Simpan otomatis** (bawaan mati; nyalakan lewat sakelar kartu **Pengaturan › Lembur › Arsip Lembur** atau di halamannya, berlaku untuk semua pengguna): perubahan
di formulir kegiatan yang sudah tersimpan disimpan sendiri 1 detik setelah berhenti mengetik. Indikator di samping
tombol Simpan: "Menyimpan…", "Tersimpan otomatis 14.05", atau "Belum tersimpan: judul kosong / tanggal salah / folder
terkunci". Kegiatan baru tetap perlu satu kali **Simpan kegiatan**; foto & keterangan foto tidak ikut. Tokoh baru hanya
didaftarkan saat Simpan manual.

**Cari berita** (kartu di antara Data kegiatan dan Isi berita): satu klik membuka beberapa tab (maks. 6) dengan kata kunci
pendek dari tokoh + kegiatan, ditambah tanggal dan kata penanda sumber, mis. `wakil wali raker pan 29/11/2026 prokopim`
(judul berita sengaja tidak dipakai). Chip **Tokoh** mengeluarkan tokoh dari kata kunci; kata bisa ditambah sendiri.
Bawaan hanya **Google Web** yang dicentang; Instagram Prokopim, Google AI (tanggal angka/huruf), dan Google Gambar
tinggal dicentang bila perlu. Sumber pencarian (termasuk media lain dan pilihan "Dicentang bawaan"), akun Instagram
Prokopim, dan kata penanda sumber diatur di **Pengaturan → Cari berita**.
Browser biasanya hanya membuka satu tab per klik dan memblokir sisanya tanpa bertanya. Bila itu terjadi, muncul
tautan **Buka manual** per tab, beserta langkah mengizinkan pop-up untuk alamat aplikasi (cukup sekali; Chrome/Edge:
ikon pop-up diblokir di kanan bilah alamat → **Selalu izinkan**). Setelah itu semua tab terbuka sekaligus. Tautan berita yang ditemukan bisa disimpan di **Tautan sumber berita** (satu per
baris, maks. 20); tautan ini tidak masuk ke Word.

**Tokoh terdaftar**: isian Tokoh menyarankan nama dari daftar tokoh (paling sering dipakai lebih dulu). Saran terbaik
tampil sebagai teks abu-abu di belakang ketikan: **Tab** memakainya (penulisan terdaftar, kursor tetap di kolom), Tab
berikutnya pindah kolom; **panah atas/bawah** mengganti saran, **Esc** menutup. Huruf besar-kecil, spasi, dan titik
diabaikan (`pj wali` = `Pj. Wali`). Nama yang belum terdaftar memunculkan pesan di bawah kolom: **Tambah ke daftar**
(didaftarkan saat kegiatan disimpan) atau **Pakai sekali saja**; bila mirip nama terdaftar, ditawarkan **Pakai <nama>**.
Daftar awal diisi otomatis dari tokoh di arsip. Ubah nama (bisa sekaligus memperbarui kegiatan lama), gabungkan entri
kembar, atau hapus dari daftar di **Pengaturan → Daftar tokoh**. Arsip bisa disaring per **Tokoh**.

Templat Word: `app/templat_docx/berita.docx` (lihat README di folder itu).

## Lembur › Seragamkan Berita
Untuk berita Lembur LAMA yang dulu dibuat manual di Word (sebelum ada aplikasi).
1. **Alat → Lembur → Seragamkan Berita**, pilih atau seret beberapa Word (.docx) sekaligus → **Baca berkas**.
2. Periksa hasil baca per berkas: tanggal, tokoh, dan kegiatan ditebak dari nama berkas
   (`18 Oktober Bu Wali - Penutupan MFCF.docx`), tahunnya dari tanggal di isi berita. Judul = baris pertama, isi =
   paragraf sampai foto pertama, foto diambil urut; teks di bawah foto disimpan sebagai keterangan foto.
   Berkas yang sudah ada di arsip ditandai dan tidak dicentang.
3. **Masukkan ke Arsip Lembur** → tiap berkas jadi satu kegiatan, Word-nya dibuat ulang dengan format seragam
   (judul 20 pt, `Medan (   )`, isi 14 pt, 3 foto 14,25 × 9,5 cm per lembar). Berkas asli tidak diubah.
   Format `.doc` lama: buka di Word lalu **Simpan Sebagai** `.docx` dulu.

## Buat SPT
Membuat Surat Perintah Tugas (kertas F4, format sama dengan SPT kantor yang dicetak: "Nama / NIP" dalam satu sel) dari isian
formulir dengan templat kantor (`app/templat_docx/spt.docx`).
1. Sekali saja, di **Pengaturan**: isi **Daftar petugas** (nama, NIP & pangkat opsional, jabatan, uraian tugas — satu isian
   per tugas lewat **Tambah tugas**, tugas pertama terisi otomatis di SPT —, "Selalu ikut"; daftar tampil sebagai tabel yang bisa dicari, disaring status/jabatan & diurutkan
   abjad, dibagi per halaman 10/25/50/semua; petugas ditambah & diubah lewat jendela pop-up; **Impor Excel** membaca
   lembar pertama .xlsx/CSV — format daftar absensi kantor dikenali: kolom "NAMA/NIP" dipisah di "/", baris judul bagian
   dilewati, beberapa tugas dalam satu sel dipisah "/"; nama yang sudah ada dilewati atau diperbarui; ada **Unduh templat**
   dengan kolom NIP berformat Teks — NIP yang diketik sebagai angka di Excel kehilangan digit terakhir dan dikosongkan)
   dan **Penandatangan SPT** (jabatan beberapa baris, nama, pangkat/golongan, NIP; satu bawaan; **Ambil dari daftar
   petugas** mengisi nama, NIP, pangkat, dan jabatan sekaligus). Di **Daftar tokoh**,
   isi **Sebutan di SPT** (mis. `Wakil Walikota Medan`); bila kosong, nama tokoh yang dipakai.
2. **Buat SPT → SPT baru**: nomor surat, tokoh (saran Tab seperti di Arsip Lembur), tanggal kegiatan, jam mulai & selesai
   (kosong = "s.d. selesai"), kegiatan, tempat (opsional), tabel petugas, tanggal penetapan (bawaan hari ini),
   penandatangan, dan keluaran Word/PDF.
   Hasil kalimat: `... Wakil Walikota Medan Tahun 2026, pada hari Minggu 6 Desember 2026, pukul 14.30 – 15.30 WIB dengan
   kegiatan ... di ...`.
3. **Tabel petugas**: petugas "Selalu ikut" sudah terisi dan bisa dihapus. Ketik nama → **Tab** memakai saran; jabatan &
   uraian terisi tugas pertama (bisa diubah khusus SPT ini; petugas yang punya beberapa tugas → pilih lewat panah di
   kolom Uraian). Nama yang tidak terdaftar dicetak apa adanya (tanda "Sekali pakai");
   daftar petugas hanya diubah di Pengaturan. Tab di sel terakhir menambah baris; menempel beberapa baris nama di
   kolom Nama membuat satu baris per nama.
4. Hasil: **Buka dokumen** (salinan sementara Word dibuka di komputer ini; bila ada Word & PDF, panah di tombol
   yang sama memilih Word atau PDF), **Cetak dokumen** (sama dengan Ctrl+P), unduh Word/PDF, **Buat ulang** setelah mengubah isian, **Duplikat** (isian tersalin, nomor kosong), **Hapus**,
   dan **Buat kegiatan Lembur dari SPT ini** (tokoh, tanggal, kegiatan, dan SPT terisi di Arsip Lembur). SPT buatan
   langsung bisa dipilih di "SPT terkait" Arsip Lembur. Nomor yang sudah dipakai SPT lain diberi peringatan.

Tabel panjang berlanjut ke halaman berikut: baris judul tabel diulang, baris tidak terpotong, dan blok
"Untuk ... Ditetapkan ... tanda tangan" tidak terpisah halaman.

## Daftar Hadir Lembur
Daftar hadir untuk ditandatangani petugas (kertas F4), dibuat dari data SPT yang sama (hari/tanggal, jam, kegiatan,
tempat, petugas beserta NIP & pangkat dari Daftar petugas).
1. Di formulir **Buat SPT**, centang **Daftar Hadir Lembur** di panel Keluaran dan pilih **Pejabat Pelaksana Teknis
   Kegiatan** di bagian Penetapan (diambil dari daftar Penandatangan SPT; pilihan terakhir diingat). Penandatangan kiri
   ("Mengetahui,") = penandatangan SPT.
2. Klik **Buat SPT** / **Buat ulang SPT**: SPT dan daftar hadir dibuat bersama dalam format yang sama (Word/PDF).
3. Kartu **Daftar Hadir Lembur** di halaman Alat menampilkan semua SPT beserta daftar hadirnya; **Buat** membuka SPT itu
   dengan centang daftar hadir sudah terpasang.
Kolom tanda tangan bernomor bergantian kiri–tengah. Judul (nama tim/bagian) bisa diubah di
`app/templat_docx/daftar_hadir.docx` selama penanda `{...}` tetap ada.

## Pemecah SPT
Memecah satu `.docx` berisi banyak Surat Perintah Tugas menjadi satu berkas per SPT (Word, PDF, atau keduanya).
1. Buka **Pemecah SPT** di halaman Alat, pilih berkas dan keluaran, klik **Analisis berkas**.
2. Periksa **pratinjau** (nomor kembar / tidak terbaca ditandai), hapus centang SPT yang tidak perlu, klik **Proses**.
3. Unduh per berkas atau **ZIP**, **Buka Word** (salinan sementara read-only; simpan hasil edit lewat Simpan Sebagai),
   atau **Buka folder** (`instance/data/spt/<id>/`).

Judul tiap SPT harus paragraf tersendiri "SURAT PERINTAH TUGAS" yang **tebal dan bergaris bawah**.
Nama berkas diambil dari baris "Nomor :"; nomor kembar diberi `(1)`, `(2)`, ...
PDF memakai Microsoft Word (Windows) atau LibreOffice; tanpa keduanya hasil tetap berupa Word.
Di Ubuntu: `sudo apt install libreoffice-writer`.

## Menjalankan
Butuh Python 3.10+ dan [Go 1.26+](https://go.dev/dl/). Pertama kali dijalankan perlu internet untuk mengunduh pustaka Go; setelah itu tidak.

```bash
pip install -r requirements.txt
python run.py
```
Buka alamat yang tercetak di terminal (misalnya http://127.0.0.1:5000).

Saat pertama kali dibuka, aplikasi meminta Anda **membuat akun pertama**. Setelah itu setiap halaman wajib masuk.

Aplikasi otomatis mencari port yang bisa dipakai (5000, 8000, 8080, ...). Port tertentu: `python run.py 8080`.

> **Error "An attempt was made to access a socket in a way forbidden by its access permissions"?**
> Windows mencadangkan port tertentu (Hyper-V/WSL/Docker). `run.py` sudah memilih port lain otomatis.
> Lihat port yang dicadangkan: `netsh interface ipv4 show excludedportrange protocol=tcp`

## Tampilan (Tailwind)
`app/static/css/app.css` adalah **hasil build** dan ikut di-commit, jadi aplikasi bisa jalan tanpa Node.
Node.js hanya dibutuhkan bila Anda mengubah tampilan:

```bash
npm install            # sekali saja
npm run watch:css      # build otomatis selama mengedit template / input.css
npm run build:css      # build sekali (minify) sebelum commit
```
- Sumber CSS: `app/static/src/input.css` (variabel warna tema, kelas komponen `.tombol`, `.lencana`, `.panel`, `.input`).
- Warna tema = CSS variable (`--warna-aksen`, `--latar`, ...) yang dipetakan ke kelas Tailwind (`bg-aksen`, `text-redup`, ...).
- Tema terang/gelap dipilih di halaman **Pengaturan** (Terang / Gelap / Ikuti sistem), disimpan di browser.

`app/static/js/app.js` juga **hasil gabungan** dan ikut di-commit. Sumbernya satu berkas per fitur di `app/static/src/js/`
(nomor berkas = nomor "app.js bagian N" di komentar, urutannya di `urutan.json`). Setelah mengubahnya (cukup Node.js, tanpa `npm install`):

```bash
npm run watch:js       # gabung ulang otomatis selama mengedit
npm run build:js       # gabung sekali sebelum commit
```

## Akun & keamanan
- Kata sandi disimpan sebagai hash (scrypt), bukan teks asli. Database: `instance/superapp.db` (tidak ikut git).
- Semua formulir dilindungi token CSRF; percobaan masuk yang salah tercatat di Log.
- Ganti kata sandi di halaman **Akun**; sesi di browser lain otomatis keluar.
- **Lupa kata sandi:** dari folder proyek jalankan
  ```bash
  python run.py reset-sandi <nama_pengguna>
  ```
- Backup data cukup dengan menyalin folder `instance/`.

## Fitur tampilan
- **Sidebar** satu-satunya navigasi: profil (nama + peran, ke halaman Akun), Cari, lalu Beranda, Alat, Arsip, Panduan.
  Saat menu dilebarkan tampil alat **Disematkan** lalu **Direktori** (Alat › tahun › bulan, seperti VS Code; klik bulan
  menampilkan isi bulan itu saja).
  Di bawah hanya **Pengaturan** — Log, Cadangan, dan semua hal teknis ada di dalamnya. Menu bisa diciutkan (diingat browser).
- **Pengaturan** dikelompokkan dalam tab: **Umum** (Tampilan, Akun), **Lembur** (Arsip Lembur, Cari berita), **Daftar Nama** (Daftar
  tokoh, Daftar petugas, Penandatangan SPT), **Sistem** (Log proses, Cadangan). Tab terakhir yang dibuka diingat. Simpan
  otomatis Arsip Lembur bisa langsung dinyalakan/dimatikan dari sakelar di kartunya.
  Di ponsel sidebar diganti navigasi mengambang di tengah bawah: Beranda, Alat, Pengaturan.
- **Beranda**: alat disematkan & terakhir dipakai (geser ke samping, maks. 5), dan **Histori berkas** (10 berkas terbaru
  buatan Anda, bisa dicari). Semat/lepas alat lewat ikon pin di kartu halaman Alat atau Beranda.
- **Arsip**: semua berkas Word/PDF hasil alat, bisa dicari dan disaring per alat (dan per bulan dari Direktori).
- **Ctrl+P** di halaman kegiatan Lembur, SPT, surat Boarding Pass, atau hasil Gabungkan PDF: isian disimpan, Word dibuat
  ulang, lalu pratinjau cetak browser langsung menampilkan dokumennya (PDF dari Word/LibreOffice). Bisa dimatikan di
  Pengaturan › Tampilan.
- **Alt+Shift+N** = buat baru: di halaman alat langsung formulir baru alat itu; di halaman lain muncul pilihan
  (Kegiatan Lembur, Materi Podcast, Seragamkan Berita).
- **Perpindahan halaman**: halaman baru muncul di atas yang lama tanpa jeda kosong; di Pengaturan hanya isi tab yang berganti. Di
  Chrome/Edge, halaman sudah diambil saat kursor berhenti di tautannya atau saat tautan mulai ditekan. Pengambilan itu tidak mengubah
  apa pun di server (`inti/dulu.go`). Browser lain berpindah halaman seperti biasa.
- **Notifikasi pop-up** di kanan atas: melayang di atas halaman, menutup sendiri, berhenti saat disorot.
  Dari server: `flash("Pesan", "sukses" | "info" | "galat")`. Dari JavaScript: `notifikasi("Pesan", "sukses")`.
- **Halaman masuk**: formulir 60% kiri, gambar 40% kanan, satu layar tanpa scroll.
  Panel kanan memakai `app/static/img/masuk.jpg` (atau `.png` / `.webp`) bila ada; tanpa gambar tampil pola polos.

## Log proses & lokasi simpan terakhir
Halaman **Log** (Pengaturan › Log proses) berisi satu tabel: waktu, modul, proses, status, dan **lokasi simpan**.
Lokasi simpan terakhir ditandai lencana *Terakhir*; setiap lokasi punya tombol *Buka folder* & *Salin lokasi*.
Modul mencatat proses dengan satu baris:

```python
from app.log_proses import catat

catat("pemecah-spt", "Memecah 12 SPT", lokasi=r"D:\Arsip\SPT\2026-11")
catat("pemecah-spt", "Gagal membaca file", status="gagal", detail=str(galat))
```
Status hanya `"sukses"` atau `"gagal"`; di tabel Log hanya proses gagal yang diberi lencana.
Aktivitas akun (masuk, percobaan gagal, ganti sandi) sudah tercatat otomatis.

## Struktur folder
```
run.py                      # peluncur: membangun lalu menjalankan program Go
inti/                       # program inti Go: login, hak akses, keamanan, halaman inti, Pengaturan, API, skema database
package.json                # skrip build Tailwind dan penggabung JS
app/
  __init__.py               # app factory, konfigurasi, halaman galat
  auth.py                   # halaman Akun dan foto profil (masuk/keluar/ganti sandi: inti/masuk.go)
  keamanan.py               # token CSRF formulir alat
  db.py                     # koneksi SQLite (skema: inti/skema/)
  log_proses.py             # catat() riwayat proses & lokasi simpan
  modules_registry.py       # DAFTAR MODUL — satu-satunya tempat menambah modul
  routes.py                 # filter templat, cetak, impor Excel (halaman inti: inti/halaman.go, atur.go)
  waktu.py                  # sapaan & tanggal Bahasa Indonesia
  templates/
    base.html               # kerangka: sidebar + konten (atau tanpa sidebar sebelum masuk)
    dashboard.html (Beranda), arsip.html, panduan.html, alat.html, log.html, modul_dev.html, galat.html, pengaturan/ (index + sub-halaman)
    auth/                   # masuk, siapkan, akun
    komponen/               # sidebar, ui (makro), ikon SVG
  static/
    src/input.css           # SUMBER CSS Tailwind (edit ini)
    css/app.css             # hasil build (jangan diedit)
    src/js/                 # SUMBER JS, satu berkas per fitur (edit ini)
    js/app.js               # hasil gabungan (jangan diedit)
app/modul/buat_spt/         # Buat SPT: templat (pembuat spt.docx), dokumen (pengisi Word), teks, pengaturan, layanan, routes
app/modul/pemecah_spt/      # Fitur 1: pemecah, penamaan, pdf, layanan, routes
app/modul/arsip_liputan/    # Fitur 2: teks, foto, ekspor, kelengkapan, cari_berita, tokoh, layanan, routes
app/modul/data_podcast/     # Fitur 3 (induk Data): materi/ = Materi Podcast (pengurai, ekspor, layanan, routes)
app/modul/protokol/         # induk Protokol: boarding_pass/ = Penggantian Boarding Pass (templat, dokumen, layanan, routes)
app/modul/utilitas/         # Fitur 4 (induk Utilitas): gabung_dokumen/ = Gabungkan PDF (penggabung, layanan, routes),
                            #   perkecil_berkas/ = Perkecil Berkas (pengecil, layanan, pekerja, routes)
app/templat_docx/           # templat Word berita (berita.docx), SPT (spt.docx), daftar_hadir.docx, boarding_pass.docx
tests/                      # uji otomatis: python -m unittest -v
```

## Uji otomatis
```bash
python -m unittest -v
```
Memakai `unittest` bawaan Python dan folder data sementara (database asli tidak tersentuh).

## Menambah modul baru
Tambahkan satu entri di `MODUL` pada `app/modules_registry.py`:

```python
{
    "id": "rekap-absensi",            # dipakai di URL: /modul/rekap-absensi
    "nama": "Rekap Absensi",
    "deskripsi": "Satu kalimat untuk kartu di halaman Alat.",
    "tujuan": "Paragraf singkat di halaman modul.",
    "ikon": "dokumen-pecah",          # nama ikon di komponen/ikon.html
    "status": "pengembangan",         # atau "siap"
    "url": None,                      # isi alamat halaman asli bila status "siap"
    "urutan": 3,
    "rencana": ["Butir 1", "Butir 2", "Butir 3"],
},
```
Muat ulang browser: kartu baru langsung muncul di halaman Alat dan halamannya otomatis tersedia (dan otomatis dilindungi login).
Bila memakai kelas Tailwind baru di template, jalankan `npm run build:css`.
