package main

import (
	"context"
	"database/sql"
	"errors"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/go-jet/jet/v2/qrm"
	. "github.com/go-jet/jet/v2/sqlite"
	_ "modernc.org/sqlite"

	"prokopim/skema"
	"prokopim/tabel/model"
	. "prokopim/tabel/table"
)

// Semua query disusun lewat go-jet (kode tabel di tabel/, dibuat ulang dengan alat/tabel): tanpa SQL mentah, dan nilai dari
// pengguna selalu dikirim terpisah dari query-nya. SQL tertulis hanya ada di folder skema/ (membuat & mengubah tabel).

type basisData struct{ db *sql.DB }

// sambungData: setelannya sama dengan ambil_db() di app/db.py. mode "rw" = harus sudah ada, "rwc" = dibuat bila belum ada.
func sambungData(jalur, mode string) (*sql.DB, error) {
	alamat := url.URL{Scheme: "file", Path: filepath.ToSlash(jalur)}
	if !strings.HasPrefix(alamat.Path, "/") {
		alamat.Path = "/" + alamat.Path // Windows: file:///C:/...
	}
	alamat.RawQuery = "mode=" + mode + "&_pragma=busy_timeout(5000)&_pragma=foreign_keys(1)&_pragma=synchronous(1)&_txlock=immediate"
	return sql.Open("sqlite", alamat.String())
}

// siapkanSkema membuat atau memperbarui tabel sebelum Python dinyalakan. Hasilnya: letak berkas databasenya.
func siapkanSkema(instance string) (string, error) {
	if err := os.MkdirAll(instance, 0o777); err != nil {
		return "", err
	}
	jalur := filepath.Join(instance, "superapp.db")
	db, err := sambungData(jalur, "rwc")
	if err != nil {
		return "", err
	}
	defer db.Close()
	if _, err := db.Exec("PRAGMA journal_mode = WAL"); err != nil { // tersimpan di berkas database
		return "", err
	}
	return jalur, skema.Terapkan(context.Background(), db, skema.Berkas())
}

func bukaData(jalur string) (*basisData, error) {
	db, err := sambungData(jalur, "rw")
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(8)
	db.SetMaxIdleConns(4)
	if err := db.Ping(); err != nil {
		db.Close()
		return nil, err
	}
	return &basisData{db}, nil
}

func waktuKini() string { return time.Now().Format("2006-01-02 15:04:05") } // = datetime('now', 'localtime')

func (d *basisData) adaPengguna(ctx context.Context) (bool, error) {
	var p model.Pengguna
	err := SELECT(Pengguna.ID).FROM(Pengguna).LIMIT(1).QueryContext(ctx, d.db, &p)
	if errors.Is(err, qrm.ErrNoRows) {
		return false, nil
	}
	return err == nil, err
}

