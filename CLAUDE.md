# CLAUDE.md — Super App Prokopim

Konteks untuk asisten AI yang bekerja di repo ini. Baca seluruhnya sebelum mengubah kode.

## Tentang proyek
"Super App Prokopim": kumpulan tools kerja pribadi untuk pegawai instansi pemerintah (Bagian Prokopim),
berjalan **lokal** di komputer pengguna (Windows), dibuka lewat browser di `http://127.0.0.1:<port>`.
Rencana: aplikasi akan dipindah ke **server Ubuntu** — urusan deploy ada di branch `Deploy` (lihat "Deploy").
Setiap fitur = satu **modul** yang terdaftar di registry dan tampil sebagai kartu di halaman Alat.

## Snapshot sebelum perubahan besar (2027-01-01)
Keadaan terakhir saat SELURUH backend masih Python (Flask + SQLite), semua uji lulus. Titik kembali bila perubahan besar gagal:
- `main`   = commit `eec14e367b8f5d536f4afc46a77cfb79a05c8074`
- `Deploy` = commit `06941e7ea0661687066e8085484740fa2ac1390b` (isi sama + berkas server; fitur beta mati)
- Isi: 15 alat dalam 5 kategori (11 siap, 4 beta: Kontak OPD, Kata Sambutan, Surat Disposisi, Absensi OS) + Laporkan Bug &
  Sarankan Fitur (beta); ±24.000 baris Python, 247 rute, 40 tabel, 84 templat, 32 berkas uji.
- Data TIDAK termasuk snapshot git: cadangkan `instance/` lewat halaman Cadangan.

- Branch `main-python` (`d335b16`, kode sama dengan `eec14e3` + catatan ini) = snapshot itu di GitHub. JANGAN diubah. Nama `main/python` tidak
  bisa dipakai karena git menolaknya selama ada branch `main`.

Arah berikutnya (keputusan pengguna): **Go = backend inti**, **Python = pembuat dokumen & modul yang sudah ada**, bertahap, tampilan tetap,
SQLite. Acuan tunggal: **`docs/rencana-go.md`** (tahapan, keamanan, database, catatan kemajuan; perbarui setiap ada perubahan).
Tahap 0–6 SELESAI (2027-01-01). Pengguna menyatakan sudah menguji Tahap 1–3; Tahap 4–6 baru diperiksa di Ubuntu, belum di Windows.
**Satu aturan = satu tempat.** Go (`inti/`): login, sesi, CSRF formulirnya, sandi, pembatas percobaan, hak fitur & tim, header keamanan, Beranda, Alat, Arsip, Cari, Log, Panduan, Pengaturan,
Pengguna, API. Python (`app/`): semua alat beserta datanya, dokumen, Cadangan, halaman Akun + foto, impor Excel, masukan (beta). Python TIDAK bisa dijalankan sendiri: setiap permintaan tanpa kunci
dari Go dijawab 403. Alat baru penghasil dokumen = Python, selain itu Go. Kode Go: tanpa Prisma, usahakan tanpa raw query (go-jet), templat Jinja yang sama lewat MiniJinja.
**Yang sengaja ada di dua bahasa** karena dipakai kedua sisi (ubah keduanya, dijaga uji kesamaan di tests/test_inti.py): pembakuan nama & tugas (`app/nama.py`, `tokoh.normal`, `rapikan_tugas` <-> `nama.go`),
pengurai kata/tanggal pencarian (`app/kueri.py` <-> `kueri.go`), teks polos jawaban (`materi/pengurai.py` <-> `jawaban.go`), batas panjang isian (`atur.go`), sidik `?v=` (`statis.go`), format tanggal (`waktu.go`), dan filter templat (`templat.go`).

## Pengguna & gaya kerja
- Berpengalaman membuat website, **belum pernah memakai Python** → beri komentar kode berbahasa Indonesia,
  jelaskan konsep Python/Flask bila perlu.
- Antarmuka & teks UI **sepenuhnya Bahasa Indonesia**. Nama variabel/fungsi juga Bahasa Indonesia
  (`ambil_db`, `catat`, `tombol`, `lencana`, ...).
- Bekerja **langsung di branch `main`** (sudah diizinkan) — fokus DEVELOPMENT; `main` tidak berisi berkas deploy.
  Branch `Deploy` = main + berkas server (lihat "Deploy"). Branch `claude/happy-pascal-l5d8dh` = arsip
  placeholder lama, jangan disentuh.
- Komunikasi dengan pengguna dalam Bahasa Indonesia, ringkas. Perintah terminal dalam blok `bash` terpisah.
- Pengguna sering mengirim daftar perubahan bernomor; kerjakan semua, laporkan per nomor.
  Bila ada poin kosong/terpotong, kerjakan sisanya lalu tanyakan.

## Stack & batasan
- Python 3.10+, Jinja2, SQLite (`sqlite3` bawaan). Dependensi Python yang **disetujui**: `flask`,
  `python-docx` (membawa `lxml`), `Pillow`, `pypdf` (Python murni; HANYA untuk membaca/menggabung PDF di
  Gabungkan PDF dan memperkecil gambar di dalam PDF di Perkecil Berkas — tanpa paket tambahan seperti `cryptography`,
  jadi PDF terenkripsi AES/bersandi ditolak sebagai "terkunci kata sandi"). Tidak ada yang lain (lihat `requirements.txt`).
- PDF dibuat **tanpa paket Python**: Windows → Microsoft Word lewat PowerShell/COM; Linux/Windows tanpa Word →
  LibreOffice `soffice --headless`. Bila keduanya tidak ada, hasil tetap Word dan batch berstatus "sebagian".
- **Tailwind CSS v4 lewat paket npm** (`@tailwindcss/cli` 4.3.2) — BUKAN CDN.
  Hasil build `app/static/css/app.css` **di-commit** agar aplikasi jalan tanpa Node & tanpa internet.
- JS biasa (tanpa framework), satu berkas `app/static/js/app.js` = HASIL GABUNGAN `app/static/src/js/` (JANGAN diedit manual; di-commit seperti app.css).
  **"app.js bagian N" = `app/static/src/js/NN-*.js`** (bagian 5 = `05-tombol-progres.js`). Ubah di sana lalu `npm run build:js` (Node tanpa paket,
  `alat_dev/gabung_js.mjs`). Semua berkas disambung apa adanya menurut `urutan.json` ke dalam SATU fungsi: variabel & fungsi dipakai bersama, jadi urutan penting
  dan nama tingkat atas tidak boleh kembar. Bagian baru = berkas bernomor berikutnya + baris di `urutan.json`. Bagian 19 = tampilkan kata sandi; editor fokus Materi Podcast
  yang dulu juga bernomor 19 (masih disebut begitu di `materi/instansi.html`) = 17b di `17-editor-pertanyaan.js`. Dijaga tests/test_gabung_js.py.
- **Lenis** 1.3.32 (gulir halus, diminta pengguna) = salinan `app/static/js/lenis.min.js` dari npm, di-commit, JANGAN disunting; dipasang di app.js
  bagian 47. HANYA gulir halaman dengan roda mouse: area ber-`overflow` & dialog modal dikenali otomatis dan tetap gulir bawaan, begitu juga
  layar sentuh & keyboard; mati saat reduced-motion. Kecepatan = `lerp`. Gulir lewat kode cukup `scrollIntoView` seperti biasa.
- Tanpa CDN / font / skrip eksternal. System font stack. Ikon & ilustrasi = SVG inline.
- Jangan menambah dependensi Python lain tanpa persetujuan pengguna.
- `subprocess` selalu dengan daftar argumen, tanpa `shell=True`; jalur lewat `pathlib`.
- Jangan mengubah/menghapus file di luar folder proyek.

## Menjalankan
```bash
pip install -r requirements.txt
python run.py            # butuh Go 1.26+: membangun bin/prokopim lalu menjalankannya dengan muat ulang otomatis; port otomatis atau: python run.py 8080
npm run build:inti       # membuat bin/prokopim saja (bin/ tidak ikut git)
bin/prokopim             # menjalankan tanpa membangun ulang (menyalakan Python sendiri)
npm install              # sekali, hanya bila mengubah tampilan
npm run watch:css        # build CSS otomatis saat mengedit template / input.css
npm run build:css        # build minify — WAJIB dijalankan sebelum commit bila kelas Tailwind berubah
npm run watch:js         # menggabungkan ulang app.js setiap app/static/src/js berubah (tanpa npm install)
npm run build:js         # sekali; WAJIB sebelum commit bila app/static/src/js berubah
python run.py reset-sandi <nama_pengguna>          # lupa kata sandi
python -m unittest -v    # uji otomatis lewat program Go sungguhan (butuh Go; wajib lulus sebelum commit)

# Cadangan (lihat bagian "Cadangan & pemulihan")
flask --app run cadangan buat [--jenis lengkap|database] [--ke FOLDER]   # tanpa batas 300 MB
flask --app run cadangan periksa <berkas.zip>     # validasi penuh (tanda, struktur, hash, database), tidak mengubah apa pun
flask --app run cadangan pulihkan <berkas.zip>    # HANYA saat aplikasi mati; ketik PULIHKAN untuk lanjut
flask --app run cadangan reset-sandi              # lupa kata sandi cadangan
```
Sandi cadangan dibaca dengan `getpass`, atau dari variabel lingkungan `SUPERAPP_SANDI_CADANGAN` (untuk penjadwalan
buat/periksa/pulihkan; tidak dipakai reset-sandi). Jangan menaruh variabel itu di berkas yang ikut git.
Port yang dicadangkan Windows (galat 10013, Hyper-V/WSL) dilewati `inti/main.go` dengan mencoba port lain.

