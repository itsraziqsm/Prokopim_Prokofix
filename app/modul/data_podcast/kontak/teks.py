"""Logika murni Kontak OPD: nomor WhatsApp, sebutan jabatan, susunan pesan, dan tautan pengirim."""
import re
from urllib.parse import quote

MAKS_PERTANYAAN = 4000
MAKS_KALIMAT = 1000                 # pembuka / penutup
PERIHAL_BAWAAN = "Pertanyaan podcast"
PEMBUKA_BAWAAN = ("Yth. Bapak/Ibu {nama}\n{jabatan}\n\nDengan hormat, kami dari Bagian Prokopim memohon jawaban atas "
                  "pertanyaan berikut untuk keperluan podcast:")
PENUTUP_BAWAAN = "Atas perhatian dan kerja sama Bapak/Ibu, kami ucapkan terima kasih."
PANJANG_MAILTO = 1900               # aplikasi email di Windows memotong alamat mailto yang lebih panjang (sekitar 2.000)

_POLA_EMAIL = re.compile(r"^[^\s@,;<>\"]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def satu_baris(teks, maks=200):
    return " ".join(str(teks or "").split())[:maks].strip()


def paragraf(teks, maks):
    """Rapikan spasi tepi; baris kosong berurutan jadi satu."""
    baris = [" ".join(b.split()) for b in str(teks or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(baris)).strip()[:maks].strip()


def normal(teks):
    """Bentuk pembanding nama: huruf kecil, hanya huruf & angka."""
    return re.sub(r"[\W_]+", "", str(teks or "").lower())


# ---------- Nomor & email ----------
def nomor_wa(teks):
    """"0812-3456-7890" / "+62 812…" / "812…" -> "62812…". Kosong -> "". Tidak bisa dipakai -> None."""
    teks = str(teks or "").strip()
    if not teks:
        return ""
    if re.search(r"[^\d\s+().-]", teks):
        return None
    angka = re.sub(r"\D", "", teks)
    if teks.startswith("+") and not angka.startswith("62"):
        return angka if 8 <= len(angka) <= 15 else None          # nomor luar negeri
    if angka.startswith("0"):
        angka = "62" + angka[1:]
    elif angka.startswith("8"):                                  # angka 0 di depan hilang di Excel
        angka = "62" + angka
    return angka if re.fullmatch(r"62[1-9]\d{7,11}", angka) else None


def tampil_nomor(wa):
    """"628123456789" -> "0812-3456-789"; nomor luar negeri -> "+60…"."""
    if not wa:
        return ""
    if not wa.startswith("62"):
        return "+" + wa
    lokal = "0" + wa[2:]
    tengah = 8 if len(lokal) > 10 else 7                          # nomor pendek: 0811-000-222, bukan 0811-0002-22
    return "-".join(b for b in (lokal[:4], lokal[4:tengah], lokal[tengah:]) if b)


def email_sah(email):
    return bool(_POLA_EMAIL.match(email or ""))


# ---------- Pesan ----------
def sebutan(jabatan, opd):
    """Jabatan lengkap: ("Kepala Dinas", "Dinas Contoh Kota Medan (DISCON)") -> "Kepala Dinas Contoh Kota Medan"."""
    opd = re.sub(r"\s*\([^()]*\)\s*$", "", opd).strip()
    if not jabatan:
        return opd
    kata = jabatan.split()
    if opd and kata[-1].lower() == opd.split()[0].lower():
        kata.pop()
    return " ".join([*kata, opd]).strip()


def susun_pesan(pembuka, pertanyaan, penutup, nama, jabatan):
    """Pesan lengkap untuk satu penerima. jabatan = hasil sebutan()."""
    pembuka = pembuka.replace("{nama}", nama).replace("{jabatan}", jabatan)
    return "\n\n".join(b for b in (paragraf(pembuka, 3000), pertanyaan.strip(), penutup.strip()) if b)


def tautan_wa(nomor, pesan):
    return f"https://wa.me/{nomor}?text={quote(pesan, safe='')}"


def tautan_gmail(email, perihal, pesan):
    return ("https://mail.google.com/mail/?view=cm&fs=1&to=" + quote(email, safe="@")
            + "&su=" + quote(perihal, safe="") + "&body=" + quote(pesan, safe=""))


def tautan_mailto(email, perihal, pesan):
    """Aplikasi email bawaan komputer. Baris baru WAJIB CRLF menurut aturan mailto."""
    return f"mailto:{quote(email, safe='@')}?subject={quote(perihal, safe='')}&body={quote(pesan.replace(chr(10), chr(13) + chr(10)), safe='')}"
