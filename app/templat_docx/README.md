# Templat Word

Taruh berkas templat berita di sini dengan nama **`berita.docx`**
(asal: "13 Oktober Wali - Zoom Meeting.docx").

Arsip Lembur memakai berkas ini untuk ukuran halaman F4, margin, serta gaya **Title** dan **Normal**.
Isi dan gambar contohnya dibuang otomatis saat ekspor.

Selama `berita.docx` belum ada, aplikasi memakai **templat sementara** yang dibuat terprogram
(`app/modul/arsip_liputan/ekspor.py`, fungsi `templat_sementara`) dengan spesifikasi yang sama,
dan setiap ekspor tercatat di Log dengan keterangan "templat sementara".

## spt.docx (Buat SPT)

Templat SPT berpenanda, dibuat dari dokumen SPT asli kantor dengan:

```bash
python -m app.modul.buat_spt.templat "contoh SPT.docx"
```

Kop (logo, kotak teks, garis) di paragraf pertama, ukuran halaman F4 21 x 33 cm (semua dokumen Lembur F4), dan margin diambil apa adanya dari
contoh. Penanda yang diisi aplikasi: `{nomor}` `{sebutan}` `{tahun}` `{hari_tanggal}` `{jam}` `{kegiatan}` `{di_tempat}`
`{tanggal_penetapan}` `{ttd_jabatan}` `{ttd_nama}` `{ttd_pangkat}` `{ttd_nip}`, dan satu baris tabel contoh
`{no}` `{nama}` / `NIP {nip}` `{jabatan}` `{uraian}` yang digandakan per petugas. Templat boleh diedit di Word
(penanda yang terpecah format tetap terbaca); paragraf berisi `{ttd_pangkat}`, `{ttd_nip}`, atau `{nip}` dibuang
bila nilainya kosong.

## boarding_pass.docx (Protokol › Penggantian Boarding Pass)

Templat surat pengganti boarding pass, dibuat dari surat asli kantor (versi F4 atau A4; ukuran kertas dipilih di
aplikasi) dengan:

```bash
python -m app.modul.protokol.boarding_pass.templat "Surat_Pengganti_Boarding_Pass_F4.docx"
```

Yang diisi aplikasi: `{nomor}`, `{tanggal_surat}`, `{kepada}` (tujuan surat), `{maskapai}` (di kalimat
"menggunakan Maskapai {maskapai}, dengan rincian"), dan satu baris tabel `{no}`
`{nama_pejabat}` `{tanggal_terbang}` `{rute}` `{kelas}` `{tiket}` yang digandakan per penerbangan. Kop, perihal, kalimat,
dan penandatangan tetap seperti contoh; ubah langsung di templat bila pejabatnya berganti (blok tanda tangan berada di
tabel tanpa garis agar tidak terpisah antarhalaman).