## Struktur
```
run.py                         peluncur: membangun & menjalankan inti/ ; `app` untuk perintah terminal (flask --app run cadangan ...)
package.json                   skrip build Tailwind
inti/                          PROGRAM INTI GO (docs/rencana-go.md): main.go (bendera, port, berhenti rapi), python.go (menyalakan,
                               menjaga, mematikan Python; kunci acak per nyala), pintu.go (proxy, header keamanan & CSP untuk SEMUA jawaban, buang header palsu,
                               halaman 503), statis.go (/static: sidik ?v= = SAMA dengan _pasang_cache_statis; jenis berkas baru -> tambah di jenisStatis),
                               kompresi.go (gzip HANYA untuk CSS/JS [sekali per isi, disimpan di memori] & halaman HTML dari Go maupun Python; JSON, unduhan, potongan Range, gambar,
                               dan jawaban yang sudah ber-Content-Encoding apa adanya -> tidak ganda dengan nginx/Cloudflare)
                               dulu.go (HALAMAN DIAMBIL SEBELUM DIKLIK: lihat "Ambil halaman lebih dulu")
                               Tahap 2: gerbang.go (SEMUA permintaan selain statis: sesi, akun nonaktif, wajib ganti sandi, hak fitur menurut awalan alamat blueprint,
                               area Admin; hasilnya dikirim ke Python lewat X-Inti-Akun [id, admin, fitur, tim, sematan]/-Tolak/-Galat/-Nonce; Python tidak menilai ulang), masuk.go (/masuk, /siapkan,
                               POST /keluar & /akun), sesi.go (cookie format Flask, dibaca & ditulis kedua sisi), sandi.go (hash werkzeug, aturan sandi, pembatas), reset_sandi.go (perintah reset-sandi), data.go
                               (SEMUA query, go-jet; JANGAN SQL mentah), templat.go (MiniJinja atas app/templates; url_for = alamatHalaman). tabel/ = HASIL alat/tabel dari skema
                               (jangan diedit; kolom pengguna/log_proses/akses_fitur berubah -> jalankan ulang, dijaga uji)
                               Tahap 3: halaman.go (/, /alat + sematkan, /arsip + pohon, /cari + saran, /log + buka, /panduan + tutorial, /modul; gagal dirangkai ->
                               halaman 500 + catatan "inti: ... GET /..." = CACAT), katalog.go (daftar alat, pola alamat
                               [url_for], tutorial dll. DIKIRIM Python, tidak disalin), hak.go, berkas.go, cari.go + kueri.go (penyedia Cari baru = tulis juga di sini),
                               jawaban.go (= pengurai.teks_polos), waktu.go. Templat bersama: TANPA metode Python pada string/dict (.get, .split, .startswith) ->
                               filter/fungsi yang ada di kedua sisi (|inisial, di_alamat(), |default); filter/fungsi baru -> templat.go juga
                               Tahap 4: skema/ (SKEMA DATABASE bernomor: 0001_dasar.sql, ...; lihat "Mengubah skema"), atur.go (halaman & formulir Pengaturan; formulir baru = daftarkan di
                               cariFormulirAtur), daftar_nama.go (tokoh, petugas, penandatangan, pegawai OS), akun.go (Pengguna), nama.go (nama_rapi, normal, mirip, templat URL), data_atur.go
                               (query-nya; satu kiriman = satu transaksi lewat g.perbarui). Templat bertingkat: impor makro DI DALAM blok
                               Tahap 5: api.go (/api/v1: daftar rute ruteV1; TANPA cookie, token Bearer; galat {"galat": {kode, pesan}}; unduhan = rute alat di Python
                               lewat cookie sekali pakai), perangkat.go (token per perangkat: hanya hash, penyegar berganti tiap dipakai; halaman /pengaturan/perangkat).
                               Kontrak = docs/openapi.json: rute/kolom berubah -> ubah keduanya (dijaga tests/test_api.py)
app/skema.py                   menerapkan inti/skema/*.sql untuk perintah terminal dan uji; versi = PRAGMA user_version
app/di_belakang.py             sisi Python-nya: Pintu (WSGI, dipasang di SETIAP create_app: tanpa X-Inti-Kunci = 403; X-Inti-Alamat -> REMOTE_ADDR; akun & keputusan Go -> environ inti.*;
                               /__inti/siap = katalog.keterangan()), python -m app.di_belakang (hanya dijalankan Go)
app/katalog.py                 yang DIKIRIM ke Go saat menyala: daftar alat + awalan alamat, pola rute, TAB_PENGATURAN & TAB_SUB, PENYEDIA (kelompok Cari, urut tampil), HALAMAN_TETAP, tutorial
app/alamat_inti.py             endpoint milik Go didaftarkan agar url_for(...) di templat & Python tetap berfungsi (fungsinya 404); rute Go baru yang ditautkan templat -> tambah di sini
app/kueri.py                   pengurai kata & tanggal untuk kolom cari di halaman alat; syarat_sql() (SELALU ber-binding, JANGAN menyusun SQL dari teks pengguna)
app/__init__.py                create_app(): config, secret key di instance/, blueprint, halaman galat; _pasang_cache_statis(): url_for('static')
                               otomatis + ?v=<sidik isi 10 heksa> dan alamat bervers SAAT INI dikirim max-age 1 tahun (tanpa/beda versi =
                               tanya ulang) — JANGAN menulis alamat /static/... manual di templat; selalu url_for
app/modules_registry.py        DAFTAR MODUL (sumber tunggal) + STATUS_LABEL; url_baru (+ nama_baru) = tujuan Alt+Shift+N di halaman
                               alat itu; DIALOG_BUAT_BARU = pilihan dialog di halaman lain (Lembur, Materi Podcast, Seragamkan); field `induk` (None = tingkat atas). Modul yang
                               punya anak = KARTU KATEGORI di halaman Alat (tanpa halaman sendiri; wajib `warna` + ikon "padat-<id>"), kartu
                               anaknya tampil setelah kategori dibuka. Kelompok saat ini: "Lembur" (id berita: Buat SPT, Daftar Hadir Lembur, Pemecah SPT,
                               Arsip Lembur, Seragamkan Berita), "Data" (id data_podcast, jangkar data: Materi Podcast, Kontak OPD [beta]), "Protokol" (id protokol:
                               Penggantian Boarding Pass, Jadwal Kegiatan, Kata Sambutan [beta], Surat Disposisi [beta]), "Utilitas" (id utilitas: Gabungkan PDF, Perkecil Berkas), dan "Kepegawaian" (id kepegawaian, url
                               /alat#kepegawaian tanpa blueprint induk: Laporan Presensi Mandiri [id presensi_mandiri], Absensi OS [beta]); modul_dev.html menyembunyikan "Rencana fitur" bila rencana kosong; kelompok_alat(), modul_utama(), anak_dari()
app/routes.py                  filter & data kerangka templat, GET /cetak/<token>, impor Excel petugas & pegawai OS + templat.xlsx (sisanya di Go: halaman.go, atur.go, daftar_nama.go). Perilaku halaman Go:
                               blueprint "utama": / (BERANDA; endpoint tetap "dashboard"), /alat (kartu modul + tombol pin),
                               POST /alat/sematkan (modul, aksi=sematkan|lepas, kembali [hanya jalur lokal "/..."]; judul kelompok/id
                               asing -> 404), /arsip (?q=&alat=&bulan=YYYY-MM&hal=; semua berkas hasil yang boleh dilihat), /arsip/pohon?simpul=
                               (fragmen Direktori sidebar, no-store; kunci tak sah -> 404), /panduan (PUSAT BANTUAN: 3 kartu
                               [Sarankan Fitur Baru & Laporkan Bug = Beta (app/masukan), hilang bila BETA_AKTIF False; Hubungi = WhatsApp], FAQ = fungsi tiap
                               alat dari fitur.kelompok_boleh(), kartu Tutorial [judul saja]) + /panduan/tutorial/<slug> (SATU halaman per tutorial, tutorial lain di samping; /panduan/tutorial lama -> /panduan; isi app/panduan_isi.TUTORIAL: video +
                               langkah + detail; app/static/panduan/umum/<slug>.mp4+.jpg dari alat_dev/panduan),
                               context processor sematan_sidebar()/akar_direktori()/buat_baru(), pencatatan "Terakhir dipakai" di inti/dulu.go,
                               /log, /log/<id>/buka, /modul/<id>,
                               /pengaturan?tab=umum|lembur|daftar-nama|sistem (TAB tautan biasa dirender server + grid kartu navigasi &
                               jumlah ringkas; tab tak dikenal/kosong -> tab terakhir di session["tab_pengaturan"] -> umum;
                               TAB_PENGATURAN + TAB_SUB [bagian -> tab, SATU sumber untuk kartu di halaman depan DAN breadcrumb]
                               dekat SUB_PENGATURAN; remah_pengaturan(bagian) = [Pengaturan, <Tab>] -> /pengaturan?tab=<tab>,
                               context processor, dipakai _sub.html, log, cadangan/*, akun; kartu Arsip Lembur punya toggle
                               role=switch ke POST simpan_pengaturan_arsip_lembur dengan kembali=/pengaturan?tab=lembur — HANYA
                               alamat tab yang ada di TAB_PENGATURAN diterima, selain itu ke sub-halaman; kartu Cadangan: status
                               perlu_cadangan() berlencana bg-dev-latar) dan sub-halaman GET /pengaturan/tampilan (tema +
                               #pintasan-cari), /arsip-lembur (toggle Simpan otomatis; POST simpan_pengaturan_arsip_lembur), /cari-berita,
                               /tokoh, /petugas, /penandatangan (SUB_PENGATURAN + _halaman_sub(bagian);
                               breadcrumb Pengaturan › <Tab> › sub; tiap sub-halaman berdaftar = panel formulir isian di ATAS lalu PANEL
                               DAFTAR terpisah di bawahnya dengan kolom cari (makro kepala_daftar di pengaturan/_daftar.html,
                               data-saring + data-saring-teks); pengaturan berdaftar BARU = sub-halaman baru + kartu, bukan bagian di
                               halaman depan; aksi POST & galat 400 kembali ke sub-halamannya lewat _ke()), POST /pengaturan/cari-berita (akun IG + kata penanda; galat
                               per kolom, tidak disimpan sebagian), POST /pengaturan/sumber-cari
                               (tambah; galat inline per field), POST /pengaturan/sumber-cari/<id> (aksi=simpan|aktif|nonaktif|
                               naik|turun|hapus; naik/turun → ?fokus=<aksi>-sumber-<id>), POST /pengaturan/tokoh (tambah),
                               POST /pengaturan/tokoh/<id> (aksi=ubah [nama_<id>, sebutan_<id> = "Sebutan di SPT", perbarui_<id>=1
                               → kegiatan ikut diganti]|gabung [tujuan_<id>; sebutan kosong mewarisi]|hapus [hanya dari daftar;
                               kegiatan tetap]), POST /pengaturan/petugas (+ /<id> aksi=simpan|naik|turun|hapus; kolom
                               berakhiran _pt_<id> / _pt_baru; POST /hapus petugas=<id>.. = hapus terpilih) → /pengaturan/petugas
                               (PENGECUALIAN pola panel-formulir-di-atas: TANPA formulir di halaman; bilah alat = saring Status &
                               Jabatan [select data-saring-pilih] + Urutkan abjad [select data-urut-pilih, app.js bagian 31] +
                               "Tambah petugas" = modal <dialog id="dialog-tambah-petugas"> [data-buka-dialog, bagian 32; tanpa JS
                               ?tambah=1]; ?ubah=<id> atau isian ditolak -> modal Ubah/Tambah terbuka [dialog open data-dialog-awal];
                               baris cari + Hapus terpilih + "Menampilkan N dari M" [data-saring-hitung]; di bawah tabel HALAMAN
                               <nav data-halaman-tabel> [app.js bagian 34; 10/25/50/Semua, localStorage "petugas-per-halaman"]; TABEL lebar: centang + Nama
                               lekat [sel-lekat], NIP, Pangkat, Jabatan, Uraian Tugas 1..n [n = maks(2, tugas terbanyak) lewat
                               _data_petugas(), juga pilihan_jabatan], aksi lekat kanan md ke atas), POST /pengaturan/penandatangan (+ /<id>
                               aksi=simpan|bawaan|hapus; kolom _ttd_<id> / _ttd_baru) → /pengaturan/penandatangan
                               (isian_ttd: select "Ambil dari daftar petugas" name dari_petugas<akhiran> [data-isi-dari-petugas,
                               app.js bagian 35 mengisi kolom & melepas name; tanpa JS pengaturan.baca_penandatangan mengisi
                               kolom KOSONG dari petugas itu]), POST /pengaturan/petugas/impor (multipart berkas + bila_ada=
                               lewati|perbarui; BATAS_IMPOR_PETUGAS 5 MB di batas_khusus; dibaca di memori, TIDAK disimpan; galat
                               berkas -> flash + ?impor=1 [dialog-impor-petugas terbuka]; ringkasan + rincian RINCIAN_IMPOR_MAKS
                               baris di flash; catat "Impor petugas" tanpa lokasi), GET /pengaturan/petugas/templat.xlsx
app/alamat_lama.py             ALAMAT YANG PERNAH DIGANTI, dipasang tanpa batas waktu: blueprint "alamat_lama" /podcast/materi|opd/... -> /data/materi|kontak/...
                               (307 agar formulir & unggahan dari halaman lama ikut terkirim; hak akses diperiksa di alamat baru; dilewati
                               progres.mulai), TAB_PENGATURAN_LAMA (spt -> daftar-nama), KELOMPOK_CARI_LAMA (kegiatan -> arsip-lembur).
                               Mengganti alamat lagi = tambahkan di sini + uji
app/masukan/                   LAPORKAN BUG & SARANKAN FITUR (BETA, bukan modul registry; blueprint "masukan" hanya didaftarkan bila BETA_AKTIF):
  isian.py                       murni: KOLOM_BUG, KOLOM_FITUR (4 langkah), STATUS (baru|diproses|selesai|ditolak); satu daftar kolom untuk
                                 formulir, validasi, rincian, dan email
  layanan.py                     tabel masukan (isian = JSON, catatan = log teknis, surel = mati|antre|terkirim|gagal), masukan_lampiran (berkas acak
                                 di instance/data/masukan/<id>/; bug = gambar saja, saran juga pdf/docx/xlsx; maks. 5 x 10 MB), masukan_dibaca
                                 (per Admin); susun_catatan() = galat server + log_proses MILIK PELAPOR (tanpa lokasi berkas); maks. 10 kiriman per
                                 akun per jam; kirim_latar() = email di thread (gangguan jaringan diulang 2x)
  catatan_galat.py               logging.Handler di app.logger: 50 galat terakhir di memori, per akun
  surel.py                       SMTP smtplib (TLS wajib, 465|587); pengaturan + sandi aplikasi di instance/surel.json (0600, DI LUAR database:
                                 tidak ikut Cadangan; sandi tidak pernah dikirim ke browser; server/pengirim berubah = sandi wajib diketik ulang)
  routes.py                      /panduan/laporkan-bug (?dari=&alat=, tautan juga di halaman galat 5xx), /panduan/sarankan-fitur, /panduan/kiriman (milik
                                 sendiri), /panduan/kiriman/<id> (pengirim | Admin; log teknis hanya Admin) + /lampiran/<lid>; Admin: /notifikasi
                                 (lonceng + angka di sidebar & nav ponsel), POST /notifikasi/<id> (status, balasan), /<id>/kirim-ulang, /baca-semua,
                                 /pengaturan/email-masukan (aksi=simpan|uji|matikan). WhatsApp = tautan chat saja (keputusan pengguna)
app/templates/masukan/         bug, fitur (form[data-form-langkah], app.js bagian 41; tanpa JS semua langkah tampil), kiriman, notifikasi, rincian,
                               surel, _isian & _daftar (makro)
app/foto_profil.py             foto profil pengguna: simpan JPEG PROPORSIONAL (object-fit:cover saat tampil = anti distorsi) di
                               instance/data/profil/<uid>-<token>.jpg, nama di pengguna.foto; jalur() aman; dilayani auth.foto_profil_tampil
app/panduan_isi.py             isi halaman Panduan: WHATSAPP + wa_link() (0->62) & daftar TUTORIAL (slug=nama berkas video,
                               judul, ringkas, langkah, detail). FAQ fungsi alat TIDAK di sini (dari registry di routes)
alat_dev/panduan/              ALAT PENGEMBANGAN (bukan bagian aplikasi; TIDAK dipasang di server): perekam video Panduan
                               (Playwright + ffmpeg; package.json sendiri). rekam.sh -> server.py (instance sementara + data
                               FIKTIF + kursor tiruan) -> keluar/*.webm; jadikan.sh -> app/static/panduan/umum/*.mp4+.jpg.
                               Rekam ulang bila tampilan berubah; hasil MP4 yang di-commit
alat_dev/pembanding/           ALAT PENGEMBANGAN: banding.py mengirim ±3.500 permintaan yang sama ke DUA server (--a = versi lama, mis. dari git worktree; --b = versi baru; 4 akun +
                               tanpa masuk; data fiktif data_uji.py; alur unggah/cetak/unduh & akun alir.py) dan melaporkan beda status/header/cookie/isi. Pakai saat mengubah
                               inti/ tanpa mengubah perilaku: hasilnya harus `SAMA` (juga dengan SUPERAPP_SERVER=1; --bagian telusur|cari|inti|alir|akun|atur [formulir Pengaturan + isi database] = jalankan sebagian, bisa serentak di port berbeda); tabel/kolom baru -> tambah isinya di data_uji.py
app/berkas.py                  ALAT_BERKAS, ALAT_TERBUKA, RUTE (detail & unduh per alat; dikirim ke Go) dan akar Direktori sidebar. ISINYA di inti/berkas.go: satu SELECT per alat (BUKAN Perkecil Berkas)
                               berkolom seragam -> UNION ALL; "milik" = Histori berkas Beranda (hanya buatan pengguna), "terlihat" = Arsip (data tim & data bersama + milik sendiri). Alat baru: kolomnya di
                               berkas.go + RUTE di sini. Unduh/detail = rute MODUL. Direktori: folder per ALAT_BERKAS -> tahun -> bulan bertautan; TANPA berkas di pohon
app/cetak.py                   CETAK LANGSUNG Ctrl+P: siapkan(sumber .docx|.pdf, uid) -> PDF SEMENTARA instance/tmp/cetak/<token>/
                               cetak.pdf (docx lewat pemecah_spt/pdf.py = Word/LibreOffice; tata letak sama dengan Word) +
                               pemilik.json; jalur_pdf(token, uid) hanya pemilik (POLA_TOKEN); sapu() > UMUR_DETIK 1 jam; jawab()/
                               jawab_pdf() = JSON {ok, pesan, url} no-store. Tanpa tabel DB (Cadangan tidak terdampak). Rute cetak
                               per alat (POST, isian formulir ikut, MEMBUAT ULANG Word dulu): /liputan/<id>/cetak (simpan seperti
                               simpan-otomatis + wajib lengkap + ekspor), /buat-spt/<id>/cetak & /protokol/boarding-pass/<id>/cetak
                               (simpan_dan_buat; PDF hasil dipakai bila ada), /utilitas/gabung/hasil/<id>/cetak (PDF hasil);
                               GET /cetak/<token> (utama.cetak_pdf, INLINE). Pemecah SPT tidak memakai Ctrl+P
                               BUKA PRATINJAU (penyimpanan PDF sama): jawab_pratinjau(susun, uid) = susun(folder kerja instance/tmp/pratinjau) ->
                               [(label, jalur .pdf|.docx)] -> JSON {ok, dokumen: [{label, url}]}; tolak_pratinjau(galat) = 422. Rute POST
                               <alat>/pratinjau (tanpa id: Buat SPT, Boarding Pass, Jadwal, Kata Sambutan, Surat Disposisi; ber-id: Lembur, Materi,
                               Presensi, Absensi OS) + layanan.susun_pratinjau(): memakai isian yang DIKIRIM, TANPA menyimpan apa pun (dijaga uji)
app/progres.py                 PROGRES TOMBOL dalam SATU permintaan (memori proses, tanpa DB): kode modul memanggil progres.tahap("Membuat PDF…",
                               90, langkah=3) / progres.maju(n) / `for x in progres.tiap(daftar, "Mengolah foto…", 95)`; di luar permintaan
                               bertoken (CLI, thread, uji) tidak melakukan apa-apa. Batas langkah sungguhan; di dalam satu langkah merayap
                               menurut lama rata-rata sebelumnya (_lama), tak pernah melewati batasnya. Token acak dari browser: isian
                               `_progres` (formulir biasa) / header X-Progres (XHR/fetch); mulai() = before_request setelah penjaga login;
                               ubah_respons() = after_request: untuk X-Progres, pengalihan & halaman HTML dititipkan lalu dijawab JSON
                               {lanjut} -> GET /progres/<token>/lanjut (sekali pakai; flash tidak hilang); GET /progres/<token> =
                               {persen|null, tahap, selesai}. Hanya pemilik token
app/buka_dokumen.py            "BUKA DOKUMEN" bersama (Buat SPT, Boarding Pass): boleh_buka() (IZINKAN_BUKA_FOLDER; False -> rute 404 &
                               tombol tersembunyi), buka(asli dari rekaman DB, docx|pdf, jenis salinan, id, ...) -> salinan read-only
                               lewat arsip_liputan/buka_word.py lalu redirect + flash; Log tanpa lokasi. Templat: makro
                               tombol_buka_dokumen(url_docx, url_pdf) (Word bawaan; keduanya ada -> panah details[data-menu]) &
                               tombol_cetak() ([data-tombol-cetak]) di komponen/ui.html (impor with context)
app/alat_pengguna.py           disematkan() (dari Go). "Terakhir dipakai" (GET + 200 + HTML di bawah awalan alamat alat -> alat_kunjungan; gerbang.jaga -> pintu.lengkapiJawaban) & menyematkan &
                               "Terakhir dipakai" di inti/halaman.go
app/auth.py                    halaman /akun (KARTU PROFIL Circle Role + formulir ganti sandi [dikirim ke Go]; checklist sandi = ANJURAN via app.js), POST /akun/profil (foto + tanggal_lahir; aksi=hapus-foto),
                               POST /akun/foto/posisi (x, y persen, zoom 1-3 -> pengguna.foto_posisi "x y zoom"; foto baru -> NULL; JSON), GET /akun/foto. Masuk, akun pertama (= Admin), keluar, ganti sandi:
                               inti/masuk.go (akun nonaktif + sandi benar -> 403 "Hubungi Admin"; sandi salah = pesan umum; wajib_ganti_sandi -> semua halaman dialihkan ke /akun)
app/peran.py                   MULTI AKUN: PERAN (dokpim, kompim, protokol, admin, penilai; kunci huruf kecil di pengguna.peran),
                               label(), adalah_admin() (peran dibaca Go dari DB tiap permintaan, BUKAN dari cookie),
                               tolak_bukan_admin() -> 403 "Khusus Admin", @wajib_admin. Fitur per akun: app/fitur.py;
                               KHUSUS ADMIN = Pengaturan › Sistem › Pengguna dan Cadangan (gerbang + kartu + hasil Cari + peringatan
                               cadangan Beranda). PENGATURAN BERSAMA (tahap 5): gerbang.go = SEMUA POST
                               /pengaturan/... -> Admin saja (403); atur.go mengirim boleh_ubah (False untuk
                               bukan Admin kecuali BAGIAN_BEBAS {tampilan}) -> templat tanpa formulir/tombol + alert di _sub.html;
                               toggle Arsip Lembur di halaman depan hanya Admin. Tokoh baru dari formulir kegiatan/SPT tetap terdaftar.
                               Sub-halaman pengaturan bersama BARU wajib ikut pola boleh_ubah
app/fitur.py                   HAK FITUR PER AKUN: tabel akses_fitur (pengguna_id, modul = id kartu). TANPA bawaan per peran (sementara, permintaan
                               pengguna): akun selain Admin kosong sampai Admin mencentang di Pengaturan › Pengguna (aksi=fitur, fitur_<uid>;
                               juga saat Tambah akun, name="fitur"); Admin = semua. hak.go + gerbang.go menilai, jaga() di Python menerapkannya = 403 "Fitur belum diberikan"
                               untuk SEMUA rute blueprint yang namanya = id kartu (blueprint alat baru WAJIB bernama sama dengan id
                               registry). PERLU: Daftar Hadir -> Buat SPT, Seragamkan -> Arsip Lembur ikut diberikan. Daftar di layar disaring
                               boleh()/kelompok_boleh(): Alat, Beranda, sidebar, Arsip, Buat baru, Cari (kolom alat di katalog.PENYEDIA
                               WAJIB diisi penyedia baru); templat: boleh_fitur(id) untuk tautan LINTAS alat. Data tidak dihapus saat dicabut.
                               Uji: UjiFitur di test_multi_akun; pengguna biasa di uji lain -> beri_semua_fitur()/jadikan_pengguna_biasa()
app/akses.py                   HAK LIHAT DATA (multi akun tahap 2). PERAN = TIM. DATA TIM (Arsip Lembur + foto, Materi Podcast):
                               kolom tim (bawaan 'admin' = data lama) = tim_pembuat(pengguna_id) saat dibuat (dibaca
                               dari DB, aman di thread); syarat_tim(kolom, modul, tim) -> (sql, param) / boleh_tim(baris); tim lain =
                               404. DATA PRIBADI (Buat SPT, Daftar Hadir, Pemecah SPT, Boarding Pass, Presensi, Gabungkan PDF): syarat_milik(kolom,
                               uid) -> pembuat saja. ADMIN MELIHAT & MENGUBAH SEMUA (kecuali Histori berkas Beranda = buatan
                               sendiri; Log tetap per pengguna). Tanpa g.pengguna (CLI) = konteks sistem (semua). AKSES TAMBAHAN (tahap 4): tabel
                               akses_tambahan (pengguna_id, modul ∈ MODUL_TIM [arsip_liputan, materi_podcast], tim; ikut Cadangan
                               TABEL_UTAMA) -> tim_terlihat(modul) = tim sendiri + tambahan (lihat & ubah seperti anggota; disimpan
                               per permintaan di g; dihitung Go di hak.go, Python hanya memakainya); SELALU kirim modul ke syarat_tim. Admin mengatur di
                               Pengguna (aksi=akses, centang akses_<uid>="modul:tim"; akun Admin ditolak). pilihan_tim_lihat(modul) =
                               saringan ?tim= & "Tim X" di daftar, tampil bila > 1 tim (juga bukan Admin). JEJAK (tahap 3): kolom diubah_oleh di liputan, materi_podcast, spt_buat, boarding_pass diisi akses.pengubah() di SETIAP UPDATE yang memajukan diubah (COALESCE: thread/CLI tanpa pengguna tidak menghapusnya; simpan Lembur tanpa perubahan tidak mengubahnya); makro jejak(r) di ui.html + filter |nama_pengguna (akses.nama_pengguna, semua nama dimuat sekali per permintaan) = "Dibuat oleh X · waktu" + "Diubah terakhir oleh Y · waktu" (data lama tanpa nama); Pemecah SPT & Gabungkan PDF: "oleh X". Admin: saringan ?tim= di /liputan & /data/materi, "Pindahkan ke tim…"
                               (POST /liputan/pindah-tim [id=.., tim_tujuan, kembali=detail] dari daftar & panel kegiatan; POST
                               /data/materi/<id>/pindah-tim), keterangan "Tim X" di daftar. Materi: before_request blueprint
                               memeriksa setiap rute ber-<materi_id>. Pemilih SPT Lembur = daftar_spt(per_tim=True) (SPT buatan
                               anggota tim) + _spt_terlihat() (juga SPT yang sudah tertaut ke kegiatan yang terlihat)
inti/akun.go                   /pengaturan/pengguna (Admin saja; endpoint tetap "kelola_akun.*"): POST "" tambah akun (sandi
                               sementara -> wajib_ganti_sandi=1), POST /<uid> aksi=simpan [nama_<uid>, peran_<uid>]|nonaktif|aktif|
                               sandi [sandi_<uid>, konfirmasi_<uid>; jadi sementara + sesi_token diputar]; lainnya 400. Akun TIDAK
                               PERNAH dihapus (ON DELETE CASCADE data) -> nonaktifkan. Admin tidak bisa menurunkan/menonaktifkan diri
                               sendiri & minimal satu Admin aktif. Templat pengaturan/pengguna.html; TAB_SUB "pengguna": "sistem"
app/keamanan.py                CSRF formulir alat (csrf_field, periksa_csrf) + csp_nonce (dari Go)
app/db.py                      koneksi SQLite per request (journal WAL + synchronous NORMAL; -wal/-shm jangan dihapus) ; tabel di inti/skema/ (pengguna, log_proses, spt_batch [jenis pecah|buat], spt,
                               liputan, liputan_foto, materi_podcast, materi_instansi, materi_pertanyaan, sumber_cari, tokoh
                               [sebutan], spt_petugas, spt_penandatangan, spt_buat, pengguna [peran, aktif, wajib_ganti_sandi
                               + tanggal_lahir + foto + foto_posisi ; data lama -> peran 'admin'], liputan.tim & materi_podcast.tim, alat_sematan & alat_kunjungan
                               [per pengguna; ikut Cadangan], pengaturan [nama/nilai;
                               JANGAN menamai kolom "kunci" — dijaga uji Cadangan]); ambil_pengaturan();
                               PRAGMA foreign_keys=ON di setiap koneksi
app/log_proses.py              catat() (halaman Log & "buka folder": inti/halaman.go)
app/waktu.py                   sapaan, tanggal_indonesia, waktu_singkat
app/nama.py                    nama_rapi(): penjaga nama HURUF BESAR SEMUA -> Kapital Di Awal (GELAR, SINGKATAN, KATA_KECIL);
                               dipakai Buat SPT (petugas, penandatangan, impor) & Arsip Lembur (tokoh, sebutan); yang dinilai
                               HANYA bagian sebelum koma pertama ("SRI HANDAYANI, S.Sos." tetap dibakukan)
app/modul/pemecah_spt/         Fitur 1 — blueprint "pemecah_spt" di /spt:
  pemecah.py                     logika murni tanpa Flask: validasi .docx, deteksi judul, nomor, pecah_satu().
                                 Rentang SPT dimulai di AWAL HALAMAN judulnya agar kop yang diketik di badan
                                 dokumen ikut ke SPT-nya (awal_halaman): 1) page break / section break /
                                 pageBreakBefore (paragraf & baris pertama tabel), 2) kop yang isinya mirip kop
                                 SPT pertama (kop diketik ulang, halaman didorong Enter; KEMIRIPAN_KOP_MIN),
                                 3) lastRenderedPageBreak; maks. KOP_MAKS elemen berisi di atas judul
  penamaan.py                    nama berkas dari nomor (sanitasi, duplikat → (1),(2) untuk SEMUA anggota)
  pdf.py                         konversi PDF (Word COM / LibreOffice), deteksi otomatis; LibreOffice dijalankan dengan
                                 profil terkunci (_siapkan_profil_aman) agar dokumen unggahan tak menarik konten luar (SSRF/baca berkas lokal)
  layanan.py                     DB & berkas; daftar_spt(), ambil_spt(id) untuk modul lain (Arsip Lembur). daftar_batch()/
                                 ambil_batch() HANYA jenis 'pecah' (batch 'buat' milik Buat SPT tidak tampil/terhapus dari /spt)
  pekerja.py                     pemrosesan batch di thread latar + laporan progres ke DB
  routes.py                      /spt, /spt/analisis, /spt/pratinjau/<token>, /spt/proses, /spt/batch/<id>,
                                 /spt/batch/<id>/status (JSON progres), /spt/batch/<id>/zip,
                                 /spt/batch/<id>/buka, /spt/unduh/<spt_id>/<docx|pdf>, POST /spt/buka-word/<spt_id>
                                 ("Buka Word" per SPT di halaman hasil: arsip_liputan/buka_word.py dengan jenis="spt" →
                                 folder salinan "spt<id>-<heksa>" di akar yang sama; hanya batch 'pecah' milik sendiri;
                                 IZINKAN_BUKA_FOLDER False → 404 & tombol tersembunyi; Log tanpa lokasi),
                                 POST /spt/hapus (satu/banyak batch + berkas hasilnya)
app/templates/pemecah_spt/     index (unggah + riwayat), pratinjau, batch (hasil)
app/modul/buat_spt/            Fitur "Buat SPT" (kelompok Lembur) — blueprint "buat_spt" di /buat-spt; SPT & berkas HANYA milik
                               pengguna yang membuat (seperti Pemecah SPT), tetapi ikut "SPT terkait" Arsip Lembur untuk semua.
  templat.py                     buat_templat(contoh, tujuan): app/templat_docx/spt.docx dari SPT asli kantor (python -m
                                 app.modul.buat_spt.templat contoh.docx). Paragraf 1 (kop: logo + kotak teks + garis melayang;
                                 header Word kosong), margin, judul, kalimat, "Untuk 1-3", "Ditetapkan : di Medan" TETAP.
                                 rapikan_format() (idempoten; `python -m app.modul.buat_spt.templat --rapikan` untuk templat yang
                                 ada) = FORMAT SPT KANTOR YANG DICETAK: sel "{nama_nip}" satu paragraf ("Nama / NIP", tanpa NIP =
                                 nama saja), tabel menempel di bawah kalimat pembuka, header after 5 pt, TANPA garis di bawah "Pada
                                 Tanggal", RUANG_TTD 4 baris kosong, huruf sisa kop dibuang, kertas F4 UKURAN_F4 11907x18711.
                                 Tabel = header (w:tblHeader + cantSplit) + SATU baris contoh
                                 (cantSplit). Blok "Untuk" s.d. "NIP {ttd_nip}" keepNext+keepLines. Jabatan ttd rata kiri.
                                 Metadata penulis contoh dikosongkan. Contoh asli TIDAK disimpan di repo (berisi nama/NIP).
  dokumen.py                     pengisi murni (zipfile + lxml, entri lain disalin apa adanya): ganti_penanda() menangani
                                 penanda terpecah run; "\n" -> w:br; paragraf berisi {ttd_nip}/{ttd_pangkat}/{nip} kosong
                                 dibuang (spasi-setelah dipindah ke paragraf sebelumnya); baris {nama} digandakan per petugas
                                 (tanpa baris pengisi kosong); GalatTemplat. Penanda: {nomor} {sebutan} {tahun}
                                 {hari_tanggal} {jam} {kegiatan} {di_tempat} {tanggal_penetapan} {ttd_jabatan} {ttd_nama}
                                 {ttd_pangkat} {ttd_nip} + baris {no} {nama_nip} {jabatan} {uraian} ({nama}/{nip} tetap diisi
                                 untuk templat lama)
  teks.py                        hari_tanggal ("Minggu 6 Desember 2026"), jam_teks ("14.30-15.30 WIB"; tanpa selesai =
                                 "14.30 WIB s.d. selesai" [ASUMSI]), di_tempat (" di X" / ""), nilai_penanda(), kalimat()
                                 nama_rapi() (dari app/nama.py, BERSAMA Arsip Lembur): PENJAGA NAMA — nama yang diketik SELURUHNYA huruf besar (atau kecil) dibakukan
                                 jadi Kapital Di Awal + gelar baku (GELAR: "S.KOM" -> "S.Kom", "SE" -> "S.E."; gelar depan
                                 hanya bila bertitik; bin/binti/br. kecil; SINGKATAN [DPRD, TNI, PKK, ...] tetap kapital); nama campuran dianggap sengaja, tidak diubah.
                                 Dipasang di 3 titik: baca_petugas/baca_penandatangan (simpan), nama sekali pakai di
                                 formulir, dan layanan._buat_berkas + nilai_penanda (penjaga data lama saat Word dibuat).
                                 Jabatan/uraian TIDAK diubah
  impor_excel.py                 IMPOR DAFTAR PETUGAS (murni, TANPA paket baru): .xlsx = zipfile + lxml (parser tanpa entitas/
                                 DTD/jaringan; MAKS_XML, MAKS_ENTRI), HANYA lembar pertama (workbook.xml + rels), sharedStrings
                                 (rich text, tanpa rPh) + inlineStr + angka (_angka: bulat utuh; notasi E > 15 digit dibiarkan ->
                                 nip_rusak -> NIP dikosongkan + catatan); .csv (utf-8-sig/cp1252, Sniffer , ; tab); .xls ditolak.
                                 petakan_kolom: baris judul di BARIS_JUDUL_MAKS 10 baris pertama, perlu Nama|Nama/NIP + Jabatan;
                                 baris_petugas: pisah_nama_nip (NIP = angka setelah "/" terakhir), pisah_tugas ("/" = tugas
                                 berikutnya, juga beberapa kolom tugas), baris tanpa nama & jabatan (judul bagian "PROTOKOL")
                                 dilewati diam-diam, maks. BARIS_MAKS 1000. templat_xlsx() = XML tulisan tangan, kolom NIP numFmt 49
                                 (Teks), tampilan sama dengan Excel "Daftar Petugas" (No|Nama|NIP|Pangkat|Jabatan|Uraian Tugas 1-2,
                                 judul biru tua, garis tipis, beku C2, saringan). FORMAT ACUAN = daftar absensi Bagian Prokopim (berisi nama/NIP asli, TIDAK di-commit;
                                 uji memakai salinan fiktif tests/test_impor_petugas.py BARIS_ABSENSI)
  pengaturan.py                  spt_petugas (nama UNIK bentuk normal = tokoh.normal; jabatan wajib; pangkat opsional [
                                 belum dicetak di SPT]; uraian = BEBERAPA TUGAS satu per baris [formulir: satu isian per tugas
                                 name "tugas_pt_<id|baru>" berulang + "Tambah tugas" (app.js bagian 33); rapikan_tugas, maks. TUGAS_MAKS 10,
                                 kembar dibuang; daftar_tugas()], tugas_bawaan() = baris pertama untuk formulir SPT [data_untuk_formulir() juga
                                 membawa "tugas" = semua tugas → menu panah [data-menu-tugas] di kolom Uraian bila > 1 tugas; teks bebas tetap boleh]; selalu_ikut, aktif,
                                 urutan; impor_petugas(baris, perbarui) satu transaksi: nama ada -> dilewati/diperbarui kolom terisi saja) & spt_penandatangan (pilihan_petugas_ttd() untuk "Ambil dari daftar petugas"; jabatan beberapa baris, bawaan satu; hapus bawaan -> yang
                                 pertama jadi bawaan). Formulir SPT TIDAK PERNAH menambah/mengubah petugas
  layanan.py                     tiap SPT = SATU spt_batch (jenis 'buat', folder instance/data/spt/<id>) + SATU baris spt
                                 (cuplikan = kalimat + nama petugas, untuk Cari). spt_buat menyimpan isian + SALINAN JSON
                                 penandatangan & petugas. simpan_dan_buat(): Word/PDF dibuat dulu di instance/tmp/buat_spt,
                                 lalu berkas lama diganti (terkunci -> GalatBerkas, tidak ada yang berubah); buat ulang
                                 memakai batch & spt.id YANG SAMA (tautan liputan.spt_id tetap). PDF gagal -> Word saja,
                                 status "sebagian". nomor_terpakai(): peringatan (bukan penolakan) bila nama berkas sama
                                 dengan SPT lain. hapus() lewat pemecah_spt.hapus_batch (liputan.spt_id -> NULL).
                                 DAFTAR HADIR LEMBUR = dokumen kedua dari isian SPT yang sama (centang daftar_hadir di Keluaran):
                                 "<nomor> - Daftar Hadir.docx|pdf" di folder batch yang sama (ikut diganti/dihapus bersama SPT),
                                 kolom spt_buat daftar_hadir/pptk_id/pptk (JSON salinan)/hadir_docx/hadir_pdf;
                                 kiri "Mengetahui," = penandatangan SPT, kanan = PPTK (dipilih dari daftar penandatangan; wajib bila
                                 dicentang; bawaan = pptk_terakhir()); pangkat petugas disalin ke JSON petugas (SPT lama: dari
                                 spt_petugas). jalur_templat_hadir() membuat templat bila belum ada
  templat_hadir.py               buat_templat(tujuan): app/templat_docx/daftar_hadir.docx DARI NOL (python-docx; python -m
                                 app.modul.buat_spt.templat_hadir) mengikuti daftar hadir kantor: 3 judul tebal tanpa kop,
                                 HARI/TANGGAL-PUKUL-KEGIATAN (tab + indentasi gantung), tabel NO|NAMA|JABATAN|PANGKAT/GOL|T. TANGAN
                                 (tblHeader + cantSplit; {no_ttd} genap rata tengah = tanda tangan bergantian, lewat dokumen.isi_tabel),
                                 tabel tanda tangan 2 kolom tanpa garis (nama sejajar), F4, Cambria 11
  daftar_hadir.py                blueprint "daftar_hadir" di /daftar-hadir (kartu alat sendiri): daftar SPT milik pengguna + unduh
                                 daftar hadir; "Buat" -> /buat-spt/<id>?daftar_hadir=1#keluaran (centang terpasang). Unduh/buka
                                 lewat rute buat_spt: /<id>/daftar-hadir/unduh/<docx|pdf>, POST /<id>/daftar-hadir/buka/<docx|pdf>
                                 (salinan jenis="dh" + id spt_buat)
  routes.py                      /buat-spt (riwayat + ?q=), /baru (?salin=<id> = Duplikat: nomor kosong, penetapan hari ini),
                                 POST /proses, /<id> (isian + hasil), POST /<id>/proses (buat ulang), /<id>/unduh/<docx|pdf>,
                                 GET /cek-nomor?nomor=&kecuali= (JSON), POST /hapus (spt=<id>, banyak), POST /<id>/buka/<docx|pdf> ("Buka
                                 dokumen" lewat app/buka_dokumen.py, salinan jenis="spt" + spt.id). Baris petugas =
                                 daftar paralel petugas_id/petugas_nama/petugas_jabatan/petugas_uraian; server mencocokkan
                                 ulang (id bila nama masih sama, lalu bentuk normal petugas aktif), NIP SELALU dari daftar,
                                 jabatan/uraian kosong diisi dari daftar; nama tak terdaftar = "sekali pakai" (nip kosong).
                                 Tokoh wajib; sebutan = tokoh.sebutan_untuk(); tokoh_tambah seperti Arsip Lembur. Maks. 500 baris
app/templates/buat_spt/        index (riwayat: centang + Hapus terpilih, Word/PDF, Duplikat), form (kiri: Surat [nomor +
                               [data-cek-nomor], combobox_tokoh(sebutan=true), tanggal, jam], Petugas [data-editor-petugas:
                               tabel table-fixed, baris makro baris_petugas + <template id="cetakan-petugas">; region
                               xl:overflow-visible agar saran baris terakhir tidak terpotong], Penetapan [+ Pejabat Pelaksana Teknis Kegiatan]; kanan: Keluaran
                               (#keluaran; + centang Daftar Hadir Lembur) + tombol Buat [form="form-spt"], Hasil [#hasil-hadir bila
                               daftar hadir dibuat; Buka dokumen (Word bawaan; bila Word & PDF ada, panah <details data-menu> = Buka Word/Buka PDF),
                               Cetak dokumen ([data-tombol-cetak] = alur Ctrl+P, tampil hanya dengan JS), unduh, Buat kegiatan Lembur, Duplikat, Hapus])
app/templates/komponen/tokoh.html  makro combobox_tokoh() — dipakai formulir Arsip Lembur & Buat SPT
app/modul/arsip_liputan/       Fitur 2 "Arsip Lembur" (id & folder tetap arsip_liputan / /liputan) — blueprint "arsip_liputan" di /liputan (data TIM: anggota tim + Admin, app/akses.py):
  teks.py                        paragraf_berita() (normalisasi saat ekspor; DB tetap apa adanya), nama_ekspor()
                                 "13 Oktober Wali - Zoom Meeting" (tokoh kosong: "13 Oktober - Zoom Meeting"),
                                 rapikan_tautan() (kolom liputan.tautan_sumber: satu per baris, trim, tanpa duplikat, hanya
                                 http/https, maks. TAUTAN_MAKS 20; baris dibuang → flash "info"), daftar_tautan()
  cari_berita.py                 "Cari berita": tabel sumber_cari (nama, templat, aktif, urutan) + pengaturan "Akun Instagram
                                 Prokopim" (nama akun huruf kecil; normalkan_akun_ig menerima @/tautan profil) & "Kata penanda
                                 sumber" (penanda_sumber, bawaan "prokopim", boleh kosong). periksa_templat(): http/https + nama
                                 situs tertulis, tanpa spasi, hanya PENANDA {kata_kunci} {tokoh} {kegiatan} {judul}
                                 {tanggal_dmy} (29/11/2026) {tanggal} (29 November 2026) {tanggal_iso} {penanda} {akun_ig}.
                                 Kolom sumber_cari.centang_bawaan = chip dicentang bawaan di formulir (atur di
                                 "Ubah"/"Tambah sumber"; lencana "Dicentang bawaan"). isi_awal() = SUMBER_AWAL (5: Instagram
                                 profil, Google Web [satu-satunya yang dicentang bawaan], Google AI udm=50 tanggal angka &
                                 huruf, Google Gambar) SEKALI (tanda "sumber_cari_awal_3"; juga setelah memulihkan cadangan
                                 lama) + MIGRASI: versi pertama ({tbs}) → templat bawaan lama (TEMPLAT_AWAL_LAMA) dihapus, {tbs}
                                 dibuang dari sumber buatan pengguna (buang_tbs), sumber baru di atas; versi ke-2 (tanda
                                 "sumber_cari_awal_2") → Google Web disisipkan di urutan 2 dan hanya ia yang dicentang
                                 bawaan. udm=50 = ASUMSI belum diuji.
                                 Pola kata kunci yang berhasil: pendek, tanggal sebagai teks, ada kata penanda, TANPA judul.
                                 URL dibentuk DI BROWSER (app.js bagian 21; fungsi murni nilaiCari/bentukUrlCari/daftarTabCari/
                                 kataPratinjau/keluarkanTokoh/masukkanTokoh di antara penanda <cari-berita-murni>, diuji lewat
                                 node); nilai di-encode dengan spasi -> "+", "+" berlebih akibat nilai kosong dirapikan; URL
                                 kembar dibuka sekali; maks. MAKS_TAB 6. Server tidak mengakses jaringan.
                                 Tab dibuka window.open("") → opener=null → location.replace (BUKAN "noopener": itu selalu
                                 mengembalikan null sehingga tab yang diblokir tak terdeteksi); rute /liputan mengirim
                                 Referrer-Policy: same-origin. Browser biasanya hanya mengizinkan 1 pop-up per klik dan web
                                 TIDAK bisa memberi izin pop-up sendiri → [data-panduan-popup]: tautan "Buka manual" per tab
                                 yang diblokir + langkah izin pop-up per browser (chromium|firefox) + salin alamat aplikasi &
                                 alamat pengaturan pop-up
  tokoh.py                       "Tokoh terdaftar": tabel tokoh (nama UNIK COLLATE NOCASE, jumlah_pakai, terakhir_dipakai) =
                                 daftar SARAN; liputan.tokoh TETAP teks (bukan relasi). Cocok = BENTUK NORMAL normal() (huruf
                                 kecil, tanpa spasi/titik). rapikan_nama()/rapikan_sebutan() memakai app/nama.nama_rapi (HURUF BESAR
                                 SEMUA -> Kapital Di Awal); rapikan_tersimpan() saat aplikasi dinyalakan merapikan data lama
                                 (tokoh, sebutan, liputan.tokoh [diubah diperbarui]); idempoten. isi_awal() dari nilai berbeda liputan.tokoh SEKALI (tanda
                                 "tokoh_awal"; varian normal digabung, penulisan tersering menang; entri yang dihapus tidak
                                 muncul lagi; cadangan lama tanpa tabel → diisi ulang). Saat simpan kegiatan: isian yang cocok
                                 disimpan dengan penulisan terdaftar (penulisan_terdaftar), field tersembunyi tokoh_tambah
                                 (berisi nama; hanya dipakai bila normal-nya = isian) mendaftarkan nama baru, catat_pakai()
                                 memperbarui terakhir_dipakai + hitung_ulang() jumlah_pakai semua entri (juga setelah hapus
                                 kegiatan). mirip(): Levenshtein pada bentuk normal, maks. 2 huruf (bila salah satu nama
                                 < 6 huruf maks. 1) — aturan SAMA dengan tokohMirip() di app.js (dijaga uji). ubah_nama()
                                 (nama milik entri lain ditolak → Gabungkan), gabungkan(), hapus(); kegiatan yang tokohnya
                                 diganti ikut diperbarui kolom diubah (nama berkas Word memuat tokoh)
  foto.py                        olah_foto(): validasi Pillow; DIOLAH hanya bila > 800 KB, format bukan
                                 JPG/PNG/GIF/BMP, atau EXIF orientasi ≠ normal → JPEG q85 (turun s.d. 60),
                                 sisi maks. 1920 (turun s.d. 1200) sampai ≤ 800 KB; selain itu byte tidak disentuh
  ekspor.py                      Word dari app/templat_docx/berita.docx (isi & gambar contoh + relasinya dibuang,
                                 sectPr F4 11907x18711 margin 1440 dipertahankan; templat_sementara() bila berkas
                                 belum ada). FORMAT PENULISAN = dokumen berita yang disetujui kantor ("29 Oktober Wali -
                                 Resepsi Audiensi.docx", tidak di-commit): judul Title 20 pt, satu paragraf kosong, baris
                                 "Medan (<tab><tab><tab>)" (Normal, diisi manual), isi Normal 14 pt (ukuran di run + tanda
                                 paragraf). Lalu LEMBAR FOTO di SECTION Word sendiri (halaman baru, margin atas/bawah
                                 MARGIN_FOTO_CM 1 cm, kiri/kanan sama): maks. 3 foto per lembar (FOTO_PER_LEMBAR_MAKS;
                                 kegiatan baru bawaan 3); FOTO SERAGAM 14,25 x 9,5 cm (rasio 3:2) disusun
                                 atas-bawah dalam tabel 1 kolom, berjarak JEDA_FOTO_CM 0,5 cm (baris jeda tanpa garis) (baris exact 9,6 cm = foto + LONGGAR_CM 1 mm untuk
                                 tebal garis; cantSplit; tcMar & tblCellMar 0; wp:inline dist* = 0 — tanpanya LibreOffice
                                 menggeser foto ±0,3 cm); hanya GARIS POTONG putus-putus di tepi tiap foto, TANPA kotak garis lurus dan TANPA keterangan/sumber (tetap tersimpan di
                                 aplikasi). Proporsi beda → dipotong tengah agar penuh lewat a:srcRect (potongan_isi; berkas
                                 foto tidak diubah, bisa digeser di Word). FOTO DI WORD = salinan JPEG seukuran cetak di memori
                                 (foto_untuk_word: bagian tampil SISI_WORD_PX 1200 px, KUALITAS_WORD 80; tidak lebih kecil/gagal -> asli;
                                 foto/ TIDAK diubah). bagi_lembar() menghormati "Mulai lembar baru".
                                 Lembar pertama mulai lewat section break; lembar berikutnya = "Page break before" di baris
                                 pertama tabel, JANGAN page break manual (di Word memicu halaman kosong);
                                 paragraf pemisah/penutup 1 pt
  kelengkapan.py                 daftar_kelengkapan(): butir URUT SESUAI FORMULIR — wajib (tanggal, nama kegiatan, judul,
                                 isi, foto) & pelengkap (status final, SPT, tautan sumber berita, keterangan foto, sumber foto,
                                 Word terbaru);
                                 wajib_belum() = PENGAMAN: rute /ekspor menolak membuat Word bila ada butir wajib kurang
                                 (isian tetap disimpan); tombol [data-butuh-wajib] nonaktif langsung via app.js
  layanan.py                     DB, folder PER BULAN KEGIATAN instance/data/liputan/<tahun>/<MM-Bulan>/<id>/{foto,ekspor}
                                 (folder_liputan(id) dihitung dari tanggal di DB; tanggal pindah bulan → folder ikut
                                 dipindah SEBELUM DB diubah, gagal → simpan ditolak; folder versi lama <id>/ dipindah
                                 otomatis saat aplikasi dinyalakan; folder bulan/tahun kosong dibersihkan),
                                 cari(..., tokoh=) → (daftar, total, jumlah_per_bulan) (filter tokoh dengan bentuk normal
                                 di SQL), jalur_aman(). PENGATURAN_SIMPAN_OTOMATIS "lembur_simpan_otomatis" (tabel pengaturan
                                 = GLOBAL, ikut Cadangan; bawaan MATI): simpan_otomatis_aktif()/atur_simpan_otomatis().
                                 simpan() memajukan liputan.diubah HANYA bila ada nilai yang berbeda (simpan tanpa perubahan tidak
                                 memicu peringatan "Buat ulang Word")
  buat_ulang.py                  "Buat ulang Word terpilih" (massal): thread latar, progres di instance/tmp/buat_ulang_lembur/
                                 <token>.json (tulis atomik; TANPA tabel DB → Cadangan tidak terdampak; > 24 jam dihapus; "proses"
                                 tanpa perubahan > 10 menit = gagal). Per kegiatan: sudah dihapus / wajib kurang → dilewati,
                                 layanan.ekspor() → dibuat ulang, PermissionError (Word lama terbuka) → gagal; satu gagal tidak
                                 menghentikan yang lain. catat("Buat ulang Word massal") TANPA lokasi; pesan_selesai() = notifikasi
  buka_word.py                   "Buka Word" (tanpa Flask; dipakai juga Pemecah SPT): SALINAN sementara Word di
                                 instance/tmp/buka_word/<jenis><id>-<6 heksa>/ (jenis "" = kegiatan, "spt" = SPT, "bp" = Boarding Pass, "dh" = Daftar Hadir, "jk" = Jadwal Kegiatan, "ks" = Kata Sambutan, "sd" = Surat Disposisi; JENIS_SAH;
                                 PDF juga boleh disalin)
                                 <nama asli>.docx, read-only (Word membuka Read-Only, Ctrl+S = Simpan Sebagai); berkas asli TIDAK
                                 PERNAH dibuka. siapkan_salinan() memakai ulang salinan yang mtime-nya >= Word asli (copy2; umur =
                                 mtime FOLDER, disentuh saat dipakai ulang), maks. MAKS_SALINAN 5 per kegiatan (tertua dihapus).
                                 buka_berkas() = buka BERKAS dengan aplikasi bawaan (Windows os.startfile, macOS open, Linux
                                 xdg-open; TidakAdaAplikasi/GagalMembuka) — beda dari log_proses.buka_di_penjelajah (folder).
                                 Pembersihan salinan > 5 menit: folder diganti nama ke "_hapus-..." dulu (gagal di Windows selama
                                 berkas terbuka = sedang dipakai -> dibiarkan), lalu read-only dilepas & dihapus (termasuk ~$...).
                                 Pemicu: jadwalkan_hapus() timer daemon per salinan baru (ulang tiap 5 menit, maks. 12 jam), sapu()
                                 saat aplikasi dinyalakan & saat rute dipanggil. Yang dihapus WAJIB folder langsung di bawah akar
                                 (di_dalam_akar, tanpa symlink); yang sudah hilang diabaikan (aman untuk 2 proses mode debug)
  routes.py                      /liputan (cari & filter, termasuk ?tokoh=), /liputan/baru?tokoh=&tanggal=&kegiatan=&spt_id=
                                 (isian awal dari Buat SPT; nilai tak valid diabaikan), GET|POST /liputan/zip?id=..&id=.. (banyak kegiatan sekaligus:
                                 folder per kegiatan = nama Word [kembar → " (2)"] berisi Word terbaru + SPT/ lewat _isi_paket()
                                 yang sama dengan /paket; tanpa Word dilewati; maks. MAKS_ZIP 100; ZIP_STORED ke berkas
                                 sementara; catat "Unduh ZIP" tanpa lokasi), POST /liputan/buat-ulang (id=.., maks. MAKS_KEGIATAN
                                 100 → buat_ulang.mulai → /liputan/buat-ulang/<token> [progres lalu tabel hasil] + /status
                                 JSON no-store; token milik pengguna lain → 404), /liputan/baru, /liputan/<id> (+ /simpan, /ekspor,
                                 /unduh, /paket, /hapus, POST /buka-word [hanya bila current_app.config.get("IZINKAN_BUKA_FOLDER",
                                 True); False di branch Deploy -> 404 & tombol tersembunyi; jalur hanya dari jalur_ekspor(); Log
                                 TANPA lokasi agar "lokasi terakhir" tidak berubah]), /liputan/<id>/foto (+ /<fid>, /simpan, /<fid>/simpan|
                                 geser|hapus), /liputan/spt/<spt_id>/<docx|pdf>,
                                 POST /liputan/<id>/simpan-otomatis (JSON {ok, sebab, waktu "HH.MM"}, no-store): _baca_form +
                                 layanan.simpan SAMA dengan simpan, TANPA redirect/flash/log_proses/_catat_tokoh; pengaturan mati
                                 -> 409; galat validasi -> 422 sebab singkat (SEBAB_GALAT: "judul kosong", "tanggal salah",
                                 "SPT belum dipilih"); OSError pindah folder -> 409 "folder terkunci"
app/modul/seragamkan_berkas/    Fitur "Seragamkan Berita" (id tetap seragamkan_berkas; kelompok Lembur) — blueprint "seragamkan_berkas" di /seragamkan: Word berita
                               Lembur LAMA (dibuat manual) -> kegiatan Arsip Lembur + Word format seragam. Sesi HANYA milik pengunggah.
  pengurai.py                    logika murni (zipfile + lxml, parser TANPA entitas/DTD/jaringan): judul = paragraf berteks PERTAMA;
                                 isi = paragraf berteks berikutnya SAMPAI foto pertama (baris "Medan (   )" kosong dilewati, teks
                                 di kotak teks & delText diabaikan); foto = a:blip + v:imagedata di badan (termasuk tabel) urut
                                 letak, target sama diambil sekali, maks. MAKS_FOTO 30; teks SETELAH foto = keterangan foto
                                 sebelumnya. urai_nama(): "18 Oktober Bu Wali - Penutupan MFCF.docx" (garis bawah = spasi;
                                 singkatan bulan; boleh berisi tahun) -> hari, bulan, tokoh, kegiatan; tanpa tanggal -> kegiatan =
                                 nama berkas. Tahun: nama berkas -> tanggal yang sama di isi ("(18/10/2026)" / "18 Oktober 2026")
                                 -> docProps created (peringatan) -> tahun berjalan (peringatan); tanggal di nama tidak ada ->
                                 tanggal pertama di isi. .doc (OLE) ditolak dengan saran Simpan Sebagai .docx. GalatBerkas
  layanan.py                     sesi instance/tmp/seragamkan_berkas/<token>/ (sesi.json [pratinjau|proses|selesai|gagal] +
                                 foto/<b>-<n>.<ext>; Word lama TIDAK disimpan), maks. MAKS_BERKAS 30, 50 MB/berkas, 200 MB/unggah,
                                 penolakan per berkas; gambar tak didukung (EMF/WMF) dilewati + peringatan. jalur_foto() hanya nama
                                 berpola di foto/. > 24 jam dihapus; "proses" tertinggal saat aplikasi dinyalakan -> gagal
  impor.py                       cari_duplikat() (judul sama ATAU tanggal + kegiatan sama -> lencana "Sudah ada di arsip", tidak
                                 dicentang bawaan); thread latar: layanan Arsip Lembur yang SAMA dengan formulir (simpan, tambah_foto
                                 [olah_foto], perbarui_foto keterangan, tokoh.catat_pakai(tambah=True), ekspor bila wajib lengkap)
                                 -> berhasil | sebagian (masuk tanpa Word) | gagal; foto_per_lembar 3, status Final/Draf dari pratinjau;
                                 foto sementara dihapus setelahnya; catat("Seragamkan berkas") TANPA lokasi. Tanpa tabel DB baru
  routes.py                      /seragamkan, POST /unggah, /<token> (pratinjau ATAU progres/hasil), POST /<token>/proses (isian
                                 berakhiran _<id>: pilih, tanggal, tokoh, kegiatan, judul; galat inline; status != pratinjau ->
                                 dialihkan, tidak memproses dua kali), /<token>/status (JSON no-store), /<token>/foto/<b>/<n>
                                 (pratinjau JPEG kecil di memori). Batas kiriman unggah di create_app (batas_khusus)
app/templates/seragamkan_berkas/ index (zona seret), pratinjau (kartu per berkas + datalist tokoh + foto kecil + isi di <details>),
                               hasil (makro progres lalu tabel per berkas + unduh Word)
app/modul/data_podcast/        Fitur 3 — INDUK "Data" (id & folder tetap data_podcast; dulu "Podcast") = judul kelompok di halaman Alat (#data); blueprint
                               "data_podcast" hanya mengalihkan /data ke /alat#data, cli_group "podcast"
                               (flask --app run podcast contoh = materi contoh FIKTIF), SEMUA_BLUEPRINT didaftarkan di create_app.
                               Fitur anak baru = sub-paket baru di sini + modul registry dengan "induk": "data_podcast".
  materi/                        Fitur anak "Materi Podcast" — blueprint "materi_podcast" di /data/materi (data TIM:
                                 anggota tim + Admin). Tabel materi_podcast → materi_instansi → materi_pertanyaan (CASCADE).
    pengurai.py                    logika murni: urai(teks) → blok (paragraf/judul/daftar{bernomor,butir[{isi,anak}]}/tabel),
                                   html(teks) → HTML AMAN (semua teks di-escape, HTML dibangun sendiri), teks_polos(),
                                   rapikan()/ada_isi(). Dipakai BERSAMA oleh web (filter jawaban_html, /pratinjau) & Word.
    layanan.py                     DB (query tanpa N+1; fungsi SQL ada_isi() didaftarkan per koneksi), status_instansi()
                                   (selesai | proses | belum), simpan_instansi() menyinkronkan SELURUH daftar pertanyaan dalam
                                   satu transaksi (pid milik instansi lain diabaikan), duplikat_materi(), ekspor(), jalur_ekspor()
    ekspor.py                      Word A4 (lihat "Ekspor Word Materi Podcast" di bawah)
    contoh.py                      data contoh fiktif (3 instansi: selesai + daftar bersarang & tabel, dalam proses, belum)
    routes.py                      /data/materi (+ ?q=), /baru, /<id> (+ /simpan, /hapus, /duplikat, /ekspor, /unduh,
                                   /baca), /<id>/instansi (POST tambah), /<id>/instansi/<iid> (GET/POST simpan, /geser,
                                   /hapus), POST /pratinjau (fragmen HTML untuk pratinjau langsung)
  kontak/                        Fitur anak "Kontak OPD" (id kontak_opd, BETA) — blueprint "kontak_opd" di /data/kontak. DATA BERSAMA semua akun
                                 yang diberi fitur ini + Admin (tanpa kolom tim). PJ (penanggung jawab) HANYA informasi, bukan ketentuan
                                 akses. Aplikasi TIDAK mengirim sendiri: membuka wa.me / Gmail / mailto dengan isi terisi; "Terkirim" &
                                 "Sudah dijawab" ditandai manual (versi otomatis menyusul bila diminta). Tabel opd → opd_kontak,
                                 opd_pertanyaan → opd_penerima (satu baris = kontak + saluran wa|email, salinan nama/tujuan; ikut kontak
                                 selama belum terkirim). Nomor & email TIDAK ditulis ke Log dan tidak ikut Cari.
    teks.py                        murni: nomor_wa() (→ "62…"; None = tidak sah), tampil_nomor(), sebutan() ("Kepala Dinas" + nama OPD tanpa
                                   singkatan), susun_pesan() ({nama}, {jabatan} di pembuka), tautan_wa/gmail/mailto
    impor.py                       Excel/CSV (pembaca buat_spt/impor_excel.py): jabatan di kolom OPD & keterangan "(SEKRETARIS)"/"PLT." di kolom
                                   Nama dipisah; satu OPD beberapa baris = beberapa kontak. Daftar asli berisi nama/nomor, TIDAK di-commit
    layanan.py                     simpan_opd() (OPD + kontak satu transaksi), impor(), simpan_pertanyaan() (isi terkunci bila sudah ada yang
                                   terkirim), kalimat_terakhir() (pembuka/penutup terakhir jadi bawaan)
    routes.py                      "" (daftar), POST /impor, /templat.xlsx, /baru, /<id> (dasbor), /<id>/setelan (aksi=tambah|hapus:<kid>
                                   menyimpan isian dulu), /<id>/hapus, /<id>/pertanyaan/baru (?salin=), /pertanyaan/<pid> (+ /ubah, /tandai,
                                   /jawaban, /hapus). Tanpa JS baru
app/modul/utilitas/            Fitur 4 — INDUK "Utilitas" (id utilitas) = judul kelompok di halaman Alat (#utilitas); blueprint
                               "utilitas" hanya mengalihkan /utilitas ke /alat#utilitas; SEMUA_BLUEPRINT didaftarkan di create_app.
  gabung_dokumen/                Fitur anak "Gabungkan PDF" (id gabung_dokumen) — blueprint "gabung_dokumen" di /utilitas/gabung;
                                 sesi & hasil HANYA milik pengguna yang masuk (milik orang lain → 404).
    penggabung.py                  logika murni (pypdf): urai_rentang("1-3,5,8-", n) → indeks (urut sesuai tulisan; kosong/"semua"
                                   = semua; tolak 0, terbalik, di luar halaman, teks lain → GalatRentang), tanda_pdf(), periksa_pdf()
                                   (rusak/terkunci/kosong → GalatBerkas), siapkan_sumber() = TITIK PERLUASAN WORD (sekarang hanya
                                   PDF; nanti .docx dikonversi lewat app/modul/pemecah_spt/pdf.py + tambah ".docx" ke
                                   EKSTENSI_DIDUKUNG), gabungkan() (hanya halaman terpilih; OpenAction/JavaScript dokumen & /AA
                                   halaman tidak ikut; bookmark per file = nama file tanpa ekstensi; Title = nama hasil; ditulis
                                   langsung ke berkas), nama_berkas_hasil() (karakter terlarang Windows → "-", maks. 100, bukan
                                   CON/PRN/COMn/LPTn, berakhiran `ekstensi` [bawaan .pdf], unik " (1)";
                                   dipakai ulang Perkecil Berkas — JANGAN diduplikasi)
    layanan.py                     sesi penyusunan instance/tmp/gabung_dokumen/<token>/ (<id acak>.pdf + sesi.json; token
                                   secrets.token_urlsafe terikat pengguna; folder > 24 jam dihapus saat halaman awal dibuka —
                                   pembersih sendiri karena pembersih tmp SPT hanya untuk berkas), unggahan per file (ekstensi
                                   .pdf + "%PDF-" di 1 KB pertama, ditulis bertahap; maks. 50 MB/file, 200 MB/penyusunan, 30 file,
                                   2000 halaman; penolakan per file tidak membatalkan file lain), gabungkan() (rekaman gabung_hasil
                                   + folder instance/data/gabung_dokumen/<id>/; gagal → folder & rekaman dibersihkan; sesi dihapus
                                   setelah berhasil), jalur_hasil_aman()/folder_hasil_aman() (pola jalur_berkas_aman/folder_batch_aman)
    routes.py                      /utilitas/gabung (unggah + riwayat), POST /unggah, /<token> (susun), POST /<token>/tambah,
                                   POST /<token>/aksi (aksi="naik|turun|hapus:<id>" atau "periksa"; simpan isian dulu; naik/turun
                                   → ?fokus=), POST /<token>/gabung (fungsi gabungkan), /hasil/<id>, /hasil/<id>/unduh,
                                   POST /hapus. Batas kiriman unggah & tambah di create_app (batas_khusus). Filter |ukuran_berkas.
app/templates/utilitas/gabung/ index (zona seret [data-seret-berkas] + riwayat dengan pilih-semua & hapus), susun (SATU form
                               multipart, banyak tombol formaction; tombol sr-only pertama = Periksa rentang untuk Enter; rentang
                               per baris lewat field(label_tersembunyi=true) dengan galat inline), hasil (Unduh, Gabungkan lagi)
  perkecil_berkas/               Fitur anak "Perkecil Berkas" (id perkecil_berkas) — blueprint "perkecil_berkas" di /utilitas/perkecil;
                                 kecilkan GAMBAR di dalam PDF/Word dan foto JPG/PNG/WebP; berkas asli TIDAK PERNAH diubah. Hanya
                                 pypdf + Pillow (tanpa program luar; sama di Windows & Ubuntu). SEMENTARA saja: tanpa tabel DB, tanpa
                                 instance/data, tanpa riwayat → Cadangan tidak terdampak (JANGAN tambahkan ke KOLOM_JALUR/TABEL_UTAMA).
    pengecil.py                    logika murni: TINGKAT (ringan 2400 px q85 | sedang [bawaan] 1800 q75 | kuat 1280 q60) = SATU
                                   tabel konstanta; mode target (500 KB/1 MB/2 MB atau angka KB/MB, 50 KB–50 MB) menuruni
                                   tangga_target() sampai ≤ target, lantai LANTAI_SISI 1000 px & LANTAI_KUALITAS 40, maks.
                                   MAKS_PERCOBAAN; lantai tercapai tapi masih di atas target → hasil terkecil, status "target".
                                   STATUS: diperkecil | optimal (hasil ≥ asli → SALINAN asli; juga bila asli sudah ≤ target) |
                                   target ("Target tak tercapai") | dilewati | gagal. PDF: PdfWriter(clone_from=) (bookmark &
                                   metadata tetap), gambar diganti di tempat HANYA bila JPEG baru lebih kecil; dilewati: gambar
                                   ber-SMask/Mask/ImageMask, JBIG2/CCITT/JPX, bukan 8 bit, /Decode, ruang warna selain RGB/Gray/
                                   ICCBased N=1|3, gambar kecil (< 128 px atau < 20 KB); lalu compress_content_streams() +
                                   compress_identical_objects() TANPA argumen (nama parameternya beda antarversi pypdf>=5).
                                   PDF terenkripsi & PDF BERTANDA TANGAN ELEKTRONIK (/FT /Sig dengan /V, lewat AcroForm & Annots,
                                   /Parent diwarisi; atau /Perms) → DILEWATI, TANPA opsi memaksa. ASUMSI BELUM TERVERIFIKASI: TTE
                                   BSrE tersimpan sebagai signature field PDF standar (perlu diuji dengan dokumen TTE asli).
                                   Word: word/media lewat zipfile (urutan & kompresi entri dipertahankan; batas 5000 entri, 600 MB
                                   terdekompresi); PNG → JPEG hanya bila tidak transparan DAN JPEG < 50% PNG, lalu SEMUA .rels
                                   (termasuk header/footer) & [Content_Types].xml diperbarui; ragu → format asli. .doc & .docm
                                   ditolak; .docx bertanda tangan (_xmlsignatures/) dilewati. Foto: EXIF & ICC dipertahankan
                                   (tanpa diputar), animasi dilewati, "Ubah ke JPG" pada foto transparan → tetap PNG + catatan.
                                   Berbeda dari arsip_liputan/foto.py (jangan diubah/digabung).
    layanan.py                     sesi instance/tmp/perkecil_berkas/<token>/ (sesi.json = pemilik, pengaturan, status/progres,
                                   daftar berkas; sumber/<id acak><ext> dihapus setelah diproses; hasil/"<nama asli> (kecil).<ext>"
                                   lewat penggabung.nama_berkas_hasil). Token terikat pengguna; > 24 jam dihapus (halaman awal &
                                   saat aplikasi dinyalakan, tanpa membuat folder kosong); sesi "proses" yang tertinggal saat
                                   aplikasi dinyalakan → "gagal". Unggahan: maks. MAKS_BERKAS 20, 50 MB/berkas, 200 MB/proses,
                                   ekstensi + tanda byte + periksa_berkas; penolakan per berkas. jalur_hasil_aman() (tepat di hasil/)
    pekerja.py                     thread latar (pola Pemecah SPT) tetapi progres di sesi.json (tulis atomik); satu berkas gagal
                                   tidak menghentikan yang lain; catat("perkecil_berkas", "Perkecil berkas", detail="3 berkas ·
                                   12,4 MB → 3,1 MB") TANPA lokasi
    routes.py                      /utilitas/perkecil (unggah + pilihan), POST /unggah (status "proses" ditulis sebelum thread),
                                   /<token> (progres lalu tabel hasil), /<token>/status (JSON, no-store), /<token>/unduh/<id>,
                                   /<token>/zip (di memori, ZIP_STORED). Batas kiriman unggah di create_app (batas_khusus).
                                   Cari global: TANPA penyedia baru (kartu sudah ditemukan penyedia "halaman").
app/templates/utilitas/perkecil/ index (zona seret + radio mode; bagian Tingkat/Target ditukar TANPA JS lewat
                               group-has-[#m-target:checked]; galat target inline), hasil (makro progres selama "proses"; ringkasan
                               asli → hasil + hemat, Unduh semua (ZIP), Perkecil lagi; tabel per berkas dengan lencana status)
app/modul/protokol/            INDUK "Protokol" (id protokol) = judul kelompok di halaman Alat (#protokol); blueprint "protokol"
                               hanya mengalihkan /protokol ke /alat#protokol; SEMUA_BLUEPRINT didaftarkan di create_app.
  boarding_pass/                 Fitur anak "Penggantian Boarding Pass" (id boarding_pass) — blueprint "boarding_pass" di
                                 /protokol/boarding-pass: surat "Mohon Surat Pernyataan/Pengganti Boardingpass". Surat & berkas
                                 HANYA milik pembuatnya. Tabel boarding_pass (penerbangan = JSON daftar baris, ukuran f4|a4,
                                 format_keluaran, nama_docx/nama_pdf, status berhasil|sebagian); berkas di
                                 instance/data/boarding_pass/<id>/ (folder dihitung dari id → TANPA kolom jalur/KOLOM_JALUR).
    templat.py                     buat_templat(contoh, tujuan): app/templat_docx/boarding_pass.docx dari surat asli kantor
                                   (python -m app.modul.protokol.boarding_pass.templat contoh.docx). Yang diisi HANYA {nomor},
                                   {tanggal_surat}, {kepada} (tujuan surat), {maskapai} (kalimat
                                   "menggunakan Maskapai {maskapai}, dengan rincian"; ganti_maskapai() lintas run) dan baris tabel {no} {nama_pejabat}
                                   {tanggal_terbang} {rute} {kelas} {tiket} (header tblHeader + cantSplit); sisanya (kop,
                                   perihal, kalimat, penandatangan) TETAP templat. Blok tanda tangan
                                   ("a.n." s.d. NIP) dibungkus tabel 1 sel tanpa garis dengan baris cantSplit — keepNext
                                   diabaikan LibreOffice sehingga NIP bisa tertinggal sendirian di halaman 2. GalatContoh
    dokumen.py                     pengisi murni (memakai ganti_penanda dari buat_spt/dokumen.py); baris tabel digandakan per
                                   penerbangan; UKURAN f4 11906x18709 / a4 11906x16838 dipasang ke pgSz saat mengisi (SATU templat)
    layanan.py                     tanggal_teks ("25 Agustus 2025"; tabel dua digit "08 Agustus 2025"), simpan_dan_buat(): Word/PDF
                                   dibuat dulu lalu isi folder diganti (terkunci → GalatBerkas, tidak ada yang berubah); PDF lewat
                                   pemecah_spt/pdf.py, gagal → Word saja + "sebagian"; hapus() berkas dulu baru rekaman
    routes.py                      /protokol/boarding-pass (riwayat + ?q=), /baru (?salin=<id> = Duplikat: nomor kosong, tanggal
                                   hari ini), POST /proses, /<id>, POST /<id>/proses, /<id>/unduh/<docx|pdf>, POST /<id>/buka/<docx|pdf>
                                   (app/buka_dokumen.py, salinan jenis="bp"), POST /hapus (surat=<id>).
                                   Kolom paralel pj_nama/pj_tanggal/pj_rute/pj_kelas/pj_tiket (nama lewat nama_rapi), maks. 100
                                   baris; tujuan bawaan "General Manager PT. Garuda Indonesia", maskapai bawaan "Garuda Indonesia"
                                   (kolom boarding_pass.maskapai; datalist lewat layanan.terpakai())
    (Cari: inti/cari.go)           Cari global (milik sendiri; nomor, tujuan, isi tabel, tanggal surat) → /<id>#hasil
app/templates/protokol/boarding_pass/ index (riwayat: centang + Hapus terpilih, Word/PDF, Duplikat), form (kiri: Surat [nomor,
                               tanggal, tujuan, maskapai], Penerbangan [data-editor-penerbangan]; kanan: Keluaran [toggle Ukuran kertas
                               F4/A4 + Format, form="form-bp"] + tombol Buat, Hasil [Buka dokumen, Cetak dokumen, unduh, Duplikat, Hapus])
  jadwal_kegiatan/               Fitur anak "Jadwal Kegiatan" (id jadwal_kegiatan) — blueprint "jadwal_kegiatan" di /protokol/jadwal: tabel
                                 jadwal pimpinan F4 mendatar. Satu jadwal = beberapa tanggal = beberapa kegiatan. DATA BERSAMA semua akun yang
                                 diberi fitur ini + Admin (BUKAN data tim, tanpa kolom tim; berkas.ALAT_TERBUKA). Semua kolom diketik
                                 manual kecuali NO (mulai 1 per tanggal) & nama hari. WARNA teks Pasti/Tentatif sengaja BELUM ada (menyusul).
    teks.py                        murni: KOLOM (8 isian), rapikan() (baris dipertahankan), judul_bawaan (tahun dari tanggal), rentang(),
                                   nama_dasar(), cuplikan() (teks untuk Cari; bukan JSON agar nama kolom tidak ikut cocok)
    templat.py                     templat dari contoh kantor: dua tabel contoh digabung jadi satu, judul kolom berulang, font tertanam dibuang
    dokumen.py                     SATU BARIS TABEL PER KEGIATAN (kolom selalu sejajar; tanpa garis antarkegiatan setanggal, sel tanggal
                                   vMerge, cantSplit, keepNext); tanggal > 1 halaman dibagi bagi_halaman() [perkiraan tinggi] -> tabel baru
                                   di halaman baru + "(lanjutan)"; "Titik Kumpul" di Tempat tebal + garis bawah
    layanan.py                     tabel jadwal_kegiatan (hari = JSON), berkas instance/data/jadwal_kegiatan/<id>/; bentrok(): jadwal sudah diubah
                                   ORANG LAIN sejak formulir dibuka (isian tersembunyi versi = diubah) -> 409 + peringatan, kiriman kedua menimpa
    routes.py                      "" (daftar ?q=), /baru (?salin=), POST /proses, /<id> (+ /proses, /cetak, /buka/<docx|pdf> [salinan "jk"],
                                   /unduh/<docx|pdf>), POST /hapus (jadwal=<id>). Isian: jk_tanggal[] + kolom paralel jk_<kolom>[] + jk_hari[]
                                   (urutan tanggal pemilik kegiatan); BATAS_BAGIAN_FORM/BATAS_TEKS_FORM dipasang di create_app
app/templates/protokol/jadwal_kegiatan/ index, form (app.js bagian 37 form[data-editor-jadwal]: tambah/naik/turun/hapus kegiatan & tanggal,
                               tanggal baru = besoknya, tahun di ujung judul mengikuti tanggal)
  kata_sambutan/                 Fitur anak "Kata Sambutan" (id kata_sambutan, BETA) — blueprint "kata_sambutan" di /protokol/kata-sambutan: naskah sambutan di
                                 kertas F5 (16,5 x 21 cm) yang SUDAH berkop "WALI KOTA MEDAN" → hasil HANYA teks, kop tidak pernah dicetak. DATA BERSAMA
                                 pemegang fitur + Admin (berkas.ALAT_TERBUKA; bentrok() dari jadwal_kegiatan). Batas teks = kotak merah dari pengguna.
    naskah.py                      murni: SATU sumber ukuran kertas & area teks (cm; ATAS_BERKOP 4,85 | ATAS_POLOS 1,8), HURUF/UKURAN/SPASI/LANJUTAN,
                                   urai() JSON [{rata, potongan [{t, b, i, u}]}] (paragraf kosong = Enter; TANPA HTML), tinggi_baris() twip
    dokumen.py                     Word dari nol; halaman 2 dst. kertas polos (bawaan) mulai lebih atas = header khusus halaman pertama mendorong teks;
                                   keepLines (paragraf pindah utuh), tinggi baris atLeast supaya jumlah baris = pratinjau
    layanan.py, routes.py          tabel kata_sambutan (+ halaman = jumlah halaman PDF), berkas instance/data/kata_sambutan/<id>/; rute seperti Jadwal
                                   Kegiatan (isian "isi" JSON, hapus naskah=<id>, salinan "ks")
app/templates/protokol/kata_sambutan/ index, form (app.js bagian 42 form[data-editor-naskah]: editor contenteditable [tebal/miring/garis bawah/rata, Tab,
                               tempel dari Word dibersihkan] → JSON → pratinjau per halaman di atas app/static/img/kop-wali-kota.png [panduan di
                               layar saja]; bagiHalaman() di antara penanda <naskah-murni> WAJIB sama dengan hasil Word; paragraf > 1 halaman diberi tahu)
  surat_disposisi/               Fitur anak "Surat Disposisi" (id surat_disposisi, BETA) — blueprint "surat_disposisi" di /protokol/surat-disposisi: mengisi
                                 LEMBAR DISPOSISI F5 yang garis & judul kolomnya SUDAH tercetak → hasil HANYA isi kolom. "Diajukan/Diteruskan" dan
                                 "Instruksi/Informasi" = tulisan tangan (tanpa isian). DATA BERSAMA pemegang fitur + Admin (berkas.ALAT_TERBUKA; bentrok()).
    lembar.py                      murni, SATU sumber: KOLOM (letak cm, diukur dari pindaian formulir kosong), SKALA + GESER (KALIBRASI dari foto cetakan di kertas asli: formulir 2,45% lebih
                                   kecil dari pindaian, isi digeser 2,2 mm ke kanan & 9,2 mm ke bawah; meleset lagi = ubah GESER), RATA_KIRI (perihal sejajar
                                   "I" Isi Ringkas, asal surat di ujung kiri garis; kolom lain di tengah kotak lewat jarak_atas()), AMAN (teks WAJIB >= 2 mm dari garis & judul, diuji per piksel), LEBAR_HURUF, bagi_baris() (baris dibagi
                                   SENDIRI, bukan oleh Word; nomor surat patah setelah "/" atau "-"), tidak_muat() = kolom kelebihan DITOLAK (400) + saran ukuran
    dokumen.py                     Word: satu paragraf berbingkai (w:framePr, terkunci ke tepi kertas) per kolom, ganti baris ditulis eksplisit
    layanan.py, routes.py          tabel surat_disposisi (satu kolom per isian), berkas instance/data/surat_disposisi/<id>/; rute seperti Kata Sambutan
                                   (hapus disposisi=<id>, salinan "sd")
app/templates/protokol/surat_disposisi/ index, form (app.js bagian 44 form[data-editor-disposisi]: pratinjau di atas app/static/img/lembar-disposisi.png [panduan
                               di layar saja] + "Baris n dari m, sisa sekitar x huruf" per kolom; fungsi <disposisi-murni> WAJIB sama dengan lembar.py)
app/modul/kepegawaian/         INDUK "Kepegawaian" = judul kelompok di halaman Alat; SEMUA_BLUEPRINT didaftarkan di create_app.
  presensi/                      Fitur anak "Laporan Presensi Mandiri" (id presensi_mandiri) — blueprint "presensi_mandiri" di
                                 /kepegawaian/presensi: paket bulanan PPPK Paruh Waktu yang tidak presensi = 1. Nota Dinas, 2. Surat
                                 Pengantar, 3. Surat Keterangan (tabel), 4. Foto Timestamp. Paket HANYA milik pembuat (+ Admin). Tabel
                                 presensi_paket → presensi_pegawai → presensi_tanggal / presensi_foto (tanggal_id NULL = belum
                                 dipasangkan), presensi_berkas (satu baris per jenis). Folder dihitung dari id (TANPA kolom jalur).
    teks.py                        murni: periode, nama berkas, awalan nomor tetap (nota 800.1.13.2/, surat pengantar 800.1.11.1/; surat
                                   keterangan = LAMPIRAN surat pengantar → nomornya SAMA, tanpa isian sendiri), hari ("Jum’at"), tanggal
                                   surat kosong = ruang kosong + tahun (diisi tangan; nota kosong = kosong), minggu_kalender,
                                   tebak_waktu(nama berkas WhatsApp/kamera) → (tanggal, masuk < 12.00 | pulang | None)
    templat.py                     buat templat dari surat asli: python -m app.modul.kepegawaian.presensi.templat nota.docx
                                   pengantar.docx keterangan.docx → app/templat_docx/presensi_*.docx (contoh asli TIDAK di-commit); SK_PPPK =
                                   nomor & tanggal SK pengangkatan di isi nota dinas (ganti di sini + templat bila ada aturan baru)
    dokumen.py                     pengisi murni; tabel: SATU BARIS PER TANGGAL (tanggal, Masuk/Pulang, alasan selalu sejajar), No/Nama/
                                   Pangkat/Jabatan & alasan yang sama digabung tegak (vMerge), satu pegawai ditahan di satu halaman
                                   (keepNext), judul tabel berulang, kolom muat juga dengan font selebar Arial (server tanpa Carlito = pengganti Calibri); RESIGN satu baris; "(Timestamp)" bila tanggal itu ada fotonya
    foto_pdf.py                    PDF foto langsung lewat pypdf: foto UTUH (tidak dipotong), nama pegawai kecil tepat di bawahnya, margin
                                   0,8 cm; TATA_LETAK 4|6|9 (2x2, 2x3, 3x3; A4 tegak) dipilih di halaman paket
                                   (presensi_paket.foto_per_halaman; paket baru mengikuti paket terakhir, bawaan 9)
    gabungan.py                    PDF GABUNGAN keempat dokumen (jenis "gabungan"; hanya bila surat ikut dibuat PDF) DIJAGA < 1 MB (BATAS
                                   980.000 byte): foto JPEG 2000 dengan satu mutu dB tertinggi yang masih muat (sisi 1000 px, turun
                                   bila perlu); terlalu banyak foto -> status "sebagian" + catatan
    layanan.py                     data pegawai dari daftar petugas dibaca LANGSUNG (JOIN spt_petugas; salinan hanya cadangan bila petugas
                                   dihapus); urut NIP; _pppk_paruh_waktu() = NIP digit 13-14 "21" & tanpa pangkat (saringan bawaan dialog,
                                   ASUMSI dari daftar petugas kantor); kekurangan() = penghalang tombol Buat, termasuk JUMLAH FOTO ≠ JUMLAH PRESENSI
                                   per pegawai (selisih_foto; RESIGN dikecualikan) — di halaman pegawai hanya PERINGATAN (langsung lewat
                                   app.js bagian 36 [data-selisih-foto] + flash), simpan/unggah tidak pernah ditolak karenanya; tandai_diubah() →
                                   perlu_buat=1; buat_berkas() semua berkas dulu baru isi folder hasil diganti (terkunci → GalatBerkas)
    routes.py                      "" (daftar), /baru (periode; bawaan bulan lalu; bawa RESIGN paket sebelumnya), /<id> (+ /simpan, /proses,
                                   /zip [?jenis=pdf = PDF saja], POST /pegawai), /<id>/pegawai/<pid> (GET + POST aksi=simpan|berikut|unggah|hapus-foto:<fid>;
                                   SEMUA aksi menyimpan kalender hari="YYYY-MM-DD:masuk", pasangan foto_<fid>, dan foto baru), /hapus,
                                   /<id>/foto/<fid>, /<id>/lembar-foto/<4|6|9> ("Lihat": PDF foto di tab baru, mutu = PDF gabungan, tidak
                                   disimpan), /unduh/<berkas_id>/<docx|pdf>, POST /hapus (paket=<id>). Batas unggah di create_app
  absensi_os/                    Fitur anak "Absensi OS" (id absensi_os, BETA) — blueprint "absensi_os" di /kepegawaian/absensi-os: paket bulanan pegawai
                                 outsourcing = nota dinas (Word, A4) + Excel daftar hadir & rekap (F4 MENDATAR) + PDF masing-masing & gabungan. DATA BERSAMA
                                 pemegang fitur + Admin (berkas.ALAT_TERBUKA; bentrok() dari jadwal_kegiatan). Satu rekaman per bulan (bulan UNIQUE).
    pegawai.py                     tabel pegawai_os (nama, bagian, uraian, jabatan [bawaan "Staf"]; absensi hanya memakai nama) = Pengaturan › Daftar Nama › "Daftar pegawai OS" (/pengaturan/pegawai-os, rute di app/routes.py,
                                   HANYA Admin mengubah; tabel & modal = desain Daftar petugas, "Impor Excel" [impor.py: kolom No, Nama (wajib), Bagian, Uraian Tugas, Jabatan (kosong = Staf); POST /impor, /templat.xlsx; Excel daftar hadir OS juga terbaca], makro kepala/pilih_saring/halaman_tabel di pengaturan/_daftar.html; 404 & kartu hilang bila betanya mati lewat tersedia("absensi_os"))
    teks.py                        murni: hari_kerja() = Senin–Jumat dikurangi libur yang dicentang; AWALAN_NOMOR "800/"; baris_jabatan()
    templat.py                     python -m app.modul.kepegawaian.absensi_os.templat contoh.docx → app/templat_docx/absensi_os_nota.docx (contoh berisi NIP,
                                   TIDAK di-commit; salah ketik kop dibetulkan)
    excel.py                       .xlsx dari XML tanpa paket: Sabtu/Minggu/libur merah, kotak Pagi/Sore KOSONG untuk paraf, kertas 14 = Folio (kode Excel
                                   terdekat dengan F4), tiap lembar kerja = satu halaman, > 16 pegawai = "Daftar Hadir 2", > 24 = "Rekap 2"; UKURAN DIMAKSIMALKAN (margin ±5 mm): ukuran asli sengaja sedikit
                                   lebih besar dari area cetak karena fitToPage hanya mengecilkan, huruf rekap = terbesar yang muat; Hadir/Tidak Hadir = rumus
    layanan.py                     pegawai = salinan JSON (nama ikut Pengaturan selama masih terdaftar; pegawai baru ikut otomatis hanya sebelum berkas
                                   dibuat); pas_f4() memotong PDF Folio jadi tepat 21 x 33 cm; PDF Excel lewat pemecah_spt/pdf.py (Excel COM [BELUM diuji di
                                   Windows] / LibreOffice CALC — server perlu paket libreoffice-calc)
app/templates/kepegawaian/absensi_os/ index, baru (pilih bulan), detail (kalender libur, tidak hadir, nota dinas; app.js bagian 43 form[data-absensi-os]
                               menghitung hari kerja & hadir langsung)
app/templates/kepegawaian/presensi/ index, baru, detail (pegawai, surat, berkas; dialog Tambah pegawai), pegawai (kalender + foto; app.js
                               bagian 36 form[data-presensi]: tanggal tiap foto dipilih lewat TOMBOL + MODAL #dialog-pasangan, BUKAN dropdown
                               (permintaan pengguna); modal hanya memuat presensi yang dicentang & belum punya foto; satu presensi =
                               satu foto, dijaga juga di layanan.simpan_pegawai)
app/cadangan/                  Fitur 5 — CADANGAN (halaman SISTEM di sidebar, bukan modul registry): blueprint "cadangan" di
                               /cadangan + cli_group "cadangan"; didaftarkan di create_app. Logika murni dipakai web & terminal:
  sandi.py                       kunci.json (hash scrypt n=2**14 r=8 p=1 + salt; tulis atomik, izin 0600), cocok(),
                                 verifikasi() dengan pembatas 5x salah -> kunci 5 menit (percobaan.json, bertahan antar-restart)
  basisdata.py                   salin_snapshot() (sqlite3 backup API) + jalur absolut -> "{instance}/..." HANYA di salinan;
                                 KOLOM_JALUR = log_proses.lokasi, spt_batch.folder, gabung_hasil.folder (Buat SPT memakai
                                 spt_batch.folder, tanpa kolom jalur baru) (cek ulang dengan grep
                                 bila menambah kolom jalur!); TABEL_UTAMA + LABEL_TABEL (hitungan pratinjau; tabel baru
                                 ditambahkan di sini); ke_relatif/ke_absolut (Windows & POSIX); validasi_db();
                                 siapkan_untuk_pasang() (jalur absolut sesuai instance tujuan + putar ulang sesi_token)
  arsip.py                       buat_cadangan() (ZIP bertahap -> .sementara -> os.replace; kunci buat.kunci; cek ruang disk
                                 >= 1,2x; batas_byte), manifest + tanda HMAC, POLA_NAMA, daftar putih entri, periksa_struktur()/
                                 periksa_isi() (tanpa extractall), uji_keutuhan() (tombol Uji, tanpa sandi), daftar_cadangan()
  pulihkan.py                    prosedur 10 langkah dengan rollback; periksa() untuk perintah periksa
  audit.py                       instance/cadangan/audit.log (JSON per baris, append-only)
  routes.py                      /cadangan (buat + daftar + ganti sandi), /sandi-baru, /kunci, /kunci-kembali, POST /buat,
                                 /unduh/<nama>, POST /uji/<nama>, POST /hapus/<nama>, POST /ganti-sandi
  perintah.py                    flask --app run cadangan buat|periksa|pulihkan|reset-sandi
app/templates/cadangan/        kunci, sandi_baru, index
inti/cari.go, kueri.go         Fitur 6 — CARI global gaya Spotlight di /cari (halaman SISTEM). kueri.go = pengurai: huruf kecil, tanda baca diabaikan, AND antarkata, min. 2 karakter, maks. 8 kata & 100 karakter,
                               % dan _ literal; token TANGGAL (29/11/2026, 2026-11-29, 29 Nov 2026, "November 2026") = OR varian teks + awalan ISO. cari.go = SATU query per penyedia, mengikuti hak lihat alatnya;
                               urutan, judul, ikon, dan alat pemilik = PENYEDIA di app/katalog.py. FITUR BARU: tulis penyedianya di cari.go lalu daftarkan di PENYEDIA. Cuplikan = [{t, m}] (BUKAN HTML); tautan membawa
                               ?cari= + jangkar. GET /cari/saran?q= (JSON, maks. 5/kelompok, no-store), GET /cari?q=&modul=&hal= (20/kelompok). ISI cadangan, kunci & data sandi TIDAK PERNAH dicari.
app/templates/cari/            index (halaman hasil lengkap; formulir data-tanpa-cari-global, hasil data-tanpa-sorot)
app/templates/data_podcast/    materi/ index, baru, detail (tabel instansi + naik/turun, Word, judul, duplikat,
                               hapus), instansi (editor pertanyaan + pratinjau + "Tandai selesai"), baca (mode baca)
app/templates/arsip_liputan/   index (arsip dikelompokkan per bulan kegiatan, terbaru di atas, satu tabel per bulan; filter
                               Tokoh = select dari daftar tokoh; SATU form POST #form-zip (csrf) membungkus semua tabel: kolom centang
                               name="id" [disabled bila berkas_ekspor kosong], "Pilih semua di halaman ini", "Unduh terpilih (ZIP)", "Buat ulang Word terpilih" [formaction
                               /liputan/buat-ulang, data-tombol-progres]), form (isian Tokoh = [data-combobox-tokoh] dengan
                               data-tokoh JSON urut saran terbaik, bayangan [data-bayang-tokoh], listbox #saran-tokoh, hidden
                               tokoh_tambah, [data-pesan-tokoh]; tanpa JS = isian teks biasa)
                               (tanggal kegiatan baru kosong; SPT terkait: radio pakai_spt Tanpa/Dengan — daftar &
                               pencarian [data-wadah-spt] hanya tampil bila "Dengan SPT"; server: "tidak" → spt_id NULL,
                               "ya" tanpa pilihan → galat) (KARTU sendiri section[data-cari-berita] "Cari berita" di antara Data
                               kegiatan dan Isi berita: kata kunci = tokoh + kegiatan (tanpa tanggal & judul), mengikuti
                               isian sampai diubah manual; chip "Tokoh: <isi>" [data-pakai-tokoh] mengeluarkan/memasukkan tokoh
                               (juga {tokoh}); pratinjau satu baris kata kunci akhir (q dari tab pertama yang punya q); chip
                               sumber aktif; maks. 6 tab; isian TANPA name = tidak disimpan;
                               JSON sumber di data-sumber lewat |tojson|forceescape; panel hidden sampai JS aktif; textarea
                               tautan_sumber di bawah Isi berita + daftar tautan target=_blank rel="noopener noreferrer")
                               (konten kiri: Data kegiatan, Cari berita, Isi berita, Foto; panel kanan
                               #panel-laporan: Word/ekspor di atas + Kelengkapan ✓/✗; sticky setinggi layar)
                               (panel Word: Buat/Buat ulang Word, lalu "Buka Word" [primer; sekunder bila perlu ekspor ulang] +
                               "Unduh Word" sekunder. Buka Word MENGGANTIKAN "Unduh paket ZIP"; tombol paket ZIP + kalimat "ikut di
                               paket ZIP" hanya tampil bila Buka Word dimatikan [mode server]; rute /paket tetap ada)
                               (Isi berita = <dialog open id="kartu-isi" data-editor-isi> kartu editor: Salin, Potong, Hapus [ikon merah], Perbesar
                               [showModal pada dialog YANG SAMA; textarea name="isi" tidak dipindah/diklon], CSS .kartu-isi
                               :modal/.hanya-kecil/.hanya-besar di input.css; form-kegiatan data-jaga-perubahan +
                               data-simpan-otomatis="<url>" bila pengaturan aktif & kegiatan sudah ada; [data-indikator-simpan]
                               di samping Simpan dan di kepala kartu saat layar penuh)
app/templat_docx/berita.docx   TEMPLAT berita (taruh berkas asli di sini; lihat README di folder itu)
app/templat_docx/spt.docx      TEMPLAT SPT berpenanda (hasil templat.py; ikut Cadangan seperti templat lain)
app/templat_docx/daftar_hadir.docx  TEMPLAT Daftar Hadir Lembur (hasil templat_hadir.py; boleh disunting di Word, penanda tetap)
app/templat_docx/jadwal_kegiatan.docx  TEMPLAT Jadwal Kegiatan (hasil protokol/jadwal_kegiatan/templat.py)
app/templat_docx/absensi_os_nota.docx  TEMPLAT nota dinas Absensi OS (hasil kepegawaian/absensi_os/templat.py)
app/templat_docx/boarding_pass.docx  TEMPLAT surat pengganti boarding pass (hasil protokol/boarding_pass/templat.py)
app/templates/base.html        kerangka: sidebar + konten; wadah notifikasi; skrip tema/sidebar di <head>
app/templates/komponen/        sidebar.html, pohon.html (makro daftar_simpul; juga fragmen /arsip/pohon), ui.html (makro), ikon.html (SVG)
app/templates/auth/            _kartu.html (tata letak 60/40), masuk, siapkan, akun (kartu-profil .kp-* di input.css: area foto
                               hijau [--profil-latar/--profil-teks] menyempit seperti corong ke lingkaran peran = mask SVG sebanding tinggi
                               kartu, ukuran cqw terhadap .wadah-kartu-profil; wadah < 32rem = corong menghadap bawah; .kp-garis = garis tepi lekukan;
                               [data-atur-foto]/[data-geser-foto] app.js bagian 40 = geser & perbesar foto, simpan sendiri + ubah profil + checklist sandi anjuran)
app/templates/                 dashboard (Beranda), arsip, panduan (pusat bantuan) + panduan/tutorial.html (video <video data-video-panduan>
                               autoplay muted loop TANPA controls [permintaan pengguna: hanya videonya]; klik/Spasi = jeda; halaman max-w-7xl lewat {% set lebar_isi %}), alat (kartu modul), log, modul_dev, pengaturan/ (index = tab + grid kartu, kartu(peringatan=, {% call %} = kontrol di kanan atas di LUAR <a>); _sub.html kerangka; _daftar.html kepala daftar + cari; tampilan, cari_berita, tokoh, petugas,
                               penandatangan), galat
app/templat_docx/presensi_{nota,pengantar,keterangan}.docx  TEMPLAT paket Presensi (hasil kepegawaian/presensi/templat.py)
app/static/src/input.css       SUMBER CSS (edit ini); transisi antarhalaman = @view-transition CSS: halaman lama tetap penuh, halaman baru muncul di
                               ATASNYA 160 ms (JANGAN memudarkan yang lama/menggeser yang baru = berkedip lagi); sidebar, nav-ponsel, dan .garis-tab
                               (garis tab aktif Pengaturan, bergeser) bernama sendiri; mati saat reduced-motion; JANGAN view-transition-name ganda
app/static/css/app.css         HASIL BUILD (jangan diedit manual)
app/static/src/js/             SUMBER app.js: satu berkas per bagian (NN-nama.js), urutan.json = urutan gabung, _awal.js & _akhir.js = pembuka & penutup fungsi
app/static/js/app.js           HASIL GABUNGAN (jangan diedit manual; npm run build:js)
app/static/img/                logo.png (logo Prokopim polos, latar transparan; sidebar & halaman masuk), logo-teks.png
                               (logo + tulisan PROKOPIM; panel kanan halaman masuk di atas alas --latar-logo karena
                               tulisannya hitam), favicon.png (64 px), gambar halaman masuk opsional: masuk.jpg/.png/.webp
instance/                      superapp.db + secret_key (tidak ikut git; backup = salin folder ini)
instance/data/profil/<uid>-<token>.jpg  foto profil pengguna (dilayani /akun/foto; ikut Cadangan: ekstensi jpg)
instance/data/spt/<id_batch>/  berkas hasil Pemecah SPT
instance/tmp/                  unggahan sementara selama pratinjau (<token>.docx + .json), dihapus >24 jam
instance/data/liputan/<tahun>/<MM-Bulan>/<id>/  foto/ (nama acak, versi olahan) dan ekspor/ (satu Word terbaru)
instance/data/podcast/<id>/ekspor/             satu Word terbaru Materi Podcast (nama dari judul + keterangan)
instance/tmp/buka_word/<id>-<token>/          salinan read-only "Buka Word" (dihapus setelah > 5 menit bila tidak terbuka)
instance/tmp/gabung_dokumen/<token>/           sesi penyusunan Gabungkan PDF (PDF sumber bernama acak + sesi.json), > 24 jam dihapus
instance/data/gabung_dokumen/<id>/             PDF hasil Gabungkan PDF (satu berkas, nama tersanitasi dari pengguna)
instance/tmp/perkecil_berkas/<token>/          sesi Perkecil Berkas (sesi.json, sumber/, hasil/), > 24 jam dihapus; tidak dicadangkan
instance/tmp/seragamkan_berkas/<token>/        sesi Seragamkan Berita (sesi.json, foto/), > 24 jam dihapus; tidak dicadangkan
instance/surel.json                            pengaturan email masukan + sandi aplikasi (0600; tidak ikut git/cadangan)
instance/data/masukan/<id>/                    lampiran laporan bug & saran fitur
instance/data/boarding_pass/<id>/              Word/PDF surat Penggantian Boarding Pass
instance/data/jadwal_kegiatan/<id>/            Word/PDF Jadwal Kegiatan
instance/data/kata_sambutan/<id>/              Word/PDF Kata Sambutan
instance/data/surat_disposisi/<id>/            Word/PDF Surat Disposisi
instance/data/absensi_os/<id>/                 Word/Excel/PDF Absensi OS
instance/data/presensi/<id>/{foto,hasil}/      foto timestamp (nama acak) & berkas paket Presensi
instance/tmp/cetak/<token>/                    PDF sementara Ctrl+P (cetak.pdf + pemilik.json), > 1 jam dihapus
instance/tmp/buat_ulang_lembur/<token>.json    status "Buat ulang Word terpilih" Arsip Lembur, > 24 jam dihapus
instance/cadangan/kunci.json                   hash scrypt kata sandi cadangan (DI LUAR database; tidak ikut cadangan)
instance/cadangan/percobaan.json               pembatas percobaan sandi cadangan
instance/cadangan/audit.log                    catatan audit cadangan (append-only; tidak tertimpa saat pemulihan)
instance/cadangan/berkas/                      cadangan-<lengkap|database|sebelum-pulihkan>-YYYY-MM-DD-HHMM[-n].zip + .json pendamping
instance/pulihkan_tmp/<stempel>/               staging pemulihan (dihapus setelah selesai/gagal)
tests/__init__.py              kerangka: app.test_client() dikirim lewat program Go SUNGGUHAN ke aplikasi uji di dalam proses ini (mock.patch & database sementara tetap berfungsi); matikan(app) = aplikasi
                               dihentikan (wajib sebelum memulihkan cadangan)
tests/test_aplikasi.py         uji inti (create_app(instance_path=folder_sementara))
tests/test_pemecah_spt.py      uji Pemecah SPT; tests/fixture_spt.py membangun .docx contoh (batch_contoh())
tests/test_cari_berita.py      uji Cari berita (validasi templat/akun IG/tautan, seed, CRUD Pengaturan, panel & JSON aman,
                               tautan_sumber, kelengkapan, cadangan baru & lama, fungsi murni app.js lewat node)
tests/test_tokoh.py            uji Tokoh terdaftar (normal/mirip, data awal idempoten, simpan + tokoh_tambah, Pengaturan
                               ubah/gabung/hapus, filter arsip, cadangan baru & lama, fungsi murni app.js bagian 22 lewat node
                               termasuk kesamaan mirip() Python vs JS)
tests/test_buka_word.py        uji Buka Word (salinan read-only & isi sama, asli tak berubah, pakai ulang, maks. 5, sapuan
                               melewati yang terkunci [os.rename -> PermissionError], validasi jalur, timer, pembuka per OS,
                               rute & tombol dengan IZINKAN_BUKA_FOLDER True/False; pembuka & timer di-mock)
tests/test_arsip_liputan.py    uji Arsip Lembur (modul arsip_liputan; UjiSimpanOtomatis: bawaan mati, tanpa flash/log/catat tokoh, galat, folder terkunci); tests/fixture_liputan.py membuat foto contoh (tujuh_foto())
tests/test_materi_podcast.py   uji Materi Podcast (pengurai + XSS, status, CRUD, N+1, ekspor Word, keamanan, CLI)
tests/test_cadangan.py         uji Cadangan (sandi & pembatas, gerbang, pembuatan, SERANGAN pada pemulihan, pemulihan
                               end-to-end ke instance lain, rollback, terminal, Dashboard)
tests/test_cari.py             uji Cari global (kueri & tanggal, LIKE literal, injeksi, hak akses penyedia, cadangan tak dicari,
                               XSS sebagai teks, login & no-store, jumlah query tetap, fungsi murni app.js bagian 23 lewat node)
tests/test_gabung_dokumen.py   uji Gabungkan PDF (rentang, nama, pypdf, alur web, batas, keamanan, kelompok Utilitas);
                               tests/fixture_pdf.py membuat PDF contoh (lebar halaman = "sidik" urutan, terkunci, rusak)
tests/test_buat_spt.py         uji Buat SPT (teks, penanda terpecah run, NIP opsional, templat: tblHeader/cantSplit/keepNext/
                               ukuran halaman/tanpa data contoh, render PDF 1/13/40 baris lewat LibreOffice [dilewati bila
                               tidak ada], Pengaturan petugas & penandatangan & sebutan, alur web, hak akses, Cari, Cadangan
                               baru & lama, pecahNamaTempel lewat node)
tests/test_perkecil_berkas.py  uji Perkecil Berkas (tingkat & target, lantai, salinan asli, PDF bookmark/metadata, TTE & terenkripsi
                               dilewati, Word rels header/Content_Types, transparansi, alur web [thread di-mock serentak], batas,
                               penolakan per berkas, keamanan, pembersihan 24 jam, log tanpa lokasi, tanpa tabel/Cadangan);
                               tests/fixture_perkecil.py membangun foto, PDF scan/teks/terenkripsi/bertanda tangan, docx bergambar
tests/test_seragamkan_berkas.py uji Seragamkan Berita (urai_nama, judul/isi/foto/keterangan, foto di tabel & kembar, tahun, XXE,
                               alur web [thread serentak], duplikat, validasi pratinjau, keamanan & milik pengguna, batas,
                               pembersihan); tests/fixture_seragamkan.py membangun Word lama bergaya manual
tests/test_boarding_pass.py    uji Penggantian Boarding Pass (templat dari contoh, pengisi & ukuran F4/A4, tata letak PDF lewat
                               LibreOffice [blok tanda tangan utuh; dilewati bila tidak ada], alur web, validasi, duplikat,
                               hapus, milik pengguna, Cari, Cadangan)
tests/test_jadwal_kegiatan.py  uji Jadwal Kegiatan (teks, templat, baris & bagi halaman, tata letak PDF juga dengan font lebar, alur web,
                               data bersama pemegang fitur, bentrok, multipart > 1.000 isian, Cari, Arsip)
tests/test_kata_sambutan.py   uji Kata Sambutan (urai isi, Word tanpa kop, kata di PDF tidak keluar batas & paragraf utuh, bagiHalaman lewat node,
                               alur web, data bersama & bentrok, Cari, Arsip)
tests/test_surat_disposisi.py  uji Surat Disposisi (pembagian baris Python = app.js lewat node, tidak muat, letak kata di PDF, alur web, data bersama)
tests/test_alamat_lama.py      uji alamat lama -> baru (halaman, formulir, unggahan berprogres, hak akses, beta di server, tab, kelompok Cari)
tests/test_kontak_opd.py       uji Kontak OPD (nomor & pesan, impor, setelan, kirim/terkunci/jawaban, data bersama, Cari & Log tanpa nomor)
                               dan aturan BETA (UjiBeta: mati total di mode server); semua data fiktif
tests/test_masukan.py          uji Laporkan Bug & Sarankan Fitur (isian, lampiran, log per akun, notifikasi, hak akses, email SMTP di-mock, mati di server)
tests/test_absensi_os.py       uji Absensi OS (hari kerja, templat tanpa data contoh, Excel & PDF F4, daftar pegawai OS khusus Admin, bentrok, beta mati di
                               server); semua data fiktif
tests/test_presensi.py         uji Laporan Presensi Mandiri (teks, templat tanpa data contoh, tabel, PDF foto, tata letak LibreOffice, alur
                               web, terkunci/PDF gagal, milik pengguna, Cari, Arsip, Cadangan); semua data fiktif
tests/test_cetak.py            uji Ctrl+P (rute cetak Lembur/SPT/Boarding Pass: isian tersimpan + Word dibuat ulang, wajib kurang &
                               galat isian 422, tanpa pengonversi 409 + folder dibersihkan, PDF inline no-store, token milik
                               sendiri/kedaluwarsa/tak sah, saklar; konversi PDF di-mock)
tests/test_pratinjau.py        uji Buka Pratinjau kesembilan alat (PDF dari isian terkirim, database & folder data tidak berubah, galat, letak tombol)
tests/test_impor_petugas.py    uji impor Excel/CSV petugas (format absensi fiktif dibangun sendiri: NAMA/NIP, judul bagian, rich
                               text, inlineStr, NIP angka rusak, XXE, .xls/rusak, batas baris & 5 MB, lewati/perbarui, templat)
                               + "Ambil dari daftar petugas" di Penandatangan
tests/test_inti.py             uji program Go + Python di belakangnya (kunci, alamat asli, mati/menyala lagi, tanpa proses tertinggal; dilewati bila Go tidak
                               ada), login lewat Go (sesi, kiriman serentak), run.py & reset-sandi, kesamaan yang sengaja ada di dua bahasa, kode tabel = skema, dan go test di inti/
tests/test_api.py              uji API ponsel (kontrak, token, hak sama dengan website, pembatas, pencabutan; butuh Go)
tests/test_skema.py            uji skema bernomor (database lama, gagal di tengah, serentak, lebih baru, cadangan); padanan Go: inti/skema/skema_test.go
tests/test_pembanding.py       uji alat pembanding (nilai acak disamakan, perbedaan terlihat, data fiktif cocok dengan skema)
tests/test_progres.py          uji progres tombol (persen & rayapan, kepemilikan token, titipan pengalihan/galat + CSP, tautan unduh wajib data-unduh)
tests/test_gabung_js.py        uji app.js = gabungan sumbernya (tahan CRLF/LF, tanpa Node), nomor bagian unik, setiap rujukan "app.js bagian N" punya berkas
tests/test_dulu.py             uji ambil halaman lebih dulu: SEMUA rute GET dengan Sec-Purpose tidak mengubah database/berkas/cookie, unduhan dikecualikan, POST /kunjungan
tests/test_cache_statis.py     uji tanda versi & cache 1 tahun berkas statis (versi berubah bila isi berubah)
tests/test_multi_akun.py       uji multi akun (akun pertama Admin, DB lama -> admin, tambah/ubah/nonaktif/atur ulang sandi,
                               wajib ganti sandi, minimal satu Admin, 403 non-admin di Pengguna & Cadangan, kartu & Cari tersembunyi;
                               UjiDataTim: kegiatan/materi per tim [daftar, rute 404, Cari, Direktori], saringan Tim, pindah tim,
                               data pribadi pembuat + Admin, pemilih SPT per tim; UjiJejak; UjiAksesTambahan; UjiPengaturanBersama)
tests/test_beranda.py          uji Beranda & sidebar baru (hak lihat berkas milik/terlihat, cari, pohon Direktori + kunci tak sah,
                               pohon sampai folder bulan + /arsip?bulan=, Buat baru per halaman, pin/lepas + kembali aman, kunjungan hanya GET html halaman alat, Arsip, Panduan, tabel di Cadangan)
```

