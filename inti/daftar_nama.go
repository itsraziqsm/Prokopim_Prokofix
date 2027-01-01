package main

import (
	"context"
	"database/sql"
	"fmt"
	"slices"
	"strconv"
	"strings"

	. "github.com/go-jet/jet/v2/sqlite"

	"prokopim/tabel/model"
	. "prokopim/tabel/table"
)

// Pengaturan › Daftar Nama: tokoh, petugas, penandatangan, pegawai OS. Dokumen yang sudah dibuat menyimpan salinannya sendiri,
// jadi tidak berubah bila daftar ini diubah.

// ---------- Tokoh ----------

func (g *gerbang) isiTokoh(ctx context.Context) (map[string]any, error) {
	semua, err := semuaTokoh(ctx, g.data.db)
	nama := []string{}
	for _, t := range semua {
		nama = append(nama, t.Nama)
	}
	type baris struct {
		kunci string
		isi   map[string]any
	}
	h := []baris{}
	for i, t := range semua {
		isi := map[string]any{"id": *t.ID, "nama": t.Nama, "jumlah_pakai": t.JumlahPakai, "terakhir_dipakai": isiAtauNil(t.TerakhirDipakai),
			"sebutan": t.Sebutan, "kembar": nil, "kembar_nama": ""}
		if j := mirip(t.Nama, nama); j >= 0 { // kemungkinan kembar: disarankan di "Gabungkan"
			isi["kembar"], isi["kembar_nama"] = *semua[j].ID, semua[j].Nama
		}
		h = append(h, baris{hurufRendah(nama[i]), isi})
	}
	slices.SortStableFunc(h, func(a, b baris) int { return strings.Compare(a.kunci, b.kunci) })
	daftar := []any{}
	for _, x := range h {
		daftar = append(daftar, x.isi)
	}
	return map[string]any{"tokoh": daftar}, err
}

// tokohCocok: tokoh yang bentuk normalnya sama dengan nama ini, atau nil.
func tokohCocok(semua []model.Tokoh, nama string) *model.Tokoh {
	for i, t := range semua {
		if n := normalNama(nama); n != "" && normalNama(t.Nama) == n {
			return &semua[i]
		}
	}
	return nil
}

func tokohBernomor(semua []model.Tokoh, id int64) *model.Tokoh {
	if i := slices.IndexFunc(semua, func(t model.Tokoh) bool { return *t.ID == id }); i >= 0 {
		return &semua[i]
	}
	return nil
}

func (g *gerbang) tambahTokoh(p *permintaan) error {
	tulisan := potong(isian(p.r, "tokoh_baru"), 300)
	nama, galat := p.kat.rapikanNama(tulisan, namaMaks), ""
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaTokoh(ctx, tx)
		if err != nil {
			return err
		}
		if nama == "" {
			galat = "Isi nama tokoh."
			return errBatal
		}
		if ada := tokohCocok(semua, nama); ada != nil {
			galat = kutip(ada.Nama) + " sudah ada di daftar."
			return errBatal
		}
		if err := jalankanSemua(ctx, tx, Tokoh.INSERT(Tokoh.Nama).VALUES(nama)); err != nil {
			return err
		}
		if err := hitungUlangTokoh(ctx, tx); err != nil {
			return err
		}
		return p.catat(tx, logLembur, "Tambah tokoh", nama)
	})
	if err != nil {
		return err
	}
	if galat != "" {
		return g.ditolak(p, "tokoh", "Tokoh belum ditambahkan.", map[string]any{"tokoh_baru": galat}, map[string]any{"tokoh_baru": tulisan})
	}
	p.sesi.pesan(kutip(nama)+" ditambahkan ke daftar tokoh.", "sukses")
	return g.kembaliKe(p, "utama.pengaturan_tokoh", "")
}

// kegiatanDiperbarui: "; 3 kegiatan diperbarui." atau ".".
func kegiatanDiperbarui(n int) string {
	if n == 0 {
		return "."
	}
	return fmt.Sprintf("; %d kegiatan diperbarui.", n)
}

