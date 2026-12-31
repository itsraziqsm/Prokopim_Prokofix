"""Konversi .docx (dan .xlsx buatan aplikasi) -> .pdf TANPA paket Python tambahan.

Urutan pengonversi:
    1. Windows dengan Microsoft Word terpasang -> PowerShell + COM (Word dibuka SEKALI untuk semua berkas)
    2. LibreOffice (`soffice --headless`) -> Linux/Ubuntu, atau Windows tanpa Word
Berkas .xlsx: Microsoft Excel dengan cara yang sama, lalu LibreOffice (Calc).
Bila tidak ada keduanya, konversi dilewati dan pemanggil tetap memakai hasil Word.
"""
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

PESAN_TIDAK_ADA = ("PDF tidak dibuat karena Microsoft Word maupun LibreOffice tidak ditemukan. "
                   "Pasang LibreOffice (Ubuntu: sudo apt install libreoffice-writer) atau Microsoft Word, "
                   "lalu proses ulang berkas ini.")

# Skrip PowerShell: buka Word sekali, konversi semua berkas dalam daftar, lalu tutup di blok finally.
# Daftar berkas dikirim lewat file teks UTF-8 (satu baris: jalur_docx<TAB>jalur_pdf) agar aman
# terhadap spasi, tanda kutip, dan huruf non-ASCII. Alasan kegagalan ditulis ke berkas $Log (UTF-8, satu baris:
# GAGAL<TAB>jalur_docx<TAB>pesan) agar bisa ditampilkan ke pengguna.
SKRIP_WORD = r"""
param([Parameter(Mandatory=$true)][string]$Daftar, [string]$Log = '')
$ErrorActionPreference = 'Stop'
function Tulis-Gagal($jalur, $pesan) {
    $baris = "GAGAL`t" + $jalur + "`t" + ($pesan -replace "[`r`n`t]+", ' ') + "`n"
    if ($Log) { [System.IO.File]::AppendAllText($Log, $baris, (New-Object System.Text.UTF8Encoding($false))) }
    else { Write-Output $baris }
}
# Word dipanggil LEWAT IDispatch (late binding: [System.__ComObject].InvokeMember), BUKAN lewat interop .NET.
# Di sebagian komputer pendaftaran pustaka tipe Office rusak (sisa Office lama) sehingga cara biasa gagal dengan
# "Unable to cast COM object ... Microsoft.Office.Interop.Word._Application ... QueryInterface". Koma di depan hasil
# mencegah PowerShell "membuka" koleksi COM (mis. Documents) menjadi isinya.
function Ambil($o, $n) { ,([System.__ComObject].InvokeMember($n, [System.Reflection.BindingFlags]::GetProperty, $null, $o, $null)) }
function Atur($o, $n, $v) { [void][System.__ComObject].InvokeMember($n, [System.Reflection.BindingFlags]::SetProperty, $null, $o, [object[]]@($v)) }
function Panggil($o, $n, [object[]]$a) { ,([System.__ComObject].InvokeMember($n, [System.Reflection.BindingFlags]::InvokeMethod, $null, $o, $a)) }
$word = $null
try {
    $word = [System.Activator]::CreateInstance([System.Type]::GetTypeFromProgID('Word.Application'))
    Atur $word 'Visible' $false
    Atur $word 'DisplayAlerts' 0
    $dokumen = Ambil $word 'Documents'
    foreach ($baris in [System.IO.File]::ReadAllLines($Daftar, [System.Text.Encoding]::UTF8)) {
        if (-not $baris) { continue }
        $bagian = $baris -split "`t"
        $doc = $null
        try {
            $doc = Panggil $dokumen 'Open' @($bagian[0], $false, $true)
            [void](Panggil $doc 'ExportAsFixedFormat' @($bagian[1], 17))
        } catch {
            Tulis-Gagal $bagian[0] $_.Exception.GetBaseException().Message
        } finally {
            if ($doc -ne $null) {
                try { [void](Panggil $doc 'Close' @(0)) } catch { }
                [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($doc)
            }
        }
    }
    if ($dokumen -ne $null) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($dokumen) }
} catch {
    Tulis-Gagal '' $_.Exception.GetBaseException().Message
} finally {
    if ($word -ne $null) {
        try { [void](Panggil $word 'Quit' @(0)) } catch { }
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
"""

