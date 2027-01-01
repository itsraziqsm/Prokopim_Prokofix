"""Naskah Kata Sambutan (logika murni tanpa Flask & DB).

Isi naskah = daftar paragraf: [{"rata": "kiri|tengah|kanan|penuh", "potongan": [{"t": teks, "b": 1, "i": 1, "u": 1}]}].
b/i/u (tebal/miring/garis bawah) hanya ditulis bila aktif; paragraf tanpa potongan = baris kosong (Enter). Tidak ada HTML
yang disimpan: editor (app.js bagian 42) mengirim JSON ini, server memeriksanya lagi, lalu Word & halaman dibangun darinya.
"""
import json
import re

# ---------- Kertas (cm), diukur dari hasil pindai kertas berkop & garis batas yang diberikan pengguna ----------
KERTAS = (16.5, 21.0)                       # F5 tegak
MARGIN_SAMPING = 1.8                        # kiri = kanan
MARGIN_BAWAH = 0.95
ATAS_BERKOP = 4.85                          # di bawah garis ganda kop
ATAS_POLOS = 1.8                            # halaman 2 dst. bila memakai kertas polos

HURUF = ("Times New Roman", "Arial")        # keduanya punya pengganti selebar aslinya di Linux (Liberation)
UKURAN = (10, 11, 12, 13, 14, 16, 18)
SPASI = ("1", "1.15", "1.5", "2")
LANJUTAN = {"polos": "Kertas polos", "berkop": "Kertas berkop"}
RATA = ("kiri", "tengah", "kanan", "penuh")
BAWAAN = {"huruf": "Times New Roman", "ukuran": 12, "spasi": "1.5", "lanjutan": "polos"}

MAKS_JUDUL = 150
MAKS_HURUF_NASKAH = 60000
MAKS_PARAGRAF = 2000
_KENDALI = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\u200b\ud800-\udfff]")     # tidak sah di XML Word / tak terlihat


class GalatNaskah(Exception):
    """Isi naskah tidak dapat dipakai; pesan aman untuk pengguna."""


def tinggi_baris(ukuran, spasi):
    """Tinggi satu baris dalam twip (1/20 poin). SAMA dengan pratinjau (data-tinggi-baris di formulir). 1,15 x ukuran
    huruf = spasi 1 di Word untuk Times New Roman & Arial."""
    return round(int(ukuran) * 23 * float(spasi))


def urai(teks_json):
    """JSON dari editor -> daftar paragraf bersih. Bentuk yang salah -> GalatNaskah; baris kosong di tepi dibuang."""
    try:
        data = json.loads(teks_json or "[]")
    except (ValueError, RecursionError):
        raise GalatNaskah("Isi naskah tidak terbaca. Muat ulang halaman lalu coba lagi.")
    if not isinstance(data, list):
        raise GalatNaskah("Isi naskah tidak terbaca. Muat ulang halaman lalu coba lagi.")
    if len(data) > MAKS_PARAGRAF:
        raise GalatNaskah(f"Naskah terlalu panjang (maksimal {MAKS_PARAGRAF} paragraf).")
    hasil, jumlah = [], 0
    for p in data:
        if not isinstance(p, dict):
            continue
        potongan = []
        mentah = p.get("potongan")
        for x in mentah if isinstance(mentah, list) else []:
            t = x.get("t") if isinstance(x, dict) else None
            t = re.sub(r"[\r\n\u00a0]", " ", _KENDALI.sub("", t)) if isinstance(t, str) else ""
            if not t:
                continue
            jumlah += len(t)
            gaya = {g: 1 for g in "biu" if x.get(g)}
            if potongan and {k: v for k, v in potongan[-1].items() if k != "t"} == gaya:
                potongan[-1]["t"] += t
            else:
                potongan.append({"t": t, **gaya})
        if not "".join(x["t"] for x in potongan).strip():
            potongan = []
        hasil.append({"rata": p["rata"] if p.get("rata") in RATA else "penuh", "potongan": potongan})
    if jumlah > MAKS_HURUF_NASKAH:
        raise GalatNaskah(f"Naskah terlalu panjang (maksimal {MAKS_HURUF_NASKAH:,} huruf).".replace(",", "."))
    while hasil and not hasil[0]["potongan"]:
        hasil.pop(0)
    while hasil and not hasil[-1]["potongan"]:
        hasil.pop()
    return hasil


def teks_polos(isi):
    return "\n".join(t for t in ("".join(x["t"] for x in p["potongan"]).strip() for p in isi) if t)


def satu_baris(teks, maks):
    return re.sub(r"\s+", " ", _KENDALI.sub("", str(teks or ""))).strip()[:maks].strip()
