package main

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"errors"
	"regexp"
	"strings"
	"time"
	"unicode"

	"github.com/go-jet/jet/v2/qrm"
	. "github.com/go-jet/jet/v2/sqlite"

	"prokopim/tabel/model"
	. "prokopim/tabel/table"
)

// Perangkat = ponsel yang sudah masuk lewat API (api.go). Setiap perangkat memegang dua token acak:
//
//	token akses     dikirim di setiap permintaan, berlaku 15 menit
//	token penyegar  hanya untuk meminta pasangan token baru, berlaku 60 hari sejak terakhir dipakai, dan diganti setiap dipakai
//
// Token penyegar yang sudah diganti tetapi dipakai lagi berarti ada salinannya di tempat lain: perangkatnya dikeluarkan.

const (
	umurAkses     = 15 * time.Minute
	umurPenyegar  = 60 * 24 * time.Hour
	jedaPenyegar  = time.Minute // jawaban yang hilang di jaringan: ponsel boleh mengulang dengan token penyegar sebelumnya
	perangkatMaks = 20          // per akun; yang paling lama tidak dipakai dikeluarkan
	jedaDipakai   = 5 * time.Minute
)

var errToken = errors.New("token tidak berlaku")

// pasanganToken = satu-satunya saat token aslinya terlihat.
type pasanganToken struct{ Akses, Penyegar string }

func sidik(t string) string { h := sha256.Sum256([]byte(t)); return hex.EncodeToString(h[:]) }

func buatToken() pasanganToken { return pasanganToken{acak(32), acak(32)} }

func (t pasanganToken) isi(x *model.Perangkat, kini time.Time) {
	x.AksesHash, x.AksesSampai = sidik(t.Akses), kini.Add(umurAkses).Unix()
	x.PenyegarHash, x.PenyegarSampai, x.Disegarkan = sidik(t.Penyegar), kini.Add(umurPenyegar).Unix(), kini.Unix()
	x.TerakhirDipakai = waktuKini()
}

func namaPerangkat(t string) string {
	t = rapikan(strings.Map(func(h rune) rune {
		if unicode.IsControl(h) || unicode.Is(unicode.Cf, h) {
			return ' '
		}
		return h
	}, t), 80)
	if t == "" {
		return "Ponsel"
	}
	return t
}

// tambahPerangkat dipanggil setelah nama pengguna dan sandinya diperiksa.
func (d *basisData) tambahPerangkat(ctx context.Context, p *model.Pengguna, nama string, kini time.Time) (pasanganToken, error) {
	token := buatToken()
	x := model.Perangkat{PenggunaID: *p.ID, Nama: nama, SandiSidik: sidik(p.SandiHash), Dibuat: waktuKini()}
	token.isi(&x, kini)
	return token, d.transaksi(ctx, func(tx *sql.Tx) error {
		if _, err := Perangkat.DELETE().WHERE(Perangkat.PenyegarSampai.LT(Int(kini.Unix()))).ExecContext(ctx, tx); err != nil {
			return err
		}
		ada, err := perangkatAkun(ctx, tx, *p.ID)
		if err != nil {
			return err
		}
		for i := perangkatMaks - 1; i < len(ada); i++ {
			if err := hapusPerangkat(ctx, tx, *ada[i].ID); err != nil {
				return err
			}
		}
		if _, err := Perangkat.INSERT(Perangkat.MutableColumns).MODEL(x).ExecContext(ctx, tx); err != nil {
			return err
		}
		return catatRinci(ctx, tx, *p.ID, "akun", "Masuk dari aplikasi ponsel", "sukses", &nama)
	})
}

// perangkatAkun: yang terakhir dipakai di atas.
func perangkatAkun(ctx context.Context, db qrm.Queryable, uid int64) ([]model.Perangkat, error) {
	var b []model.Perangkat
	return b, SELECT(Perangkat.AllColumns).FROM(Perangkat).WHERE(Perangkat.PenggunaID.EQ(Int(uid))).
		ORDER_BY(Perangkat.TerakhirDipakai.DESC(), Perangkat.ID.DESC()).QueryContext(ctx, db, &b)
}

func hapusPerangkat(ctx context.Context, tx *sql.Tx, id int64) error {
	_, err := Perangkat.DELETE().WHERE(Perangkat.ID.EQ(Int(id))).ExecContext(ctx, tx)
	return err
}

// pemilikPerangkat: nil bila akunnya dinonaktifkan atau sandinya sudah diganti sejak perangkat itu masuk.
func pemilikPerangkat(ctx context.Context, db qrm.Queryable, x *model.Perangkat) (*model.Pengguna, error) {
	p, err := akunBernomor(ctx, db, x.PenggunaID)
	if err != nil || p == nil || p.Aktif == 0 || p.WajibGantiSandi != 0 || sidik(p.SandiHash) != x.SandiSidik {
		return nil, err
	}
	return p, nil
}

