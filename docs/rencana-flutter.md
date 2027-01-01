# Rencana aplikasi ponsel (Flutter)

Status: **rancangan, menunggu persetujuan pengguna** (ditulis 2027-01-01). Belum ada kode aplikasi.
Acuan API: `docs/openapi.json`. Latar belakang backend: `docs/rencana-go.md`, "Hasil Tahap 5".

## Keputusan yang ditunggu
| # | Pertanyaan | Saran | Alasan singkat |
|---|---|---|---|
| 1 | Android saja, atau iPhone juga? | **Android dulu** | iPhone perlu komputer Mac dan akun Apple Developer berbayar; tidak bisa dibuat atau diuji dari sini |
| 2 | Folder di repo ini, atau repo terpisah? | **Folder `ponsel/` di repo ini** | Aplikasi, kontrak API, dan server uji berubah bersama dalam satu commit |
| 3 | APK langsung, atau Play Store? | **APK langsung** | Pemakainya sedikit dan tertutup; lihat "Cara membagikan" |
| 4 | Fitur lain yang wajib di versi pertama? | **Tidak ada** | Kelima fitur cukup untuk mencari dan mengambil berkas dari ponsel |
| 5 | Mengetuk hasil Cari membuka apa? | **Halamannya di browser** | API hanya memberi alamat website, bukan berkasnya; lihat "Batas API" |

## Cakupan versi pertama
1. Masuk dan keluar.
2. Beranda: sapaan dan daftar alat milik akun itu. Mengetuk alat yang punya berkas membuka Arsip yang sudah tersaring; alat lain membuka halamannya di browser.
3. Arsip: saring alat dan bulan, cari, muat halaman berikutnya (50 berkas per halaman).
4. Cari di semua data: 5 teratas per kelompok, lalu "lihat semua" per kelompok (20 per halaman).
5. Unduh, lalu buka atau bagikan Word, Excel, dan PDF.

Tidak termasuk: membuat dokumen, mengisi formulir, notifikasi, dan membaca arsip tanpa internet.

### Batas API yang terasa di aplikasi
Semuanya bisa diterima untuk versi pertama. Mengubah API perlu persetujuan pengguna.
- **Hasil Cari tidak membawa berkas**, hanya alamat website. Browser meminta masuk sendiri, terpisah dari aplikasi.
- **Tidak ada daftar bulan yang berisi.** Bulan dipilih bebas, jadi bisa kosong.
- **Kata sandi hanya bisa diganti di website.** Akun bersandi sementara melihat pesan dari server dan tombol ke website.

## Hasil pemeriksaan lingkungan (2027-01-01)
Dicoba sungguhan di folder sementara, di luar repo.

| Yang diperiksa | Hasil |
|---|---|
| Flutter 3.50.4 (Dart 3.14.4) | Terpasang, uji contoh lulus |
| Android SDK 36, NDK 28.2 | Terpasang, setelah `dl.google.com` diizinkan di pengaturan lingkungan |
| Membuat APK rilis | Berhasil: aplikasi kosong + penyimpanan aman, 15 MB (ponsel 64-bit), ditandatangani kunci uji |
| Memakai API dari Dart | Berhasil ke `bin/prokopim` lokal berisi data fiktif: masuk, saya, arsip, cari, unduh Word dan PDF |
| Emulator Android | **Tidak tersedia**: lingkungan ini tidak punya KVM, tanpanya emulator terlalu lambat |
| iPhone | **Tidak bisa**: perlu macOS dan Xcode |

- Perangkat pembangun memakan ±7 GB dan hilang saat sesi cloud berakhir. Pemasangannya dijadikan skrip lingkungan di Tahap 0.
- Maven Central sempat membatasi unduhan (galat 429). Selesai dengan membatasi unduhan serentak dan mengulang.

## Paket
Prinsip: pakai bawaan Flutter dan Dart dulu. Hanya **satu** paket dari luar.

| Kebutuhan | Dipakai | Alasan |
|---|---|---|
| Menyimpan token | **`flutter_secure_storage`** 11.2.0 | Tidak ada bawaannya. Mengunci data dengan Android Keystore; menulis enkripsi sendiri lebih berisiko |
| Teks bawaan berbahasa Indonesia | `flutter_localizations` | Bagian dari Flutter SDK (menarik `intl` untuk tanggal) |
| Permintaan ke server | `HttpClient` bawaan Dart | Cukup untuk JSON, unduhan berprogres, dan batas waktu |
| Keadaan halaman | `ChangeNotifier` bawaan | Aplikasinya kecil |
| Buka, bagikan, buka browser, nama ponsel, folder sementara | Kode Kotlin sendiri, ±100 baris | Menggantikan lima paket: `open_filex`, `share_plus`, `url_launcher`, `device_info_plus`, `path_provider` |

