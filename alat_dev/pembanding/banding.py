"""Membandingkan jawaban DUA server: A = Python (acuan), B = calon penggantinya (nanti: Go di depan Python).

    python alat_dev/pembanding/banding.py                          # A vs A: memeriksa pembandingnya sendiri
    python alat_dev/pembanding/banding.py --b "inti/prokopim --instance {instance} --port {port}"

Kedua server mendapat salinan data fiktif yang SAMA (data_uji.py) lalu menerima permintaan yang sama persis:
1. setiap akun menelusuri halaman lewat tautan yang dilihatnya sendiri;
2. setiap akun (juga tanpa masuk) membuka SEMUA alamat yang ditemukan akun mana pun -> hak akses ikut dibandingkan;
3. alamat ganjil dan kiriman tidak sah (tanpa CSRF, sandi salah).
Yang dibandingkan: kode status, header penting, sifat cookie, dan isi. Nilai yang memang acak (CSRF, nonce) disamakan dulu.
Keluar dengan kode 1 bila ada perbedaan. Hanya pustaka bawaan Python."""
import argparse
import http.client
import io
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

DI_SINI = Path(__file__).resolve().parent
AKAR = DI_SINI.parents[1]
sys.path.insert(0, str(AKAR))
from alat_dev.pembanding.data_uji import AKUN, SANDI, isi     # noqa: E402

MAKS_PER_POLA = 4       # /liputan/1, /liputan/2, ... = satu pola; cukup beberapa contoh
LEWATI = re.compile(r"^/(keluar|progres|cetak)|/buka(/|$)")      # mengubah sesi atau membuka aplikasi di komputer
HEADER = ("location", "content-type", "content-disposition", "cache-control", "content-security-policy", "x-frame-options",
          "x-content-type-options", "referrer-policy", "permissions-policy", "cross-origin-opener-policy",
          "cross-origin-resource-policy", "strict-transport-security", "retry-after", "allow", "vary", "accept-ranges")
GANJIL = ["/tidak-ada", "/liputan/99999", "/liputan/99999999999999999999999", "/liputan/abc", "/liputan/", "/liputan//1", "//contoh.test/x",
          "/static/../run.py", "/static/%2e%2e/run.py", "/static/js/tidak-ada.js", "/alat?x=%FF", "/liputan?hal=abc", "/liputan?hal=-1",
          "/arsip?bulan=2026-11&hal=2", "/arsip?q=%25", "/cari?q=rapat", "/cari/saran?q=rapat", "/cari/saran?q=29+November+2026",
          "/cari/saran?q=%27%20OR%201=1", "/arsip/pohon?simpul=arsip_liputan", "/arsip/pohon?simpul=buat_spt:2026", "/arsip/pohon?simpul=../x",
          "/log?hal=2", "/podcast/materi", "/masuk?next=//contoh.test", "/data/materi?q=mitigasi", "/buat-spt?q=000", "/liputan?tokoh=Wali"]