func (g *gerbang) aksiTokoh(p *permintaan) error {
	id, aksi := p.nomor(), isian(p.r, "aksi")
	var t *model.Tokoh
	var galat, isi map[string]any
	pesan, jenis, kenal := "", "sukses", true
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaTokoh(ctx, tx)
		if err != nil {
			return err
		}
		if t = tokohBernomor(semua, id); t == nil {
			return errBatal
		}
		ini := Tokoh.ID.EQ(Int(id))
		switch aksi {
		case "ubah":
			kn, kp, ks := "nama_"+p.id, "perbarui_"+p.id, "sebutan_"+p.id
			tulisan, perbarui := potong(isian(p.r, kn), 300), isian(p.r, kp) == "1"
			sebutan := potong(isian(p.r, ks), 400)
			nama := p.kat.rapikanNama(tulisan, namaMaks)
			salah := ""
			if nama == "" {
				salah = "Isi nama tokoh."
			} else if lain := tokohCocok(semua, nama); lain != nil && *lain.ID != id {
				salah = kutip(lain.Nama) + " sudah ada di daftar. Gunakan Gabungkan untuk menyatukan keduanya."
			}
			if salah != "" {
				galat = map[string]any{kn: salah, "tokoh": id}
				isi = map[string]any{kn: tulisan, kp: perbarui, ks: sebutan}
				return errBatal
			}
			n := 0
			if perbarui {
				if n, err = gantiTokohKegiatan(ctx, tx, p.a.id, t.Nama, nama, nama); err != nil {
					return err
				}
			}
			s := []Statement{Tokoh.UPDATE(Tokoh.Nama).SET(nama).WHERE(ini)}
			if _, dikirim := p.r.PostForm[ks]; dikirim {
				s = append(s, Tokoh.UPDATE(Tokoh.Sebutan).SET(p.kat.rapikanNama(sebutan, sebutanMaks)).WHERE(ini))
			}
			if err := jalankanSemua(ctx, tx, s...); err != nil {
				return err
			}
			if err := hitungUlangTokoh(ctx, tx); err != nil {
				return err
			}
			if pesan = "Nama tokoh diubah menjadi " + kutip(nama) + kegiatanDiperbarui(n); nama == t.Nama && n == 0 {
				pesan = "Tokoh " + kutip(nama) + " disimpan."
			}
			return p.catat(tx, logLembur, "Ubah nama tokoh", fmt.Sprintf("%s → %s; %d kegiatan", t.Nama, nama, n))
		case "gabung":
			ke := tokohBernomor(semua, angkaID(isian(p.r, "tujuan_"+p.id)))
			if ke == nil || *ke.ID == id {
				pesan, jenis = "Pilih tokoh lain sebagai tujuan penggabungan.", "galat"
				return errBatal
			}
			n, err := gantiTokohKegiatan(ctx, tx, p.a.id, t.Nama, ke.Nama, "")
			if err != nil {
				return err
			}
			terakhir := ke.TerakhirDipakai
			if t.TerakhirDipakai != nil && (terakhir == nil || *t.TerakhirDipakai > *terakhir) {
				terakhir = t.TerakhirDipakai
			}
			if terakhir != nil && *terakhir == "" {
				terakhir = nil
			}
			sebutan := ke.Sebutan
			if strings.Trim(sebutan, " ") == "" {
				sebutan = t.Sebutan
			}
			if err := jalankanSemua(ctx, tx, Tokoh.UPDATE(Tokoh.TerakhirDipakai, Tokoh.Sebutan).SET(terakhir, sebutan).WHERE(Tokoh.ID.EQ(Int(*ke.ID))),
				Tokoh.DELETE().WHERE(ini)); err != nil {
				return err
			}
			if err := hitungUlangTokoh(ctx, tx); err != nil {
				return err
			}
			pesan = kutip(t.Nama) + " digabungkan ke " + kutip(ke.Nama) + kegiatanDiperbarui(n)
			return p.catat(tx, logLembur, "Gabungkan tokoh", fmt.Sprintf("%s → %s; %d kegiatan", t.Nama, ke.Nama, n))
		case "hapus":
			if err := jalankanSemua(ctx, tx, Tokoh.DELETE().WHERE(ini)); err != nil {
				return err
			}
			pesan = kutip(t.Nama) + " dihapus dari daftar tokoh. Kegiatan yang memakainya tidak berubah."
			return p.catat(tx, logLembur, "Hapus tokoh", t.Nama)
		}
		kenal = false
		return errBatal
	})
	switch {
	case err != nil:
		return err
	case t == nil:
		return g.tidakAda(p)
	case !kenal:
		return g.tidakDikenal(p)
	case len(galat) > 0:
		return g.ditolak(p, "tokoh", "Nama "+kutip(t.Nama)+" belum diubah.", galat, isi)
	}
	p.sesi.pesan(pesan, jenis)
	return g.kembaliKe(p, "utama.pengaturan_tokoh", "")
}

