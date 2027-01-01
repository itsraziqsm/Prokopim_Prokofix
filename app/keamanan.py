"""Token formulir (CSRF) dan nonce CSP.

CSRF = serangan yang membuat browser Anda mengirim formulir tanpa sepengetahuan Anda. Setiap formulir POST wajib menyertakan
{{ csrf_field() }}. Token diperiksa oleh pihak yang membaca isi formulirnya: di sini untuk formulir alat (bisa berisi unggahan ratusan MB),
di inti/gerbang.go untuk formulir yang dikerjakan Go.

Header keamanan, pembatas percobaan masuk, dan alamat IP pengirim: inti/pintu.go, sandi.go, gerbang.go.
"""
import hmac
import secrets

from flask import abort, request, session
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


def csp_nonce():
    """Nonce acak untuk <script nonce="..."> di templat. Dibuat Go, yang juga menulisnya di header Content-Security-Policy."""
    return request.environ.get("inti.nonce", "")
