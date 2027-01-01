"""Akses data paket presensi: tabel presensi_* + berkas instance/data/presensi/<id>/{foto,hasil}.

Paket HANYA milik pembuatnya (Admin melihat semua; akses.syarat_milik). Data pegawai yang berasal dari daftar petugas
dibaca langsung dari sana (Pengaturan > Petugas), jadi perbaikan NIP/jabatan cukup di satu tempat. Urutan pegawai
otomatis menurut NIP seperti surat kantor; yang tanpa NIP di bawah.
"""
import json
import re
import secrets
import shutil
import tempfile
from pathlib import Path

from flask import current_app

from .... import akses, progres
from ....db import ambil_db
from ....nama import nama_rapi
from ...arsip_liputan.foto import olah_foto
from ...arsip_liputan.tokoh import normal
from ...buat_spt import pengaturan
from ...pemecah_spt import pdf
from ...pemecah_spt.layanan import FORMAT_LABEL
from ...protokol.boarding_pass.layanan import GalatBerkas, _ganti_isi_folder
from . import dokumen, foto_pdf, gabungan, teks
from .templat import NAMA_TEMPLAT

__all__ = ["FORMAT_LABEL", "GalatBerkas"]
SURAT = ("nota", "pengantar", "keterangan")
KOLOM_SURAT = tuple(f"{j}_{k}" for j in SURAT for k in ("nomor", "tanggal"))
FOTO_MAKS = 70                 # per pegawai
MAKS_RIWAYAT = 200
_KOLOM_ORANG = "p.id, p.paket_id, p.petugas_id, p.resign, " + ", ".join(
    f"COALESCE(s.{k}, p.{k}) AS {k}" for k in ("nama", "nip", "pangkat", "jabatan"))
_DARI_ORANG = "FROM presensi_pegawai p LEFT JOIN spt_petugas s ON s.id = p.petugas_id"


# ---------- Berkas ----------
def folder_paket(paket_id):
    """instance/data/presensi/<id> — HANYA bila persis di bawah folder data (tanpa symlink)."""
    akar = Path(current_app.instance_path) / "data" / "presensi"
    folder = (akar / str(int(paket_id))).resolve()
    return folder if folder.parent == akar.resolve() and folder.name == str(int(paket_id)) else None


def _jalur(paket_id, sub, nama):
    folder = folder_paket(paket_id)
    if folder is None or not nama:
        return None
    jalur = (folder / sub / nama).resolve()
    return jalur if jalur.parent == folder / sub and jalur.is_file() else None


def jalur_foto(foto):
    return _jalur(foto["paket_id"], "foto", foto["berkas"])


def _hapus_berkas_foto(paket_id, daftar_nama):
    for nama in daftar_nama:
        jalur = _jalur(paket_id, "foto", nama)
        if jalur is not None:
            jalur.unlink(missing_ok=True)


# ---------- Baca ----------
def daftar(pengguna_id):
    syarat, param = akses.syarat_milik("k.pengguna_id", pengguna_id)
    return ambil_db().execute(
        f"""SELECT k.*, (SELECT COUNT(*) FROM presensi_pegawai p WHERE p.paket_id = k.id) AS jumlah_pegawai,
            (SELECT COUNT(*) FROM presensi_foto f JOIN presensi_pegawai p ON p.id = f.pegawai_id WHERE p.paket_id = k.id)
            AS jumlah_foto, (SELECT COUNT(*) FROM presensi_berkas b WHERE b.paket_id = k.id) AS jumlah_berkas
            FROM presensi_paket k WHERE {syarat} ORDER BY k.bulan DESC, k.id DESC LIMIT ?""",
        (*param, MAKS_RIWAYAT)).fetchall()


def ambil(paket_id, pengguna_id):
    syarat, param = akses.syarat_milik("pengguna_id", pengguna_id)
    baris = ambil_db().execute(f"SELECT * FROM presensi_paket WHERE id = ? AND {syarat}", (paket_id, *param)).fetchone()
    if baris is None:
        return None
    data = dict(baris)
    data["penandatangan"] = json.loads(data["penandatangan"] or "{}")
    data["periode"] = teks.periode_teks(data["bulan"])
    return data