## Pola & konvensi penting
- **Kertas dokumen Lembur = F4 (21 x 33 cm, 11907x18711 twip)**: SPT (Buat SPT), Berita Lembur (Arsip Lembur & Seragamkan
  Berkas), dan dokumen Lembur berikutnya (Daftar Hadir Lembur, Undangan, Jadwal Kegiatan). Pemecah SPT tidak mengubah ukuran
  dokumen yang diunggah.
- **Fitur BETA** (keputusan pengguna): `status="beta"` di registry = dipakai penuh di `main` dengan lencana "Beta", tetapi MATI TOTAL
  di Deploy (juga untuk Admin) sampai pengguna meminta betanya dicabut (ganti jadi `"siap"`, lalu gabung seperti biasa).
  Mekanisme: `BETA_AKTIF` di create_app (False bila `SUPERAPP_SERVER` terpasang) → blueprint tidak didaftarkan (404);
  `modules_registry.tersedia()` menyaring semua_modul()/cari_modul(), dan `fitur.boleh()` False → hilang dari Alat, Beranda,
  Cari, Buat baru, dan Atur fitur. Kode & tabel kosongnya tetap ikut tergabung. Fitur beta baru: blueprint = id modul,
  dan jangan menautkan url_for fitur beta dari halaman fitur lain tanpa `boleh_fitur(id)`. Beta saat ini: `kontak_opd`, `kata_sambutan`, `surat_disposisi`, `absensi_os`, dan `app/masukan`
  (bukan modul registry: dijaga langsung lewat `BETA_AKTIF`).
