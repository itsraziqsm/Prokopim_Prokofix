"""Perkecil Berkas — logika murni tanpa Flask (mudah diuji).

Mengecilkan PDF, Word (.docx), dan foto (JPG/PNG/WebP) dengan mengompres GAMBAR di dalamnya. Hanya Pillow + pypdf
(Python murni, sama di Windows & Ubuntu); tanpa program eksternal. Berkas asli tidak pernah diubah: hasil selalu
ditulis ke berkas lain.

Isi:
    TINGKAT, LANTAI_*, tangga_target()   tabel parameter (sisi gambar maks. & kualitas JPEG)
    Pengaturan                            pilihan pengguna (mode tingkat/target, format foto)
    jenis_dari_nama(), periksa_berkas()   jenis & validasi unggahan (signature, isi)
    perkecil(sumber, jenis, tujuan, pengaturan) -> Hasil(status, ukuran, ekstensi, keterangan)

Aturan penting:
    - PDF: PdfWriter(clone_from=...) agar bookmark/metadata/form tetap. Gambar DIGANTI hanya bila hasilnya lebih
      kecil. Dilewati: gambar bermasker (/SMask, /Mask, /ImageMask), JBIG2/CCITT/JPX, bukan 8 bit, ruang warna selain
      DeviceRGB/DeviceGray/ICCBased(N=1|3), ber-/Decode, dan gambar kecil. Lalu content stream dikompres dan objek
      kembar digabung.
    - PDF bertanda tangan elektronik (field /Sig terisi, atau /Perms) DILEWATI: mengubah isi membuat TTE tidak sah.
      ASUMSI belum terverifikasi: TTE BSrE tersimpan sebagai signature field PDF standar.
    - PDF terenkripsi DILEWATI (yang bersandi sudah ditolak saat unggah, sama seperti Gabungkan PDF).
    - Word: hanya word/media/*.jpg|jpeg|png. PNG diubah ke JPEG hanya bila tidak transparan DAN JPEG-nya kurang dari
      setengah ukuran PNG (gambar foto, bukan tangkapan layar); bila diubah, semua .rels yang menunjuk gambar itu
      (dokumen, header, footer, ...) dan [Content_Types].xml diperbarui. Dokumen Word bertanda tangan dilewati.
    - Foto: format "sama" atau "jpg"; foto transparan tetap PNG/WebP. EXIF & profil warna dipertahankan (orientasi
      tidak diubah, jadi foto tetap tegak).
"""
import io
import logging
import posixpath
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, IndirectObject, NameObject, NumberObject

logging.getLogger("pypdf").setLevel(logging.ERROR)

# ---------- Tabel parameter (satu tempat; ubah di sini saja) ----------
TINGKAT = {
    "ringan": {"label": "Ringan", "sisi": 2400, "kualitas": 85},
    "sedang": {"label": "Sedang", "sisi": 1800, "kualitas": 75},
    "kuat": {"label": "Kuat", "sisi": 1280, "kualitas": 60},
}
TINGKAT_BAWAAN = "sedang"
LANTAI_SISI = 1000            # mode target: sisi gambar tidak diturunkan di bawah ini
LANTAI_KUALITAS = 40          # mode target: kualitas JPEG tidak diturunkan di bawah ini
MAKS_PERCOBAAN = 8            # mode target: batas jumlah percobaan per berkas
TARGET_PILIHAN = {"500k": 500 * 1024, "1m": 1024 * 1024, "2m": 2 * 1024 * 1024}
TARGET_MIN = 50 * 1024        # isian target sendiri: 50 KB s.d. 50 MB
TARGET_MAKS = 50 * 1024 * 1024

GAMBAR_KECIL_SISI = 128       # gambar dengan sisi terpendek di bawah ini tidak disentuh
GAMBAR_KECIL_BYTE = 20 * 1024 # ... atau yang datanya di bawah 20 KB
RASIO_PNG_KE_JPEG = 0.5       # Word: PNG diubah ke JPEG hanya bila JPEG < 50% PNG

ENTRI_ZIP_MAKS = 5000                      # .docx: batas jumlah isi arsip
TERDEKOMPRESI_MAKS = 600 * 1024 * 1024     # .docx: cegah "zip bomb"