def daftar_pegawai(paket_id):
    """Pegawai paket urut NIP, lengkap dengan tanggal [{id, tanggal, sesi, ada_foto}] dan foto [{id, tanggal_id, ...}]."""
    db = ambil_db()
    orang = [dict(b, tanggal=[], foto=[]) for b in db.execute(
        f"SELECT {_KOLOM_ORANG} {_DARI_ORANG} WHERE p.paket_id = ?", (paket_id,))]
    orang.sort(key=lambda o: (not o["nip"], o["nip"], o["nama"].casefold(), o["id"]))
    peta = {o["id"]: o for o in orang}
    for b in db.execute("SELECT t.*, EXISTS (SELECT 1 FROM presensi_foto f WHERE f.tanggal_id = t.id) AS ada_foto "
                        "FROM presensi_tanggal t JOIN presensi_pegawai p ON p.id = t.pegawai_id WHERE p.paket_id = ? "
                        "ORDER BY t.tanggal, t.sesi", (paket_id,)):          # 'masuk' < 'pulang'
        peta[b["pegawai_id"]]["tanggal"].append(dict(b))
    for b in db.execute("SELECT f.*, p.paket_id FROM presensi_foto f JOIN presensi_pegawai p ON p.id = f.pegawai_id "
                        "LEFT JOIN presensi_tanggal t ON t.id = f.tanggal_id WHERE p.paket_id = ? "
                        "ORDER BY t.tanggal IS NULL, t.tanggal, t.sesi, f.id", (paket_id,)):
        peta[b["pegawai_id"]]["foto"].append(dict(b))
    return orang


def daftar_berkas(paket_id):
    """Berkas hasil urut 1-4: [{id, jenis, label, nama, jalur_docx, jalur_pdf}]."""
    ada = {b["jenis"]: b for b in ambil_db().execute("SELECT * FROM presensi_berkas WHERE paket_id = ?", (paket_id,))}
    return [{"id": ada[j]["id"], "jenis": j, "label": label,
             "jalur_docx": _jalur(paket_id, "hasil", ada[j]["nama_docx"]),
             "jalur_pdf": _jalur(paket_id, "hasil", ada[j]["nama_pdf"])} for j, label in teks.JENIS.items() if j in ada]


def ambil_berkas(berkas_id, pengguna_id):
    baris = ambil_db().execute("SELECT paket_id FROM presensi_berkas WHERE id = ?", (berkas_id,)).fetchone()
    if baris is None or ambil(baris["paket_id"], pengguna_id) is None:
        return None
    return next(b for b in daftar_berkas(baris["paket_id"]) if b["id"] == berkas_id)


def selisih_foto(orang):
    """Jumlah foto dikurangi jumlah presensi yang dicentang (0 = pas). RESIGN tidak memakai foto."""
    return 0 if orang["resign"] else len(orang["foto"]) - len(orang["tanggal"])


def teks_selisih(orang):
    """"4 foto untuk 6 presensi, kurang 2"; kosong bila sudah pas. Kalimatnya sama dengan app.js bagian 36."""
    n = selisih_foto(orang)
    return f"{len(orang['foto'])} foto untuk {len(orang['tanggal'])} presensi, {'lebih' if n > 0 else 'kurang'} {abs(n)}" if n else ""


def kekurangan(paket, pegawai, periksa_foto=True):
    """Alasan berkas BELUM bisa dibuat: [(pesan, id pegawai | None)]. Kosong = siap. Pratinjau tidak memeriksa kelengkapan foto."""
    hasil = []
    if not paket["penandatangan"].get("nama"):
        hasil.append(("Penandatangan belum dipilih", None))
    if not pegawai:
        hasil.append(("Belum ada pegawai", None))
    for o in pegawai:
        if o["resign"]:
            continue
        if not o["tanggal"]:
            hasil.append((f"{o['nama']}: tanggal belum diisi", o["id"]))
            continue
        if not periksa_foto:
            continue
        lepas = sum(f["tanggal_id"] is None for f in o["foto"])
        if selisih_foto(o):
            hasil.append((f"{o['nama']}: {teks_selisih(o)}", o["id"]))
        elif lepas:
            hasil.append((f"{o['nama']}: {lepas} foto belum dipasangkan", o["id"]))
    return hasil


# ---------- Paket ----------
def tandai_diubah(paket_id):
    ambil_db().execute("UPDATE presensi_paket SET perlu_buat = 1, diubah = datetime('now', 'localtime'), "
                       "diubah_oleh = COALESCE(?, diubah_oleh) WHERE id = ?", (akses.pengubah(), paket_id))