class Peramban:
    """Klien HTTP kecil dengan cookie sendiri dan sambungan tetap. TIDAK mengikuti pengalihan (itu pun dibandingkan)."""

    def __init__(self, port):
        self.port, self.cookie, self.lama = port, {}, []
        self.sambungan = http.client.HTTPConnection("127.0.0.1", port, timeout=60)

    def minta(self, metode, url, data=None):
        kepala = {"Accept-Encoding": "identity"}
        if self.cookie:
            kepala["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookie.items())
        badan = None
        if data is not None:
            badan, kepala["Content-Type"] = urllib.parse.urlencode(data), "application/x-www-form-urlencoded"
        for percobaan in (1, 2):
            mulai = time.perf_counter()
            try:
                self.sambungan.request(metode, url, badan, kepala)
                r = self.sambungan.getresponse()
                isi_ = r.read()
                break
            except (http.client.HTTPException, OSError):    # sambungan tetap ditutup server: ulangi sekali
                self.sambungan.close()
                if percobaan == 2:
                    raise
        self.lama.append((time.perf_counter() - mulai) * 1000)
        sifat = []
        for k, v in r.getheaders():
            if k.lower() == "set-cookie":
                nama, _, sisa = v.partition("=")
                nilai, _, atribut = sisa.partition(";")
                self.cookie[nama] = nilai
                sifat.append((nama, re.sub(r"Expires=[^;]+", "Expires=*", atribut)))
        return Jawaban(r.status, {k.lower(): v for k, v in r.getheaders()}, sifat, isi_, self.port)


class Jawaban:
    def __init__(self, status, header, cookie, isi_, port):
        self.status, self.header, self.cookie, self.isi, self.port = status, header, cookie, isi_, port

    @property
    def teks(self):
        return self.isi.decode("utf-8", "replace")

    def ringkas(self):
        """Bentuk yang dibandingkan: {bagian: nilai}."""
        h = {k: re.sub(r"'nonce-[^']+'", "'nonce-*'", self.header[k]).replace(f"127.0.0.1:{self.port}", "*")
             for k in HEADER if k in self.header}
        if "allow" in h:                                    # daftar tanpa urutan
            h["allow"] = ", ".join(sorted(x.strip() for x in h["allow"].split(",")))
        if h.get("retry-after", "").isdigit():              # sisa detik: boleh berselisih sedikit
            h["retry-after"] = f"{round(int(h['retry-after']) / 60)} menit"
        jenis = self.header.get("content-type", "")
        if jenis.startswith("text/html") or "json" in jenis:
            badan = re.sub(r'(name="csrf_token" value=|nonce=|data-csrf=)"[^"]*"', r'\1"*"', self.teks)
            badan = badan.replace(f"127.0.0.1:{self.port}", "*")
        elif jenis == "application/zip":                    # waktu di dalam ZIP berbeda; yang penting isinya
            with zipfile.ZipFile(io.BytesIO(self.isi)) as z:
                badan = [(i.filename, i.CRC) for i in z.infolist()]
        else:
            badan = self.isi
        return {"status": self.status, "cookie": self.cookie, **h, "isi": badan}


def beda(a, b):
    a, b = a.ringkas(), b.ringkas()
    hasil = []
    for k in {**a, **b}:
        if a.get(k) == b.get(k):
            continue
        va, vb = a.get(k), b.get(k)
        if k == "isi" and isinstance(va, str) and isinstance(vb, str):
            baris = next(((x, y) for x, y in zip(va.splitlines(), vb.splitlines()) if x != y),
                         (f"{len(va)} huruf", f"{len(vb)} huruf"))
            va, vb = baris
        hasil.append(f"{k}: {str(va)[:160]!r} -> {str(vb)[:160]!r}")
    return hasil


def pola(url):
    return re.sub(r"\d+", "#", url.split("?")[0]) + "?" + ",".join(sorted(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)))


class Pembanding:
    def __init__(self, a, b):
        self.port, self.beda, self.jumlah, self.status = (a, b), [], 0, Counter()
        self.semua_lama = ([], [])
        self.kolam = ThreadPoolExecutor(2)

    def pasangan(self):
        return Peramban(self.port[0]), Peramban(self.port[1])

    def minta(self, siapa, pasang, metode, url, data=(None, None)):
        """Kirim ke kedua server bersamaan (agar jam yang tampil sama). Bila berbeda, GET diulang sekali: siapa tahu menitnya berganti."""
        for percobaan in (1, 2):
            a, b = self.kolam.map(lambda i: pasang[i].minta(metode, url, data[i]), (0, 1))
            d = beda(a, b)
            if not d or metode != "GET":
                break
        self.jumlah += 1
        self.status[a.status] += 1
        if d:
            self.beda.append((siapa, metode, url, d))
        return a, b

    def masuk(self, nama, sandi=SANDI):
        pasang = self.pasangan()
        jawaban = self.minta(nama, pasang, "GET", "/masuk")
        token = [re.search(r'name="csrf_token" value="([^"]+)"', j.teks)[1] for j in jawaban]
        a, _ = self.minta(nama, pasang, "POST", "/masuk",
                          [{"csrf_token": t, "nama_pengguna": nama, "sandi": sandi, "ingat": "1"} for t in token])
        if sandi == SANDI and a.status != 302:
            raise SystemExit(f"Gagal masuk sebagai {nama}: {a.status}")
        return pasang

    def telusuri(self, nama, pasang, awal):
        antre, sudah, per_pola = list(awal), set(), Counter()
        while antre:
            url = antre.pop(0)
            if url in sudah or LEWATI.search(url) or per_pola[pola(url)] >= MAKS_PER_POLA:
                continue
            sudah.add(url)
            per_pola[pola(url)] += 1
            a, _ = self.minta(nama, pasang, "GET", url)
            calon = [a.header["location"]] if "location" in a.header else []
            if a.header.get("content-type", "").startswith("text/html"):
                calon += re.findall(r'(?:href|src|data-url)="([^"]+)"', a.teks)
            for c in calon:
                u = urllib.parse.urlsplit(urllib.parse.urljoin(f"http://x{url}", unescape(c)))
                if u.netloc in ("x", f"127.0.0.1:{self.port[0]}"):
                    antre.append(u.path + (f"?{u.query}" if u.query else ""))
        return sudah


