package main

import (
	"context"
	"database/sql"
	"errors"
	"net/url"
	"path/filepath"
	"strings"
	"time"

	"github.com/go-jet/jet/v2/qrm"
	. "github.com/go-jet/jet/v2/sqlite"
	_ "modernc.org/sqlite"

	"prokopim/tabel/model"
	. "prokopim/tabel/table"
)

// Semua query disusun lewat go-jet (kode tabel di tabel/, dibuat ulang dengan alat/tabel): tanpa SQL mentah, dan nilai dari
// pengguna selalu dikirim terpisah dari query-nya. Skema tetap milik Python (app/db.py) sampai Tahap 4.

type basisData struct{ db *sql.DB }

func bukaData(jalur string) (*basisData, error) {
	// mode=rw: database dibuat Python, bukan di sini. Setelan sama dengan ambil_db() di app/db.py.
	alamat := url.URL{Scheme: "file", Path: filepath.ToSlash(jalur)}
	if !strings.HasPrefix(alamat.Path, "/") {
		alamat.Path = "/" + alamat.Path // Windows: file:///C:/...
	}
	alamat.RawQuery = "mode=rw&_pragma=busy_timeout(5000)&_pragma=foreign_keys(1)&_pragma=synchronous(1)&_txlock=immediate"
	db, err := sql.Open("sqlite", alamat.String())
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

func (d *basisData) fiturDiberikan(ctx context.Context, uid int64, modul string) (bool, error) {
	var f model.AksesFitur
	err := SELECT(AksesFitur.AllColumns).FROM(AksesFitur).
		WHERE(AksesFitur.PenggunaID.EQ(Int(uid)).AND(AksesFitur.Modul.EQ(String(modul)))).QueryContext(ctx, d.db, &f)
	if errors.Is(err, qrm.ErrNoRows) {
		return false, nil
	}
	return err == nil, err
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
	_, err := LogProses.INSERT(LogProses.PenggunaID, LogProses.Waktu, LogProses.Modul, LogProses.Aksi, LogProses.Status).
		VALUES(uid, waktuKini(), modul, aksi, status).ExecContext(ctx, d.db)
	return err
}