# Skrip yang sama untuk Excel (berkas .xlsx): yang berbeda hanya nama objek & argumen panggilannya
SKRIP_EXCEL = SKRIP_WORD
for _lama, _baru in (("'Word.Application'", "'Excel.Application'"), ("'DisplayAlerts' 0", "'DisplayAlerts' $false"),
                     ("'Documents'", "'Workbooks'"), ("@($bagian[0], $false, $true)", "@($bagian[0], 0, $true)"),
                     ("@($bagian[1], 17)", "@(0, $bagian[1])"), ("'Close' @(0)", "'Close' @($false)"),
                     ("'Quit' @(0)", "'Quit' @()")):
    SKRIP_EXCEL = SKRIP_EXCEL.replace(_lama, _baru)

LOKASI_SOFFICE = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    "/usr/bin/soffice",
    "/usr/lib/libreoffice/program/soffice",
    "/opt/libreoffice/program/soffice",
    "/snap/bin/libreoffice",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
]


@dataclass
class HasilKonversi:
    pengonversi: str | None   # "Microsoft Word" | "LibreOffice" | None
    galat: str | None         # pesan untuk pengguna bila ada masalah


def _batas_waktu(jumlah):
    return 90 + 30 * jumlah


def _com_tersedia(progid):
    """True bila Windows dan program Office itu terdaftar sebagai objek COM."""
    if os.name != "nt" or not shutil.which("powershell"):
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\CLSID"))
        return True
    except OSError:
        return False


def word_tersedia():
    return _com_tersedia("Word.Application")


def excel_tersedia():
    return _com_tersedia("Excel.Application")


def cari_soffice():
    for nama in ("soffice", "libreoffice"):
        jalur = shutil.which(nama)
        if jalur:
            return Path(jalur)
    for jalur in LOKASI_SOFFICE:
        if Path(jalur).is_file():
            return Path(jalur)
    return None


def pengonversi_tersedia():
    if word_tersedia():
        return "Microsoft Word"
    if cari_soffice():
        return "LibreOffice"
    return None


