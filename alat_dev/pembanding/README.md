# Pembanding dua server

Alat pengembangan untuk pemindahan bertahap ke Go (`docs/rencana-go.md`): memastikan server baru menjawab **sama persis** dengan Python.
Tidak dipakai aplikasi dan tidak dipasang di server. Semua data fiktif, di folder sementara.

```bash
python alat_dev/pembanding/banding.py
```
Tanpa pilihan = Python dibandingkan dengan dirinya sendiri; hasilnya harus `SAMA` (±10 detik, ±1.300 permintaan).

```bash
python alat_dev/pembanding/banding.py --b "inti/prokopim --instance {instance} --port {port}"
```
Membandingkan server lain. Awali dengan `SUPERAPP_SERVER=1` untuk memeriksa mode server (fitur beta mati).

Yang dibandingkan: kode status, header penting, sifat cookie, dan isi, untuk 4 akun berbeda hak + tanpa masuk. Setiap akun juga membuka
alamat yang hanya ditemukan akun lain, jadi kebocoran hak akses ikut tertangkap.

Belum tercakup: unggahan, unduhan besar, progres tombol, cetak, dan formulir yang berhasil disimpan. Ditambahkan di tahap yang memindahkannya.