EKSTENSI_JENIS = {".pdf": "pdf", ".docx": "docx", ".jpg": "foto", ".jpeg": "foto", ".png": "foto", ".webp": "foto"}
FORMAT_FOTO = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}

# Status hasil per berkas (kunci -> label tampilan)
STATUS = {
    "diperkecil": "Diperkecil",
    "optimal": "Sudah optimal",
    "target": "Target tak tercapai",
    "dilewati": "Dilewati",
    "gagal": "Gagal",
}

_CT_MAKRO = "application/vnd.ms-word.document.macroEnabled.main+xml"
_NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"


class GalatBerkas(Exception):
    """Berkas tidak bisa dipakai; pesan aman untuk pengguna."""


class Lewati(Exception):
    """Berkas sengaja tidak diubah (mis. bertanda tangan elektronik); pesan aman untuk pengguna."""


@dataclass
class Pengaturan:
    mode: str = "tingkat"                 # "tingkat" | "target"
    tingkat: str = TINGKAT_BAWAAN
    target_byte: int = 0
    format_foto: str = "sama"             # "sama" | "jpg"

    def ke_dict(self):
        return {"mode": self.mode, "tingkat": self.tingkat, "target_byte": self.target_byte,
                "format_foto": self.format_foto}

    @classmethod
    def dari_dict(cls, data):
        return cls(**{k: data[k] for k in ("mode", "tingkat", "target_byte", "format_foto") if k in data})

    def langkah(self):
        """Daftar (sisi, kualitas) yang dicoba berurutan."""
        if self.mode == "target":
            return tangga_target()
        t = TINGKAT[self.tingkat]
        return [(t["sisi"], t["kualitas"])]


@dataclass
class Hasil:
    status: str                           # kunci STATUS
    ukuran: int = 0                       # ukuran berkas hasil (0 bila tidak ada hasil)
    ekstensi: str = ""                    # ekstensi berkas hasil (bisa berubah, mis. .png -> .jpg)
    keterangan: str = ""
    catatan: list = field(default_factory=list)


def tangga_target():
    """Langkah mode target, dari ringan ke lantai: semua tingkat di TINGKAT (urut makin kuat), lalu kualitas
    turun 10 dan sisi turun 15% bergantian sampai lantai q40 / 1000 px. Maks. MAKS_PERCOBAAN langkah."""
    langkah = [(t["sisi"], t["kualitas"]) for t in sorted(TINGKAT.values(), key=lambda t: -t["kualitas"])]
    sisi, kualitas = langkah[-1]
    while (sisi, kualitas) != (LANTAI_SISI, LANTAI_KUALITAS):
        kualitas = max(LANTAI_KUALITAS, kualitas - 10)
        sisi = max(LANTAI_SISI, int(sisi * 0.85))
        langkah.append((sisi, kualitas))
    if len(langkah) > MAKS_PERCOBAAN:            # lantai selalu termasuk sebagai langkah terakhir
        langkah = langkah[:MAKS_PERCOBAAN - 1] + [langkah[-1]]
    return langkah


def target_dari_isian(pilihan, angka="", satuan="KB"):
    """Target dalam byte dari chip (500k/1m/2m) atau isian angka + KB/MB. ValueError dengan pesan ramah."""
    if pilihan in TARGET_PILIHAN:
        return TARGET_PILIHAN[pilihan]
    teks = (angka or "").strip().replace(",", ".")
    try:
        nilai = float(teks)
    except ValueError:
        raise ValueError("Isi target ukuran dengan angka, mis. 800.") from None
    if nilai != nilai or nilai <= 0:            # NaN / nol / negatif
        raise ValueError("Target ukuran harus lebih dari 0.")
    byte = int(nilai * (1024 * 1024 if satuan == "MB" else 1024))
    if not TARGET_MIN <= byte <= TARGET_MAKS:
        raise ValueError("Target ukuran antara 50 KB dan 50 MB.")
    return byte


