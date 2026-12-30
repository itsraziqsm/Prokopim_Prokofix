# Perekam video Panduan (alat PENGEMBANGAN)

Membuat video singkat untuk halaman **Panduan**. Bukan bagian aplikasi — **jangan dipasang di server**
(punya `package.json` sendiri; aplikasi tidak pernah memakai Playwright saat berjalan).

Cara kerja: `rekam.sh` menjalankan aplikasi dengan instance SEMENTARA berisi data FIKTIF (akun demo),
lalu Playwright menggerakkan kursor tiruan yang halus dan menyimpan `.webm` di `keluar/`. Lalu `jadikan.sh`
mengubahnya menjadi MP4 kecil + poster JPG di `app/static/panduan/umum/`.

## Pakai
```bash
cd alat_dev/panduan
npm install            # sekali (hanya untuk merekam; tidak pernah di server)
./rekam.sh             # hasil .webm di keluar/
./jadikan.sh           # kompres ke app/static/panduan/umum/*.mp4 + *.jpg
```
Butuh `ffmpeg` dan Chromium Playwright. Semua data di video fiktif — tidak pernah memuat data asli.
Rekam ulang bila tampilan berubah; hasil MP4-lah yang di-commit (dipakai halaman Panduan), bukan `.webm`.
