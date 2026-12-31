"""Pengiriman email lewat SMTP — tanpa Flask, tanpa paket tambahan (smtplib bawaan Python).

Pengaturan (email pengirim, sandi aplikasi, email tujuan, server) disimpan di instance/surel.json dengan izin
hanya-pemilik, DI LUAR database dan folder data, sehingga sandinya tidak ikut Cadangan maupun git. Sandi tidak
pernah dikirim balik ke browser. Sambungan selalu terenkripsi (TLS) dan sertifikat server diperiksa.
"""
import json
import re
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

from ..cadangan.sandi import tulis_atomik

NAMA_BERKAS = "surel.json"
SERVER_BAWAAN = "smtp.gmail.com"
PORT = {465: "465 (SSL)", 587: "587 (STARTTLS)"}
TUNGGU_DETIK = 30
_POLA_EMAIL = re.compile(r"\A[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+\Z")
_POLA_SERVER = re.compile(r"\A[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+\Z")


class GalatSurel(Exception):
    """Email gagal dikirim; pesan aman untuk ditampilkan. ulangi = True bila layak dicoba lagi (gangguan jaringan)."""

    def __init__(self, pesan, ulangi=False):
        super().__init__(pesan)
        self.ulangi = ulangi


def baca(folder_instance):
    """Pengaturan tersimpan, atau None bila belum diatur / berkas rusak."""
    try:
        isi = json.loads((Path(folder_instance) / NAMA_BERKAS).read_text(encoding="utf-8"))
        if all(isi[k] for k in ("pengirim", "sandi", "tujuan", "server", "port")):
            return isi
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def hapus(folder_instance):
    (Path(folder_instance) / NAMA_BERKAS).unlink(missing_ok=True)


def simpan(folder_instance, form):
    """Validasi + simpan. Mengembalikan (isian tanpa sandi, galat). Sandi kosong = sandi lama dipakai, KECUALI
    pengirim/server berubah (sandi lama tidak boleh terkirim ke server lain)."""
    lama = baca(folder_instance) or {}
    isian = {k: (form.get(k, "") or "").strip() for k in ("pengirim", "tujuan", "server", "port")}
    isian["server"] = (isian["server"] or SERVER_BAWAAN).lower()
    sandi = (form.get("sandi", "") or "").strip()
    galat = {}
    for k in ("pengirim", "tujuan"):
        if not _POLA_EMAIL.match(isian[k]):
            galat[k] = "Alamat email tidak valid."
    if not _POLA_SERVER.match(isian["server"]):
        galat["server"] = "Nama server tidak valid."
    if isian["port"] not in {str(p) for p in PORT}:
        galat["port"] = "Pilih port."
    if not sandi:
        if lama and lama["pengirim"] == isian["pengirim"] and lama["server"] == isian["server"]:
            sandi = lama["sandi"]
        else:
            galat["sandi"] = "Isi sandi aplikasi."
    elif isian["server"] == SERVER_BAWAAN:
        sandi = sandi.replace(" ", "")             # Google menampilkannya dalam 4 kelompok berspasi
    if not galat:
        tulis_atomik(Path(folder_instance) / NAMA_BERKAS, {**isian, "port": int(isian["port"]), "sandi": sandi})
    return isian, galat


def susun(pengaturan, subjek, isi, lampiran=()):
    """EmailMessage siap kirim. lampiran = [(nama, bytes, "image/png"), ...]."""
    pesan = EmailMessage()
    pesan["Subject"] = " ".join(subjek.split())[:200]     # satu baris: judul dari pengguna tidak bisa menambah header
    pesan["From"] = f"Super App Prokopim <{pengaturan['pengirim']}>"
    pesan["To"] = pengaturan["tujuan"]
    pesan.set_content(isi)
    for nama, data, mime in lampiran:
        utama, _, sub = mime.partition("/")
        pesan.add_attachment(data, maintype=utama, subtype=sub, filename=nama)
    return pesan


def kirim(pengaturan, pesan):
    """Kirim satu email. Melempar GalatSurel dengan penyebab yang bisa ditindaklanjuti."""
    konteks = ssl.create_default_context()
    server, port = pengaturan["server"], pengaturan["port"]
    try:
        if port == 465:
            smtp = smtplib.SMTP_SSL(server, port, timeout=TUNGGU_DETIK, context=konteks)
        else:
            smtp = smtplib.SMTP(server, port, timeout=TUNGGU_DETIK)
        with smtp:
            if port != 465:
                smtp.starttls(context=konteks)
            smtp.login(pengaturan["pengirim"], pengaturan["sandi"])
            smtp.send_message(pesan)
    except smtplib.SMTPAuthenticationError:
        raise GalatSurel("Email pengirim atau sandi aplikasi ditolak server email.")
    except smtplib.SMTPRecipientsRefused:
        raise GalatSurel("Alamat email tujuan ditolak server email.")
    except ssl.SSLError:
        raise GalatSurel("Sambungan aman ke server email gagal. Periksa server dan port.")
    except smtplib.SMTPResponseException as e:
        raise GalatSurel(f"Server email menolak pesan (kode {e.smtp_code}).", ulangi=400 <= e.smtp_code < 500)
    except (OSError, smtplib.SMTPException):
        raise GalatSurel("Server email tidak dapat dihubungi. Periksa sambungan internet server aplikasi.", ulangi=True)