# ---------- Jenis & validasi unggahan ----------
def jenis_dari_nama(nama):
    """'pdf' | 'docx' | 'foto', atau GalatBerkas dengan pesan yang jelas (termasuk .doc dan .docm)."""
    akhiran = Path(nama).suffix.lower()
    if akhiran == ".doc":
        raise GalatBerkas("format .doc lama tidak didukung; simpan ulang sebagai .docx")
    if akhiran == ".docm":
        raise GalatBerkas(".docm berisi makro dan tidak didukung")
    if akhiran not in EKSTENSI_JENIS:
        raise GalatBerkas("bukan PDF, Word (.docx), JPG, PNG, atau WebP")
    return EKSTENSI_JENIS[akhiran]


def tanda_cocok(jenis, awal):
    """True bila byte awal berkas sesuai jenisnya (bukan sekadar ekstensi)."""
    if jenis == "pdf":
        return b"%PDF-" in awal[:1024]
    if jenis == "docx":
        return awal[:4] == b"PK\x03\x04"
    return (awal[:3] == b"\xff\xd8\xff" or awal[:8] == b"\x89PNG\r\n\x1a\n"
            or (awal[:4] == b"RIFF" and awal[8:12] == b"WEBP"))


def periksa_berkas(jalur, jenis):
    """Validasi isi berkas yang sudah tersimpan; GalatBerkas bila rusak/tidak didukung."""
    if jenis == "pdf":
        # Aturan yang sama dengan Gabungkan PDF: rusak, terkunci kata sandi, atau tanpa halaman ditolak
        from ..gabung_dokumen import penggabung
        try:
            penggabung.periksa_pdf(jalur)
        except penggabung.GalatBerkas as e:
            raise GalatBerkas(str(e)) from None
    elif jenis == "docx":
        _periksa_docx(jalur)
    else:
        try:
            with Image.open(jalur) as gambar:
                if gambar.format not in FORMAT_FOTO:
                    raise GalatBerkas("bukan foto JPG, PNG, atau WebP")
                gambar.verify()
        except GalatBerkas:
            raise
        except Image.DecompressionBombError:
            raise GalatBerkas("ukuran piksel foto terlalu besar") from None
        except Exception:
            raise GalatBerkas("foto rusak atau tidak dapat dibaca") from None


def _periksa_docx(jalur):
    try:
        with zipfile.ZipFile(jalur) as arsip:
            isi = arsip.infolist()
            nama = {i.filename for i in isi}
            if len(isi) > ENTRI_ZIP_MAKS or sum(i.file_size for i in isi) > TERDEKOMPRESI_MAKS:
                raise GalatBerkas("isi dokumen terlalu besar")
            if "[Content_Types].xml" not in nama or "word/document.xml" not in nama:
                raise GalatBerkas("bukan dokumen Word (.docx) yang sah")
            if _CT_MAKRO.encode() in arsip.read("[Content_Types].xml") or "word/vbaProject.bin" in nama:
                raise GalatBerkas("dokumen berisi makro dan tidak didukung")
    except GalatBerkas:
        raise
    except (zipfile.BadZipFile, OSError, KeyError, RuntimeError):
        raise GalatBerkas("dokumen Word rusak atau terkunci kata sandi") from None