// kenaliPerangkat memeriksa token akses. Semuanya nil bila tidak berlaku.
func (d *basisData) kenaliPerangkat(ctx context.Context, token string, kini time.Time) (*model.Perangkat, *model.Pengguna, error) {
	x, err := satuBaris[model.Perangkat](ctx, d.db, SELECT(Perangkat.AllColumns).FROM(Perangkat).WHERE(Perangkat.AksesHash.EQ(String(sidik(token)))))
	if err != nil || x == nil || x.AksesSampai <= kini.Unix() {
		return nil, nil, err
	}
	p, err := pemilikPerangkat(ctx, d.db, x)
	if err != nil || p == nil {
		return nil, nil, err
	}
	if x.TerakhirDipakai < kini.Add(-jedaDipakai).Format("2006-01-02 15:04:05") { // tidak menulis di setiap permintaan
		_, err = Perangkat.UPDATE(Perangkat.TerakhirDipakai).SET(waktuKini()).WHERE(Perangkat.ID.EQ(Int(*x.ID))).ExecContext(ctx, d.db)
	}
	return x, p, err
}

// segarkanPerangkat menukar token penyegar dengan pasangan baru; errToken bila tidak berlaku.
func (d *basisData) segarkanPerangkat(ctx context.Context, penyegar string, kini time.Time) (token pasanganToken, p *model.Pengguna, err error) {
	sah := false
	h := String(sidik(penyegar))
	err = d.transaksi(ctx, func(tx *sql.Tx) error {
		x, err := satuBaris[model.Perangkat](ctx, tx, SELECT(Perangkat.AllColumns).FROM(Perangkat).
			WHERE(Perangkat.PenyegarHash.EQ(h).OR(Perangkat.PenyegarLama.EQ(h))).LIMIT(1))
		if err != nil || x == nil {
			return err
		}
		if p, err = pemilikPerangkat(ctx, tx, x); err != nil {
			return err
		}
		ulang := x.PenyegarHash != sidik(penyegar)
		if p == nil || x.PenyegarSampai <= kini.Unix() || ulang && kini.Sub(time.Unix(x.Disegarkan, 0)) > jedaPenyegar {
			if ulang && p != nil {
				if err := catatRinci(ctx, tx, x.PenggunaID, "akun", "Perangkat ponsel dikeluarkan: token lama dipakai lagi", "gagal", &x.Nama); err != nil {
					return err
				}
			}
			return hapusPerangkat(ctx, tx, *x.ID)
		}
		sah, token = true, buatToken()
		if !ulang { // pengulangan dalam satu menit: waktunya tetap dihitung dari penukaran pertama
			x.PenyegarLama = x.PenyegarHash
		}
		disegarkan := x.Disegarkan
		token.isi(x, kini)
		if ulang {
			x.Disegarkan = disegarkan
		}
		_, err = Perangkat.UPDATE(Perangkat.MutableColumns).MODEL(x).WHERE(Perangkat.ID.EQ(Int(*x.ID))).ExecContext(ctx, tx)
		return err
	})
	if err == nil && !sah {
		err = errToken
	}
	return token, p, err
}

// ---------- Pengaturan › Umum › Perangkat ponsel: setiap akun mengelola perangkatnya sendiri ----------

var alamatPerangkat = regexp.MustCompile(`^/pengaturan/perangkat/([0-9]{1,18})$`)

func (g *gerbang) halamanPerangkat(p *permintaan) error {
	semua, err := perangkatAkun(p.r.Context(), g.data.db, p.a.id)
	if err != nil {
		return err
	}
	daftar := []any{}
	for _, x := range semua {
		if x.PenyegarSampai > time.Now().Unix() && x.SandiSidik == sidik(p.a.SandiHash) {
			daftar = append(daftar, map[string]any{"id": *x.ID, "nama": x.Nama, "dibuat": x.Dibuat, "terakhir_dipakai": x.TerakhirDipakai})
		}
	}
	return g.kirim(p, "pengaturan/perangkat.html", map[string]any{"judul_sub": "Perangkat ponsel", "bagian_sub": "perangkat", "perangkat": daftar})
}

func (g *gerbang) keluarkanPerangkat(p *permintaan) error {
	nama := ""
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		x, err := satuBaris[model.Perangkat](ctx, tx, SELECT(Perangkat.AllColumns).FROM(Perangkat).
			WHERE(Perangkat.ID.EQ(Int(p.nomor())).AND(Perangkat.PenggunaID.EQ(Int(p.a.id))))) // milik sendiri, juga untuk Admin
		if err != nil || x == nil {
			return err
		}
		nama = x.Nama
		if err := hapusPerangkat(ctx, tx, *x.ID); err != nil {
			return err
		}
		return p.catat(tx, "akun", "Perangkat ponsel dikeluarkan", nama)
	})
	if err != nil {
		return err
	}
	if nama == "" {
		return g.tidakAda(p)
	}
	p.sesi.pesan(kutip(nama)+" dikeluarkan. Untuk memakainya lagi, masuk ulang di aplikasi ponsel.", "sukses")
	return g.kembaliKe(p, "utama.pengaturan_perangkat", "")
}

func (d *basisData) punyaPerangkat(ctx context.Context, uid int64) (bool, error) {
	n, err := d.jumlah(ctx, SELECT(COUNT(STAR).AS("hitung.n")).FROM(Perangkat).WHERE(Perangkat.PenggunaID.EQ(Int(uid))))
	return n > 0, err
}