- **Id modul**: huruf kecil dengan tanda hubung/garis bawah (mis. `pemecah_spt`); id yang sama dipakai di `catat()`
  agar nama modul tampil di tabel Log. Modul siap: `status="siap"`, `url` diisi (mis. `/spt`).
- **Menambah modul**: tambah satu dict di `MODUL` (`app/modules_registry.py`): id, nama, deskripsi,
  tujuan, ikon, status (`"siap"`/`"beta"`/`"pengembangan"`), url (None → `/modul/<id>`), urutan, rencana.
  Modul "pengembangan" tetap bisa diklik → template tunggal `modul_dev.html`; `/modul/<id>` untuk modul "siap" dialihkan ke `url`-nya.
  Lencana status di halaman Alat hanya muncul bila status modul berbeda-beda, dan hanya pada modul yang belum siap.
  Logika modul nyata: buat blueprint sendiri (mis. `app/modul/pemecah_spt/`), daftarkan di `create_app`,
  isi `url` di registry, ubah status jadi `"siap"`. Logika berat ditaruh di modul murni tanpa Flask agar mudah diuji.
  Sidebar menandai "Alat" aktif untuk semua blueprint modul; breadcrumb modul diawali ("Alat", /alat).
- **Materi Podcast — format jawaban** (kolom teks biasa, BUKAN HTML; DB menyimpan apa adanya, maks. 20.000 karakter):
  satu baris = satu paragraf (baris kosong diabaikan); `1. ` bernomor (di dalam satu daftar tak terputus nomor ketikan
  diabaikan; bila daftar tingkat teratas diselingi paragraf/judul/tabel: ketik `1.` = daftar baru mulai 1, ketik `2.`+ =
  MELANJUTKAN daftar bernomor sebelumnya — blok berbagi `rantai`, HTML `<ol start>`, Word memakai w:num yang sama per
  rantai dalam satu jawaban); `- ` poin; indentasi ≥2 spasi/tab di bawah butir = butir bersarang, baris tanpa penanda yang lebih menjorok
  = paragraf lanjutan butir; `**tebal**`, `*miring*`; baris yang seluruhnya `**teks**` = judul kecil; baris diawali `|` =
  tabel (`|---|` menandai baris sebelumnya header, `\|` = garis tegak di dalam sel); spasi ganda/NBSP/tepi dirapikan
  saat tampil & ekspor; tanda tak berpasangan tampil apa adanya, pengurai tidak pernah melempar galat.