# ---------- Proses utama ----------
def perkecil(sumber, jenis, tujuan, pengaturan):
    """Kecilkan `sumber` (tidak diubah) ke berkas `tujuan` (ekstensi boleh diganti fungsi ini; lihat Hasil.ekstensi).

    Mode tingkat: satu percobaan. Mode target: langkah tangga_target() sampai hasil <= target; bila lantai tercapai
    tapi masih di atas target, hasil terkecil yang dipakai (status "target"). Bila hasil >= asli, salinan asli yang
    dipakai (status "optimal"). Dilewati/gagal: tidak ada berkas hasil."""
    sumber, tujuan = Path(sumber), Path(tujuan)
    data = sumber.read_bytes()
    asli = len(data)
    ekstensi_asli = sumber.suffix.lower()
    try:
        if jenis == "pdf":
            persiapan = _siapkan_pdf(data)
        elif jenis == "docx":
            persiapan = _siapkan_docx(data)
        else:
            persiapan = _siapkan_foto(data, pengaturan)
    except Lewati as e:
        return Hasil("dilewati", keterangan=str(e))
    except GalatBerkas as e:
        return Hasil("gagal", keterangan=str(e))

    def salin_asli(keterangan):
        tujuan.write_bytes(data)
        return Hasil("optimal", asli, ekstensi_asli, keterangan)

    target = pengaturan.target_byte if pengaturan.mode == "target" else 0
    if target and asli <= target:
        return salin_asli("Sudah di bawah target.")

    terbaik = None              # (bytes, ekstensi)
    for sisi, kualitas in pengaturan.langkah():
        if jenis == "pdf":
            hasil = (_coba_pdf(persiapan, sisi, kualitas), ".pdf")
        elif jenis == "docx":
            hasil = (_coba_docx(persiapan, sisi, kualitas), ".docx")
        else:
            hasil = _coba_foto(persiapan, sisi, kualitas)
        if terbaik is None or len(hasil[0]) < len(terbaik[0]):
            terbaik = hasil
        if not target or len(terbaik[0]) <= target:
            break

    catatan = persiapan.get("catatan", []) if isinstance(persiapan, dict) else []
    if len(terbaik[0]) >= asli:
        hasil = salin_asli("Tidak ada yang bisa dikecilkan lagi; salinan asli yang dipakai.")
        hasil.catatan = catatan
        return hasil
    tujuan.write_bytes(terbaik[0])
    status = "target" if target and len(terbaik[0]) > target else "diperkecil"
    keterangan = "Sudah di batas kualitas terendah." if status == "target" else ""
    return Hasil(status, len(terbaik[0]), terbaik[1], keterangan, catatan)


# ---------- PDF ----------
def _siapkan_pdf(data):
    try:
        pembaca = PdfReader(io.BytesIO(data), strict=False)
        if pembaca.is_encrypted:
            raise Lewati("PDF terenkripsi; tidak diubah agar perlindungannya tetap.")
        if ada_tanda_tangan(pembaca):
            raise Lewati("PDF bertanda tangan elektronik; mengubahnya membuat tanda tangan tidak sah.")
        len(pembaca.pages)
    except Lewati:
        raise
    except Exception:
        raise GalatBerkas("PDF rusak atau tidak dapat dibaca") from None
    return {"data": data}


def ada_tanda_tangan(pembaca):
    """True bila PDF punya signature field (/FT /Sig) yang TERISI (/V), atau kamus /Perms (DocMDP/UR)."""
    akar = pembaca.trailer["/Root"].get_object()
    if "/Perms" in akar:
        return True
    tumpukan = []
    form = akar.get("/AcroForm")
    if form is not None:
        tumpukan.extend(form.get_object().get("/Fields", []) or [])
    for halaman in pembaca.pages:
        tumpukan.extend(halaman.get("/Annots", []) or [])
    dilihat, langkah = set(), 0
    while tumpukan and langkah < 20000:
        langkah += 1
        acuan = tumpukan.pop()
        kunci = (acuan.idnum, acuan.generation) if isinstance(acuan, IndirectObject) else id(acuan)
        if kunci in dilihat:
            continue
        dilihat.add(kunci)
        objek = acuan.get_object()
        if not hasattr(objek, "get"):
            continue
        jenis_field, induk = objek.get("/FT"), objek.get("/Parent")
        while jenis_field is None and induk is not None:          # /FT bisa diwarisi dari induk
            induk = induk.get_object()
            jenis_field, induk = induk.get("/FT"), induk.get("/Parent")
        if jenis_field == "/Sig" and objek.get("/V") is not None:
            return True
        tumpukan.extend(objek.get("/Kids", []) or [])
    return False


def _coba_pdf(persiapan, sisi, kualitas):
    pembaca = PdfReader(io.BytesIO(persiapan["data"]), strict=False)
    penulis = PdfWriter(clone_from=pembaca)          # bookmark, metadata, form, dsb. ikut
    dilihat = set()
    for halaman in penulis.pages:
        _olah_sumber_daya(halaman.get("/Resources"), dilihat, sisi, kualitas, 0)
    for halaman in penulis.pages:
        try:
            halaman.compress_content_streams()
        except Exception:      # content stream aneh: biarkan apa adanya
            pass
    # Tanpa argumen: nama parameternya berbeda antarversi pypdf (remove_identicals/remove_duplicates)
    penulis.compress_identical_objects()
    keluar = io.BytesIO()
    penulis.write(keluar)
    return keluar.getvalue()


