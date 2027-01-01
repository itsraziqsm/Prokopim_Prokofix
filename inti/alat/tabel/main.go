// Membuat ulang kode tabel go-jet (inti/tabel/) dari skema database (inti/skema/). Jalankan setiap kali skema berubah:
//
//	go -C inti run ./alat/tabel [folder tujuan]
//
// Hanya tabel di daftar ini yang dibuat; tambahkan saat bagian baru pindah ke Go. Dijaga uji tests/test_inti.py.
package main

import (
	"context"
	"database/sql"
	"log"
	"os"
	"slices"

	"github.com/go-jet/jet/v2/generator/metadata"
	jet "github.com/go-jet/jet/v2/generator/sqlite"
	"github.com/go-jet/jet/v2/generator/template"
	"github.com/go-jet/jet/v2/sqlite"
	_ "modernc.org/sqlite"

	"prokopim/skema"
)

var dipakai = []string{"absensi_os", "absensi_os_berkas", "akses_fitur", "akses_tambahan", "alat_kunjungan", "alat_sematan", "boarding_pass",
	"gabung_hasil", "jadwal_kegiatan", "kata_sambutan", "liputan", "liputan_foto", "log_proses", "masukan", "masukan_dibaca",
	"materi_instansi", "materi_pertanyaan", "materi_podcast", "opd", "opd_kontak", "opd_pertanyaan", "pegawai_os", "perangkat", "pengaturan", "pengguna", "presensi_berkas",
	"presensi_paket", "presensi_pegawai", "spt", "spt_batch", "spt_buat", "spt_penandatangan", "spt_petugas", "sumber_cari", "surat_disposisi", "tokoh"}

func main() {
	tujuan := "tabel"
	if len(os.Args) > 1 {
		tujuan = os.Args[1]
	}
	db, err := sql.Open("sqlite", ":memory:")
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()
	db.SetMaxOpenConns(1) // tiap sambungan ke :memory: = database kosong yang baru
	if err := skema.Terapkan(context.Background(), db, skema.Berkas()); err != nil {
		log.Fatal(err)
	}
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