`open_filex` juga meminta izin membaca foto, video, dan audio, padahal aplikasi ini tidak memerlukannya. Aplikasi hanya akan meminta izin **internet**.
Konsekuensinya: bila iPhone menyusul, kode Kotlin itu perlu padanan Swift, atau diganti paket di atas.

## Struktur folder
```
ponsel/
  pubspec.yaml            versi aplikasi dan paket
  lib/
    main.dart             titik mulai
    aplikasi.dart         tema, bahasa, memilih halaman Masuk atau isi
    tema.dart             warna dari app/static/src/input.css, terang dan gelap
    api/
      klien.dart          kirim permintaan, batas waktu, galat, penyegaran SATU kali
      sesi.dart           menyimpan dan mengganti token
      model.dart          Akun, Alat, Berkas, Temuan (ditulis tangan dari openapi.json)
    berkas/unduhan.dart   unduh ke folder sementara, buka, bagikan, bersihkan
    halaman/              masuk, beranda, arsip, cari, akun
    komponen/             baris berkas, keadaan kosong, pesan galat
  android/                termasuk kode Kotlin di atas
  test/                   uji cepat dan gambar acuan tampilan
  uji_server/             uji terhadap bin/prokopim sungguhan dengan data fiktif
```
- Model ditulis tangan: hanya ±10 bentuk, dan pembuat kode otomatis menambah paket. Uji mencocokkannya dengan `docs/openapi.json`.
- Navigasi bawah: Beranda, Arsip, Cari, Akun. Halaman Akun berisi nama, peran, nama perangkat, versi aplikasi, dan Keluar.

## Aturan token
1. Token akses dan penyegar disimpan sebagai **satu** nilai di penyimpanan aman, jadi tidak pernah tersimpan separuh.
2. Penyegaran memakai satu antrean. Permintaan lain yang mendapat 401 menunggu hasilnya, lalu mengulang sekali.
3. Permintaan yang gagal dengan token yang sudah diganti cukup diulang dengan token terbaru, tanpa menyegarkan lagi.
4. Pasangan baru disimpan **sebelum** dipakai.
5. Jaringan putus saat menyegarkan: diulang dengan token yang sama dalam batas satu menit yang diizinkan server.
6. Hanya 401 berbentuk galat API yang mengeluarkan pengguna. Galat 5xx, halaman galat Cloudflare, atau tanpa sinyal **tidak** menghapus token.
7. Keluar: kabari server, lalu hapus token dan semua unduhan. Tanpa sinyal, token di ponsel tetap dihapus dan pengguna diberi tahu cara mencabut perangkatnya di website.
8. Token dan sandi tidak pernah dicatat. Cadangan otomatis Android dimatikan. Tidak ada pelacak atau pelapor galat pihak ketiga.

## Alamat server
- Versi rilis: tetap `https://prokofix.warkophajisobirin.fun`, HTTPS saja, tidak bisa diubah.
- Versi uji: ada isian alamat di halaman Masuk. HTTP hanya boleh ke `127.0.0.1`.
- Versi uji memakai id dan nama aplikasi berbeda, jadi bisa terpasang berdampingan dengan versi rilis.

## Tahapan
Satu tahap selesai dan dilaporkan dulu, baru lanjut. Semua uji memakai data fiktif di server lokal.

| Tahap | Isi | Selesai bila |
|---|---|---|
| 0. Persiapan | Folder `ponsel/`, tema, ikon, skrip pemasangan lingkungan, catatan di `CLAUDE.md` | APK uji terbentuk; tampilan terang dan gelap tergambar |
| 1. Sambungan | Klien API, token, galat, uji terhadap server | Semua aturan token punya uji, termasuk 10 permintaan 401 serentak = satu penyegaran |
| 2. Masuk & Beranda | Masuk, keluar, sapaan, daftar alat, halaman Akun | Sandi salah, akun nonaktif, sandi sementara, dan percobaan terlalu sering tampil dengan benar |
| 3. Arsip & berkas | Saring, cari, halaman berikutnya, unduh, buka, bagikan | **Pengguna mencoba di ponsel sungguhan** |
| 4. Cari | Hasil per kelompok, lihat semua, buka di browser | Hasil sama dengan website untuk akun yang sama |
| 5. Rilis | Kunci penanda tangan, versi 1.0.0, panduan memasang | APK bertanda tangan terpasang dan tersambung ke website asli |

## Cara menguji
| Cara | Yang dibuktikan | Di mana |
|---|---|---|
| `flutter analyze`, `flutter test` | Logika token, pembacaan jawaban, perilaku halaman | Sini |
| Gambar acuan halaman | Tampilan terang/gelap, layar kecil, huruf besar | Sini; gambarnya dikirim ke pengguna |
| `uji_server/` | Aplikasi dan API sungguhan benar-benar cocok | Sini, dengan data uji dari `tests/` |
| APK di ponsel | Keystore, buka di Word/WPS, bagikan ke WhatsApp, jaringan seluler | **Hanya oleh pengguna** |