// ---------- Petugas ----------

func barisPetugas(x model.SptPetugas) map[string]any {
	tugas := []string{}
	for _, t := range strings.Split(x.Uraian, "\n") {
		if strings.TrimFunc(t, spasiPython) != "" {
			tugas = append(tugas, t)
		}
	}
	return map[string]any{"id": *x.ID, "nama": x.Nama, "nip": x.Nip, "pangkat": x.Pangkat, "jabatan": x.Jabatan, "uraian": x.Uraian,
		"selalu_ikut": x.SelaluIkut, "aktif": x.Aktif, "tugas": tugas}
}

func (g *gerbang) isiPetugas(ctx context.Context, idUbah any) (map[string]any, error) {
	semua, err := semuaPetugas(ctx, g.data.db)
	daftar, jabatan, kolom := []any{}, []string{}, 2 // kolom "Uraian Tugas 3" dst. hanya bila ada yang memakainya
	for _, x := range semua {
		b := barisPetugas(x)
		daftar, jabatan, kolom = append(daftar, b), append(jabatan, x.Jabatan), max(kolom, len(b["tugas"].([]string)))
	}
	return map[string]any{"petugas": daftar, "kolom_tugas": kolom, "pilihan_jabatan": pilihanSaring(jabatan), "tugas_maks": tugasMaks, "id_ubah": idUbah}, err
}

func petugasBernomor(semua []model.SptPetugas, id int64) *model.SptPetugas {
	if i := slices.IndexFunc(semua, func(x model.SptPetugas) bool { return *x.ID == id }); i >= 0 {
		return &semua[i]
	}
	return nil
}

// bacaPetugas mengambil isian formulir petugas; akhiran "_pt_baru" atau "_pt_<id>".
func (p *permintaan) bacaPetugas(akhiran string) model.SptPetugas {
	ambil := func(nama string) string { return isian(p.r, nama+akhiran) }
	tugas := ambil("uraian") // bentuk lama: satu isian beberapa baris
	if _, dikirim := p.r.PostForm["tugas"+akhiran]; dikirim {
		tugas = strings.Join(p.pilihan("tugas"+akhiran), "\n")
	}
	return model.SptPetugas{Nama: p.kat.rapikanNama(ambil("nama"), namaMaks), Nip: rapikan(ambil("nip"), nipMaks), Pangkat: rapikan(ambil("pangkat"), pangkatMaks),
		Jabatan: rapikan(ambil("jabatan"), jabatanMaks), Uraian: rapikanTugas(tugas), SelaluIkut: satuAtauNol(ambil("selalu_ikut") == "1"),
		Aktif: satuAtauNol(ambil("nonaktif") != "1")}
}

