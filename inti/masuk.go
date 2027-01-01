package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"strconv"
	"strings"
	"unicode/utf8"

	"prokopim/tabel/model"
)

// Halaman Masuk, Buat akun pertama, Keluar, dan ganti kata sandi. Padanan app/auth.py (yang tetap dipakai python run.py).

func (g *gerbang) halamanMasuk(k *kunjungan) error {
	if selesai, err := g.belumBolehMasuk(k); selesai || err != nil {
		return err
	}
	return g.tampilMasuk(k, http.StatusOK, "", tujuanDari(k.r))
}

// belumBolehMasuk: belum ada akun sama sekali -> /siapkan; sudah masuk -> Beranda.
func (g *gerbang) belumBolehMasuk(k *kunjungan) (bool, error) {
	ada, err := g.data.adaPengguna(k.r.Context())
	switch {
	case err != nil:
		return false, err
	case !ada:
		g.alihkan(k, "/siapkan")
	case k.pengguna != nil:
		g.alihkan(k, "/")
	default:
		return false, nil
	}
	return true, nil
}

func tujuanDari(r *http.Request) string {
	if k := r.URL.Query(); k.Has("next") {
		return strings.ToValidUTF8(k.Get("next"), "\uFFFD")
	}
	if r.Method == "POST" {
		return isian(r, "next")
	}
	return ""
}

func (g *gerbang) tampilMasuk(k *kunjungan, kode int, nama, tujuan string) error {
	return g.halaman(k, kode, "auth/masuk.html", map[string]any{"nama_pengguna": nama, "tujuan": tujuan})
}

func (g *gerbang) prosesMasuk(k *kunjungan) error {
	if selesai, err := g.belumBolehMasuk(k); selesai || err != nil {
		return err
	}
	r, ctx := k.r, k.r.Context()
	tujuan, nama, sandi, ip := tujuanDari(r), potong(strings.TrimSpace(isian(r, "nama_pengguna")), 150), isian(r, "sandi"), g.alamatKlien(r)

	p, kode, err := g.cobaMasuk(ctx, nama, sandi, ip)
	if err != nil || ctx.Err() != nil {
		return err
	}
	switch kode {
	case http.StatusTooManyRequests:
		tunggu := max(1, g.pembatas.sisaTunggu(nama, ip))
		k.sesi.pesan(fmt.Sprintf("Terlalu banyak percobaan masuk yang gagal. Coba lagi dalam %d menit.", (tunggu+59)/60), "galat")
		k.w.Header().Set("Retry-After", strconv.Itoa(tunggu))
	case http.StatusForbidden:
		k.sesi.pesan("Akun ini dinonaktifkan. Hubungi Admin untuk mengaktifkannya kembali.", "galat")
	case http.StatusUnauthorized:
		k.sesi.pesan("Nama pengguna atau kata sandi salah.", "galat")
	default:
		if err := g.data.catatMasuk(ctx, *p.ID); err != nil {
			return err
		}
		bukaSesi(k.sesi, p, isian(r, "ingat") == "1")
		if err := g.data.catat(ctx, *p.ID, "akun", "Masuk ke aplikasi", "sukses"); err != nil {
			return err
		}
		if !jalurLokalAman(tujuan) { // cegah pengalihan ke situs lain
			tujuan = "/"
		}
		g.alihkan(k, tujuan)
		return nil
	}
	return g.tampilMasuk(k, kode, nama, tujuan)
}

