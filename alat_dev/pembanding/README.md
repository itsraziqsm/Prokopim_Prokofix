# Pembanding dua server

Alat pengembangan: memastikan perubahan di `inti/` tidak mengubah jawaban aplikasi, dengan membandingkan versi baru dan versi lama.
Tidak dipakai aplikasi dan tidak dipasang di server. Semua data fiktif, di folder sementara. Bangun dulu: `npm run build:inti`.

```bash
python alat_dev/pembanding/banding.py
```
Tanpa pilihan = versi ini dibandingkan dengan dirinya sendiri; hasilnya harus `SAMA`.

Membandingkan dengan commit lain: siapkan salinannya di luar folder proyek dan bangun di sana, lalu tunjuk lewat `--a`.

```bash
python alat_dev/pembanding/banding.py --a "/jalur/salinan/bin/prokopim -instance {instance} -port {port}"
```
Awali dengan `SUPERAPP_SERVER=1` untuk memeriksa mode server (fitur beta mati).

Yang dibandingkan: kode status, header penting, sifat cookie, dan isi, untuk 4 akun berbeda hak + tanpa masuk. Setiap akun juga membuka
alamat yang hanya ditemukan akun lain, jadi kebocoran hak akses ikut tertangkap.

`alir.py` menjalankan alur kerja sungguhan di kedua sisi: simpan, unggah foto dengan progres, Word, unduh, cetak, gabung PDF, pekerjaan latar,
unggahan 188 MB, dan unggahan yang melebihi batas. Perlu LibreOffice; lewati dengan `--tanpa-alir`.