def resign_sebelumnya(pengguna_id):
    """Pegawai RESIGN di paket terakhir pengguna, untuk ditawarkan di paket baru."""
    b = ambil_db().execute("SELECT id FROM presensi_paket WHERE pengguna_id = ? ORDER BY bulan DESC, id DESC LIMIT 1",
                           (pengguna_id,)).fetchone()
    return [o for o in daftar_pegawai(b["id"]) if o["resign"]] if b else []


def buat_paket(bulan, pengguna_id, sertakan_resign):
    db = ambil_db()
    resign = resign_sebelumnya(pengguna_id) if sertakan_resign else []
    ttd = pengaturan.penandatangan_bawaan()
    paket_id = db.execute(
        "INSERT INTO presensi_paket (pengguna_id, bulan, penandatangan_id, penandatangan, foto_per_halaman) "
        "VALUES (?, ?, ?, ?, COALESCE((SELECT foto_per_halaman FROM presensi_paket WHERE pengguna_id = ? ORDER BY id DESC LIMIT 1), ?))",
        (pengguna_id, bulan, ttd["id"] if ttd else None,
         json.dumps(pengaturan.salinan_penandatangan(ttd), ensure_ascii=False) if ttd else "{}",
         pengguna_id, foto_pdf.PER_HALAMAN)).lastrowid           # tata letak foto mengikuti paket terakhir pengguna ini
    for o in resign:
        _sisipkan(paket_id, o["petugas_id"], o, resign=1)
    db.commit()
    return paket_id


def _penandatangan(paket, isian):
    """(baris | None, salinan). Tetap yang lama (salinan) bila yang dipilih sudah dihapus dari Pengaturan."""
    ttd = pengaturan.ambil_penandatangan(isian["penandatangan_id"]) if isian["penandatangan_id"] else None
    return ttd, pengaturan.salinan_penandatangan(ttd) if ttd else paket["penandatangan"]


def dengan_isian(paket, isian):
    """Paket seolah-olah isian formulir sudah disimpan (untuk Buka Pratinjau)."""
    return {**paket, **isian, "penandatangan": _penandatangan(paket, isian)[1]}


def simpan_paket(paket, isian):
    """isian: KOLOM_SURAT + penandatangan_id + format_keluaran + foto_per_halaman. perlu_buat hanya naik bila ada nilai yang berbeda."""
    ttd, salinan = _penandatangan(paket, isian)
    baru = {k: isian[k] for k in (*KOLOM_SURAT, "format_keluaran", "foto_per_halaman")}
    if all(paket[k] == v for k, v in baru.items()) and salinan == paket["penandatangan"]:
        return False
    kolom = ", ".join(f"{k} = ?" for k in baru)                 # nama kolom dari daftar tetap di atas
    db = ambil_db()
    db.execute(f"UPDATE presensi_paket SET {kolom}, penandatangan_id = ?, penandatangan = ? WHERE id = ?",
               (*baru.values(), ttd["id"] if ttd else None, json.dumps(salinan, ensure_ascii=False), paket["id"]))
    tandai_diubah(paket["id"])
    db.commit()
    return True


def hapus_paket(paket):
    folder = folder_paket(paket["id"])
    if folder is not None and folder.is_dir():
        try:
            shutil.rmtree(folder)
        except OSError:
            raise GalatBerkas("Berkas paket sedang dibuka (mis. di Word atau pembaca PDF). Tutup berkasnya lalu coba lagi.")
    db = ambil_db()
    db.execute("DELETE FROM presensi_paket WHERE id = ?", (paket["id"],))
    db.commit()


# ---------- Pegawai ----------
def _pppk_paruh_waktu(b):
    """NIP PPPK berkode bulan pengangkatan "21" (digit 13-14); yang penuh waktu punya golongan (mis. "Gol. IX")."""
    nip = re.sub(r"\D", "", b["nip"])
    return len(nip) == 18 and nip[12:14] == "21" and not b["pangkat"].strip()


def pilihan_petugas(pegawai):
    """Petugas aktif yang belum ada di paket: [{id, nama, nip, jabatan, paruh_waktu}], PPPK Paruh Waktu dulu."""
    ada = {o["petugas_id"] for o in pegawai}
    nama = {normal(o["nama"]) for o in pegawai}
    hasil = [{"id": b["id"], "nama": b["nama"], "nip": b["nip"], "jabatan": b["jabatan"], "paruh_waktu": _pppk_paruh_waktu(b)}
             for b in pengaturan.daftar_petugas(hanya_aktif=True) if b["id"] not in ada and normal(b["nama"]) not in nama]
    return sorted(hasil, key=lambda b: (not b["paruh_waktu"], b["nama"].casefold()))