- **Materi Podcast — status instansi**: "Belum ada jawaban" (tak satu pun terjawab), "Dalam proses", "Selesai" (kolom
  `selesai`, hanya berlaku bila SEMUA pertanyaan berjawaban; server menolak tanda selesai bila ada yang kosong, isian lain
  tetap disimpan). Lencana: selesai = `lencana-siap`, proses = `lencana-peringatan`, belum = `lencana-netral`.
- **Ekspor Word Materi Podcast** (ekspor.py, python-docx, dibangun dari nol): A4 11906x16838, margin 2 cm, Calibri 12,
  baris 1,2, setelah 6 pt; GAYA BERNAMA (Title [caps, 19 pt, 1F3A5F, 2 baris lewat bagi_judul()], Subjudul, Ringkas,
  Heading 1 [bookmark instansi_<n>, garis bawah, keepNext], Status Instansi, Pertanyaan [latar EDF1F6, garis kiri aksen,
  nomor i.k + tab, keepNext hanya bila berjawaban], Label Jawaban "JAWABAN", Isi Jawaban [indentasi 0,6 cm], Judul
  Jawaban, Butir Jawaban, Lanjutan Butir, Sel Tabel, Kaki). Tabel ringkasan No/Instansi(tautan internal)/Pertanyaan/Status
  (warna latar + teks status tertulis). Daftar = numbering asli Word: tiap daftar/rantai w:num baru + startOverride=1 (lanjutan = w:num sama). Tabel
  jawaban: header biru tua, border C5CDD6, cantSplit, lebar ≤ area cetak. Footer "<judul>  ·  Halaman PAGE dari NUMPAGES".
  Isi teks tidak boleh berubah selain perapian spasi (diuji: urutan kata dokumen = urutan kata DB).
  Acuan tampilan: dokumen "REKAP_JAWABAN_UNTUK_PODCAST_PER_11_NOVEMBER_RAPI.docx" (berisi data asli; tidak di-commit).