def jalankan(perintah, instance, port):
    argumen = [b.format(instance=instance, port=port) for b in shlex.split(perintah)]
    catatan = open(f"{instance}.log", "w", encoding="utf-8")
    p = subprocess.Popen(argumen, cwd=AKAR, stdout=catatan, stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            Peramban(port).minta("GET", "/masuk")
            return p
        except OSError:
            if p.poll() is not None:
                break
            time.sleep(0.1)
    p.terminate()
    raise SystemExit(f"Server tidak menyala: {' '.join(argumen)}\n{Path(f'{instance}.log').read_text()[-1500:]}")


def main():
    python = f"{shlex.quote(sys.executable)} {shlex.quote(str(DI_SINI / 'server.py'))} {{instance}} {{port}}"
    ap = argparse.ArgumentParser(description="Bandingkan dua server")
    ap.add_argument("--a", default=python, help="perintah server acuan; {instance} dan {port} diganti otomatis")
    ap.add_argument("--b", default=python, help="perintah server yang diuji")
    ap.add_argument("--port", type=int, default=5180)
    opsi = ap.parse_args()

    kerja = Path(tempfile.mkdtemp(prefix="pembanding-"))
    proses = []
    mulai = time.monotonic()
    try:
        from app import create_app
        app = create_app(instance_path=str(kerja / "a"))
        isi(app)
        # Halaman tanpa parameter dari daftar rute: titik awal penelusuran (juga yang tidak ditautkan dari mana pun)
        awal = ["/"] + sorted(r.rule for r in app.url_map.iter_rules() if "GET" in r.methods and not r.arguments)
        shutil.copytree(kerja / "a", kerja / "b")
        proses = [jalankan(opsi.a, kerja / "a", opsi.port), jalankan(opsi.b, kerja / "b", opsi.port + 1)]
        p = Pembanding(opsi.port, opsi.port + 1)

        akun = {nama: p.masuk(nama) for nama, _, _ in AKUN}
        ditemukan = {nama: p.telusuri(nama, pasang, awal) for nama, pasang in akun.items()}
        semua = set().union(*ditemukan.values())
        akun["(tanpa masuk)"], ditemukan["(tanpa masuk)"] = p.pasangan(), set()
        for nama, pasang in akun.items():
            for url in sorted(semua - ditemukan[nama]) + GANJIL:
                p.minta(nama, pasang, "GET", url)
            for metode in ("HEAD", "OPTIONS", "DELETE"):
                p.minta(nama, pasang, metode, "/alat")
            for url in ("/liputan/baru", "/pengaturan/tokoh", "/pengaturan/pengguna", "/keluar", "/tidak-ada"):
                p.minta(nama, pasang, "POST", url, ({"x": "1"}, {"x": "1"}))        # tanpa token CSRF -> 400
        for _ in range(6):                                                         # pembatas percobaan -> 429
            p.masuk("dokpimuji", "sandi-yang-salah")

        for siapa, metode, url, d in p.beda[:40]:
            print(f"BEDA  {siapa:14} {metode} {url}")
            for baris in d[:4]:
                print("        ", baris)
        rerata = [statistics.median([x for pasang in akun.values() for x in pasang[i].lama]) for i in (0, 1)]
        print(f"{p.jumlah} permintaan, {len(semua)} alamat, {len(akun)} akun, {time.monotonic() - mulai:.0f} detik; status "
              + ", ".join(f"{k}: {v}" for k, v in sorted(p.status.items())))
        print(f"median A {rerata[0]:.1f} ms, B {rerata[1]:.1f} ms (A & B dijalankan bersamaan, jadi hanya perbandingan kasar)")
        print("SAMA" if not p.beda else f"{len(p.beda)} PERBEDAAN")
        return 1 if p.beda else 0
    finally:
        for x in proses:
            x.terminate()
            x.wait(10)
        shutil.rmtree(kerja, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
