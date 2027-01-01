# Pembanding dua server

Alat pengembangan untuk pemindahan bertahap ke Go (`docs/rencana-go.md`): memastikan server baru menjawab **sama persis** dengan Python.
Tidak dipakai aplikasi dan tidak dipasang di server. Semua data fiktif, di folder sementara.

```bash
python alat_dev/pembanding/banding.py
```
Tanpa pilihan = Python dibandingkan dengan dirinya sendiri; hasilnya harus `SAMA` (±15 detik, ±1.300 permintaan).

```bash
python alat_dev/pembanding/banding.py --b "bin/prokopim -instance {instance} -port {port}"
```
Membandingkan Go di depan Python (bangun dulu: `npm run build:inti`). Awali dengan `SUPERAPP_SERVER=1` untuk memeriksa mode server (fitur beta mati).

Yang dibandingkan: kode status, header penting, sifat cookie, dan isi, untuk 4 akun berbeda hak + tanpa masuk. Setiap akun juga membuka
alamat yang hanya ditemukan akun lain, jadi kebocoran hak akses ikut tertangkap.

`alir.py` menjalankan alur kerja sungguhan di kedua sisi: simpan, unggah foto dengan progres, Word, unduh, cetak, gabung PDF, pekerjaan latar,
unggahan 188 MB, dan unggahan yang melebihi batas. Perlu LibreOffice; lewati dengan `--tanpa-alir`.