- **Semua halaman wajib login** (`inti/gerbang.go`; yang tidak dikenali Go tidak pernah sampai ke Python).
- **Setiap `<form method="post">` wajib `{{ csrf_field() }}`.**
- **Pencatatan proses**: modul memanggil `catat(modul_id, aksi, status="sukses"|"gagal", detail=..., lokasi=...)`.
  Lokasi tampil di tabel Log; buka folder hanya dari lokasi di DB milik pengguna (bukan input bebas).
- **Berkas hasil & unduhan**: simpan di `instance/data/<modul>/<id>/` dengan nama dari data tepercaya
  (nama berkas dari klien hanya untuk tampilan). Unduh HANYA dari rekaman database, lalu resolve dan pastikan
  jalurnya di dalam folder data modul (lihat `layanan.jalur_berkas_aman`) → `send_file(as_attachment=True)`.
  ZIP dibuat di memori. "Buka folder" hanya dari lokasi yang tercatat. Unggahan: validasi ekstensi, signature,
  isi ZIP & batas ukuran; simpan dengan nama acak; token sementara terikat ke pengguna.
- **Hapus data + berkas**: selalu lewat `<form data-konfirmasi="... {n} ..." data-konfirmasi-judul="..."
  data-konfirmasi-tombol="Hapus">` (dialog `#dialog-konfirmasi` di base.html; `{n}` = jumlah `data-pilih-item` tercentang),
  tombol `.tombol-bahaya` di dialog. Server: hanya milik pengguna, tolak yang masih "proses", hapus folder HANYA
  bila jalurnya persis `instance/data/<modul>/<id>` (lihat `layanan.folder_batch_aman`), hapus berkas dulu baru
  rekaman DB (bila berkas terkunci, rekaman dipertahankan), lalu `catat(..., "Hapus batch", ...)`.
  Catatan: SPT yang dihapus juga hilang dari `daftar_spt()`; `liputan.spt_id` otomatis jadi NULL (ON DELETE SET NULL).