def _olah_sumber_daya(sumber_daya, dilihat, sisi, kualitas, kedalaman):
    if sumber_daya is None or kedalaman > 8:
        return
    xobjek = sumber_daya.get_object().get("/XObject")
    if xobjek is None:
        return
    for acuan in xobjek.get_object().values():
        if not isinstance(acuan, IndirectObject) or acuan.idnum in dilihat:
            continue
        dilihat.add(acuan.idnum)
        objek = acuan.get_object()
        subtipe = objek.get("/Subtype")
        if subtipe == "/Form":                    # gambar di dalam form XObject
            _olah_sumber_daya(objek.get("/Resources"), dilihat, sisi, kualitas, kedalaman + 1)
        elif subtipe == "/Image":
            try:
                _ganti_gambar_pdf(objek, sisi, kualitas)
            except Exception:     # satu gambar bermasalah tidak menggagalkan berkas
                pass


def _daftar_filter(objek):
    f = objek.get("/Filter")
    if f is None:
        return []
    f = f.get_object()
    return [str(x) for x in f] if isinstance(f, ArrayObject) else [str(f)]


def _ruang_warna_aman(objek):
    cs = objek.get("/ColorSpace")
    if cs is None:
        return False
    cs = cs.get_object()
    if cs in ("/DeviceRGB", "/DeviceGray"):
        return True
    if isinstance(cs, ArrayObject) and len(cs) == 2 and cs[0] == "/ICCBased":
        return cs[1].get_object().get("/N") in (1, 3)
    return False


def _ganti_gambar_pdf(objek, sisi, kualitas):
    """Ganti data gambar dengan JPEG yang lebih kecil, di tempat (objek yang sama, acuan tetap). True bila diganti."""
    if "/SMask" in objek or "/Mask" in objek or objek.get("/ImageMask"):
        return False
    if any(f in ("/JBIG2Decode", "/CCITTFaxDecode", "/JPXDecode") for f in _daftar_filter(objek)):
        return False
    if objek.get("/BitsPerComponent") != 8 or "/Decode" in objek or not _ruang_warna_aman(objek):
        return False
    lebar, tinggi = int(objek.get("/Width", 0)), int(objek.get("/Height", 0))
    data_lama = objek._data
    if min(lebar, tinggi) < GAMBAR_KECIL_SISI or len(data_lama) < GAMBAR_KECIL_BYTE:
        return False
    gambar = objek.decode_as_image()
    if gambar.mode not in ("RGB", "L"):
        return False
    if max(gambar.size) > sisi:
        gambar = gambar.copy()
        gambar.thumbnail((sisi, sisi), Image.Resampling.LANCZOS)
    keluar = io.BytesIO()
    gambar.save(keluar, "JPEG", quality=kualitas, optimize=True)
    baru = keluar.getvalue()
    if len(baru) >= len(data_lama):
        return False
    for kunci in ("/Filter", "/DecodeParms", "/Length"):
        if kunci in objek:
            del objek[NameObject(kunci)]
    objek[NameObject("/Filter")] = NameObject("/DCTDecode")
    objek[NameObject("/Width")] = NumberObject(gambar.width)
    objek[NameObject("/Height")] = NumberObject(gambar.height)
    objek[NameObject("/BitsPerComponent")] = NumberObject(8)
    objek._data = baru
    if hasattr(objek, "decoded_self"):
        objek.decoded_self = None
    return True


