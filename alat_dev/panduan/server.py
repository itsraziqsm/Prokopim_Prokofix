"""Server demo untuk perekam Panduan (alat PENGEMBANGAN, tidak dipakai aplikasi/Deploy).
Menjalankan aplikasi dengan instance SEMENTARA berisi data FIKTIF + akun demo, agar video
tidak pernah memuat data asli. Pemakaian: python server.py <folder_instance> <port>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app import create_app                                    # noqa: E402
from app.db import ambil_db                                   # noqa: E402
from werkzeug.security import generate_password_hash          # noqa: E402
import secrets                                                # noqa: E402

AKUN = {"nama": "Dinda Lestari", "pengguna": "dinda", "sandi": "panduan-prokopim-9"}


def seed(app):
    with app.app_context():
        db = ambil_db()
        if db.execute("SELECT 1 FROM pengguna LIMIT 1").fetchone():
            return
        db.execute("INSERT INTO pengguna (nama_lengkap, nama_pengguna, sandi_hash, sesi_token, peran) "
                   "VALUES (?, ?, ?, ?, 'admin')",
                   (AKUN["nama"], AKUN["pengguna"], generate_password_hash(AKUN["sandi"]), secrets.token_hex(16)))
        db.commit()


if __name__ == "__main__":
    folder, port = sys.argv[1], int(sys.argv[2])
    app = create_app({"TESTING": False}, instance_path=folder)
    seed(app)
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
