"""Rute pencarian global: /cari/saran (JSON untuk panel Spotlight) dan /cari (halaman hasil lengkap).
Wajib login lewat penjaga global di auth.py (tidak masuk ENDPOINT_PUBLIK)."""
import math

from flask import Blueprint, g, jsonify, redirect, render_template, request, url_for

from ..alamat_lama import KELOMPOK_CARI_LAMA
from .registri import IKON_HASIL, cari_semua, semua_penyedia

bp = Blueprint("cari", __name__, url_prefix="/cari")

SARAN_PER_KELOMPOK = 5
HALAMAN_PER_KELOMPOK = 20


@bp.app_context_processor
def _ikon_cari():
    """Nama ikon untuk cetakan <template> di dialog Cari (base.html)."""
    return {"ikon_hasil_cari": IKON_HASIL}


@bp.route("/saran")
def saran():
    q = request.args.get("q", "")
    kueri, kelompok = cari_semua(q, g.pengguna["id"], batas=SARAN_PER_KELOMPOK)
    for k in kelompok:
        k["url_semua"] = url_for(".index", q=kueri.asli, modul=k["id"])
    respons = jsonify({"q": kueri.asli, "kelompok": kelompok, "url_semua": url_for(".index", q=kueri.asli)})
    respons.headers["Cache-Control"] = "no-store"
    respons.headers["X-Content-Type-Options"] = "nosniff"   # isi data pengguna tidak pernah ditafsirkan sebagai HTML
    return respons


@bp.route("")
def index():
    q = request.args.get("q", "")
    modul = request.args.get("modul", "")
    if modul in KELOMPOK_CARI_LAMA:                      # alamat lama
        return redirect(url_for(".index", q=q, modul=KELOMPOK_CARI_LAMA[modul], hal=request.args.get("hal", type=int)))
    if modul not in {p.id for p in semua_penyedia()}:
        modul = ""
    halaman = max(request.args.get("hal", 1, type=int), 1)
    kueri, kelompok = cari_semua(q, g.pengguna["id"], batas=HALAMAN_PER_KELOMPOK, modul=modul or None,
                                 mulai=(halaman - 1) * HALAMAN_PER_KELOMPOK if modul else 0)
    dipilih = next((k for k in kelompok if k["id"] == modul), None)
    respons = render_template(
        "cari/index.html", q=kueri.asli, kueri=kueri, kelompok=kelompok, modul=modul, dipilih=dipilih,
        halaman=halaman, per_kelompok=HALAMAN_PER_KELOMPOK,
        jumlah_halaman=max(math.ceil(dipilih["total"] / HALAMAN_PER_KELOMPOK), 1) if dipilih else 1,
        total=sum(k["total"] for k in kelompok))
    return respons, 200, {"Cache-Control": "no-store"}
