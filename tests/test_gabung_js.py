"""Uji app.js = gabungan app/static/src/js/ (npm run build:js) dan rujukan "app.js bagian N" tetap bisa ditelusuri. Tanpa Node."""
import json
import re
import unittest
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
SUMBER = AKAR / "app/static/src/js"
JUDUL = re.compile(r"^ *(?:/\*|//) -{10} (\d+[a-z]?)\. ", re.M)


def baca(jalur):
    """Isi berkas dengan akhir baris disamakan (git di Windows bisa menulis CRLF)."""
    return jalur.read_bytes().decode("utf-8").replace("\r\n", "\n")


class UjiGabungJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.urutan = json.loads(baca(SUMBER / "urutan.json"))

    def test_app_js_sama_dengan_gabungan_sumbernya(self):
        gabungan = "".join(baca(SUMBER / n) for n in self.urutan)
        self.assertTrue(gabungan == baca(AKAR / "app/static/js/app.js"),       # assertEqual akan menulis ribuan baris beda
                        "app.js berbeda dari app/static/src/js: jalankan npm run build:js (ubah sumbernya, bukan app.js)")

    def test_semua_sumber_terdaftar_sekali(self):
        self.assertEqual(sorted(self.urutan), sorted(p.name for p in SUMBER.glob("*.js")))
        self.assertEqual((self.urutan[0], self.urutan[-1]), ("_awal.js", "_akhir.js"))

    def test_nomor_berkas_sama_dengan_judul_bagiannya(self):
        semua = []
        for n in self.urutan[1:-1]:
            nomor = JUDUL.findall(baca(SUMBER / n))
            self.assertEqual(f"{int(nomor[0]):02d}", n.split("-")[0], n)
            semua += nomor
        self.assertEqual(len(semua), len(set(semua)), "nomor bagian ganda")

    def test_rujukan_bagian_punya_berkas(self):
        ada = {int(n[:2]) for n in self.urutan[1:-1]}
        berkas = [AKAR / "CLAUDE.md", AKAR / "README.md", AKAR / "app/static/src/input.css"]
        for folder, pola in (("app", "*.py"), ("app/templates", "*.html"), ("inti", "*.go"), ("tests", "*.py"), ("docs", "*.md")):
            berkas += (AKAR / folder).rglob(pola)
        jumlah = 0
        for p in berkas:
            for m in re.finditer(r"app\.js,?\s+bagian (\d+)", baca(p)):
                jumlah += 1
                self.assertIn(int(m[1]), ada, p)
        self.assertGreater(jumlah, 50)


if __name__ == "__main__":
    unittest.main()