# ---------- Word (.docx) ----------
def _siapkan_docx(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as arsip:
            nama = arsip.namelist()
    except zipfile.BadZipFile:
        raise GalatBerkas("dokumen Word rusak") from None
    if any(n.startswith("_xmlsignatures/") for n in nama):
        raise Lewati("Dokumen Word bertanda tangan digital; mengubahnya membuat tanda tangan tidak sah.")
    return {"data": data}


def _coba_docx(persiapan, sisi, kualitas):
    sumber = zipfile.ZipFile(io.BytesIO(persiapan["data"]))
    daftar = sumber.infolist()
    semua_nama = {i.filename for i in daftar}
    isi_baru, ganti_nama = {}, {}         # nama lama -> bytes baru; nama lama -> nama baru (format berubah)
    for info in daftar:
        nama = info.filename
        akhiran = posixpath.splitext(nama)[1].lower()
        if not nama.startswith("word/media/") or akhiran not in (".jpg", ".jpeg", ".png"):
            continue
        lama = sumber.read(info)
        try:
            hasil = _kecilkan_gambar_docx(lama, akhiran, sisi, kualitas)
        except Exception:     # gambar rusak / format aneh: biarkan apa adanya
            continue
        if hasil is None:
            continue
        baru, akhiran_baru = hasil
        isi_baru[nama] = baru
        if akhiran_baru != akhiran:
            dasar, n = posixpath.splitext(nama)[0], 1
            calon = dasar + akhiran_baru
            while calon in semua_nama:
                calon = f"{dasar}_{n}{akhiran_baru}"
                n += 1
            semua_nama.add(calon)
            ganti_nama[nama] = calon
    if ganti_nama:
        for info in daftar:
            if info.filename.endswith(".rels"):
                isi_baru[info.filename] = _perbarui_rels(info.filename, sumber.read(info), ganti_nama)
        isi_baru["[Content_Types].xml"] = _perbarui_jenis_isi(sumber.read("[Content_Types].xml"), ganti_nama)
    keluar = io.BytesIO()
    with zipfile.ZipFile(keluar, "w") as tujuan:
        for info in daftar:          # urutan entri dipertahankan ([Content_Types].xml tetap pertama)
            nama = info.filename
            info_baru = zipfile.ZipInfo(ganti_nama.get(nama, nama), date_time=info.date_time)
            info_baru.compress_type = info.compress_type
            info_baru.external_attr = info.external_attr
            tujuan.writestr(info_baru, isi_baru[nama] if nama in isi_baru else sumber.read(info))
    sumber.close()
    return keluar.getvalue()


def _kecilkan_gambar_docx(lama, akhiran, sisi, kualitas):
    """(bytes baru, akhiran) bila lebih kecil, atau None. JPEG tetap JPEG (EXIF/ICC dipertahankan); PNG tetap PNG
    kecuali tidak transparan dan JPEG-nya < RASIO_PNG_KE_JPEG ukuran PNG."""
    with Image.open(io.BytesIO(lama)) as gambar:
        gambar.load()
        if min(gambar.size) < GAMBAR_KECIL_SISI or len(lama) < GAMBAR_KECIL_BYTE:
            return None
        if gambar.format == "JPEG":
            baru = _simpan(gambar, "JPEG", sisi, kualitas)
            hasil = (baru, akhiran)
        elif gambar.format == "PNG":
            png = _simpan(gambar, "PNG", sisi, kualitas)
            hasil = (png, akhiran)
            if not _transparan(gambar):
                jpeg = _simpan(gambar, "JPEG", sisi, kualitas)
                if len(jpeg) < len(png) * RASIO_PNG_KE_JPEG:
                    hasil = (jpeg, ".jpeg")
        else:
            return None
    return hasil if len(hasil[0]) < len(lama) else None


def _target_relatif(bagian_rels, target):
    """Jalur mutlak dalam paket dari Target relatif di berkas .rels (mis. word/_rels/header1.xml.rels)."""
    folder_sumber = posixpath.dirname(posixpath.dirname(bagian_rels))   # word/_rels/x.rels -> word
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(folder_sumber, target))


def _perbarui_rels(nama_rels, isi, ganti_nama):
    akar = etree.fromstring(isi)
    berubah = False
    for rel in akar.iter(f"{{{_NS_REL}}}Relationship"):
        if rel.get("TargetMode") == "External":
            continue
        target = rel.get("Target", "")
        jalur = _target_relatif(nama_rels, target)
        if jalur in ganti_nama:
            baru = posixpath.basename(ganti_nama[jalur])
            rel.set("Target", target[: len(target) - len(posixpath.basename(target))] + baru)
            berubah = True
    if not berubah:
        return isi
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