- **SPT lintas modul**: `layanan_spt.daftar_spt(semua_pengguna=True, cari=...)` dan `ambil_spt(id, semua_pengguna=True)`
  untuk modul yang dilihat semua pengguna; default tetap hanya milik pengguna yang masuk.
- **Foto pengguna**: tampilkan lewat rute yang wajib login (`send_file`), BUKAN folder static. Simpan dengan nama acak.
  Unggah: pilih/seret/tempel (Ctrl+V) via `[data-zona-unggah]` (DataTransfer → input file). Batas ukuran khusus
  per rute dipasang di `create_app` (`batas_khusus`) SEBELUM penjaga login, karena CSRF membaca formulir lebih dulu.
- **Konfirmasi di tombol**: `data-konfirmasi` juga boleh di tombol pengirim (mis. Hapus di dalam form besar).
- **Satu form, banyak aksi**: tombol dengan `formaction` (mis. Naik/Turun/Hapus foto, "Buat Word" dengan
  `form="form-kegiatan"`) — rute aksi menyimpan isian form dulu agar ketikan tidak hilang.
- **Proses lama + progres**: kerjakan di thread latar (`threading.Thread(daemon=True)` dengan
  `app.app_context()`, kirim `current_app._get_current_object()`), simpan progres di DB (kolom `status="proses"`,
  `progres`, `total_langkah`, `tahap`), sediakan endpoint JSON `{selesai, progres, total, persen, tahap, pesan, jenis}`,
  lalu tampilkan makro `progres(url_status, ...)` dari `ui.html`. app.js menanyakan status tiap detik, lalu memuat
  ulang halaman dengan notifikasi. Di thread tidak ada `g.pengguna`: panggil `catat(..., pengguna_id=...)`.
  Batch yang tertinggal berstatus "proses" ditandai gagal saat aplikasi dinyalakan (`db.siapkan_db`).
- **Mengubah skema** (tabel/kolom baru): tambah berkas `inti/skema/<nomor berikutnya>_<nama>.sql`; berkas yang sudah dipakai JANGAN diubah. Lalu `go -C inti run ./alat/tabel`
  (membuat ulang `inti/tabel/`), dan tabel baru didaftarkan di `cadangan/basisdata.py`. Uji yang meniru database lama: `PRAGMA user_version = 0`.
- **Notifikasi**: server `flash(pesan, "sukses"|"info"|"galat")`; JS `window.notifikasi(pesan, jenis)`.
  Tampil pop-up kanan atas (fixed), jangan pakai alert inline untuk pesan umum. Galat per-field tetap inline (makro `field`).
- **Breadcrumb di bilah atas**: tulis `{% block remah %}{{ breadcrumb([...]) }}{% endblock %}` (atau `kembali(...)`), BUKAN di
  dalam `konten`. base.html menampilkannya sebagai bilah selebar konten di paling atas (setinggi profil sidebar, ikut tergulir,
  tidak dicetak): ikon rumah › induk berupa keping / halaman ini berwarna aksen. Halaman tingkat atas tidak memakai bilah.
- **Komponen ulang-pakai** di `komponen/ui.html`: `lencana`, `kartu_modul`, `breadcrumb`, `kembali(label, url)` (satu tautan
  kembali untuk halaman yang lebih dalam dari tingkat kedua, mis. halaman materi/instansi), `tombol`, `toast`, `field` (+ `placeholder`,
  `label_tersembunyi` untuk isian di dalam tabel yang sudah punya judul kolom),
  `field(tipe="password")` otomatis memberi tombol mata tampilkan/sembunyikan (`data-tampil-sandi`, hidden sampai JS aktif;
  isian sandi WAJIB lewat makro ini — dijaga uji `UjiTampilSandi`),
  `alert` (peringatan inline yang menetap, jenis info|peringatan|galat). Kelas komponen CSS: `.tombol(-primer|-sekunder|-teks|-bahaya)`,
  `.lencana(-siap|-pengembangan|-peringatan|-gagal)`,
  `.panel`, `.input`, `.label`, `.petunjuk`, `.galat-field`, `.ikon`.
- **Warna**: hanya lewat CSS variable di `input.css` (`--warna-aksen`, `--latar`, `--permukaan`, `--teks`, `--teks-redup`,
  `--garis`, ...) yang dipetakan ke kelas Tailwind (`bg-aksen`, `text-redup`, `border-garis`, `bg-siap-latar`, ...).
  Jangan menulis warna hex langsung di template.
- **Tema**: `<html data-theme="light|dark">`, dipilih di halaman Pengaturan (Terang/Gelap/Ikuti sistem),
  disimpan di `localStorage["tema"]`. `--latar-sorot` = latar gelap ::backdrop panel Cari (gelap di KEDUA tema); posisi atas kotak dikunci agar isian + hasil setinggi maks. 60vh tepat di tengah layar.
  Scrollbar tipis global (`scrollbar-width: thin` + `::-webkit-scrollbar`, warna `--garis-kuat`) di input.css.
  **Sidebar**: `<html data-sidebar="lebar|ringkas">` (bawaan ringkas), `localStorage["sidebar"]`.
- **Buat baru = Alt+Shift+N** (app.js bagian 28; Ctrl+N TIDAK bisa dicegat Chrome/Edge): di halaman alat yang punya
  `url_baru` langsung ke sana (`#dialog-buat-baru[data-url-konteks]`), di halaman lain `<dialog id="dialog-buat-baru">` berisi
  DIALOG_BUAT_BARU (panah atas/bawah, Enter, Esc); e.code "KeyN" (macOS); tidak aktif saat dialog modal lain terbuka. Tercantum di
  Pengaturan › Tampilan › Pintasan keyboard.
- **Cetak langsung = Ctrl+P/Cmd+P** (app.js bagian 29): hanya di halaman yang punya `form[data-cetak-url]` (kegiatan Lembur
  & SPT & surat Boarding Pass yang SUDAH tersimpan, hasil Gabungkan PDF [form hidden + csrf]); FormData formulir dikirim ->
  JSON -> PDF dimuat di iframe tersembunyi `#bingkai-cetak` (1px, opacity 0 — BUKAN display:none) lalu contentWindow.print();
  gagal -> PDF di tab baru; berhasil -> event "tersimpan" ke penjaga perubahan. Saklar "Ambil alih Ctrl+P" di Pengaturan ›
  Tampilan (`localStorage["cetak-ctrl-p"]` = "mati"); halaman lain/saklar mati/dialog modal = cetak bawaan browser.
- **Buka Pratinjau** (app.js bagian 45; makro `tombol_pratinjau(url, id_form)` di ui.html): WAJIB ada tepat di bawah tombol Buat/Buat
  ulang setiap alat penghasil dokumen; dokumen asli (PDF) dibuka selayar penuh di `<dialog id="dialog-pratinjau">` (base.html), beberapa
  dokumen = pilihan di atas, ponsel tanpa penampil PDF = tombol ke tab baru. TATA LETAK (keputusan pengguna): dua sisi dengan
  pratinjau langsung HANYA untuk isian sedikit yang letaknya di kertas penting (Kata Sambutan, Surat Disposisi); alat lain satu
  halaman penuh + Buka Pratinjau.
- **Ambil halaman lebih dulu** (inti/dulu.go + app.js bagian 48; Chrome/Edge, browser lain mengabaikannya): header `Speculation-Rules` di halaman setelah masuk ->
  /prapengambilan.json, HANYA prefetch, "moderate" (kursor diam ±0,2 detik / mulai ditekan). Permintaan ber-`Sec-Purpose: prefetch` TIDAK BOLEH mengubah apa pun: cookie dibuang,
  kunjungan tidak dicatat; selain HTML 200, atau bila ada notifikasi menunggu -> 503 (browser mengambil ulang saat diklik). Halaman yang dipakai mengirim POST /kunjungan
  (catat "Terakhir dipakai" & tab Pengaturan; jawaban selain 204, mis. umurnya > 1 menit atau sudah keluar -> muat ulang). Setiap POST menjawab `Clear-Site-Data: "prefetchCache"`
  supaya data lama tidak tampil. Rute GET BARU yang berupa berkas/JSON atau punya efek samping WAJIB cocok dengan `bukanUntukDulu` (dijaga uji).
- **Cari global** (app.js bagian 23; `<dialog id="dialog-cari">` di base.html, hanya bila login): dibuka Ctrl+F/Cmd+F
  (bisa dimatikan di Pengaturan → "Ambil alih Ctrl+F", `localStorage["cari-ctrl-f"]` = "mati"; bawaan aktif), Ctrl+K, atau
  `/` di luar isian, atau tombol sidebar `[data-buka-cari]` (tautan /cari tanpa JS). TIDAK mengambil alih saat
  isComposing, saat panel sudah terbuka (Ctrl+F kedua = cari bawaan browser; Ctrl+K memfokuskan isian), saat dialog MODAL
  lain terbuka (adaModal(): `<dialog open>` non-modal seperti kartu Isi berita TIDAK dihitung), atau fokus di dalam `[data-tanpa-cari-global]`. Seleksi satu baris ≤ 100 karakter jadi isian awal.
  Debounce 200 ms + AbortController + nomor urut (respons basi diabaikan); cuplikan dibangun dengan textContent/<mark>,
  TANPA innerHTML. Enter = hasil aktif, Shift+Enter = /cari. Fungsi murni di antara penanda <cari-global-murni> (diuji node).