// cobaMasuk = satu percobaan masuk, dari halaman Masuk maupun aplikasi ponsel: antre, dibatasi, dan dicatat dengan aturan yang sama.
func (g *gerbang) cobaMasuk(ctx context.Context, nama, sandi, ip string) (*model.Pengguna, int, error) {
	select { // pembatas diperiksa SETELAH mendapat giliran: kiriman serentak tidak bisa mendahului hitungannya
	case giliranHash <- struct{}{}:
	case <-ctx.Done():
		return nil, 0, ctx.Err()
	}
	p, kode, err := g.periksaMasuk(ctx, nama, sandi, ip)
	<-giliranHash
	switch {
	case err != nil:
		return nil, 0, err
	case kode == http.StatusTooManyRequests:
		log.Printf("masuk ditahan sementara: pengguna=%q ip=%s", nama, ip)
	case kode == http.StatusUnauthorized:
		log.Printf("percobaan masuk gagal: pengguna=%q ip=%s", nama, ip)
		if p != nil { // dicatat agar pemilik akun tahu ada percobaan salah sandi
			asal := ""
			if g.ket.Proxy {
				asal = " dari " + ip
			}
			err = g.data.catat(ctx, *p.ID, "akun", "Percobaan masuk gagal (kata sandi salah)"+asal, "gagal")
		}
	}
	return p, kode, err
}

// periksaMasuk mengembalikan kode 200 | 401 | 403 | 429. Selalu menghitung satu hash, juga bila nama penggunanya tidak ada.
func (g *gerbang) periksaMasuk(ctx context.Context, nama, sandi, ip string) (*model.Pengguna, int, error) {
	p, err := g.data.penggunaBernama(ctx, nama)
	if err != nil {
		return nil, 0, err
	}
	if !g.pembatas.mulai(nama, ip) {
		return nil, http.StatusTooManyRequests, nil
	}
	simpanan := hashTiruan()
	if p != nil {
		simpanan = p.SandiHash
	}
	cocok := utf8.RuneCountInString(sandi) <= sandiMaks && sandiCocok(simpanan, sandi)
	if p == nil || !cocok {
		return p, http.StatusUnauthorized, nil
	}
	g.pembatas.berhasil(nama, ip)
	if p.Aktif == 0 {
		return p, http.StatusForbidden, nil
	}
	return p, http.StatusOK, nil
}

// bukaSesi memulai sesi BARU: isi lama dibuang agar cookie yang ditanam orang lain tidak ikut menjadi sah.
func bukaSesi(s *sesi, p *model.Pengguna, ingat bool) {
	s.kosongkan()
	s.pasang("uid", *p.ID)
	s.pasang("token", p.SesiToken)
	s.pasang("_permanent", ingat) // true = tetap masuk 30 hari; false = sampai browser ditutup
}

func potong(t string, maks int) string {
	if h := []rune(t); len(h) > maks {
		return string(h[:maks])
	}
	return t
}

func (g *gerbang) halamanSiapkan(k *kunjungan) error {
	ada, err := g.data.adaPengguna(k.r.Context())
	if err != nil {
		return err
	}
	if ada {
		g.alihkan(k, "/masuk")
		return nil
	}
	return g.tampilSiapkan(k, http.StatusOK, map[string]any{}, map[string]any{})
}

func (g *gerbang) tampilSiapkan(k *kunjungan, kode int, galat, isi map[string]any) error {
	return g.halaman(k, kode, "auth/siapkan.html", map[string]any{"galat": galat, "isian": isi})
}