Mencoba di ponsel terhadap server lokal: nyalakan `python run.py 8000` di komputer, sambungkan ponsel lewat USB, lalu jalankan perintah ini
(perlu Android platform-tools dan USB debugging) dan isi alamat `http://127.0.0.1:8000`:
```bash
adb reverse tcp:8000 tcp:8000
```

## Cara membagikan
| | APK langsung | Play Store |
|---|---|---|
| Biaya | Gratis, atau $25 bila kelak perlu akun penuh | Akun pengembang berbayar |
| Sebelum bisa dipakai | Kirim berkasnya, izinkan pemasangan | Akun pribadi baru: uji tertutup 12 orang selama 14 hari berturut-turut |
| Pembaruan | Dikirim dan dipasang manual | Otomatis |
| Peninjauan | Tidak ada | Ada; aplikasi berlogin umumnya perlu akun contoh untuk peninjau di website asli |

**Aturan verifikasi pengembang Android.** Sejak 30 September 2026 Indonesia termasuk wilayah pertama, tetapi baru untuk pemasangan dari toko
aplikasi peserta. Menurut tanya jawab Google, APK yang dipasang langsung belum terkena. Perluasan ke semua aplikasi dijadwalkan "2027" tanpa tanggal pasti,
dan satu halaman Google lain menulisnya lebih ketat, jadi perlu dicek ulang di Tahap 5.
- Jalan keluar yang murah: **akun distribusi terbatas** dari Google. Gratis, tanpa KTP, sampai 50 perangkat yang didaftarkan. Google menujukannya untuk pelajar dan
  penghobi tanpa tujuan komersial, jadi kelayakan untuk pemakaian kantor perlu dipastikan saat mendaftar.
- Lebih dari 50 perangkat: akun penuh $25 dengan kartu identitas dan bukti alamat; atas nama instansi juga perlu nomor D-U-N-S.

Sumber (dibaca 2027-01-01): [verifikasi pengembang](https://developer.android.com/developer-verification),
[tanya jawab](https://developer.android.com/developer-verification/guides/faq),
[distribusi terbatas](https://developer.android.com/developer-verification/guides/limited-distribution),
[syarat uji tertutup Play](https://support.google.com/googleplay/android-developer/answer/14151465).

### Kunci penanda tangan
Dibuat dan disimpan pengguna di luar repo, minimal dua salinan. **Bila hilang, aplikasi tidak bisa diperbarui** tanpa dihapus dan dipasang ulang.
Repo ini publik, jadi `.gitignore` menolak berkas kunci dan `key.properties`. Cara membuat APK rilis tanpa menyerahkan kunci ke sesi cloud ditetapkan di Tahap 5.

## Risiko
| Risiko | Penanganan |
|---|---|
| Belum bisa dicoba di ponsel dari sini | Percobaan oleh pengguna di Tahap 3, sebelum fitur berikutnya |
| Sinyal hilang lebih dari satu menit tepat saat token diganti: perangkat dikeluarkan dan harus masuk ulang | Diulang cepat (aturan token 5). Jarang, tidak merusak data. Bila sering terjadi, batas satu menit di server perlu dibahas |
| Cloudflare Access atau pelindung bot memblokir aplikasi | Diperiksa di Tahap 5. Bila Access dipasang, `/api/v1` perlu dikecualikan |
| Ponsel tidak punya aplikasi pembuka Word/Excel | Pesan yang jelas; tombol Bagikan tetap berfungsi |
| Dokumen tertinggal di ponsel | Disimpan di folder sementara milik aplikasi, dihapus setelah 24 jam dan saat keluar. Salinan yang dibagikan di luar kendali aplikasi |
| Aturan Android 2027 berubah | Dicek ulang sebelum rilis |
| Versi uji dari sesi berbeda memakai kunci uji berbeda | Hapus versi uji lama sebelum memasang yang baru |

## Menjaga rencana ini
Berkas ini acuan tunggal untuk aplikasi ponsel. Backend dan API tidak diubah tanpa persetujuan pengguna; bila berubah, `docs/openapi.json` dan `tests/test_api.py`
ikut diubah. Tidak digabung ke `Deploy` kecuali diminta. Branch `main-python` dan `claude/happy-pascal-l5d8dh` tidak disentuh.

### Catatan kemajuan
| Tanggal | Catatan |
|---|---|
| 2027-01-01 | Lingkungan diperiksa, rancangan ditulis; menunggu lima keputusan di atas |