def _sisipkan(paket_id, petugas_id, o, resign=0):
    return ambil_db().execute(
        "INSERT INTO presensi_pegawai (paket_id, petugas_id, nama, nip, pangkat, jabatan, resign) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (paket_id, petugas_id, o["nama"], o["nip"], o["pangkat"], o["jabatan"], resign)).lastrowid


def baca_manual(form):
    """Data pegawai di luar daftar petugas; None bila namanya kosong."""
    r = lambda k, n: re.sub(r"\s+", " ", form.get(k, "")).strip()[:n]     # noqa: E731
    nama = nama_rapi(r("nama_manual", pengaturan.NAMA_MAKS))
    return {"nama": nama, "nip": r("nip_manual", pengaturan.NIP_MAKS), "pangkat": "",
            "jabatan": r("jabatan_manual", pengaturan.JABATAN_MAKS)} if nama else None


def tambah_pegawai(paket_id, petugas_ids, manual=None):
    """Mengembalikan (id pegawai baru, [nama yang sudah ada])."""
    sekarang = daftar_pegawai(paket_id)
    boleh = {b["id"] for b in pilihan_petugas(sekarang)}
    nama = {normal(o["nama"]) for o in sekarang}
    baru, kembar = [], []
    for pid in petugas_ids:
        if pid in boleh:
            b = pengaturan.ambil_petugas(pid)
            baru.append(_sisipkan(paket_id, pid, b))
            nama.add(normal(b["nama"]))
            boleh.discard(pid)
    if manual:
        if normal(manual["nama"]) in nama:
            kembar.append(manual["nama"])
        else:
            petugas = pengaturan.cari_petugas(manual["nama"])      # ternyata terdaftar: pakai data petugas
            baru.append(_sisipkan(paket_id, petugas["id"] if petugas else None, petugas or manual))
    if baru:
        tandai_diubah(paket_id)
    ambil_db().commit()
    return baru, kembar


def simpan_pegawai(orang, bulan, kunci_tanggal, resign, pasangan, manual=None):
    """Samakan tanggal pegawai dengan `kunci_tanggal` {(tanggal, sesi)}, lalu pasangkan foto lama.
    pasangan: {foto_id: (tanggal, sesi) | None}. Tanggal di luar periode dibuang. Foto dari tanggal yang dilepas menjadi
    belum dipasangkan. Satu presensi hanya untuk SATU foto: yang kedua menjadi belum dipasangkan. Tanpa commit. Mengembalikan True bila ada perubahan."""
    db = ambil_db()
    ingin = {(t, s) for t, s in kunci_tanggal if t.startswith(bulan + "-") and s in teks.SESI}
    ada = {(t["tanggal"], t["sesi"]): t["id"] for t in orang["tanggal"]}
    berubah = ingin != set(ada) or bool(resign) != bool(orang["resign"])
    for k in set(ada) - ingin:
        db.execute("DELETE FROM presensi_tanggal WHERE id = ?", (ada.pop(k),))
    for t, s in sorted(ingin - set(ada)):
        ada[t, s] = db.execute("INSERT INTO presensi_tanggal (pegawai_id, tanggal, sesi) VALUES (?, ?, ?)",
                               (orang["id"], t, s)).lastrowid
    terpakai = {f["tanggal_id"] for f in orang["foto"] if f["tanggal_id"] and f["id"] not in pasangan}
    for f in orang["foto"]:
        if f["id"] in pasangan:
            tujuan = ada.get(pasangan[f["id"]])
            if tujuan in terpakai:
                tujuan = None
            elif tujuan:
                terpakai.add(tujuan)
            if tujuan != f["tanggal_id"]:
                db.execute("UPDATE presensi_foto SET tanggal_id = ? WHERE id = ?", (tujuan, f["id"]))
                berubah = True
    db.execute("UPDATE presensi_pegawai SET resign = ? WHERE id = ?", (1 if resign else 0, orang["id"]))
    if manual and orang["petugas_id"] is None and any(manual[k] != orang[k] for k in ("nama", "nip", "jabatan")):
        db.execute("UPDATE presensi_pegawai SET nama = ?, nip = ?, jabatan = ? WHERE id = ?",
                   (manual["nama"], manual["nip"], manual["jabatan"], orang["id"]))
        berubah = True
    if berubah:
        tandai_diubah(orang["paket_id"])
    return berubah


def hapus_pegawai(orang):
    db = ambil_db()
    db.execute("DELETE FROM presensi_pegawai WHERE id = ?", (orang["id"],))
    tandai_diubah(orang["paket_id"])
    db.commit()
    _hapus_berkas_foto(orang["paket_id"], [f["berkas"] for f in orang["foto"]])


# ---------- Foto ----------
def tambah_foto(orang, data, nama_asli):
    """Olah & simpan satu foto (GalatFoto bila tidak valid), lalu tebak pasangannya dari nama berkas: hanya bila tanggal
    itu memang dicentang dan belum punya foto. Mengembalikan True bila langsung berpasangan. Tanpa commit."""
    hasil = olah_foto(data)
    folder = folder_paket(orang["paket_id"]) / "foto"
    folder.mkdir(parents=True, exist_ok=True)
    nama = secrets.token_hex(12) + hasil.akhiran
    (folder / nama).write_bytes(hasil.data)
    db = ambil_db()
    pasangan = None
    tebakan = teks.tebak_waktu(nama_asli)
    if tebakan:
        kosong = db.execute("SELECT id, sesi FROM presensi_tanggal t WHERE pegawai_id = ? AND tanggal = ? AND NOT EXISTS "
                            "(SELECT 1 FROM presensi_foto f WHERE f.tanggal_id = t.id)", (orang["id"], tebakan[0])).fetchall()
        cocok = [b["id"] for b in kosong if tebakan[1] in (None, b["sesi"])]
        pasangan = cocok[0] if len(cocok) == 1 else None
    db.execute("INSERT INTO presensi_foto (pegawai_id, tanggal_id, berkas, nama_asli) VALUES (?, ?, ?, ?)",
               (orang["id"], pasangan, nama, nama_asli[:200]))
    tandai_diubah(orang["paket_id"])
    return pasangan is not None


def hapus_foto(foto):
    db = ambil_db()
    db.execute("DELETE FROM presensi_foto WHERE id = ?", (foto["id"],))
    tandai_diubah(foto["paket_id"])
    db.commit()
    _hapus_berkas_foto(foto["paket_id"], [foto["berkas"]])


# ---------- Buat berkas ----------
def _foto_terpakai(pegawai):
    """[(jalur, nama pegawai)] foto yang sudah berpasangan tanggal, urut seperti tabel."""
    foto = [(jalur_foto(f), o["nama"]) for o in pegawai if not o["resign"] for f in o["foto"] if f["tanggal_id"]]
    if any(jalur is None for jalur, _ in foto):
        raise GalatBerkas("Ada berkas foto yang hilang dari folder data. Hapus lalu unggah ulang fotonya.")
    return foto


def pratinjau_foto(paket, pegawai, per_halaman):
    """Byte PDF lembar foto saja, dengan mutu yang sama seperti di PDF gabungan; None bila belum ada foto. Tidak disimpan."""
    foto = _foto_terpakai(pegawai)
    return gabungan.buat([], foto, f"Lembar foto {paket['periode']}", per_halaman,
                         gabungan.BATAS - gabungan.PERKIRAAN_SURAT) if foto else None


def _susun(paket, pegawai, kerja, dengan_gabungan=True):
    """Tulis semua dokumen paket ke folder kerja. Mengembalikan catatan (None = lengkap)."""
    ttd = paket["penandatangan"]
    umum = {"periode": paket["periode"], "ttd_jabatan": ttd["jabatan"], "ttd_nama": ttd["nama"],
            "ttd_pangkat": ttd.get("pangkat", ""), "ttd_nip": ttd.get("nip", "")}
    jalur_docx, catatan = [], None
    for jenis in progres.tiap(SURAT, "Menyusun surat…", 8):
        tujuan = kerja / f"{teks.nama_berkas(jenis, paket['bulan'])}.docx"
        tanggal = paket[f"{jenis}_tanggal"]
        nilai = {**umum, "nomor": paket[f"{jenis}_nomor"],
                 # Nota dinas tanpa tanggal dibiarkan kosong seperti contoh; surat lain "Medan,      <tahun>"
                 "tanggal": "" if jenis == "nota" and not tanggal else teks.tanggal_surat(tanggal, paket["bulan"])}
        dokumen.buat_word(Path(current_app.config["FOLDER_TEMPLAT"]) / NAMA_TEMPLAT[jenis], tujuan, nilai,
                          pegawai if jenis == "keterangan" else None)
        jalur_docx.append(tujuan)
    if paket["format_keluaran"] in ("pdf", "keduanya"):
        progres.tahap("Membuat PDF…", 45, len(jalur_docx))
        hasil = pdf.konversi_ke_pdf(jalur_docx, kerja, lambda n, _: progres.maju(n))
        if not all(j.with_suffix(".pdf").is_file() for j in jalur_docx):
            catatan = (hasil.galat or "Sebagian PDF tidak dapat dibuat.") + " Hasil tersedia dalam bentuk Word."
    foto = _foto_terpakai(pegawai)
    if foto:
        progres.tahap("Menyusun foto…", 60)
        nama = teks.nama_berkas("foto", paket["bulan"])
        foto_pdf.buat_pdf(foto, kerja / f"{nama}.pdf", nama[3:], paket["foto_per_halaman"])
    if paket["format_keluaran"] in ("pdf", "keduanya") and dengan_gabungan and not catatan:
        progres.tahap("Menggabungkan…", 95)
        nama = teks.nama_berkas("gabungan", paket["bulan"])
        isi = gabungan.buat([j.with_suffix(".pdf") for j in jalur_docx], foto, nama, paket["foto_per_halaman"])
        (kerja / f"{nama}.pdf").write_bytes(isi)
        if len(isi) > 1_000_000:
            catatan = f"PDF gabungan melebihi 1 MB karena fotonya terlalu banyak ({len(foto)} foto)."
    return catatan


def susun_pratinjau(paket, pegawai, kerja):
    """[(label, jalur)] tiap dokumen untuk Buka Pratinjau (Word bila PDF gagal: dicoba lagi & dijelaskan app/cetak.py).
    Tanpa PDF gabungan karena isinya sama; tidak menyimpan apa pun."""
    _susun({**paket, "format_keluaran": "keduanya"}, pegawai, kerja, dengan_gabungan=False)
    hasil = []
    for jenis, label in teks.JENIS.items():
        dasar = teks.nama_berkas(jenis, paket["bulan"])
        jalur = next((j for j in (kerja / f"{dasar}.pdf", kerja / f"{dasar}.docx") if j.is_file()), None)
        if jalur:
            hasil.append((label, jalur))
    return hasil


def buat_berkas(paket, pegawai):
    """Buat ulang semua berkas paket. Berkas lama baru diganti setelah semuanya jadi; ada yang sedang dibuka ->
    GalatBerkas dan tidak ada yang berubah. Mengembalikan catatan (None = lengkap)."""
    akar_tmp = Path(current_app.instance_path) / "tmp" / "presensi"
    akar_tmp.mkdir(parents=True, exist_ok=True)
    kerja = Path(tempfile.mkdtemp(prefix="kerja-", dir=akar_tmp))
    db = ambil_db()
    try:
        catatan = _susun(paket, pegawai, kerja)
        progres.tahap("Menyimpan…", 98)
        db.execute("DELETE FROM presensi_berkas WHERE paket_id = ?", (paket["id"],))
        for jenis in teks.JENIS:
            dasar = teks.nama_berkas(jenis, paket["bulan"])
            ada_docx, ada_pdf = (kerja / f"{dasar}.docx").is_file(), (kerja / f"{dasar}.pdf").is_file()
            if ada_docx and ada_pdf and paket["format_keluaran"] == "pdf":
                (kerja / f"{dasar}.docx").unlink()
                ada_docx = False
            if ada_docx or ada_pdf:
                db.execute("INSERT INTO presensi_berkas (paket_id, jenis, nama_docx, nama_pdf) VALUES (?, ?, ?, ?)",
                           (paket["id"], jenis, f"{dasar}.docx" if ada_docx else None, f"{dasar}.pdf" if ada_pdf else None))
        db.execute("UPDATE presensi_paket SET status = ?, catatan = ?, perlu_buat = 0 WHERE id = ?",
                   ("sebagian" if catatan else "sukses", catatan, paket["id"]))
        _ganti_isi_folder(folder_paket(paket["id"]) / "hasil", kerja)
        db.commit()
        return catatan
    except Exception:
        db.rollback()
        raise
    finally:
        shutil.rmtree(kerja, ignore_errors=True)
