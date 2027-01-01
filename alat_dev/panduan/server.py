"""Server demo untuk perekam Panduan (alat PENGEMBANGAN, tidak dipakai aplikasi/Deploy).
Menjalankan aplikasi dengan instance SEMENTARA berisi data FIKTIF + akun demo, agar video
tidak pernah memuat data asli. Pemakaian: python server.py <folder_instance> <port>"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app import create_app                                    # noqa: E402
from app.db import ambil_db                                   # noqa: E402
from werkzeug.security import generate_password_hash          # noqa: E402
import secrets                                                # noqa: E402

AKUN = {"nama": "Dinda Lestari", "pengguna": "dinda", "sandi": "panduan-prokopim-9"}


ISI_DEMO = (
    "Wali Kota memimpin rapat koordinasi lintas bagian di ruang rapat utama.\n\n"
    "Rapat membahas kesiapan kegiatan akhir tahun dan penyelarasan jadwal antarbagian. "
    "Seluruh pimpinan bagian hadir dan menyampaikan laporan singkat.\n\n"
    "Rapat ditutup dengan kesimpulan dan tindak lanjut yang disepakati bersama."
)


def _foto_demo():
    """JPEG fiktif (bukan foto asli) untuk kegiatan contoh."""
    import io
    from PIL import Image, ImageDraw
    g = Image.new("RGB", (1280, 853), (37, 99, 175))
    d = ImageDraw.Draw(g)
    for i in range(0, 853, 6):
        d.line([(0, i), (1280, i - 300)], fill=(47, 112, 196), width=2)
    d.rectangle([340, 300, 940, 560], fill=(224, 231, 243))
    d.text((360, 320), "FOTO CONTOH (FIKTIF)", fill=(37, 99, 175))
    b = io.BytesIO()
    g.save(b, "JPEG", quality=80)
    return b.getvalue()


def seed(app):
    with app.app_context():
        db = ambil_db()
        if db.execute("SELECT 1 FROM pengguna LIMIT 1").fetchone():
            return
        uid = db.execute(
            "INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token, peran) "
            "VALUES (?, ?, ?, ?, 'admin')",
            (AKUN["nama"], AKUN["pengguna"], generate_password_hash(AKUN["sandi"]), secrets.token_hex(16))).lastrowid
        db.commit()
        # Satu kegiatan Arsip Lembur contoh (data fiktif) agar demo "mengubah dokumen", pencarian,
        # dan direktori sidebar ada isinya. Word diekspor supaya tampil di Arsip.
        from app.modul.arsip_liputan import layanan as lay
        data = {"tanggal": "2026-12-15", "tokoh": "Wali Kota",
                "kegiatan": "Rapat Koordinasi Lintas Bagian",
                "judul": "Wali Kota Pimpin Rapat Koordinasi Lintas Bagian",
                "isi": ISI_DEMO, "spt_id": None, "foto_per_lembar": 3, "status": "draf", "tautan_sumber": ""}
        lid = lay.simpan(None, data, uid)
        lay.tambah_foto(lid, _foto_demo(), "foto-rapat.jpg")
        lay.ekspor(lay.ambil(lid))


if __name__ == "__main__":
    folder, port = sys.argv[1], int(sys.argv[2])
    app = create_app({"TESTING": False}, instance_path=folder)
    seed(app)
    akar = Path(__file__).resolve().parents[2]                # diganti program inti Go (bangun dulu: npm run build:inti)
    os.execv(akar / "bin" / "prokopim", ["prokopim", "-python", sys.executable, "-instance", folder, "-port", str(port)])
