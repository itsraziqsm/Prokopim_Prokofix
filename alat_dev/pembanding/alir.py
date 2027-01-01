"""Alur kerja sungguhan untuk pembanding: simpan, unggah, progres tombol, ekspor Word, unduh, cetak, gabung PDF, pekerjaan latar,
unggahan 190 MB, dan unggahan yang melebihi batas. Dijalankan di KEDUA server; setiap jawaban dibandingkan."""
import io
import re
import secrets
import socket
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
