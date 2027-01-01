package main

import (
	"context"
	"database/sql"
	"errors"
	"slices"
	"strings"

	"github.com/go-jet/jet/v2/qrm"
	. "github.com/go-jet/jet/v2/sqlite"

	"prokopim/tabel/model"
	. "prokopim/tabel/table"
)

// Membaca dan menyimpan pengaturan bersama & akun (Tahap 4). Satu kiriman formulir = satu transaksi: diperiksa, disimpan, dan
// dicatat di Log bersama-sama, atau tidak sama sekali.

// errBatal dikembalikan isi transaksi bila isiannya ditolak: semua dibatalkan, tetapi bukan gangguan.
var errBatal = errors.New("isian ditolak")

// transaksi mengambil giliran menulis lebih dulu (_txlock=immediate), jadi yang dibaca di dalamnya tidak bisa berubah di tengah jalan.
func (d *basisData) transaksi(ctx context.Context, f func(tx *sql.Tx) error) error {
	tx, err := d.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if err := f(tx); err != nil {
		if errors.Is(err, errBatal) {
			return nil
		}
		return err
	}
	return tx.Commit()
}

// satuBaris: nil bila tidak ada.
func satuBaris[T any](ctx context.Context, db qrm.Queryable, s SelectStatement) (*T, error) {
	var b T
	err := s.QueryContext(ctx, db, &b)
	if errors.Is(err, qrm.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &b, nil
}

func jalankanSemua(ctx context.Context, db qrm.Executable, s ...Statement) error {
	for _, x := range s {
		if _, err := x.ExecContext(ctx, db); err != nil {
			return err
		}
	}
	return nil
}

// geserUrutan menukar satu baris dengan tetangganya lalu menomori ulang 1..n. simpan dipanggil untuk tiap baris.
func geserUrutan(id []int64, yang int64, arah int, simpan func(id, urutan int64) error) error {
	i := slices.Index(id, yang)
	if j := i + arah; i < 0 || j < 0 || j >= len(id) {
		return nil
	} else {
		id[i], id[j] = id[j], id[i]
	}
	for n, x := range id {
		if err := simpan(x, int64(n+1)); err != nil {
			return err
		}
	}
	return nil
}

// ---------- Nilai pengaturan ----------

const (
	aturSimpanOtomatis = "lembur_simpan_otomatis"
	aturAkunIg         = "akun_ig_prokopim"
	aturPenanda        = "penanda_sumber"
	penandaBawaan      = "prokopim"
)

func (d *basisData) pengaturan(ctx context.Context, nama, bawaan string) (string, error) {
	b, err := satuBaris[model.Pengaturan](ctx, d.db, SELECT(Pengaturan.AllColumns).FROM(Pengaturan).WHERE(Pengaturan.Nama.EQ(String(nama))))
	if b == nil {
		return bawaan, err
	}
	return b.Nilai, err
}

func simpanPengaturan(nama, nilai string) Statement {
	return Pengaturan.INSERT(Pengaturan.Nama, Pengaturan.Nilai).VALUES(nama, nilai).
		ON_CONFLICT(Pengaturan.Nama).DO_UPDATE(SET(Pengaturan.Nilai.SET(Pengaturan.EXCLUDED.Nilai)))
}

// ---------- Sumber Cari berita ----------

func semuaSumber(ctx context.Context, db qrm.Queryable) ([]model.SumberCari, error) {
	var b []model.SumberCari
	return b, SELECT(SumberCari.AllColumns).FROM(SumberCari).ORDER_BY(SumberCari.Urutan, SumberCari.ID).QueryContext(ctx, db, &b)
}

// ---------- Petugas & penandatangan ----------

func semuaPetugas(ctx context.Context, db qrm.Queryable) ([]model.SptPetugas, error) {
	var b []model.SptPetugas
	return b, SELECT(SptPetugas.AllColumns).FROM(SptPetugas).ORDER_BY(SptPetugas.Urutan, LOWER(SptPetugas.Nama)).QueryContext(ctx, db, &b)
}

func semuaPenandatangan(ctx context.Context, db qrm.Queryable) ([]model.SptPenandatangan, error) {
	var b []model.SptPenandatangan
	return b, SELECT(SptPenandatangan.AllColumns).FROM(SptPenandatangan).
		ORDER_BY(SptPenandatangan.Bawaan.DESC(), SptPenandatangan.Urutan, SptPenandatangan.ID).QueryContext(ctx, db, &b)
}

func semuaPegawaiOS(ctx context.Context, db qrm.Queryable) ([]model.PegawaiOS, error) {
	var b []model.PegawaiOS
	return b, SELECT(PegawaiOS.AllColumns).FROM(PegawaiOS).ORDER_BY(LOWER(PegawaiOS.Nama), PegawaiOS.ID).QueryContext(ctx, db, &b)
}

// ---------- Tokoh ----------

// semuaTokoh urut paling sering dipakai, lalu yang terbaru.
func semuaTokoh(ctx context.Context, db qrm.Queryable) ([]model.Tokoh, error) {
	var b []model.Tokoh
	return b, SELECT(Tokoh.AllColumns).FROM(Tokoh).
		ORDER_BY(Tokoh.JumlahPakai.DESC(), StringExp(COALESCE(Tokoh.TerakhirDipakai, String(""))).DESC(), LOWER(Tokoh.Nama)).QueryContext(ctx, db, &b)
}

// tokohKegiatan: id kegiatan Lembur -> tokohnya (yang kosong tidak ikut).
func tokohKegiatan(ctx context.Context, db qrm.Queryable) ([]model.Liputan, error) {
	var b []model.Liputan
	err := SELECT(Liputan.ID, Liputan.Tokoh).FROM(Liputan).QueryContext(ctx, db, &b)
	return slices.DeleteFunc(b, func(x model.Liputan) bool { return strings.Trim(x.Tokoh, " ") == "" }), err
}

// gantiTokohKegiatan mengganti tokoh kegiatan bernama lama. Kolom diubah ikut maju agar Word lama ditandai perlu dibuat ulang
// (nama berkasnya memuat tokoh). kecuali = penulisan yang sudah benar. Hasil: jumlah kegiatan.
func gantiTokohKegiatan(ctx context.Context, tx *sql.Tx, oleh int64, lama, baru, kecuali string) (int, error) {
	semua, err := tokohKegiatan(ctx, tx)
	n := 0
	for _, x := range semua {
		if err != nil {
			break
		}
		if normalNama(x.Tokoh) == normalNama(lama) && (kecuali == "" || x.Tokoh != kecuali) {
			n++
			_, err = Liputan.UPDATE(Liputan.Tokoh, Liputan.Diubah, Liputan.DiubahOleh).SET(baru, waktuKini(), oleh).
				WHERE(Liputan.ID.EQ(Int(*x.ID))).ExecContext(ctx, tx)
		}
	}
	return n, err
}

// hitungUlangTokoh: jumlah_pakai = banyaknya kegiatan yang tokohnya cocok.
func hitungUlangTokoh(ctx context.Context, tx *sql.Tx) error {
	kegiatan, err := tokohKegiatan(ctx, tx)
	if err != nil {
		return err
	}
	jumlah := map[string]int64{}
	for _, x := range kegiatan {
		jumlah[normalNama(x.Tokoh)]++
	}
	tokoh, err := semuaTokoh(ctx, tx)
	for _, t := range tokoh {
		if n := jumlah[normalNama(t.Nama)]; err == nil && n != t.JumlahPakai {
			_, err = Tokoh.UPDATE(Tokoh.JumlahPakai).SET(n).WHERE(Tokoh.ID.EQ(Int(*t.ID))).ExecContext(ctx, tx)
		}
	}
	return err
}

// ---------- Akun ----------

func semuaAkun(ctx context.Context, db qrm.Queryable) ([]model.Pengguna, error) {
	var b []model.Pengguna
	return b, SELECT(Pengguna.AllColumns).FROM(Pengguna).ORDER_BY(Pengguna.Aktif.DESC(), LOWER(Pengguna.NamaLengkap)).QueryContext(ctx, db, &b)
}

func akunBernomor(ctx context.Context, db qrm.Queryable, id int64) (*model.Pengguna, error) {
	return satuBaris[model.Pengguna](ctx, db, SELECT(Pengguna.AllColumns).FROM(Pengguna).WHERE(Pengguna.ID.EQ(Int(id))))
}

func namaPenggunaTerpakai(ctx context.Context, db qrm.Queryable, nama string) (bool, error) {
	b, err := satuBaris[model.Pengguna](ctx, db, SELECT(Pengguna.ID).FROM(Pengguna).WHERE(Pengguna.NamaPengguna.EQ(String(nama))))
	return b != nil, err
}

// adaAdminLain: masih ada Admin aktif selain akun ini.
func adaAdminLain(ctx context.Context, db qrm.Queryable, id int64) (bool, error) {
	b, err := satuBaris[model.Pengguna](ctx, db, SELECT(Pengguna.ID).FROM(Pengguna).
		WHERE(Pengguna.Peran.EQ(String(peranAdmin)).AND(Pengguna.Aktif.EQ(Int(1))).AND(Pengguna.ID.NOT_EQ(Int(id)))).LIMIT(1))
	return b != nil, err
}

// aturFitur mengganti SELURUH fitur satu akun; daftar sudah disaring katalog.fiturSah.
func aturFitur(ctx context.Context, tx *sql.Tx, uid int64, daftar []string) error {
	s := []Statement{AksesFitur.DELETE().WHERE(AksesFitur.PenggunaID.EQ(Int(uid)))}
	for _, m := range daftar {
		s = append(s, AksesFitur.INSERT(AksesFitur.PenggunaID, AksesFitur.Modul).VALUES(uid, m))
	}
	return jalankanSemua(ctx, tx, s...)
}
