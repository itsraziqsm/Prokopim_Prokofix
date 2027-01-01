// Membuat ulang kode tabel go-jet (inti/tabel/) dari skema database. Jalankan setiap kali tabel yang dipakai Go berubah:
//
//	go -C inti run ./alat/tabel <superapp.db> [folder tujuan]
//
// Hanya tabel di daftar ini yang dibuat; tambahkan saat bagian baru pindah ke Go. Dijaga uji tests/test_inti.py.
package main

import (
	"database/sql"
	"log"
	"os"
	"path/filepath"
	"slices"

	"github.com/go-jet/jet/v2/generator/metadata"
	jet "github.com/go-jet/jet/v2/generator/sqlite"
	"github.com/go-jet/jet/v2/generator/template"
	"github.com/go-jet/jet/v2/sqlite"
	_ "modernc.org/sqlite"
)

var dipakai = []string{"akses_fitur", "log_proses", "pengguna"}

func main() {
	if len(os.Args) < 2 {
		log.Fatal("pemakaian: go -C inti run ./alat/tabel <superapp.db> [folder tujuan]")
	}
	tujuan := "tabel"
	if len(os.Args) > 2 {
		tujuan = os.Args[2]
	}
	db, err := sql.Open("sqlite", "file:"+filepath.ToSlash(os.Args[1])+"?mode=ro")
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()
	atur := template.Default(sqlite.Dialect).UseSchema(func(s metadata.Schema) template.Schema {
		return template.DefaultSchema(s).
			UseModel(template.DefaultModel().UseTable(func(t metadata.Table) template.TableModel {
				m := template.DefaultTableModel(t)
				m.Skip = !slices.Contains(dipakai, t.Name)
				return m
			})).
			UseSQLBuilder(template.DefaultSQLBuilder().UseTable(func(t metadata.Table) template.TableSQLBuilder {
				b := template.DefaultTableSQLBuilder(t)
				b.Skip = !slices.Contains(dipakai, t.Name)
				return b
			}))
	})
	if err := jet.GenerateDB(db, tujuan, atur); err != nil {
		log.Fatal(err)
	}
}
