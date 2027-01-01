"""Alur kerja sungguhan untuk pembanding: simpan, unggah, progres tombol, ekspor Word, unduh, cetak, gabung PDF, pekerjaan latar,
unggahan 190 MB, dan unggahan yang melebihi batas. Dijalankan di KEDUA server; setiap jawaban dibandingkan."""
import io
import random
import re
import secrets
import socket
import sqlite3
import threading
import time
import uuid

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject


def multipart(isian, berkas=()):
    """(badan, content-type). berkas = [(nama isian, nama berkas, isi)]."""
    batas = uuid.uuid4().hex
    b = io.BytesIO()
    for k, v in isian.items():
        b.write(f'--{batas}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, nama, isi in berkas:
        b.write(f'--{batas}\r\nContent-Disposition: form-data; name="{k}"; filename="{nama}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n".encode())
        b.write(isi)
        b.write(b"\r\n")
    b.write(f"--{batas}--\r\n".encode())
    return b.getvalue(), f"multipart/form-data; boundary={batas}"


def pdf(halaman=2, ukuran=0):
    w = PdfWriter()
    for _ in range(halaman):
        h = w.add_blank_page(300, 400)
    if ukuran:                                      # isi acak = tidak bisa dikecilkan, seperti hasil pindaian
        s = DecodedStreamObject()
        s.set_data(b"%" + secrets.token_bytes(ukuran).replace(b"\n", b"n").replace(b"\r", b"r"))
        h[NameObject("/Contents")] = w._add_object(s)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def foto(warna):
    from PIL import Image
    b = io.BytesIO()
    Image.effect_noise((2600, 1800), 60).convert("RGB").resize((2600, 1800)).save(b, "JPEG", quality=92)
    Image.new("RGB", (1500, 1000), warna).save(b2 := io.BytesIO(), "JPEG")
    return b.getvalue(), b2.getvalue()


def jalankan(p, pasang, siapa="dokpimuji"):
    """p = Pembanding, pasang = dua Peramban yang sudah masuk."""
    def wajib(jawaban, status):
        """Alur harus benar-benar berhasil: dua sisi yang sama-sama gagal bukan "sama"."""
        if jawaban[0].status != status:
            raise SystemExit(f"Alur pembanding terputus: {jawaban[0].status}, seharusnya {status}: {jawaban[0].teks[:300]}")
        return jawaban

    def ambil(url, status=200, **kepala):
        return wajib(p.minta(siapa, pasang, "GET", url, kepala=kepala), status)

    def token(url):
        return [re.search(r'name="csrf_token" value="([^"]+)"', j.teks)[1] for j in ambil(url)]

    def kirim(url, t, isian=None, berkas=(), status=302, **kepala):
        """url boleh satu untuk keduanya atau sepasang (alamat bertoken acak)."""
        badan = [multipart({"csrf_token": x, **(isian or {})}, berkas) for x in t]
        return wajib(p.minta(siapa, pasang, "POST", url, badan, kepala), status)

    def lokasi(jawaban):
        return [j.header.get("location", "/tanpa-lokasi").split("#")[0] for j in jawaban]

    # Lembur: simpan -> galat isian -> foto lewat XHR berprogres -> Word -> unduh -> cetak (PDF)
    t = token("/liputan/baru")
    isian = {"tanggal": "2026-12-20", "tokoh": "Wali", "kegiatan": "Uji alir “berkutip” & é", "judul": "Judul alir",
             "isi": "Paragraf satu.\nParagraf dua.", "pakai_spt": "tidak", "foto_per_lembar": "3", "status": "final"}
    kirim("/liputan/baru", t, {**isian, "judul": ""}, status=400)
    kegiatan = lokasi(kirim("/liputan/baru", t, isian))[0]
    besar, kecil = foto((200, 60, 60))
    kode = secrets.token_urlsafe(18)
    berkas_foto = [("foto", "besar.jpg", besar), ("foto", "kecil.jpg", kecil), ("foto", "bukan.jpg", b"bukan foto")]
    terlihat = ([], [])

    def tanya(i):                                   # seperti app.js: progres ditanyakan SELAMA unggahan berjalan
        teman = pasang[i].kembar()
        while not selesai.is_set():
            terlihat[i].append(re.findall(r'"persen": *([\d.]+|null)', teman.minta("GET", f"/progres/{kode}").teks)[0])
            time.sleep(0.03)

    selesai = threading.Event()
    utas = [threading.Thread(target=tanya, args=(i,)) for i in (0, 1)]
    for u in utas:
        u.start()
    kirim(f"{kegiatan}/foto", t, {}, berkas_foto, status=200, **{"X-Progres": kode})
    selesai.set()
    for u in utas:
        u.join()
    for i, nama in enumerate("AB"):
        if not any(x not in ("null", "100.0") for x in terlihat[i]):
            p.beda.append((siapa, "GET", "/progres", [f"server {nama}: persen tidak pernah bergerak selama unggahan: {terlihat[i]}"]))
    lanjut = f"/progres/{kode}/lanjut"
    ambil(lanjut, 302)
    ambil(lanjut, 404)                              # sekali pakai
    ambil(kegiatan)
    kirim(f"{kegiatan}/ekspor", t, isian)
    ambil(f"{kegiatan}/unduh")
    ambil(f"{kegiatan}/paket")
    alamat = [re.search(r'"url": *"([^"]+)"', x.teks)[1] for x in kirim(f"{kegiatan}/cetak", t, isian, status=200)]
    ambil(alamat)
    ambil(alamat, 206, Range="bytes=0-99")
    wajib(p.minta("(tanpa masuk)", p.pasangan(), "GET", alamat), 302)

    # Gabungkan PDF: unggah, galat rentang, gabung, unduh, cetak
    t = token("/utilitas/gabung")
    sesi = lokasi(kirim("/utilitas/gabung/unggah", t, {}, [("berkas", "satu.pdf", pdf(2)), ("berkas", "dua.pdf", pdf(3)),
                                                           ("berkas", "salah.pdf", b"bukan pdf")]))
    ambil(sesi)
    hasil = lokasi(kirim([f"{s}/gabung" for s in sesi], t, {"nama_hasil": "Gabungan uji"}))[0]
    ambil(hasil)
    ambil(f"{hasil}/unduh")
    kirim(f"{hasil}/cetak", t, status=200)

    # Pekerjaan di thread latar yang progresnya ditanyakan
    t = token("/utilitas/perkecil")
    sesi = lokasi(kirim("/utilitas/perkecil/unggah", t, {"mode": "tingkat", "tingkat": "sedang"}, [("berkas", "foto.jpg", besar)]))
    for i in (0, 1):
        for _ in range(200):
            if '"selesai":true' in pasang[i].minta("GET", f"{sesi[i]}/status").teks.replace(" ", ""):
                break
            time.sleep(0.05)
    ambil([f"{s}/status" for s in sesi])
    ambil(sesi)
    ambil([f"{s}/zip" for s in sesi])

    # Unggahan besar yang sah: 4 x 47 MB, lalu yang melebihi batas 200 MB
    t = token("/utilitas/gabung")
    lembar = pdf(1, 47 * 1024 * 1024)
    berkas = [("berkas", f"besar{n}.pdf", lembar) for n in range(4)]
    mulai = [len(x.lama) for x in pasang]
    sesi = lokasi(kirim("/utilitas/gabung/unggah", t, {}, berkas))
    p.catatan.append("unggah 188 MB: " + ", ".join(f"{n} {x.lama[m] / 1000:.1f} dtk" for n, x, m in zip("AB", pasang, mulai)))
    hasil = lokasi(kirim([f"{s}/gabung" for s in sesi], t, {"nama_hasil": "Besar"}))[0]
    ambil(f"{hasil}/unduh")
    jawab = [_terlalu_besar(x) for x in pasang]
    p.catatan.append(f"unggahan 260 MB ditolak: A {jawab[0]}, B {jawab[1]}")
    p.jumlah += 1
    if jawab[0] != jawab[1]:
        p.beda.append((siapa, "POST", "/utilitas/gabung/unggah (260 MB)", [f"{jawab[0]} -> {jawab[1]}"]))


def sematan(p, pasang, siapa):
    """Tombol pin di halaman Alat & Beranda, termasuk alamat kembali yang berbahaya."""
    for modul, aksi, kembali in (("buat_spt", "lepas", "/?fokus=pin-sematan-buat_spt"), ("buat_spt", "sematkan", "/alat?fokus=pin-x#data"),
                                 ("gabung_dokumen", "sematkan", "//contoh.test"), ("gabung_dokumen", "sematkan", "/\\contoh.test"),
                                 ("gabung_dokumen", "x", "https://contoh.test"), ("jadwal_kegiatan", "sematkan", "/.//contoh.test"),
                                 ("berita", "sematkan", "/alat"), ("tidak-ada", "sematkan", "/alat"), ("", "", ""), ("presensi_mandiri", "sematkan", None)):
        token = [re.search(r'name="csrf_token" value="([^"]+)"', x.minta("GET", "/alat" if siapa != "kosonguji" else "/akun").teks)[1] for x in pasang]
        isi = {"modul": modul, "aksi": aksi, **({"kembali": kembali} if kembali is not None else {})}
        p.minta(siapa, pasang, "POST", "/alat/sematkan", [{"csrf_token": t, **isi} for t in token])
        for url in ("/alat", "/"):                          # notifikasi, urutan favorit, sidebar
            p.minta(siapa, pasang, "GET", url)


def akun(p, sandi):
    """Login & keamanan: sandi sementara, ganti sandi, keluar, cookie lama, akun nonaktif. Status tiap langkah dipastikan."""
    siapa = "(akun baru)"

    def langkah(pasang, metode, url, status, isian=None, halaman=None, tujuan=None):
        badan = (None, None)
        if metode == "POST":
            sumber = [x.minta("GET", halaman or url) for x in pasang]
            badan = [{"csrf_token": re.search(r'name="csrf_token" value="([^"]+)"', j.teks)[1], **isian} for j in sumber]
        a, _ = j = p.minta(siapa, pasang, metode, url, badan)
        if a.status != status or (tujuan and a.header.get("location") != tujuan):
            raise SystemExit(f"Alur akun terputus di {metode} {url}: {a.status} {a.header.get('location')}, seharusnya {status} {tujuan}")
        return j

    def masuk(nama, kata, status=302, **lain):
        pasang = p.pasangan()
        langkah(pasang, "POST", "/masuk", status, {"nama_pengguna": nama, "sandi": kata, **lain})
        return pasang

    admin, kelola = p.masuk("adminuji"), "/pengaturan/pengguna"
    sementara, baru = "sementara-Uji-1", "sandi-baru-Uji-2 é"
    langkah(admin, "POST", kelola, 302, {"nama_lengkap": "Akun <Baru> & 'Uji'", "nama_pengguna": "baru.uji", "peran": "dokpim", "sandi": sementara,
                                         "konfirmasi": sementara, "fitur": "arsip_liputan"})
    uid = re.search(r'name="nama_(\d+)"[^>]*value="Akun &lt;Baru', admin[0].minta("GET", kelola).teks)[1]
    satu = masuk("BARU.UJI", sementara, next="/liputan?hal=1", ingat="1")
    for url in ("/", "/alat", "/liputan", "/akun/foto/posisi"):                 # semua dialihkan sampai sandinya diganti
        langkah(satu, "GET", url, 302, tujuan="/akun")
    langkah(satu, "GET", "/akun", 200)
    for isian in ({}, {"sandi_lama": "salah", "sandi_baru": "pendek"}, {"sandi_lama": sementara, "sandi_baru": sementara, "konfirmasi": sementara},
                  {"sandi_lama": sementara, "sandi_baru": "password123", "konfirmasi": "password123"},
                  {"sandi_lama": sementara, "sandi_baru": "Baru.Uji", "konfirmasi": "Baru.Uji"},
                  {"sandi_lama": sementara, "sandi_baru": baru, "konfirmasi": "beda"}):
        langkah(satu, "POST", "/akun", 400, isian)
    langkah(satu, "POST", "/akun", 302, {"sandi_lama": sementara, "sandi_baru": baru, "konfirmasi": baru}, tujuan="/")
    langkah(satu, "GET", "/", 200)
    masuk("baru.uji", sementara, 401)
    dua = masuk("baru.uji", baru, next="/.//contoh.test")
    langkah(dua, "GET", "/liputan", 200)
    langkah(dua, "GET", "/buat-spt", 403)
    langkah(dua, "GET", kelola, 403)
    langkah(dua, "GET", "/cadangan", 403)
    langkah(dua, "POST", "/pengaturan/tokoh", 403, {"nama": "X"}, halaman="/akun")
    langkah(dua, "POST", "/akun", 302, {"sandi_lama": baru, "sandi_baru": baru + "3", "konfirmasi": baru + "3"}, tujuan="/akun")
    langkah(satu, "GET", "/alat", 302, tujuan="/masuk?next=/alat")              # sesi di perangkat lain berakhir
    lama = [x.kembar() for x in dua]
    langkah(dua, "POST", "/keluar", 302, {}, halaman="/akun", tujuan="/masuk")
    langkah(dua, "GET", "/masuk", 200)
    langkah(lama, "GET", "/alat?x=a b&y=é".replace(" ", "%20").replace("é", "%C3%A9"), 302)     # cookie sebelum keluar tidak berlaku
    tiga = masuk("baru.uji", baru + "3")
    langkah(admin, "POST", f"{kelola}/{uid}", 302, {"aksi": "nonaktif"}, halaman=kelola)
    langkah(tiga, "GET", "/alat", 302)
    langkah(tiga, "GET", "/masuk", 200)
    masuk("baru.uji", baru + "3", 403)
    langkah(p.masuk("kosonguji"), "GET", "/log", 200)                           # catatan percobaan masuk ikut dibandingkan
    masuk("tidak.ada", "x" * 300, 401)
    langkah(p.pasangan(), "POST", "/masuk", 302, {"nama_pengguna": "kosonguji", "sandi": sandi, "next": "/log?hal=1#log-1"}, tujuan="/log?hal=1#log-1")
    multi = p.pasangan()                                                        # formulir multipart juga diterima
    t = [re.search(r'name="csrf_token" value="([^"]+)"', x.minta("GET", "/masuk").teks)[1] for x in multi]
    p.minta(siapa, multi, "POST", "/masuk", [multipart({"csrf_token": x, "nama_pengguna": "kosonguji", "sandi": sandi}) for x in t])


TABEL_ATUR = ("pengaturan", "sumber_cari", "tokoh", "spt_petugas", "spt_penandatangan", "pegawai_os", "pengguna", "akses_fitur", "akses_tambahan",
              "log_proses", "liputan")
TEKS_ATUR = ["", " ", "BUDI SANTOSO, S.KOM", "budi santoso", "Budi  Santoso", "Dr. ANI, M.Si", "wali", "Wali.", "Wal i", "Sekdaa", "<b>\"x\"</b> & 'y'", "a\tb\u00a0c", "x" * 320,
             "ÉCOLE İZMİR ß", "Kepala Bagian\r\nProtokol\n\n dan  Pimpinan ", "{{ 7*7 }}", "٣", "\u2028baris", "pj. H. ANDI br. TARIGAN, SE, m.m", "'; DROP TABLE tokoh; --", "Petugas Contoh 2"]
URL_ATUR = ["https://contoh.test/?q={kata_kunci}", "http://contoh.test/{tokoh}+{x}", "ftp://x", "https://", "https://a b", "https://contoh.test/{", "HTTPS://Contoh.test/{tanggal_dmy}", " https://x?q= ", "javascript:alert(1)"]


def _isi_tabel(folder):
    """Isi tabel yang diubah halaman Pengaturan. Hash, token acak, dan detik disamakan; yang lain harus sama persis."""
    with sqlite3.connect(folder / "superapp.db") as db:
        db.row_factory = sqlite3.Row
        hasil = {}
        for tabel in TABEL_ATUR:
            hasil[tabel] = [{k: "*" if k in ("sandi_hash", "sesi_token") and b[k] else re.sub(r"^(\d{4}-\d\d-\d\d \d\d:\d\d):\d\d$", r"\1", b[k])
                             if isinstance(b[k], str) else b[k] for k in b.keys()} for b in db.execute(f"SELECT * FROM {tabel} ORDER BY rowid")]
    db.close()
    return hasil


def atur(p, folder, server=False, acak=260):
    """Semua formulir Pengaturan & Pengguna: yang wajar, yang salah, dan isian acak. Jawaban DAN isi database harus sama."""
    halaman = {n: f"/pengaturan/{n}" for n in ("arsip-lembur", "cari-berita", "tokoh", "petugas", "penandatangan", "pegawai-os", "pengguna")}
    halaman["sumber-cari"] = halaman["cari-berita"]
    akun_, kode = {n: p.masuk(n) for n in ("adminuji", "dokpimuji")}, {}
    for n, pasang in akun_.items():
        kode[n] = [re.search(r'name="csrf_token" value="([^"]+)"', x.minta("GET", "/akun").teks)[1] for x in pasang]
    hitung, r = {}, random.Random(20270102)

    def kirim(alamat, siapa="adminuji", status=None, **isian):
        """isian bernilai daftar = isian berulang. Kiriman 302 diikuti membuka halamannya (notifikasi dan isinya ikut dibandingkan)."""
        baris = [(k, v) for k, n in isian.items() for v in (n if isinstance(n, list) else [n])]
        a, _ = p.minta(siapa, akun_[siapa], "POST", f"/pengaturan/{alamat}", [[("csrf_token", t), *baris] for t in kode[siapa]])
        if status and a.status != status and not (server and "pegawai-os" in alamat):
            raise SystemExit(f"Alur pengaturan terputus di {alamat} {isian}: {a.status}, seharusnya {status}: {a.teks[-900:]}")
        hitung[a.status] = hitung.get(a.status, 0) + 1
        if a.status == 302:
            p.minta(siapa, akun_[siapa], "GET", a.header["location"])
        satu, dua = (_isi_tabel(f) for f in folder)
        for tabel in TABEL_ATUR:
            if satu[tabel] != dua[tabel]:
                beda = [(x, y) for x, y in zip(satu[tabel], dua[tabel]) if x != y] or [(len(satu[tabel]), len(dua[tabel]))]
                p.beda.append((siapa, "ISI TABEL", f"{tabel} setelah {alamat} {str(isian)[:150]}", [str(beda[0][0])[:400], str(beda[0][1])[:400]]))
                raise SystemExit("Isi database berbeda: " + str(p.beda[-1]))
        return a

    def id_(tabel, kolom, nilai):
        return next(b["id"] for b in _isi_tabel(folder[0])[tabel] if b[kolom] == nilai)

    # ---- yang wajar: status tiap langkah dipastikan
    for nilai, kembali in (("1", "/pengaturan?tab=lembur"), ("0", "//contoh.test"), ("1", "/pengaturan?tab=zzz")):
        kirim("arsip-lembur", status=302, simpan_otomatis=nilai, kembali=kembali)
    kirim("cari-berita", status=302, akun_ig="https://www.instagram.com/Prokopim.Medan/?hl=id", penanda_sumber=" kata  penanda ")
    kirim("cari-berita", status=400, akun_ig="tidak sah!", penanda_sumber="{x}")
    kirim("sumber-cari", status=302, nama_baru="Sumber <baru>", templat_baru=URL_ATUR[0], centang_baru="1")
    kirim("sumber-cari", status=400, nama_baru="", templat_baru="x")
    s = id_("sumber_cari", "nama", "Sumber <baru>")
    for aksi in ("naik", "naik", "turun", "nonaktif", "aktif"):
        kirim(f"sumber-cari/{s}", status=302, aksi=aksi)
    kirim(f"sumber-cari/{s}", status=302, aksi="simpan", **{f"nama_{s}": "Diubah", f"templat_{s}": URL_ATUR[6]})
    kirim(f"sumber-cari/{s}", status=400, aksi="simpan", **{f"nama_{s}": "y" * 90, f"templat_{s}": URL_ATUR[1], f"centang_{s}": "1"})
    kirim(f"sumber-cari/{s}", status=302, aksi="hapus")
    kirim(f"sumber-cari/{s}", status=404, aksi="hapus")
    kirim("tokoh", status=302, tokoh_baru="SEKRETARIS DAERAH KOTA")
    kirim("tokoh", status=400, tokoh_baru="Sekretaris Daerah. Kota")
    kirim("tokoh", status=400, tokoh_baru=" ")
    wali, sekda = id_("tokoh", "nama", "Wali"), id_("tokoh", "nama", "Sekda")
    kirim(f"tokoh/{wali}", status=302, aksi="ubah", **{f"nama_{wali}": "Bapak Wali", f"sebutan_{wali}": "WALI KOTA MEDAN", f"perbarui_{wali}": "1"})
    kirim(f"tokoh/{wali}", status=302, aksi="ubah", **{f"nama_{wali}": "Bapak Wali"})
    kirim(f"tokoh/{wali}", status=400, aksi="ubah", **{f"nama_{wali}": "sek da", f"sebutan_{wali}": "<i>"})
    kirim(f"tokoh/{wali}", status=302, aksi="gabung", **{f"tujuan_{wali}": str(wali)})
    kirim(f"tokoh/{wali}", status=302, aksi="gabung", **{f"tujuan_{wali}": str(sekda)})
    kirim(f"tokoh/{sekda}", status=302, aksi="hapus")
    kirim("petugas", status=302, nama_pt_baru="SRI HANDAYANI, S.SOS", nip_pt_baru="1990 01", jabatan_pt_baru="Analis", tugas_pt_baru=["Foto", "foto", "", "Tulis"], selalu_ikut_pt_baru="1")
    kirim("petugas", status=400, nama_pt_baru="sri handayani, s.sos", tugas_pt_baru=["<b>", "x"])
    t = id_("spt_petugas", "nama", "Sri Handayani, S.Sos")
    kirim(f"petugas/{t}", status=302, aksi="simpan", **{f"nama_pt_{t}": "Sri H.", f"jabatan_pt_{t}": "Staf", f"uraian_pt_{t}": "a\r\nb", f"nonaktif_pt_{t}": "1"})
    kirim(f"petugas/{t}", status=400, aksi="simpan", **{f"nama_pt_{t}": "Petugas Contoh 2", f"nonaktif_pt_{t}": "1"})
    for aksi in ("naik", "naik", "turun", "hapus"):
        kirim(f"petugas/{t}", status=302, aksi=aksi)
    kirim("penandatangan", status=302, dari_petugas_ttd_baru="1", jabatan_ttd_baru="Kepala\nBagian")
    kirim("penandatangan", status=400, nama_ttd_baru="X")
    d = max(b["id"] for b in _isi_tabel(folder[0])["spt_penandatangan"])
    kirim(f"penandatangan/{d}", status=302, aksi="bawaan")
    kirim(f"penandatangan/{d}", status=302, aksi="simpan", **{f"nama_ttd_{d}": "ANDI, SH", f"jabatan_ttd_{d}": "Plt.\n Kepala"})
    kirim(f"penandatangan/{d}", status=400, aksi="simpan", **{f"jabatan_ttd_{d}": "Plt."})
    kirim(f"penandatangan/{d}", status=302, aksi="hapus")
    kirim("pegawai-os", status=302, nama_os_baru="OS SATU", bagian_os_baru="Umum", uraian_os_baru="Kebersihan", jabatan_os_baru="Staf")
    kirim("pegawai-os", status=400, nama_os_baru="os.satu", jabatan_os_baru="")
    if not server:
        o = id_("pegawai_os", "nama", "Os Satu")
        kirim(f"pegawai-os/{o}", status=302, aksi="simpan", **{f"nama_os_{o}": "Os Dua", f"jabatan_os_{o}": "Staf"})
        kirim(f"pegawai-os/{o}", status=400, aksi="simpan", **{f"nama_os_{o}": ""})
        kirim(f"pegawai-os/{o}", status=302, aksi="hapus")
    akun_baru = {"nama_lengkap": "Kelola <Uji>", "nama_pengguna": "kelola.uji", "peran": "kompim", "sandi": "sementara-Uji-9", "konfirmasi": "sementara-Uji-9"}
    kirim("pengguna", status=302, **akun_baru, fitur=["daftar_hadir", "x", "gabung_dokumen"])
    kirim("pengguna", status=400, **{**akun_baru, "nama_pengguna": "KELOLA.uji"}, fitur=["daftar_hadir"])
    kirim("pengguna", status=400, nama_lengkap="", nama_pengguna="a b", peran="raja", sandi="x", konfirmasi="y")
    u, admin = id_("pengguna", "nama_pengguna", "kelola.uji"), id_("pengguna", "nama_pengguna", "adminuji")
    kirim(f"pengguna/{u}", status=302, aksi="fitur", **{f"fitur_{u}": ["seragamkan_berkas", "tidak-ada"]})
    kirim(f"pengguna/{u}", status=302, aksi="akses", **{f"akses_{u}": ["materi_podcast:protokol", "arsip_liputan:dokpim", "arsip_liputan:kompim", "x:dokpim", "arsip_liputan"]})
    kirim(f"pengguna/{u}", status=302, aksi="simpan", **{f"nama_{u}": "Ubah", f"peran_{u}": "admin"})
    for aksi in ("fitur", "akses", "nonaktif", "aktif"):
        kirim(f"pengguna/{u}", status=302, aksi=aksi)
    kirim(f"pengguna/{u}", status=302, aksi="simpan", **{f"nama_{u}": "Ubah", f"peran_{u}": "penilai"})
    kirim(f"pengguna/{u}", status=400, aksi="simpan", **{f"nama_{u}": "", f"peran_{u}": "x"})
    kirim(f"pengguna/{u}", status=302, aksi="sandi", **{f"sandi_{u}": "sandi-lain-9", f"konfirmasi_{u}": "sandi-lain-9"})
    kirim(f"pengguna/{u}", status=400, aksi="sandi", **{f"sandi_{u}": "kelola.uji", f"konfirmasi_{u}": "beda"})
    kirim(f"pengguna/{admin}", status=400, aksi="simpan", **{f"nama_{admin}": "Admin", f"peran_{admin}": "dokpim"})
    for aksi in ("nonaktif", "sandi"):
        kirim(f"pengguna/{admin}", status=302, aksi=aksi)
    # ---- hak, token, metode, dan nomor yang tidak ada
    for alamat in ("arsip-lembur", "cari-berita", "sumber-cari", "sumber-cari/1", "tokoh", "tokoh/2", "petugas", "petugas/1", "petugas/hapus", "penandatangan", "penandatangan/1",
                   "pegawai-os", "pegawai-os/1", "pegawai-os/hapus", "pengguna", "pengguna/1"):
        kirim(alamat, siapa="dokpimuji", status=403, aksi="hapus", nama="x")
        p.minta("adminuji", akun_["adminuji"], "POST", f"/pengaturan/{alamat}", [{"aksi": "hapus"}] * 2)
        p.minta("(tanpa masuk)", p.pasangan(), "POST", f"/pengaturan/{alamat}", [{"aksi": "hapus"}] * 2)
        if "/" in alamat and "hapus" not in alamat:
            for nomor in ("0", "00", "999999", "9" * 18, "9" * 30, "-1", "x"):
                kirim(f"{alamat.split('/')[0]}/{nomor}", aksi="simpan")
            kirim(alamat, aksi="tidak-dikenal")
            kirim(alamat)
        for metode in ("GET", "HEAD", "OPTIONS", "DELETE"):
            p.minta("adminuji", akun_["adminuji"], metode, f"/pengaturan/{alamat}")
    for siapa in akun_:
        for alamat in sorted(set(halaman.values())):
            for kueri in ("?tambah=1", "?impor=1", "?ubah=1", "?ubah=x&tambah=", "?ubah=%D9%A3", "?ubah=999", "?ubah=" + "9" * 40, "/", "?cari=petugas", "?fokus=akun-1"):
                p.minta(siapa, akun_[siapa], "GET", alamat + kueri)
        for kueri in ("?tab=lembur", "", "?tab=zzz", "?tab=daftar-nama", "?tab=spt", "", "?tab=sistem", "?tab=", "?tab=umum&tab=sistem", "/"):
            p.minta(siapa, akun_[siapa], "GET", "/pengaturan" + kueri)
    # ---- isian acak: tambah, ubah, geser, gabung, hapus dalam urutan sembarang
    def kata(bahan=TEKS_ATUR):
        return r.choice(bahan)

    def nomor(tabel):
        return r.choice([b["id"] for b in _isi_tabel(folder[0])[tabel]] or [1])

    for n in range(acak):
        jenis = r.choice(("sumber", "tokoh", "petugas", "ttd", "os", "akun"))
        baru = r.random() < 0.4
        if jenis == "sumber":
            i = "baru" if baru else nomor("sumber_cari")
            kirim("sumber-cari" if baru else f"sumber-cari/{i}", aksi=r.choice(("simpan", "simpan", "naik", "turun", "aktif", "nonaktif", "hapus")),
                  **{f"nama_{i}": kata(), f"templat_{i}": kata(URL_ATUR), f"centang_{i}": r.choice("01")})
            kirim("cari-berita", akun_ig=kata(TEKS_ATUR + ["@a.b_c", "instagram.com/x/", "m.instagram.com//y?z"]), penanda_sumber=kata())
        elif jenis == "tokoh":
            i = nomor("tokoh")
            if baru:
                kirim("tokoh", tokoh_baru=kata() + kata())
            else:
                kirim(f"tokoh/{i}", aksi=r.choice(("ubah", "ubah", "gabung", "hapus")),
                      **{f"nama_{i}": kata(), f"sebutan_{i}": kata(), f"perbarui_{i}": r.choice("01"), f"tujuan_{i}": r.choice((str(nomor("tokoh")), "٣", "", "x"))})
        elif jenis in ("petugas", "ttd"):
            tabel, a, alamat = ("spt_petugas", "_pt_", "petugas") if jenis == "petugas" else ("spt_penandatangan", "_ttd_", "penandatangan")
            i = "baru" if baru else nomor(tabel)
            kirim(alamat if baru else f"{alamat}/{i}", aksi=r.choice(("simpan", "simpan", "naik", "turun", "bawaan", "hapus")),
                  **{f"{k}{a}{i}": kata() for k in ("nama", "nip", "pangkat", "jabatan", "uraian") if r.random() < 0.9},
                  **({f"tugas{a}{i}": [kata() for _ in range(r.randint(1, 13))]} if r.random() < 0.7 else {}),
                  **{f"{k}{a}{i}": r.choice("01") for k in ("selalu_ikut", "nonaktif")}, **{f"dari_petugas{a}{i}": r.choice(("", "1", "2", "٣", "x"))})
            if n % 9 == 0:
                kirim("petugas/hapus", petugas=[str(nomor("spt_petugas")), str(nomor("spt_petugas")), "x", "٣", "999"])
        elif jenis == "os":
            i = "baru" if baru else nomor("pegawai_os")
            kirim("pegawai-os" if baru else f"pegawai-os/{i}", aksi=r.choice(("simpan", "simpan", "hapus")), **{f"{k}_os_{i}": kata() for k in ("nama", "bagian", "uraian", "jabatan")})
            if n % 5 == 0:
                kirim("pegawai-os/hapus", pegawai=[str(nomor("pegawai_os")), str(nomor("pegawai_os")), "x"])
        else:
            i = nomor("pengguna")
            if i == admin:
                continue
            kirim(f"pengguna/{i}", aksi=r.choice(("simpan", "fitur", "akses", "nonaktif", "aktif")), **{f"nama_{i}": kata(), f"peran_{i}": r.choice(("dokpim", "admin", "penilai", "x"))},
                  **{f"fitur_{i}": r.sample(["buat_spt", "daftar_hadir", "arsip_liputan", "seragamkan_berkas", "surat_disposisi", "x"], 3)},
                  **{f"akses_{i}": [f"{r.choice(('arsip_liputan', 'materi_podcast', 'x'))}:{r.choice(('dokpim', 'protokol', 'x'))}" for _ in range(3)]})
    p.minta("adminuji", akun_["adminuji"], "GET", "/log")
    p.catatan.append("formulir pengaturan: " + ", ".join(f"{k}: {v}" for k, v in sorted(hitung.items())) + f"; isi {len(TABEL_ATUR)} tabel sama")


def _terlalu_besar(x):
    """Kirim 260 MB dan laporkan apa yang dialami browser: kode status, atau "terputus"."""
    s = socket.create_connection(("127.0.0.1", x.port), timeout=30)
    kue = "; ".join(f"{k}={v}" for k, v in x.cookie.items())
    s.sendall((f"POST /utilitas/gabung/unggah HTTP/1.1\r\nHost: 127.0.0.1:{x.port}\r\nCookie: {kue}\r\nConnection: close\r\n"
               f"Content-Type: multipart/form-data; boundary=x\r\nContent-Length: {260 * 1024 * 1024}\r\n\r\n").encode())
    potong = b"\0" * (1 << 20)
    try:
        for _ in range(260):
            s.sendall(potong)
    except OSError:
        pass                                        # server menutup lebih dulu
    try:
        return s.recv(4096).split(b"\r\n")[0].split(b" ")[1].decode()
    except (OSError, IndexError):
        return "terputus"
