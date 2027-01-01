"""Ingatan galat server terakhir (di memori proses, hilang saat aplikasi dimulai ulang).

Flask mencatat setiap galat tak terduga ke app.logger; penangan ini menyimpan salinannya agar laporan bug bisa
membawa galat yang dialami pelapor tanpa ia perlu tahu apa-apa.
"""
import collections
import logging
from datetime import datetime

from flask import g, has_request_context, request

MAKS_TEKS = 4000


class PenangkapGalat(logging.Handler):
    def __init__(self, maks=50):
        super().__init__(level=logging.WARNING)
        self._isi = collections.deque(maxlen=maks)      # penuh -> yang tertua terbuang sendiri

    def emit(self, record):
        try:
            teks = self.format(record)
            pengguna = g.get("pengguna") if has_request_context() else None
            # Jalur tanpa ?kueri: kueri bisa berisi kata kunci pencarian pengguna
            alamat = f"{request.method} {request.path}" if has_request_context() else ""
            self._isi.append({"waktu": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "alamat": alamat,
                              "pengguna_id": pengguna["id"] if pengguna else None, "teks": teks[-MAKS_TEKS:]})
        except Exception:                                # pencatat tidak boleh menambah galat baru
            self.handleError(record)

    def milik(self, pengguna_id, batas=3):
        """Galat terbaru yang dialami akun ini, terbaru di atas."""
        return [b for b in reversed(list(self._isi)) if b["pengguna_id"] == pengguna_id][:batas]

    def kosongkan(self):
        self._isi.clear()


PENANGKAP = PenangkapGalat()


def pasang(app):
    app.logger.addHandler(PENANGKAP)                     # objek yang sama tidak terpasang dua kali