def _perbarui_jenis_isi(isi, ganti_nama):
    akar = etree.fromstring(isi)
    ada_default = {d.get("Extension", "").lower() for d in akar.iter(f"{{{_NS_CT}}}Default")}
    for override in akar.iter(f"{{{_NS_CT}}}Override"):
        nama = override.get("PartName", "").lstrip("/")
        if nama in ganti_nama:
            override.set("PartName", "/" + ganti_nama[nama])
            override.set("ContentType", "image/jpeg")
    for baru in ganti_nama.values():
        akhiran = posixpath.splitext(baru)[1].lstrip(".").lower()
        if akhiran not in ada_default:
            elemen = etree.SubElement(akar, f"{{{_NS_CT}}}Default")
            elemen.set("Extension", akhiran)
            elemen.set("ContentType", "image/jpeg")
            ada_default.add(akhiran)
            # Default sebaiknya sebelum Override (urutan skema); pindahkan ke posisi pertama
            akar.remove(elemen)
            akar.insert(0, elemen)
    return etree.tostring(akar, xml_declaration=True, encoding="UTF-8", standalone=True)


# ---------- Foto ----------
def _transparan(gambar):
    if gambar.mode in ("RGBA", "LA", "PA"):
        return gambar.getchannel("A").getextrema()[0] < 255
    return "transparency" in gambar.info


def _siapkan_foto(data, pengaturan):
    try:
        gambar = Image.open(io.BytesIO(data))
        if getattr(gambar, "n_frames", 1) > 1:
            raise Lewati("Foto bergerak (animasi) tidak diubah.")
        gambar.load()
    except Lewati:
        raise
    except Image.DecompressionBombError:
        raise GalatBerkas("ukuran piksel foto terlalu besar") from None
    except (UnidentifiedImageError, OSError, ValueError):
        raise GalatBerkas("foto rusak atau tidak dapat dibaca") from None
    format_asli = gambar.format
    if format_asli not in FORMAT_FOTO:
        raise GalatBerkas("bukan foto JPG, PNG, atau WebP")
    catatan = []
    format_hasil = format_asli
    if pengaturan.format_foto == "jpg" and format_asli != "JPEG":
        if _transparan(gambar):
            catatan.append(f"Tetap {FORMAT_FOTO[format_asli][1:].upper()} karena transparan.")
        else:
            format_hasil = "JPEG"
    return {"gambar": gambar, "format": format_hasil, "catatan": catatan}


def _coba_foto(persiapan, sisi, kualitas):
    fmt = persiapan["format"]
    return _simpan(persiapan["gambar"], fmt, sisi, kualitas), FORMAT_FOTO[fmt]


def _simpan(gambar, fmt, sisi, kualitas):
    """Simpan ke bytes dengan format `fmt`: sisi terpanjang maks. `sisi`, kualitas JPEG/WebP `kualitas`.
    EXIF (termasuk orientasi) dan profil warna ICC ikut disimpan agar foto tetap tegak dan warnanya sama."""
    info = gambar.info
    if max(gambar.size) > sisi:
        kerja = gambar.copy()
        if kerja.mode == "P":
            kerja = kerja.convert("RGBA" if _transparan(gambar) else "RGB")
        kerja.thumbnail((sisi, sisi), Image.Resampling.LANCZOS)
    else:
        kerja = gambar
    opsi = {}
    if info.get("icc_profile"):
        opsi["icc_profile"] = info["icc_profile"]
    if info.get("exif") and fmt in ("JPEG", "WEBP"):
        opsi["exif"] = info["exif"]
    if fmt == "JPEG":
        if kerja.mode not in ("RGB", "L", "CMYK"):
            kerja = kerja.convert("RGB")
        opsi.update(quality=kualitas, optimize=True)
    elif fmt == "WEBP":
        opsi.update(quality=kualitas, method=4)
    else:
        opsi.update(optimize=True)
    keluar = io.BytesIO()
    kerja.save(keluar, fmt, **opsi)
    return keluar.getvalue()