- **Sorotan `?cari=`**: tautan hasil membawa `?cari=<kueri>` (+ jangkar). Halaman tujuan menyorot kata di dalam
  `[data-sorot-cari]` (pembungkus konten base.html) dengan `mark[data-sorot-global]` (lewati script/style/textarea/input
  dan `[data-tanpa-sorot]`), menggulir ke jangkar/sorotan pertama; textarea → fokus + setSelectionRange; Esc menghapus.
  Mode baca materi (`[data-alat-baca]`) mengisi kolom carinya sendiri dari `?cari=` (sorotannya `mark[data-sorot-baca]`).
  Halaman yang jadi tujuan hasil WAJIB punya jangkar id (#spt-<id>, #log-<id>, #instansi-<id>, #pertanyaan-<id>).
- Tanggal/waktu tampil format Indonesia (`waktu.py`, filter Jinja `waktu_singkat`, `jalur` untuk path panjang).
  Sapaan & tanggal dihitung di server saja (server = komputer pengguna); jangan duplikasi di JS.
- **Ukuran**: pakai skala bawaan Tailwind (`text-sm`, `size-4`, `min-h-10`, ...). Hindari nilai sembarang `[...]`.
- Ikon baru: tambahkan cabang di `komponen/ikon.html`, warna `currentColor`.
- **Cetak**: `@media print` di input.css memaksa warna tema terang, menyembunyikan sidebar/notifikasi/`[data-tidak-dicetak]`.
  Isi jawaban bergaya lewat `.isi-jawaban` (daftar bertingkat via `data-tingkat`, tabel); ukuran huruf mode baca dalam `em`.
- **Tabel lebar**: bungkus dengan `<div class="relative overflow-x-auto" tabindex="0" role="region" aria-label="...">`.
  `relative` WAJIB: tanpa itu teks `sr-only` (absolute) di dalam tabel lolos dan melebarkan halaman di ponsel.
  Teks panjang berisi garis miring (nomor surat, jalur) pakai filter `|jalur` + `wrap-break-word`.
  Tabel di dalam `grid`: pakai `grid-cols-1` (atau `min-w-0` pada item) agar lebar minimum tabel tidak melebarkan halaman.
- **Tombol ekspor/proses WAJIB `data-tombol-progres="Membuat Word…"`** (pada `<button type="submit">`, juga yang memakai
  `formaction`): saat diklik tombol itu sendiri, di tempat & ukuran yang sama, menjadi putih lalu TERISI BIRU dari kiri mengikuti
  persentase ("Membuat PDF… 48%"; sempit → huruf kecil → hanya "48%"; `.tombol-progres`, app.js bagian 5 `progresTombol`) dan
  formulirnya terkunci — kiriman berikutnya (klik ganda, Enter, tombol lain) ditolak sampai halaman berganti. Persen dari
  app/progres.py: rute proses BARU yang lebih dari sekejap wajib melaporkan `progres.tahap/tiap` (teks tahap pendek, berakhiran "…").
  Formulir berisi berkas dikirim lewat XHR (0–50% = byte terkirim). Dijaga uji `UjiTombolProgres` (memindai templat:
  form/formaction ke rute berisi "ekspor", "proses", "analisis"). `data-kirim-sekali data-teks-proses` berperilaku sama. Proses di
  thread latar tetap memakai makro `progres` di halaman berikutnya.
- **Tombol unduh WAJIB `data-unduh`** (`<a data-unduh href>` atau `<button type="submit" data-unduh>` untuk ZIP lewat POST): diambil lewat
  fetch, bilah = byte yang diterima, baru muncul setelah 250 ms; > 250 MB diserahkan ke pengunduh browser; tanpa JS = tautan biasa.
  Dijaga uji `test_progres.UjiTemplat`.
- **Perilaku JS siap pakai** (app.js): `<form data-kirim-sekali data-teks-proses="Memproses...">` (cegah kirim ganda untuk
  formulir biasa; tombol dinonaktifkan SETELAH formulir mulai terkirim agar name/value tombol pengirim — mis.
  aksi="naik:<id>" — tetap ikut; untuk ekspor pakai `data-tombol-progres`),
  `data-pilih-semua` + `data-pilih-item` + `data-jumlah-dipilih` (centang semua), `data-pilih-berkas` +
  `data-nama-berkas` (input berkas bergaya tombol; input multiple → "3 berkas: a.pdf, ..."), tombol
  `data-butuh-berkas="<id input>"` (aktif hanya bila input berisi berkas), `<div data-seret-berkas>` (zona seret-lepas
  umum untuk input file di dalamnya, menyaring sesuai `accept`; berbeda dari `data-zona-unggah` yang khusus foto), `data-salin="teks"` (salin ke clipboard),
  `data-pantau-progres="url"` (dipasang makro `progres`), `data-konfirmasi` (dialog konfirmasi),
  `data-perlu-pilihan` (tombol nonaktif bila belum ada `data-pilih-item` tercentang),
  `data-zona-unggah` + `data-pratinjau-unggah` + `data-tombol-unggah` (unggah foto), `window.konfirmasi(pesan,
  {judul, tombol}, lanjut)` (dialog konfirmasi dari JS), `?fokus=<id>` (fokus kembali ke tombol setelah dialihkan, mis.
  naik/turun; dipasang setelah event load agar tidak ditimpa jangkar #... di alamat), `<form data-jaga-perubahan>` + `[data-tanda-berubah]` (peringatan beforeunload; event "ubah-daftar"),
  `[data-editor-pertanyaan]` (tambah/naik/turun/hapus pertanyaan di browser, pratinjau langsung lewat POST /pratinjau,
  `[data-tanda-selesai]` aktif hanya bila semua berjawaban), `[data-buka-editor="<id textarea>"]` + `<dialog data-editor-fokus>`
  (editor fokus layar penuh untuk satu jawaban: bilah format tebal/miring/judul/daftar/tabel/indentasi, Ctrl+B/I,
  Enter melanjutkan daftar, Tab/Shift+Tab menjorok; teks disalin langsung ke kolom asli; pratinjau kanan bisa
  disembunyikan dan lebarnya diseret 20–50% — `--lebar-pratinjau`, localStorage "editor-pratinjau" &
  "editor-lebar-pratinjau"; di ponsel pratinjau di bawah),
  `[data-combobox-tokoh]` (bagian 22: inti combobox = pabrik `pasangSaranTab(o)` [hooks daftar/keterangan/saatTerima/
  saatInput/saatBlur], dipakai Tokoh dan kolom Nama petugas — JANGAN diduplikasi; combobox ARIA aria-autocomplete="both" untuk Tokoh; fungsi murni normalTokoh/
  saranTokoh/sisaInline/jarakEdit/tokohTerdaftar/tokohMirip di antara penanda <tokoh-murni>; Tab hanya dicegat bila ada
  saran terlihat; nilai yang diisi combobox memicu event "input" agar chip Tokoh Cari berita ikut), `[data-editor-petugas]` (bagian 24: editor tabel petugas Buat SPT — nomor otomatis, tambah/hapus/naik/turun,
  Tab di sel terakhir baris terakhir = baris baru, tempel beberapa baris di kolom Nama = satu baris per nama
  [pecahNamaTempel di antara penanda <petugas-murni>], tanda "Sekali pakai", NIP di bawah nama, menu tugas tersimpan
  di kolom Uraian [pasangMenuTugas]) + `[data-cek-nomor]`
  (peringatan nomor kembar, debounce 300 ms), `[data-daftar-tugas-petugas]` (bagian 33: satu isian per tugas di modal petugas,
  Tambah tugas dari <template data-cetakan-tugas>, hapus per baris, Enter = tugas berikutnya, maks. data-maks), `details[data-menu]` (bagian 30: menu tarik-turun, tertutup saat klik di luar/Esc; didelegasikan ke document), `select[data-urut-pilih="#tabel"]` (bagian 31: urut baris tbody di browser menurut tr[data-urut-nilai]; ""=semula,
  "naik"=A–Z, "turun"=Z–A), `[data-buka-dialog="#id"]` + `dialog[data-dialog-awal]` (bagian 32: buka formulir dalam modal;
  dialog yang dirender `open` oleh server dijadikan modal, ?tambah/?ubah dibuang dari alamat saat ditutup; Batal =
  formmethod="dialog"), `data-saring-hitung="#id"` (bagian 11: jumlah item yang tampil; `select[data-saring-pilih="#wadah"]
  data-saring-kunci="k"` menyaring bersama kolom cari lewat item data-saring-k [kata dipisah spasi atau sama persis];
  baris tersaring diberi [data-tersaring] + event "tersaring"), `<nav data-halaman-tabel="#tabel" data-ingat="kunci" hidden>`
  (bagian 34: halaman tabel di browser — select[data-ukuran-halaman] (0 = semua), [data-halaman-sebelum|berikut],
  [data-halaman-info] "1–10 dari 23"; mengikuti saringan & urutan (event "terurut"), jangkar/?fokus= membuka halaman barisnya;
  data-pilih-semua hanya mencentang baris yang TAMPIL),
  `select[data-isi-dari-petugas]` (bagian 35: isi nama/NIP/pangkat/jabatan penandatangan dari petugas), `[data-tombol-cetak]` (bagian 29: tombol
  yang menjalankan alur Ctrl+P, tidak bergantung pada saklar), `[data-editor-penerbangan]` (bagian 26: tambah/hapus baris
  tabel Boarding Pass dari `<template id="cetakan-penerbangan">`, nomor & aria-label diperbarui, baris terakhir dikosongkan
  bukan dihapus, event "ubah-daftar"), `[data-editor-isi]` + `form[data-simpan-otomatis]` (bagian 25: Salin/Potong/Hapus pada seleksi atau
  seluruh isi lewat salinTeks() [Promise; Clipboard API lalu execCommand("copy")], Potong = execCommand("cut") sinkron di
  dalam klik (sekali klik; cadangan: salin lalu hapus HANYA setelah salin berhasil lewat execCommand("delete")) agar Ctrl+Z
  tetap jalan + "Batalkan"; simpan otomatis debounce 1 detik,
  satu fetch pada satu waktu, perubahan saat menyimpan = satu simpan lagi; kiriman form-kegiatan menunggu fetch yang
  berjalan [capture di document + requestSubmit(submitter)], form lain di halaman menyimpan dulu perubahan tertunda;
  berhasil & tanpa perubahan baru -> event "tersimpan" ke penjaga data-jaga-perubahan [bagian 16; isian tanpa name
  diabaikan]), `[data-alat-baca]` (mode baca: filter status, cari + sorot
  `<mark>`, ukuran huruf `localStorage["ukuran-baca"]`, cetak), `data-saring="#wadah"` +
  `data-saring-teks` + `data-saring-kosong` (saring daftar di sisi klien), `data-kelengkapan` + `data-cek=
  "isi:ID | pilih:NAMA | nilai:NAMA=NILAI"` (centang/silang panel diperbarui langsung dari isian formulir;
  klik butir = gulir halus ke isian + fokus + sorotan sesaat `[data-sorot]`, tanpa animasi bila reduced-motion), notifikasi titipan lewat
  `sessionStorage["notifikasi-tertunda"]` agar tetap tampil setelah halaman dimuat ulang.

## Standar UI/UX
- Rapi, tenang, profesional (kantor pemerintahan); satu warna aksen biru tua + netral; tanpa gradasi mencolok.
- Kontras WCAG AA, fokus keyboard terlihat, elemen HTML semantik + ARIA seperlunya, hormati `prefers-reduced-motion`.
- Responsif 1366×768 sampai monitor lebar; tetap rapi di tablet/ponsel (sidebar jadi ikon saja).
- Navigasi **hanya sidebar** (lebar md:w-64; logo TIDAK lagi di sidebar): puncak = PROFIL (inisial, nama, peran "User" [placeholder,
  belum ada backend peran]; ke /akun); kolom Cari (panel Spotlight, `Ctrl K`); menu Beranda, Alat, Arsip, Panduan; lalu (HANYA saat
  menu lebar, `.sidebar-lebar-saja`, md ke atas) FAVORIT (= alat disematkan; di layar SELALU "Favorit", nama kode tetap sematan) lalu DIREKTORI gaya VS Code yang HANYA SAMPAI FOLDER: Alat > tahun > "MM - Bulan"
  (`<details data-simpul data-url>` untuk alat & tahun, dimuat saat dibuka lewat app.js bagian 27, simpul terbuka diingat di
  `localStorage["direktori-terbuka"]`); folder bulan = tautan: Arsip Lembur -> /liputan?tahun=&bulan= (semua kegiatan menurut
  tanggal kegiatan), alat lain -> /arsip?alat=&bulan=YYYY-MM (berkas menurut waktu dibuat); folder bulan halaman ini aria-current; tombol "Lebarkan/Ciutkan menu" (`#tombol-sidebar`, hanya md ke atas); bawah = HANYA Pengaturan. SEMUA hal teknis
  (Log, Cadangan, daftar, tampilan) masuk Pengaturan: tab "Sistem", breadcrumb "Pengaturan › Sistem › Log proses/Cadangan" (TANPA sub-sidebar), menu
  Pengaturan aktif untuk /pengaturan*, /log*, blueprint cadangan & kelola_akun (blueprint non-modul baru WAJIB ditambahkan ke pengecualian "Alat" di sidebar.html & nav_ponsel.html). Bawaan menu **tertutup** (ringkas) kecuali
  `localStorage["sidebar"] == "lebar"`. PONSEL (< md): sidebar disembunyikan, gantinya
  `komponen/nav_ponsel.html` = kapsul mengambang di tengah bawah (`.nav-ponsel`, jarak bawah ikut safe-area; viewport-fit=cover)
  berisi IKON SAJA (aria-label) Beranda, Alat, Panduan, [Notifikasi], Pengaturan (aturan aktif sama dengan sidebar); konten diberi pb-28 di bawah md agar tidak tertutup;
  elemen sticky bawah di ponsel memakai bottom-24 md:bottom-0. Akun bisa dibuka dari kartu "Akun" di Pengaturan.
- **Halaman Alat** (/alat; rancangan pengguna meniru galeri template Notion + daftar ekstensi Raycast): judul besar + subjudul di tengah (.kat-kepala: tengah baris kartu ±53% tinggi layar), kartu kategori
  berikon warna (--kat-*, satu-satunya tempat warna selain aksen); diklik → kartu pindah ke ujung kiri & membesar potret, kartu alat masuk
  dari kanan (app.js bagian 46, CSS .kat-*; tanpa animasi bila reduced-motion). Kategori terbuka = jangkar (/alat#protokol); klik kartu
  lagi/Esc/Kembali = tutup; panah kiri/kanan = kategori sebelum/sesudah (geser searah, memutar; belum terbuka = pindah fokus antarkartu). Di bawah: pil "Terakhir dipakai" (maks. 6) | "Favorit" (= alat disematkan) + Cari alat (semua alat).
  `<html data-js>` (base.html) + kelas `.butuh-js` = bagian yang hanya berguna dengan JS; tanpa JS semua kategori tampil berurutan.
- **Beranda** (/): sapaan + tanggal, peringatan cadangan, baris geser "Favorit" & "Terakhir dipakai" (maks. 5 kartu, tombol pin
  di luar tautan kartu, makro `tombol_pin` di ui.html — impor `with context` karena csrf_field), lalu panel "Histori berkas" (maks. 10
  berkas buatan pengguna, tinggi tetap + gulir, cari ?berkas=, tautan "Lihat semua di Arsip"). Tanpa subhalaman.
- Tanpa footer. Halaman auth: formulir 60% kiri, gambar 40% kanan, satu layar tanpa scroll.
- Jangan membuat form/tombol palsu yang seolah berfungsi.
- **Hindari AI-slop**: tanpa ilustrasi/kartu pengisi, tanpa teks pengisi, tanpa instruksi developer di UI,
  tanpa ikon centang untuk hal yang belum selesai, tanpa lencana yang nilainya sama di semua item,
  tanpa judul kecil huruf kapital berjarak, tanpa kalimat penjelas di bawah tombol, contoh pengisian ditaruh di
  placeholder (bukan petunjuk), petunjuk syarat hanya tampil selama syaratnya belum terpenuhi, butir opsional yang belum
  diisi bertanda netral (bukan silang merah). Breadcrumb maks. 3 tingkat; halaman lebih dalam memakai `kembali()`;
  satu jalan kembali saja.
- Keamanan secukupnya untuk aplikasi lokal satu pengguna: hash sandi, CSRF, wajib login, rotasi token sesi
  saat ganti sandi. Tanpa pembatas percobaan login.

## Cadangan & pemulihan (keamanan WAJIB dijaga)
- Pembuatan: web (/cadangan) + terminal. PEMULIHAN HANYA TERMINAL — jangan pernah menambah rute web yang menerima
  unggahan ZIP cadangan.
- Halaman /cadangan butuh KATA SANDI CADANGAN terpisah (min. 12, bukan sandi masuk), disimpan sebagai hash scrypt di
  instance/cadangan/kunci.json. Berhasil -> `session["cadangan_sampai"]` (10 menit). JANGAN menyimpan sandi/kunci HMAC
  di session (cookie Flask hanya ditandatangani). Pesan galat sandi tidak membedakan "salah" dan "terkunci".
  "Buat cadangan" & "Ganti sandi" meminta sandi diketik ulang (lewat pembatas yang sama).
- Isi ZIP: manifest.json, database/superapp.db (snapshot konsisten, TANPA kompresi agar tidak tertolak cek rasio),
  data/** (hanya ekstensi pdf/docx/xlsx/jpg/jpeg/png/gif/bmp/webp/json; lain-lain, symlink & .lama* dilewati),
  templat_docx/*.docx. TIDAK PERNAH: secret_key, tmp/, cadangan/, pulihkan_tmp/, .lama*.
- Manifest: versi_format, dibuat (ISO+zona), jenis, skema, hitungan, berkas (jalur/ukuran/SHA-256), kdf (scrypt + salt),
  tanda = HMAC-SHA256(JSON kanonik terurut tanpa "tanda"), kunci = scrypt(sandi, salt). Parameter KDF dari manifest
  dibatasi (cegah DoS). Bandingkan dengan hmac.compare_digest.
- Pemulihan (pulihkan.py) berurutan: aplikasi mati (locking_mode=EXCLUSIVE + BEGIN EXCLUSIVE: menangkap koneksi penjaga WAL aplikasi yang menganggur; hanya membaca kunci) + kunci -> tanda -> struktur (daftar putih, tolak
  jalur absolut/../huruf drive/backslash/NUL/symlink/terenkripsi/nama ganda case-insensitive/tidak di manifest/hilang;
  batas MAKS_ENTRI, MAKS_TOTAL_BYTE, MAKS_RASIO) -> bongkar ke staging (jalur dihitung sendiri) sambil cek SHA-256 ->
  validasi DB (trusted_schema=OFF, integrity, foreign_key_check, skema ⊆ inti/skema, tanpa trigger/view/
  virtual) -> pratinjau + ketik PULIHKAN -> cadangan otomatis "sebelum-pulihkan" -> pasang (db/data/templat; yang lama
  jadi *.lama-<stempel>, rollback bila gagal) -> sesi_token semua pengguna diputar -> cek akhir + laporan berkas hilang.
  secret_key tidak pernah diubah. Bila kunci.json belum ada (server baru), sandi cadangan yang dipakai memulihkan
  dijadikan sandi cadangan di sana.
- Aksi dicatat ke tabel Log (catat("cadangan", ...)) DAN audit.log. Unduh hanya nama yang cocok POLA_NAMA dan berada di
  instance/cadangan/berkas/ (Cache-Control: no-store). Beranda memberi peringatan bila cadangan terakhir > 7 hari.
- **ZIP cadangan berisi data rahasia** (hash kata sandi pengguna, data kegiatan, foto). Simpan di tempat aman (bukan
  folder bersama/publik); sandi cadangan tanpa catatan = cadangan tidak bisa dipulihkan.
- Pemulihan bisa lintas OS: jalur Windows di database otomatis diubah ke jalur instance tujuan.

## Deploy
Semua urusan server (systemd + gunicorn + nginx/Cloudflare Tunnel, `requirements-server.txt`, mode
`SUPERAPP_SERVER`/`SUPERAPP_HTTPS`/`SUPERAPP_PERCAYA_PROXY`, panduan `deploy/README.md`, pembersihan server
`deploy/BERSIHKAN.md`) HANYA di branch `Deploy`. Jangan menambah berkas deploy ke `main`. Alur: kerjakan di `main` →
gabungkan `main` ke `Deploy` (bukan sebaliknya) → push → pull di worktree deploy → restart layanan.
- Tahap 1–6 digabung ke `Deploy` 2027-01-01 (`5ad9a9a`): layanannya menjalankan `bin/prokopim` (Go) yang menyalakan gunicorn; gunicorn langsung ditolak. Setiap pembaruan server =
  pull + `go -C inti build -trimpath -o ../bin/ .` + restart. Langkah pindah & kembali ke versi lama: `deploy/README.md` di branch Deploy.
- Website live `prokofix.warkophajisobirin.fun` (Cloudflare Tunnel → `http://localhost:8000`) menjalankan branch
  `Deploy` dari **worktree terpisah** `/run/media/jiboziqma/Projects/Prokofix-deploy` (venv & `instance/` sendiri =
  DATA ASLI), lewat layanan systemd pengguna `prokofix` (`deploy/prokofix-laptop.service`). Folder repo utama
  (`main`) hanya untuk pengembangan; `instance/`-nya data uji, bukan data live.
- Branch Deploy pernah ditimpa dari main (2026-12-18); versi lama di tag `Deploy-lama`.
- Cloudflare Access hanya untuk hostname publik (branch Deploy); folder pengembangan tidak dibuka lewat tunnel. Catatan yang belum ditangani di sana: multi-pengguna (hanya /siapkan untuk akun pertama).

## Keamanan (OWASP Top 10) — inti/pintu.go, gerbang.go, masuk.go, sandi.go
- Header di SETIAP respons (`pintu.go`): nosniff, X-Frame-Options SAMEORIGIN,
  Referrer-Policy, Permissions-Policy, COOP/CORP; HSTS bila `SESSION_COOKIE_SECURE`. CSP hanya untuk text/html:
  `script-src 'self' 'nonce-…'` → JANGAN menambah `<script>` inline / atribut `onclick=` / `<style>`; skrip baru
  masuk `app/static/src/js`. Bila terpaksa inline: `<script nonce="{{ csp_nonce() }}">`. Atribut `style="…"` masih boleh.
  Halaman HTML setelah masuk: `Cache-Control: no-store` (kecuali rute mengatur sendiri).
- Pembatas percobaan masuk (memori proses; 1 worker): 5 gagal/nama pengguna, 20 gagal/IP per 15 menit → 429 +
  Retry-After. IP asli dari CF-Connecting-IP/X-Forwarded-For HANYA bila `PERCAYA_PROXY=True` dan permintaan dari
  127.0.0.1/::1. Nama pengguna tak terdaftar tetap menghitung hash tiruan (anti-enumerasi lewat waktu).
- Kebijakan sandi (`sandi.go`): 8–256 karakter, bukan sandi umum, ≥3 karakter berbeda, tidak sama dengan nama pengguna. Dipakai /siapkan, /akun, reset-sandi.
- `instance/secret_key` dibuat 0600 (izin longgar diperbaiki saat start). Rute `/log/<id>/buka` 404 bila
  `IZINKAN_BUKA_FOLDER` False.
- Pengerasan hasil uji keamanan (tests/test_keamanan_perbaikan.py):
  - Konversi .docx→PDF (pdf.py) memakai profil LibreOffice terkunci (`_siapkan_profil_aman`: Update/Link Mode=0,
    BlockUntrustedRefererLinks, MacroSecurityLevel=3) → dokumen unggahan TIDAK bisa menarik berkas luar
    (`file://`/`http://` via INCLUDETEXT/INCLUDEPICTURE/gambar bertaut) = cegah baca berkas lokal & SSRF. Jalur
    Word (COM, khusus Windows lokal) tidak diubah.
  - `/keluar` memutar `sesi_token` → cookie lama langsung tak berlaku di semua perangkat.
  - Open redirect: `inti/masuk.go` & tombol pin menolak jalur yang
    diringkas peramban jadi `//host` (karakter kontrol, backslash, segmen titik awal `/.//`).
  - `periksa_csrf` membandingkan token sebagai byte (token non-ASCII → 400, bukan 500 via TypeError).
  - Masukan angka cacat: konverter `IntTerbatas` (<int:…> raksasa → 404) + errorhandler `OverflowError`/`ValueError`
    (→ 404/400) + `.isascii()` di parameter GET opsional (mis. `?ubah=`, `?salin=`) agar tidak 500.
- Uji: tests/test_keamanan.py, tests/test_keamanan_perbaikan.py.

## Verifikasi sebelum selesai
1. `npm run build:css` bila ada kelas Tailwind baru; `npm run build:js` bila `app/static/src/js` berubah.
2. Bila kode Go berubah: `gofmt -l inti` kosong, `go -C inti vet ./...` dan `go -C inti test ./...` lulus; bila perilaku tidak boleh berubah, pembanding `SAMA` terhadap commit sebelumnya.
3. `python -m unittest -v` harus lulus; tambah uji untuk perilaku baru di `tests/`.
4. Jalankan aplikasi, cek halaman yang diubah di mode terang & gelap, lebar 1366 dan 390 (tanpa scroll horizontal).
5. Commit ke `main` dengan pesan Bahasa Indonesia, lalu push.