def _jalankan(argumen, batas_waktu, pantau=None):
    """Jalankan program luar dan tunggu selesai. Selama menunggu, `pantau()` dipanggil tiap 0,5 detik
    (dipakai untuk melaporkan progres). Melempar subprocess.TimeoutExpired bila melewati batas waktu."""
    proses = subprocess.Popen(argumen, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    mulai = time.monotonic()
    while True:
        try:
            proses.wait(timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            if pantau:
                pantau()
            if time.monotonic() - mulai > batas_waktu:
                proses.kill()
                proses.wait()
                raise
    if pantau:
        pantau()


def _baca_galat_word(berkas_log):
    """Pesan kegagalan unik dari log skrip Word (urut kemunculan), atau []."""
    try:
        isi = berkas_log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    pesan = []
    for baris in isi.splitlines():
        bagian = baris.split("\t", 2)
        if len(bagian) == 3 and bagian[0] == "GAGAL" and bagian[2].strip() and bagian[2].strip() not in pesan:
            pesan.append(bagian[2].strip())
    return pesan


def _konversi_word(daftar, folder_kerja, pantau, skrip=SKRIP_WORD):
    """Jalankan skrip Word (atau Excel). Mengembalikan daftar alasan kegagalannya (boleh kosong)."""
    berkas_daftar = folder_kerja / "daftar.txt"
    berkas_daftar.write_text(
        "\n".join(f"{d.resolve()}\t{d.with_suffix('.pdf').resolve()}" for d in daftar), encoding="utf-8")
    berkas_skrip = folder_kerja / "konversi.ps1"
    berkas_skrip.write_text(skrip, encoding="utf-8-sig")
    berkas_log = folder_kerja / "gagal.log"
    _jalankan(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
               "-File", str(berkas_skrip), "-Daftar", str(berkas_daftar), "-Log", str(berkas_log)],
              _batas_waktu(len(daftar)), pantau)
    return _baca_galat_word(berkas_log)


# Profil LibreOffice dikunci agar TIDAK menarik konten luar saat mengonversi .docx yang diunggah pengguna.
# Tanpa ini, field INCLUDETEXT/INCLUDEPICTURE dan gambar bertaut (file://, http://) di dalam dokumen bisa
# memaksa server membaca berkas lokal atau menghubungi alamat internal (SSRF) lalu menanamkannya ke PDF hasil.
#   Update/Link Mode=0            -> taut TIDAK PERNAH diperbarui saat dokumen dibuka
#   BlockUntrustedRefererLinks    -> konten bertaut dari sumber tak tepercaya diblokir
#   MacroSecurityLevel=3          -> makro ditolak (sabuk pengaman; berkas .docm sudah ditolak lebih awal)
PROFIL_AMAN_XCU = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
 <item oor:path="/org.openoffice.Office.Writer/Content/Update/Link"><prop oor:name="Mode" oor:op="fuse"><value>0</value></prop></item>
 <item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="BlockUntrustedRefererLinks" oor:op="fuse"><value>true</value></prop></item>
 <item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item>
 <item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableActiveContent" oor:op="fuse"><value>true</value></prop></item>
</oor:items>
"""


def _siapkan_profil_aman(profil: Path):
    """Tulis registrymodifications.xcu ke profil SEBELUM soffice dijalankan (dibaca saat profil dibuat)."""
    pengguna = profil / "user"
    pengguna.mkdir(parents=True, exist_ok=True)
    (pengguna / "registrymodifications.xcu").write_text(PROFIL_AMAN_XCU, encoding="utf-8")


def _konversi_soffice(soffice, daftar, folder_keluar, folder_kerja, pantau):
    profil = folder_kerja / "profil"  # profil terpisah agar tidak bentrok dengan LibreOffice yang sedang dibuka
    _siapkan_profil_aman(profil)      # kunci: jangan tarik konten luar (file://, http://) dari dokumen unggahan
    _jalankan([str(soffice), f"-env:UserInstallation={profil.resolve().as_uri()}",
               "--headless", "--norestore", "--convert-to", "pdf", "--outdir", str(folder_keluar),
               *[str(d) for d in daftar]],
              _batas_waktu(len(daftar)), pantau)


def konversi_ke_pdf(daftar_docx, folder_keluar, saat_progres=None):
    """Konversi semua berkas sekaligus. PDF ditulis di folder_keluar dengan nama yang sama.
    Keberhasilan per berkas diperiksa pemanggil lewat keberadaan berkas .pdf.
    saat_progres(jumlah_pdf_jadi, nama_pengonversi) dipanggil berkala selama konversi berjalan."""
    daftar = [Path(d) for d in daftar_docx]
    if not daftar:
        return HasilKonversi(None, None)
    folder_keluar = Path(folder_keluar)

    def belum():
        return [d for d in daftar if not (folder_keluar / f"{d.stem}.pdf").exists()]

    def pantau_dengan(nama):
        if saat_progres is None:
            return None
        return lambda: saat_progres(len(daftar) - len(belum()), nama)

    dipakai, galat, alasan = None, None, []
    with tempfile.TemporaryDirectory(prefix="superapp-pdf-") as tmp:
        kerja = Path(tmp)
        excel = [d for d in daftar if d.suffix.lower() == ".xlsx"]
        for berkas, ada, nama, skrip in (([d for d in daftar if d not in excel], word_tersedia, "Microsoft Word", SKRIP_WORD),
                                         (excel, excel_tersedia, "Microsoft Excel", SKRIP_EXCEL)):
            if not berkas or not ada():
                continue
            dipakai = nama if dipakai is None else f"{dipakai} + {nama}"
            folder_office = kerja / nama
            folder_office.mkdir()
            try:
                alasan += _konversi_word(berkas, folder_office, pantau_dengan(nama), skrip)
            except subprocess.TimeoutExpired:
                galat = f"Waktu konversi PDF lewat {nama} habis."
            except OSError as e:
                galat = f"{nama} tidak dapat dijalankan ({e})."
        soffice = cari_soffice()
        if belum() and soffice:   # tanpa Word, atau Word gagal untuk sebagian berkas
            dipakai = "LibreOffice" if dipakai is None else f"{dipakai} + LibreOffice"
            try:
                _konversi_soffice(soffice, belum(), folder_keluar, kerja, pantau_dengan("LibreOffice"))
                galat = None
            except subprocess.TimeoutExpired:
                galat = "Waktu konversi PDF lewat LibreOffice habis."
            except OSError as e:
                galat = f"LibreOffice tidak dapat dijalankan ({e})."

    if dipakai is None:
        return HasilKonversi(None, PESAN_TIDAK_ADA)
    if belum() and not galat:
        galat = f"Sebagian PDF gagal dibuat oleh {dipakai}."
        if alasan:   # alasan dari Word (mis. berkas terkunci, dialog keamanan) agar pengguna tahu sebabnya
            ringkas = "; ".join(alasan)
            galat = f"{galat[:-1]}: {ringkas[:300]}"
    return HasilKonversi(dipakai, galat)
