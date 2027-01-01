// Package skema = skema database, milik program inti. Perubahan skema adalah berkas SQL baru di folder ini:
//
//	0002_nama_singkat.sql, 0003_..., tanpa nomor yang terlewat dan tanpa mengubah berkas yang sudah dipakai
//
// lalu buat ulang kode tabelnya (alat/tabel). Setiap berkas diterapkan sekali, dalam satu transaksi, sebelum Python dinyalakan.
// Versi yang sudah diterapkan dicatat di dalam berkas database (PRAGMA user_version). app/skema.py menerapkan berkas yang SAMA
// untuk perintah terminal Cadangan (cadangan lama bisa berisi skema lama) dan uji.
package skema

import (
	"context"
	"database/sql"
	"embed"
	"errors"
	"fmt"
	"io/fs"
	"strings"
)

//go:embed *.sql
var berkas embed.FS

// Berkas = isi folder skema yang ikut di dalam program.
func Berkas() fs.FS { return berkas }

var errLebihBaru = errors.New("database ini dipakai versi aplikasi yang lebih baru; perbarui aplikasinya lebih dulu")

// Terapkan menjalankan berkas yang belum pernah diterapkan. db harus dibuka dengan _txlock=immediate agar dua program yang
// menyala bersamaan tidak mengerjakannya dua kali.
func Terapkan(ctx context.Context, db *sql.DB, folder fs.FS) error {
	nama, err := fs.Glob(folder, "[0-9]*.sql")
	if err != nil {
		return err
	}
	isi := []string{}
	for i, n := range nama { // Glob mengurutkan menurut nama
		if !strings.HasPrefix(n, fmt.Sprintf("%04d_", i+1)) {
			return fmt.Errorf("berkas skema %s tidak berurutan", n)
		}
		b, err := fs.ReadFile(folder, n)
		if err != nil {
			return err
		}
		isi = append(isi, string(b))
	}
	for {
		var kini int
		if err := db.QueryRowContext(ctx, "PRAGMA user_version").Scan(&kini); err != nil {
			return err
		}
		if kini > len(isi) {
			return errLebihBaru
		}
		if kini == len(isi) {
			return nil
		}
		if err := satu(ctx, db, kini, isi[kini]); err != nil {
			return fmt.Errorf("skema %s: %w", nama[kini], err)
		}
	}
}

func satu(ctx context.Context, db *sql.DB, kini int, isi string) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var versi int
	if err := tx.QueryRowContext(ctx, "PRAGMA user_version").Scan(&versi); err != nil || versi != kini {
		return err // versi berbeda: proses lain mendahului saat menunggu giliran
	}
	if _, err := tx.ExecContext(ctx, isi); err != nil {
		return err
	}
	if kini == 0 {
		if err := lengkapi(ctx, tx, isi); err != nil {
			return err
		}
	}
	if _, err := tx.ExecContext(ctx, fmt.Sprintf("PRAGMA user_version = %d", kini+1)); err != nil {
		return err
	}
	return tx.Commit()
}

type pembaca interface {
	QueryContext(context.Context, string, ...any) (*sql.Rows, error)
}

type kolom struct {
	nama, tipe string
	wajib      bool
	bawaan     sql.NullString
}

func kolomTabel(ctx context.Context, db pembaca, tabel string) ([]kolom, error) {
	b, err := db.QueryContext(ctx, "PRAGMA table_info("+tabel+")") // nama tabel dari berkas skema, bukan dari pengguna
	if err != nil {
		return nil, err
	}
	defer b.Close()
	h := []kolom{}
	for b.Next() {
		var k kolom
		var nomor, kunci int
		if err := b.Scan(&nomor, &k.nama, &k.tipe, &k.wajib, &k.bawaan, &kunci); err != nil {
			return nil, err
		}
		h = append(h, k)
	}
	return h, b.Err()
}

// lengkapi menambahkan kolom yang belum ada di database dari sebelum skema bernomor: CREATE TABLE IF NOT EXISTS tidak
// mengubah tabel yang sudah ada.
func lengkapi(ctx context.Context, tx *sql.Tx, dasar string) error {
	acuan, err := sql.Open("sqlite", ":memory:")
	if err != nil {
		return err
	}
	defer acuan.Close()
	acuan.SetMaxOpenConns(1) // tiap sambungan ke :memory: = database kosong yang baru
	if _, err := acuan.ExecContext(ctx, dasar); err != nil {
		return err
	}
	tabel := []string{}
	b, err := acuan.QueryContext(ctx, "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'")
	if err != nil {
		return err
	}
	for b.Next() {
		var n string
		if err := b.Scan(&n); err != nil {
			b.Close()
			return err
		}
		tabel = append(tabel, n)
	}
	b.Close()
	if err := b.Err(); err != nil {
		return err
	}
	for _, t := range tabel {
		seharusnya, err := kolomTabel(ctx, acuan, t)
		if err != nil {
			return err
		}
		sekarang, err := kolomTabel(ctx, tx, t)
		if err != nil {
			return err
		}
		ada := map[string]bool{}
		for _, k := range sekarang {
			ada[k.nama] = true
		}
		for _, k := range seharusnya {
			if ada[k.nama] {
				continue
			}
			ubah := "ALTER TABLE " + t + " ADD COLUMN " + k.nama + " " + k.tipe
			if k.wajib {
				ubah += " NOT NULL"
			}
			if k.bawaan.Valid {
				ubah += " DEFAULT " + k.bawaan.String
			}
			if _, err := tx.ExecContext(ctx, ubah); err != nil {
				return err
			}
		}
	}
	return nil
}