// simpanPetugas: tambah (alamat tanpa id) atau ubah.
func (g *gerbang) simpanPetugas(p *permintaan) error {
	id, akhiran := p.nomor(), "_pt_baru"
	if id != 0 {
		akhiran = "_pt_" + strconv.FormatInt(id, 10)
	}
	x, galat := p.bacaPetugas(akhiran), map[string]any{}
	var lama *model.SptPetugas
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaPetugas(ctx, tx)
		if err != nil {
			return err
		}
		if lama = petugasBernomor(semua, id); id != 0 && lama == nil {
			return errBatal
		}
		if x.Nama == "" {
			galat["nama"] = "Isi nama petugas."
		}
		urutan := int64(1)
		for _, y := range semua {
			if x.Nama != "" && galat["nama"] == nil && *y.ID != id && normalNama(y.Nama) == normalNama(x.Nama) {
				galat["nama"] = kutip(y.Nama) + " sudah ada di daftar petugas."
			}
			urutan = max(urutan, y.Urutan+1)
		}
		if x.Jabatan == "" {
			galat["jabatan"] = "Isi jabatan."
		}
		if len(galat) > 0 {
			return errBatal
		}
		kolom := ColumnList{SptPetugas.Nama, SptPetugas.Nip, SptPetugas.Pangkat, SptPetugas.Jabatan, SptPetugas.Uraian, SptPetugas.SelaluIkut, SptPetugas.Aktif}
		if lama != nil {
			if err := jalankanSemua(ctx, tx, SptPetugas.UPDATE(kolom).MODEL(x).WHERE(SptPetugas.ID.EQ(Int(id)))); err != nil {
				return err
			}
			return p.catat(tx, logSpt, "Ubah petugas", x.Nama)
		}
		x.Urutan = urutan
		if err := jalankanSemua(ctx, tx, SptPetugas.INSERT(append(kolom, SptPetugas.Urutan)).MODEL(x)); err != nil {
			return err
		}
		return p.catat(tx, logSpt, "Tambah petugas", x.Nama)
	})
	if err != nil {
		return err
	}
	if id != 0 && lama == nil {
		return g.tidakAda(p)
	}
	if len(galat) > 0 {
		isi := berakhiran(map[string]any{"nama": x.Nama, "nip": x.Nip, "pangkat": x.Pangkat, "jabatan": x.Jabatan, "uraian": x.Uraian,
			"selalu_ikut": x.SelaluIkut, "aktif": x.Aktif}, akhiran)
		galat, pesan := berakhiran(galat, akhiran), "Petugas belum ditambahkan."+periksaIsian
		if lama != nil {
			galat["petugas"], pesan = id, "Petugas "+kutip(lama.Nama)+" belum disimpan." // modal Ubah tetap terbuka
		}
		return g.ditolak(p, "petugas", pesan, galat, isi)
	}
	if lama != nil {
		p.sesi.pesan("Petugas "+kutip(x.Nama)+" disimpan.", "sukses")
	} else {
		p.sesi.pesan(kutip(x.Nama)+" ditambahkan ke daftar petugas.", "sukses")
	}
	return g.kembaliKe(p, "utama.pengaturan_petugas", "")
}

func (g *gerbang) aksiPetugas(p *permintaan) error {
	id, aksi, fokus := p.nomor(), isian(p.r, "aksi"), ""
	if aksi == "simpan" && id != 0 {
		return g.simpanPetugas(p)
	}
	var x *model.SptPetugas
	kenal := true
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaPetugas(ctx, tx)
		if err != nil {
			return err
		}
		if x = petugasBernomor(semua, id); x == nil {
			return errBatal
		}
		switch aksi {
		case "naik", "turun":
			fokus = aksi + "-petugas-" + strconv.FormatInt(id, 10)
			slices.SortFunc(semua, func(a, b model.SptPetugas) int {
				if a.Urutan != b.Urutan {
					return int(a.Urutan - b.Urutan)
				}
				return int(*a.ID - *b.ID)
			})
			urut := []int64{}
			for _, y := range semua {
				urut = append(urut, *y.ID)
			}
			return geserUrutan(urut, id, arah(aksi), func(id, n int64) error {
				return jalankanSemua(ctx, tx, SptPetugas.UPDATE(SptPetugas.Urutan).SET(n).WHERE(SptPetugas.ID.EQ(Int(id))))
			})
		case "hapus":
			if err := jalankanSemua(ctx, tx, SptPetugas.DELETE().WHERE(SptPetugas.ID.EQ(Int(id)))); err != nil {
				return err
			}
			return p.catat(tx, logSpt, "Hapus petugas", x.Nama)
		}
		kenal = false
		return errBatal
	})
	switch {
	case err != nil:
		return err
	case x == nil:
		return g.tidakAda(p)
	case !kenal:
		return g.tidakDikenal(p)
	case aksi == "hapus":
		p.sesi.pesan(kutip(x.Nama)+" dihapus dari daftar petugas. SPT yang sudah dibuat tidak berubah.", "sukses")
	}
	return g.kembaliKe(p, "utama.pengaturan_petugas", fokus)
}