func (d *basisData) cariPengguna(ctx context.Context, syarat BoolExpression) (*model.Pengguna, error) {
	var p model.Pengguna
	err := SELECT(Pengguna.AllColumns).FROM(Pengguna).WHERE(syarat).QueryContext(ctx, d.db, &p)
	if errors.Is(err, qrm.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &p, nil
}

func (d *basisData) pengguna(ctx context.Context, id int64) (*model.Pengguna, error) {
	return d.cariPengguna(ctx, Pengguna.ID.EQ(Int(id)))
}

// penggunaBernama tidak membedakan huruf besar/kecil (kolomnya COLLATE NOCASE).
func (d *basisData) penggunaBernama(ctx context.Context, nama string) (*model.Pengguna, error) {
	return d.cariPengguna(ctx, Pengguna.NamaPengguna.EQ(String(nama)))
}

var errSudahAda = errors.New("akun pertama sudah dibuat")

// buatAkunPertama memeriksa dan menyimpan dalam SATU transaksi tulis: dua kiriman serentak tidak bisa membuat dua Admin.
func (d *basisData) buatAkunPertama(ctx context.Context, nama, namaPengguna, hash string) (*model.Pengguna, error) {
	tx, err := d.db.BeginTx(ctx, nil)
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()
	var p model.Pengguna
	if err := SELECT(Pengguna.ID).FROM(Pengguna).LIMIT(1).QueryContext(ctx, tx, &p); err == nil {
		return nil, errSudahAda
	} else if !errors.Is(err, qrm.ErrNoRows) {
		return nil, err
	}
	err = Pengguna.INSERT(Pengguna.NamaLengkap, Pengguna.NamaPengguna, Pengguna.SandiHash, Pengguna.SesiToken, Pengguna.Peran, Pengguna.DibuatPada).
		VALUES(nama, namaPengguna, hash, tokenSesi(), peranAdmin, waktuKini()).
		RETURNING(Pengguna.AllColumns).QueryContext(ctx, tx, &p)
	if err != nil {
		return nil, err
	}
	return &p, tx.Commit()
}

func (d *basisData) catatMasuk(ctx context.Context, id int64) error {
	_, err := Pengguna.UPDATE(Pengguna.LoginTerakhir).SET(waktuKini()).WHERE(Pengguna.ID.EQ(Int(id))).ExecContext(ctx, d.db)
	return err
}

// putarToken membuat SEMUA cookie lama akun ini tidak berlaku lagi, di semua perangkat.
func (d *basisData) putarToken(ctx context.Context, id int64) error {
	_, err := Pengguna.UPDATE(Pengguna.SesiToken).SET(tokenSesi()).WHERE(Pengguna.ID.EQ(Int(id))).ExecContext(ctx, d.db)
	return err
}

func (d *basisData) gantiSandi(ctx context.Context, id int64, hash, token string) error {
	_, err := Pengguna.UPDATE(Pengguna.SandiHash, Pengguna.SesiToken, Pengguna.WajibGantiSandi).SET(hash, token, 0).
		WHERE(Pengguna.ID.EQ(Int(id))).ExecContext(ctx, d.db)
	return err
}

// catat menulis ke tabel Log (padanan log_proses.catat).
func (d *basisData) catat(ctx context.Context, uid int64, modul, aksi, status string) error {
	return catatRinci(ctx, d.db, uid, modul, aksi, status, nil)
}

func catatRinci(ctx context.Context, db qrm.Executable, uid int64, modul, aksi, status string, rincian *string) error {
	_, err := LogProses.INSERT(LogProses.PenggunaID, LogProses.Waktu, LogProses.Modul, LogProses.Aksi, LogProses.Status, LogProses.Detail).
		VALUES(uid, waktuKini(), modul, aksi, status, rincian).ExecContext(ctx, db)
	return err
}

// ---------- Halaman inti (Tahap 3) ----------

func (d *basisData) disematkan(ctx context.Context, uid int64) ([]string, error) {
	var b []model.AlatSematan
	err := SELECT(AlatSematan.AllColumns).FROM(AlatSematan).WHERE(AlatSematan.PenggunaID.EQ(Int(uid))).
		ORDER_BY(AlatSematan.Dibuat, IntegerColumn("rowid")).QueryContext(ctx, d.db, &b)
	h := []string{}
	for _, x := range b {
		h = append(h, x.ModulID)
	}
	return h, err
}

func (d *basisData) aturSematan(ctx context.Context, uid int64, modul string, sematkan bool) error {
	var err error
	if sematkan {
		_, err = AlatSematan.INSERT(AlatSematan.PenggunaID, AlatSematan.ModulID, AlatSematan.Dibuat).VALUES(uid, modul, waktuKini()).
			ON_CONFLICT().DO_NOTHING().ExecContext(ctx, d.db)
	} else {
		_, err = AlatSematan.DELETE().WHERE(AlatSematan.PenggunaID.EQ(Int(uid)).AND(AlatSematan.ModulID.EQ(String(modul)))).ExecContext(ctx, d.db)
	}
	return err
}

func (d *basisData) kunjungan(ctx context.Context, uid int64) ([]model.AlatKunjungan, error) {
	var b []model.AlatKunjungan
	err := SELECT(AlatKunjungan.AllColumns).FROM(AlatKunjungan).WHERE(AlatKunjungan.PenggunaID.EQ(Int(uid))).
		ORDER_BY(AlatKunjungan.Terakhir.DESC(), IntegerColumn("rowid").DESC()).QueryContext(ctx, d.db, &b)
	return b, err
}

func (d *basisData) catatKunjungan(ctx context.Context, uid int64, modul string) error {
	_, err := AlatKunjungan.INSERT(AlatKunjungan.PenggunaID, AlatKunjungan.ModulID, AlatKunjungan.Terakhir).VALUES(uid, modul, waktuKini()).
		ON_CONFLICT(AlatKunjungan.PenggunaID, AlatKunjungan.ModulID).
		DO_UPDATE(SET(AlatKunjungan.Terakhir.SET(String(waktuKini())), AlatKunjungan.Jumlah.SET(AlatKunjungan.Jumlah.ADD(Int(1))))).
		ExecContext(ctx, d.db)
	return err
}

// belumDibaca = angka di ikon lonceng Admin (Laporkan Bug & Sarankan Fitur).
func (d *basisData) belumDibaca(ctx context.Context, uid int64) (int64, error) {
	sudah := SELECT(MasukanDibaca.MasukanID).FROM(MasukanDibaca).
		WHERE(MasukanDibaca.MasukanID.EQ(Masukan.ID).AND(MasukanDibaca.PenggunaID.EQ(Int(uid))))
	return d.jumlah(ctx, SELECT(COUNT(STAR).AS("hitung.n")).FROM(Masukan).WHERE(NOT(EXISTS(sudah))))
}

func (d *basisData) jumlah(ctx context.Context, s SelectStatement) (int64, error) {
	var h struct {
		N int64 `alias:"hitung.n"`
	}
	err := s.QueryContext(ctx, d.db, &h)
	return h.N, err
}

// logSaya = satu halaman log milik akun ini (terbaru dulu) dan jumlah seluruhnya.
func (d *basisData) logSaya(ctx context.Context, uid, batas, mulai int64) ([]model.LogProses, int64, error) {
	n, err := d.jumlah(ctx, SELECT(COUNT(STAR).AS("hitung.n")).FROM(LogProses).WHERE(LogProses.PenggunaID.EQ(Int(uid))))
	if err != nil {
		return nil, 0, err
	}
	var b []model.LogProses
	err = SELECT(LogProses.AllColumns).FROM(LogProses).WHERE(LogProses.PenggunaID.EQ(Int(uid))).
		ORDER_BY(LogProses.ID.DESC()).LIMIT(batas).OFFSET(mulai).QueryContext(ctx, d.db, &b)
	return b, n, err
}

// logBerlokasi mencari satu baris log milik akun ini yang punya lokasi simpan; id 0 = yang terbaru. nil = tidak ada.
func (d *basisData) logBerlokasi(ctx context.Context, uid, id int64) (*model.LogProses, error) {
	syarat := LogProses.PenggunaID.EQ(Int(uid)).AND(LogProses.Lokasi.IS_NOT_NULL()).AND(LogProses.Lokasi.NOT_EQ(String("")))
	if id != 0 {
		syarat = syarat.AND(LogProses.ID.EQ(Int(id)))
	}
	var b model.LogProses
	err := SELECT(LogProses.AllColumns).FROM(LogProses).WHERE(syarat).ORDER_BY(LogProses.ID.DESC()).LIMIT(1).QueryContext(ctx, d.db, &b)
	if errors.Is(err, qrm.ErrNoRows) {
		return nil, nil
	}
	return &b, err
}
