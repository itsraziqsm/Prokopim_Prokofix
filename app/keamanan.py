"""Keamanan aplikasi: token CSRF, header keamanan HTTP, dan pembatas percobaan masuk.

Token CSRF — CSRF = serangan yang membuat browser Anda mengirim formulir tanpa sepengetahuan Anda.
Setiap formulir POST wajib menyertakan {{ csrf_field() }}; token dicek di sini.
"""
import hmac
import secrets
import threading
import time

from flask import abort, current_app, g, request, session
from markupsafe import Markup


PESAN_CSRF = "Formulir kedaluwarsa atau tidak sah. Muat ulang halaman lalu coba lagi."


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def csrf_field():
    """Input tersembunyi untuk dimasukkan ke setiap <form method="post">."""
    return Markup(f'<input type="hidden" name="csrf_token" value="{csrf_token()}">')


def periksa_csrf():
    """Dipanggil sebelum setiap request; menolak POST tanpa token yang cocok."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        # Bandingkan sebagai byte: compare_digest melempar TypeError bila str berisi karakter non-ASCII
        # (token yang dikirim penyerang), yang tanpa ini menjadi Error 500.
        dikirim = request.form.get("csrf_token", "").encode("utf-8", "ignore")
        disimpan = session.get("_csrf", "").encode("utf-8", "ignore")
        if not disimpan or not hmac.compare_digest(dikirim, disimpan):
            abort(400, description=PESAN_CSRF)


# =====================================================================================================
# Header keamanan HTTP (OWASP A05: Security Misconfiguration)
# =====================================================================================================
# Dipasang di SETIAP respons oleh pasang_header_keamanan() (didaftarkan di create_app).
#   - Content-Security-Policy (CSP): browser hanya menjalankan skrip/gaya dari aplikasi ini sendiri.
#     Satu-satunya <script> inline (base.html, pengatur tema) diberi "nonce" acak per permintaan.
#     Atribut style="..." masih diizinkan (style-src-attr) karena dipakai bilah progres.
#   - frame-ancestors 'self' / X-Frame-Options: halaman tidak bisa dibingkai situs lain (clickjacking);
#     iframe cetak PDF milik aplikasi sendiri tetap boleh.
#   - HSTS hanya bila cookie khusus HTTPS aktif (SESSION_COOKIE_SECURE), agar mode lokal http:// tidak rusak.

def csp_nonce():
    """Nonce acak untuk <script nonce="..."> di template; sama untuk seluruh satu permintaan."""
    if "csp_nonce" not in g:
        g.csp_nonce = secrets.token_urlsafe(16)
    return g.csp_nonce


def _csp(nonce, https):
    arahan = [
        "default-src 'self'",
        f"script-src 'self' 'nonce-{nonce}'",
        "style-src 'self'",
        "style-src-attr 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "connect-src 'self'",
        "frame-src 'self'",
        "frame-ancestors 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ]
    if https:
        arahan.append("upgrade-insecure-requests")
    return "; ".join(arahan)


def pasang_header_keamanan(respons):
    """after_request: tambahkan header keamanan tanpa menimpa header yang sudah diatur rute."""
    h = respons.headers
    https = bool(current_app.config.get("SESSION_COOKIE_SECURE"))
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "SAMEORIGIN")
    h.setdefault("Referrer-Policy", "same-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=(), "
                                       "interest-cohort=()")
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    if https:
        h.setdefault("Strict-Transport-Security", "max-age=31536000")
    if respons.mimetype == "text/html":
        # CSP hanya untuk halaman HTML (bukan PDF/gambar/ZIP; penampil PDF browser punya aturannya sendiri)
        h.setdefault("Content-Security-Policy", _csp(csp_nonce(), https))
        # Halaman setelah masuk berisi data pribadi: jangan disimpan cache browser/proxy (tombol Kembali
        # setelah keluar tidak menampilkan data lagi)
        if getattr(g, "pengguna", None) is not None and "Cache-Control" not in h:
            h["Cache-Control"] = "no-store"
    return respons


# =====================================================================================================
# Pembatas percobaan masuk (OWASP A07: Identification and Authentication Failures)
# =====================================================================================================
# Menahan tebak-tebakan kata sandi (brute force): bila dalam JENDELA detik ada terlalu banyak percobaan gagal
# untuk satu nama pengguna ATAU dari satu alamat IP, masuk ditolak sementara (HTTP 429).
# Disimpan di memori proses (aplikasi memakai 1 proses gunicorn), jadi kembali nol saat aplikasi dimulai ulang.
BATAS_GAGAL_AKUN = 5      # percobaan gagal per nama pengguna ...
BATAS_GAGAL_IP = 20       # ... dan per alamat IP ...
JENDELA_DETIK = 15 * 60   # ... dalam 15 menit


class PembatasMasuk:
    def __init__(self, batas_akun=BATAS_GAGAL_AKUN, batas_ip=BATAS_GAGAL_IP, jendela=JENDELA_DETIK,
                 jam=time.monotonic):
        self.batas = {"akun": batas_akun, "ip": batas_ip}
        self.jendela = jendela
        self.jam = jam
        self._gagal = {}          # (jenis, kunci) -> [waktu gagal, ...]
        self._kunci = threading.Lock()

    def _bersihkan(self, k, sekarang):
        daftar = [t for t in self._gagal.get(k, []) if sekarang - t < self.jendela]
        if daftar:
            self._gagal[k] = daftar
        else:
            self._gagal.pop(k, None)
        return daftar

    def sisa_tunggu(self, nama_pengguna, ip):
        """Detik sampai boleh mencoba lagi (0 = boleh sekarang)."""
        sekarang = self.jam()
        tunggu = 0
        with self._kunci:
            for jenis, kunci in (("akun", nama_pengguna.lower()), ("ip", ip)):
                daftar = self._bersihkan((jenis, kunci), sekarang)
                if len(daftar) >= self.batas[jenis]:
                    # Terbuka lagi saat percobaan gagal tertua (yang masih dihitung) keluar dari jendela
                    tunggu = max(tunggu, self.jendela - (sekarang - daftar[-self.batas[jenis]]))
        return int(tunggu) + (1 if tunggu % 1 else 0)

    def catat_gagal(self, nama_pengguna, ip):
        sekarang = self.jam()
        with self._kunci:
            for k in (("akun", nama_pengguna.lower()), ("ip", ip)):
                self._bersihkan(k, sekarang)
                self._gagal.setdefault(k, []).append(sekarang)

    def catat_berhasil(self, nama_pengguna):
        with self._kunci:
            self._gagal.pop(("akun", nama_pengguna.lower()), None)


def pembatas_masuk():
    """Satu pembatas per objek aplikasi (uji otomatis tiap kali membuat aplikasi baru)."""
    return current_app.extensions.setdefault("pembatas_masuk", PembatasMasuk())


def ip_klien():
    """Alamat IP pengunjung. Di belakang Cloudflare Tunnel/nginx (PERCAYA_PROXY=True), permintaan datang dari
    127.0.0.1 dan IP asli ada di header CF-Connecting-IP / X-Forwarded-For. Header itu HANYA dipercaya bila
    permintaan memang datang dari mesin ini, agar tidak bisa dipalsukan dari luar."""
    alamat = request.remote_addr or "?"
    if current_app.config.get("PERCAYA_PROXY") and alamat in ("127.0.0.1", "::1"):
        asli = request.headers.get("CF-Connecting-IP", "").strip()
        if not asli:
            diteruskan = [a.strip() for a in request.headers.get("X-Forwarded-For", "").split(",") if a.strip()]
            asli = diteruskan[-1] if diteruskan else ""
        if asli:
            return asli[:64]
    return alamat