func (g *gerbang) hapusPetugas(p *permintaan) error {
	nama := []string{}
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaPetugas(ctx, tx)
		for _, id := range p.idTerpilih("petugas") {
			if x := petugasBernomor(semua, id); err == nil && x != nil {
				nama = append(nama, x.Nama)
				err = jalankanSemua(ctx, tx, SptPetugas.DELETE().WHERE(SptPetugas.ID.EQ(Int(id))))
			}
		}
		if err != nil || len(nama) == 0 {
			return err
		}
		return p.catat(tx, logSpt, "Hapus petugas", potong(strings.Join(nama, ", "), 300))
	})
	if err != nil {
		return err
	}
	if len(nama) > 0 {
		p.sesi.pesan(fmt.Sprintf("%d petugas dihapus dari daftar. SPT yang sudah dibuat tidak berubah.", len(nama)), "sukses")
	} else {
		p.sesi.pesan("Tidak ada petugas yang dipilih.", "info")
	}
	return g.kembaliKe(p, "utama.pengaturan_petugas", "")
}

// ---------- Penandatangan ----------

// bacaPenandatangan: kolom yang kosong diisi dari petugas terpilih (dengan JS sudah terisi di browser; yang diketik tetap menang).
func (p *permintaan) bacaPenandatangan(akhiran string, petugas []model.SptPetugas) model.SptPenandatangan {
	ambil := func(nama string) string { return isian(p.r, nama+akhiran) }
	t := model.SptPenandatangan{Jabatan: rapikanJabatan(ambil("jabatan")), Nama: p.kat.rapikanNama(ambil("nama"), namaMaks),
		Pangkat: rapikan(ambil("pangkat"), namaMaks), Nip: rapikan(ambil("nip"), nipMaks)}
	if x := petugasBernomor(petugas, angkaID(ambil("dari_petugas"))); x != nil {
		for _, y := range []struct {
			kolom *string
			nilai string
		}{{&t.Jabatan, x.Jabatan}, {&t.Nama, p.kat.namaRapi(x.Nama)}, {&t.Pangkat, x.Pangkat}, {&t.Nip, x.Nip}} {
			if *y.kolom == "" {
				*y.kolom = y.nilai
			}
		}
	}
	return t
}

func penandatanganBernomor(semua []model.SptPenandatangan, id int64) *model.SptPenandatangan {
	if i := slices.IndexFunc(semua, func(x model.SptPenandatangan) bool { return *x.ID == id }); i >= 0 {
		return &semua[i]
	}
	return nil
}

func (g *gerbang) simpanPenandatangan(p *permintaan) error {
	id, akhiran := p.nomor(), "_ttd_baru"
	if id != 0 {
		akhiran = "_ttd_" + strconv.FormatInt(id, 10)
	}
	var t model.SptPenandatangan
	var lama *model.SptPenandatangan
	galat := map[string]any{}
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		petugas, err := semuaPetugas(ctx, tx)
		if err != nil {
			return err
		}
		semua, err := semuaPenandatangan(ctx, tx)
		if err != nil {
			return err
		}
		if lama = penandatanganBernomor(semua, id); id != 0 && lama == nil {
			return errBatal
		}
		if t = p.bacaPenandatangan(akhiran, petugas); t.Jabatan == "" {
			galat["jabatan"] = "Isi jabatan penandatangan."
		}
		if t.Nama == "" {
			galat["nama"] = "Isi nama penandatangan."
		}
		if len(galat) > 0 {
			return errBatal
		}
		kolom := ColumnList{SptPenandatangan.Jabatan, SptPenandatangan.Nama, SptPenandatangan.Pangkat, SptPenandatangan.Nip}
		if lama != nil {
			if err := jalankanSemua(ctx, tx, SptPenandatangan.UPDATE(kolom).MODEL(t).WHERE(SptPenandatangan.ID.EQ(Int(id)))); err != nil {
				return err
			}
			return p.catat(tx, logSpt, "Ubah penandatangan", t.Nama)
		}
		t.Bawaan, t.Urutan = satuAtauNol(len(semua) == 0), 1 // yang pertama otomatis menjadi bawaan
		for _, x := range semua {
			t.Urutan = max(t.Urutan, x.Urutan+1)
		}
		if err := jalankanSemua(ctx, tx, SptPenandatangan.INSERT(append(kolom, SptPenandatangan.Bawaan, SptPenandatangan.Urutan)).MODEL(t)); err != nil {
			return err
		}
		return p.catat(tx, logSpt, "Tambah penandatangan", t.Nama)
	})
	if err != nil {
		return err
	}
	if id != 0 && lama == nil {
		return g.tidakAda(p)
	}
	if len(galat) > 0 {
		galat, pesan := berakhiran(galat, akhiran), "Penandatangan belum ditambahkan."+periksaIsian
		if lama != nil {
			galat["ttd"], pesan = id, "Penandatangan "+kutip(lama.Nama)+" belum disimpan."
		}
		return g.ditolak(p, "penandatangan", pesan, galat,
			berakhiran(map[string]any{"jabatan": t.Jabatan, "nama": t.Nama, "pangkat": t.Pangkat, "nip": t.Nip}, akhiran))
	}
	if lama != nil {
		p.sesi.pesan("Penandatangan "+kutip(t.Nama)+" disimpan.", "sukses")
	} else {
		p.sesi.pesan(kutip(t.Nama)+" ditambahkan sebagai penandatangan.", "sukses")
	}
	return g.kembaliKe(p, "utama.pengaturan_penandatangan", "")
}

