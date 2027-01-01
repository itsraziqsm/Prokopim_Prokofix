package skema

import (
	"context"
	"database/sql"
	"errors"
	"path/filepath"
	"sync"
	"testing"
	"testing/fstest"

	_ "modernc.org/sqlite"
)

// Padanan tests/test_skema.py. Kesamaan hasil kedua sisi pada database lama yang sungguhan diperiksa di tests/test_inti.py.

func buka(t *testing.T, jalur string) *sql.DB {
	db, err := sql.Open("sqlite", "file:"+filepath.ToSlash(jalur)+"?_pragma=busy_timeout(5000)&_txlock=immediate")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { db.Close() })
	return db
}

func angka(t *testing.T, db *sql.DB, tanya string) (n int) {
	t.Helper()
	if err := db.QueryRow(tanya).Scan(&n); err != nil {
		t.Fatal(err)
	}
	return n
}

func folder(isi ...string) fstest.MapFS {
	nama := []string{"0001_dasar.sql", "0002_warna.sql", "0003_x.sql"}
	f := fstest.MapFS{}
	for i, x := range isi {
		f[nama[i]] = &fstest.MapFile{Data: []byte(x)}
	}
	return f
}

const dasar = "CREATE TABLE IF NOT EXISTS a (id INTEGER PRIMARY KEY, nama TEXT NOT NULL DEFAULT 'x;y', n INTEGER);\nCREATE INDEX IF NOT EXISTS a_n ON a (n);\n"

func TestTerapkan(t *testing.T) {
	ctx, db := context.Background(), buka(t, filepath.Join(t.TempDir(), "a.db"))
	if _, err := db.Exec("CREATE TABLE a (id INTEGER PRIMARY KEY, n INTEGER); INSERT INTO a (n) VALUES (7)"); err != nil { // dari sebelum skema bernomor
		t.Fatal(err)
	}
	for range 2 { // aman diulang
		if err := Terapkan(ctx, db, folder(dasar)); err != nil {
			t.Fatal(err)
		}
	}
	if angka(t, db, "PRAGMA user_version") != 1 || angka(t, db, "SELECT COUNT(*) FROM a WHERE nama = 'x;y' AND n = 7") != 1 {
		t.Error("kolom yang kurang tidak dilengkapi")
	}
	if err := Terapkan(ctx, db, folder(dasar, "ALTER TABLE a ADD COLUMN warna TEXT;\nUPDATE a SET n = 8;\nSALAH;")); err == nil {
		t.Error("skema yang salah diterima")
	}
	if angka(t, db, "PRAGMA user_version") != 1 || angka(t, db, "SELECT n FROM a") != 7 || angka(t, db, "SELECT COUNT(*) FROM pragma_table_info('a')") != 3 {
		t.Error("skema yang gagal meninggalkan perubahan sebagian")
	}
	if err := Terapkan(ctx, db, folder(dasar, "ALTER TABLE a ADD COLUMN warna TEXT;\nUPDATE a SET n = n + 1;")); err != nil {
		t.Fatal(err)
	}
	if angka(t, db, "SELECT n FROM a WHERE warna IS NULL") != 8 {
		t.Error("skema kedua tidak diterapkan")
	}
	if err := Terapkan(ctx, db, folder(dasar)); !errors.Is(err, errLebihBaru) {
		t.Errorf("database yang lebih baru: %v", err)
	}
	if err := Terapkan(ctx, db, fstest.MapFS{"0001_a.sql": {}, "0003_b.sql": {}}); err == nil {
		t.Error("nomor yang terlewat diterima")
	}
}

func TestTerapkanBersamaan(t *testing.T) {
	jalur := filepath.Join(t.TempDir(), "a.db")
	var tunggu sync.WaitGroup
	for range 6 {
		db := buka(t, jalur)
		tunggu.Go(func() {
			if err := Terapkan(context.Background(), db, folder(dasar, "ALTER TABLE a ADD COLUMN warna TEXT;\nINSERT INTO a (n) VALUES (1);")); err != nil {
				t.Error(err)
			}
		})
	}
	tunggu.Wait()
	if n := angka(t, buka(t, jalur), "SELECT COUNT(*) FROM a"); n != 1 {
		t.Errorf("skema kedua diterapkan %d kali", n)
	}
}