func (g *gerbang) prosesSiapkan(k *kunjungan) error {
	r, ctx := k.r, k.r.Context()
	if ada, err := g.data.adaPengguna(ctx); err != nil {
		return err
	} else if ada {
		g.alihkan(k, "/masuk")
		return nil
	}
	nama, namaPengguna, sandi := strings.TrimSpace(isian(r, "nama_lengkap")), strings.TrimSpace(isian(r, "nama_pengguna")), isian(r, "sandi")
	galat := map[string]any{}
	if nama == "" {
		galat["nama_lengkap"] = "Nama lengkap wajib diisi."
	} else if utf8.RuneCountInString(nama) > 150 {
		galat["nama_lengkap"] = "Nama lengkap maksimal 150 karakter."
	}
	if !namaPenggunaSah(namaPengguna) {
		galat["nama_pengguna"] = "Gunakan huruf, angka, titik, atau garis bawah tanpa spasi (maks. 64 karakter)."
	}
	if p := cekSandiBaru(sandi, isian(r, "konfirmasi"), namaPengguna); p != "" {
		galat["sandi"] = p
	}
	if len(galat) > 0 {
		k.sesi.pesan("Periksa kembali isian yang ditandai.", "galat")
		return g.tampilSiapkan(k, http.StatusBadRequest, galat, map[string]any{"nama_lengkap": nama, "nama_pengguna": namaPengguna})
	}
	p, err := g.data.buatAkunPertama(ctx, nama, namaPengguna, hashSandi(sandi)) // akun pertama selalu Admin
	if errors.Is(err, errSudahAda) {
		g.alihkan(k, "/masuk")
		return nil
	}
	if err != nil {
		return err
	}
	bukaSesi(k.sesi, p, false)
	if err := g.data.catat(ctx, *p.ID, "akun", "Akun dibuat", "sukses"); err != nil {
		return err
	}
	k.sesi.pesan("Akun berhasil dibuat. Selamat datang!", "sukses")
	g.alihkan(k, "/")
	return nil
}

func (g *gerbang) prosesKeluar(k *kunjungan) error {
	if k.pengguna == nil {
		return g.keHalamanMasuk(k)
	}
	if err := g.data.putarToken(k.r.Context(), *k.pengguna.ID); err != nil {
		return err
	}
	k.sesi.kosongkan()
	k.sesi.pesan("Anda telah keluar.", "info")
	g.alihkan(k, "/masuk")
	return nil
}

func (g *gerbang) keHalamanMasuk(k *kunjungan) error {
	ada, err := g.data.adaPengguna(k.r.Context())
	if err != nil {
		return err
	}
	if !ada {
		g.alihkan(k, "/siapkan")
	} else {
		g.alihkan(k, "/masuk"+kueriTujuan(k.r))
	}
	return nil
}

// prosesSandi mengganti kata sandi akun sendiri. Halaman Akun masih dirangkai Python: bila ada galat, Python diminta
// menampilkannya kembali beserta galat per kolom.
func (g *gerbang) prosesSandi(k *kunjungan) error {
	p, r, ctx := k.pengguna, k.r, k.r.Context()
	if p == nil {
		return g.keHalamanMasuk(k)
	}
	lama, baru := isian(r, "sandi_lama"), isian(r, "sandi_baru")
	galat := map[string]string{}
	select {
	case giliranHash <- struct{}{}:
	case <-ctx.Done():
		return nil
	}
	cocok := sandiCocok(p.SandiHash, lama)
	<-giliranHash
	if !cocok {
		galat["sandi_lama"] = "Kata sandi saat ini salah."
	}
	if t := cekSandiBaru(baru, isian(r, "konfirmasi"), p.NamaPengguna); t != "" {
		galat["sandi_baru"] = t
	} else if p.WajibGantiSandi != 0 && baru == lama {
		galat["sandi_baru"] = "Gunakan kata sandi yang berbeda dari kata sandi sementara."
	}
	if len(galat) > 0 {
		teks, _ := json.Marshal(galat)
		g.kirimKosong(k, http.MethodGet, "", func(h http.Header) {
			h.Set(headerGalat, base64.StdEncoding.EncodeToString(teks))
		})
		return nil
	}
	token := tokenSesi() // sesi di browser/perangkat lain otomatis keluar; sesi ini tetap masuk
	if err := g.data.gantiSandi(ctx, *p.ID, hashSandi(baru), token); err != nil {
		return err
	}
	k.sesi.pasang("token", token)
	if err := g.data.catat(ctx, *p.ID, "akun", "Kata sandi diganti", "sukses"); err != nil {
		return err
	}
	k.sesi.pesan("Kata sandi berhasil diganti.", "sukses")
	if p.WajibGantiSandi != 0 {
		g.alihkan(k, "/")
	} else {
		g.alihkan(k, "/akun")
	}
	return nil
}