func (g *gerbang) aksiPenandatangan(p *permintaan) error {
	id, aksi := p.nomor(), isian(p.r, "aksi")
	if aksi == "simpan" && id != 0 {
		return g.simpanPenandatangan(p)
	}
	var t *model.SptPenandatangan
	pesan, kenal := "", true
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaPenandatangan(ctx, tx)
		if err != nil {
			return err
		}
		if t = penandatanganBernomor(semua, id); t == nil {
			return errBatal
		}
		bawaan := func(id int64) error {
			return jalankanSemua(ctx, tx, SptPenandatangan.UPDATE(SptPenandatangan.Bawaan).SET(0).WHERE(SptPenandatangan.ID.NOT_EQ(Int(id))),
				SptPenandatangan.UPDATE(SptPenandatangan.Bawaan).SET(1).WHERE(SptPenandatangan.ID.EQ(Int(id))))
		}
		switch aksi {
		case "bawaan":
			pesan = kutip(t.Nama) + " menjadi penandatangan bawaan."
			return bawaan(id)
		case "hapus":
			pesan = kutip(t.Nama) + " dihapus dari daftar penandatangan. SPT yang sudah dibuat tidak berubah."
			if err := jalankanSemua(ctx, tx, SptPenandatangan.DELETE().WHERE(SptPenandatangan.ID.EQ(Int(id)))); err != nil {
				return err
			}
			// Urut: bawaan dulu, lalu menurut urutan. Tidak ada bawaan tersisa = yang teratas menjadi bawaan.
			sisa := slices.DeleteFunc(slices.Clone(semua), func(x model.SptPenandatangan) bool { return *x.ID == id })
			if len(sisa) > 0 && sisa[0].Bawaan == 0 {
				if err := bawaan(*sisa[0].ID); err != nil {
					return err
				}
			}
			return p.catat(tx, logSpt, "Hapus penandatangan", t.Nama)
		}
		kenal = false
		return errBatal
	})
	switch {
	case err != nil:
		return err
	case t == nil:
		return g.tidakAda(p)
	case !kenal:
		return g.tidakDikenal(p)
	}
	p.sesi.pesan(pesan, "sukses")
	return g.kembaliKe(p, "utama.pengaturan_penandatangan", "")
}

// ---------- Pegawai OS ----------

// pegawaiOS: formulirnya ikut mati (404) bersama alat Absensi OS selama masih beta.
func (g *gerbang) pegawaiOS(f func(*permintaan) error) func(*permintaan) error {
	return func(p *permintaan) error {
		if p.kat.modul(logOs) == nil {
			return g.tidakAda(p)
		}
		return f(p)
	}
}

func pegawaiBernomor(semua []model.PegawaiOS, id int64) *model.PegawaiOS {
	if i := slices.IndexFunc(semua, func(x model.PegawaiOS) bool { return *x.ID == id }); i >= 0 {
		return &semua[i]
	}
	return nil
}

func (g *gerbang) simpanPegawaiOS(p *permintaan) error {
	id, akhiran := p.nomor(), "_os_baru"
	if id != 0 {
		akhiran = "_os_" + strconv.FormatInt(id, 10)
	}
	ambil := func(nama string) string { return isian(p.r, nama+akhiran) }
	x := model.PegawaiOS{Nama: p.kat.rapikanNama(ambil("nama"), namaMaks), Bagian: rapikan(ambil("bagian"), jabatanMaks),
		Uraian: rapikan(ambil("uraian"), uraianMaks), Jabatan: rapikan(ambil("jabatan"), jabatanMaks)}
	galat, ada := map[string]any{}, true
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaPegawaiOS(ctx, tx)
		if err != nil {
			return err
		}
		if ada = id == 0 || pegawaiBernomor(semua, id) != nil; !ada {
			return errBatal
		}
		if x.Nama == "" {
			galat["nama"] = "Isi nama lengkap."
		} else if slices.ContainsFunc(semua, func(y model.PegawaiOS) bool { return *y.ID != id && normalNama(y.Nama) == normalNama(x.Nama) }) {
			galat["nama"] = kutip(x.Nama) + " sudah ada di daftar."
		}
		if x.Jabatan == "" {
			galat["jabatan"] = "Isi jabatan."
		}
		if len(galat) > 0 {
			return errBatal
		}
		kolom := ColumnList{PegawaiOS.Nama, PegawaiOS.Bagian, PegawaiOS.Uraian, PegawaiOS.Jabatan}
		if id != 0 {
			if err := jalankanSemua(ctx, tx, PegawaiOS.UPDATE(kolom).MODEL(x).WHERE(PegawaiOS.ID.EQ(Int(id)))); err != nil {
				return err
			}
			return p.catat(tx, logOs, "Ubah pegawai OS", x.Nama)
		}
		if err := jalankanSemua(ctx, tx, PegawaiOS.INSERT(kolom).MODEL(x)); err != nil {
			return err
		}
		return p.catat(tx, logOs, "Tambah pegawai OS", x.Nama)
	})
	if err != nil {
		return err
	}
	if !ada {
		return g.tidakAda(p)
	}
	if len(galat) > 0 {
		galat = berakhiran(galat, akhiran)
		if id != 0 {
			galat["pegawai_os"] = id
		}
		return g.ditolak(p, "pegawai_os", "Pegawai OS belum disimpan."+periksaIsian, galat,
			berakhiran(map[string]any{"nama": x.Nama, "bagian": x.Bagian, "uraian": x.Uraian, "jabatan": x.Jabatan}, akhiran))
	}
	if id != 0 {
		p.sesi.pesan(kutip(x.Nama)+" disimpan.", "sukses")
	} else {
		p.sesi.pesan(kutip(x.Nama)+" ditambahkan.", "sukses")
	}
	return g.kembaliKe(p, "utama.pengaturan_pegawai_os", "")
}

func (g *gerbang) aksiPegawaiOS(p *permintaan) error {
	aksi := isian(p.r, "aksi")
	if aksi == "simpan" && p.nomor() != 0 {
		return g.simpanPegawaiOS(p)
	}
	semua, err := semuaPegawaiOS(p.r.Context(), g.data.db)
	switch {
	case err != nil:
		return err
	case pegawaiBernomor(semua, p.nomor()) == nil:
		return g.tidakAda(p)
	case aksi == "hapus":
		return g.hapusPegawai(p, []int64{p.nomor()})
	}
	return g.tidakDikenal(p)
}

func (g *gerbang) hapusPegawaiOS(p *permintaan) error {
	return g.hapusPegawai(p, p.idTerpilih("pegawai"))
}

func (g *gerbang) hapusPegawai(p *permintaan, id []int64) error {
	nama := []string{}
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaPegawaiOS(ctx, tx)
		for _, i := range id {
			if x := pegawaiBernomor(semua, i); err == nil && x != nil {
				nama = append(nama, x.Nama)
				err = jalankanSemua(ctx, tx, PegawaiOS.DELETE().WHERE(PegawaiOS.ID.EQ(Int(i))))
			}
		}
		if err != nil || len(nama) == 0 {
			return err
		}
		return p.catat(tx, logOs, "Hapus pegawai OS", potong(strings.Join(nama, ", "), 300))
	})
	if err != nil {
		return err
	}
	switch len(nama) {
	case 0:
		p.sesi.pesan("Tidak ada pegawai yang dipilih.", "info")
	case 1:
		p.sesi.pesan(kutip(nama[0])+" dihapus dari daftar. Absensi yang sudah dibuat tidak berubah.", "sukses")
	default:
		p.sesi.pesan(fmt.Sprintf("%d pegawai OS dihapus dari daftar. Absensi yang sudah dibuat tidak berubah.", len(nama)), "sukses")
	}
	return g.kembaliKe(p, "utama.pengaturan_pegawai_os", "")
}
