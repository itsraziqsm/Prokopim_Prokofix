package main

import (
	"context"
	"database/sql"
	"net/http"
	"slices"
	"strconv"
	"strings"
	"unicode/utf8"

	. "github.com/go-jet/jet/v2/sqlite"

	"prokopim/tabel/model"
	. "prokopim/tabel/table"
)

// Pengaturan › Sistem › Pengguna: Admin mengelola akun lain. Padanan app/kelola_akun.py.
//
// Akun tidak pernah dihapus (menghapusnya ikut menghapus SPT, surat, dan lognya), hanya dinonaktifkan. Selalu tersisa minimal satu
// Admin aktif, dan Admin tidak bisa menurunkan atau menonaktifkan dirinya sendiri. Keduanya diperiksa di dalam transaksi tulis:
// dua Admin yang saling menurunkan pada saat yang sama tidak bisa menyisakan nol Admin.

const (
	pesanAdminTerakhir = "Harus tersisa minimal satu Admin aktif."
	endpointPengguna   = "kelola_akun.index"
)

func (k *katalog) peranSah(t string) bool { return slices.Contains(k.UrutanPeran, t) }

// fiturSah: alat yang dikenal, urut daftar alat; alat yang diperlukan alat lain ikut ditambahkan.
func (k *katalog) fiturSah(pilihan []string) []string {
	h := []string{}
	for _, m := range k.Kartu {
		if slices.Contains(pilihan, m) || slices.ContainsFunc(pilihan, func(x string) bool { return k.Perlu[x] == m }) {
			h = append(h, m)
		}
	}
	return h
}

func (k *katalog) namaFitur(id []string) string {
	h := []string{}
	for _, m := range id {
		h = append(h, teks(k.modul(m)["nama"]))
	}
	if len(h) == 0 {
		return "tidak ada"
	}
	return strings.Join(h, ", ")
}

func (g *gerbang) tampilPengguna(p *permintaan, galat, isi map[string]any, kode int) error {
	ctx, db := p.r.Context(), g.data.db
	semua, err := semuaAkun(ctx, db)
	if err != nil {
		return err
	}
	var fitur []model.AksesFitur
	if err := SELECT(AksesFitur.AllColumns).FROM(AksesFitur).QueryContext(ctx, db, &fitur); err != nil {
		return err
	}
	var tambahan []model.AksesTambahan
	if err := SELECT(AksesTambahan.AllColumns).FROM(AksesTambahan).ORDER_BY(AksesTambahan.Modul, AksesTambahan.Tim).QueryContext(ctx, db, &tambahan); err != nil {
		return err
	}
	modulTim := map[string]string{}
	for _, m := range p.kat.ModulTim {
		modulTim[m[0]] = m[1]
	}
	daftar := []any{}
	for _, a := range semua {
		milik, lain, namaLain, namaFitur := []string{}, []string{}, []string{}, []string{}
		for _, f := range fitur {
			if f.PenggunaID == *a.ID {
				milik = append(milik, f.Modul)
			}
		}
		for _, k := range p.kat.Kelompok {
			for _, m := range k.Modul {
				if slices.Contains(milik, teks(m["id"])) {
					namaFitur = append(namaFitur, teks(m["nama"]))
				}
			}
		}
		for _, t := range tambahan {
			if label, ada := modulTim[t.Modul]; ada && t.PenggunaID == *a.ID {
				lain = append(lain, t.Modul+":"+t.Tim)
				namaLain = append(namaLain, label+" – Tim "+p.kat.labelPeran(t.Tim))
			}
		}
		daftar = append(daftar, map[string]any{"id": *a.ID, "nama_lengkap": a.NamaLengkap, "nama_pengguna": a.NamaPengguna, "peran": a.Peran,
			"aktif": a.Aktif, "wajib_ganti_sandi": a.WajibGantiSandi, "login_terakhir": isiAtauNil(a.LoginTerakhir), "fitur": milik,
			"nama_fitur": strings.Join(namaFitur, ", "), "tambahan": lain, "nama_tambahan": strings.Join(namaLain, "; ")})
	}
	peran := []any{}
	for _, x := range p.kat.UrutanPeran {
		peran = append(peran, []any{x, p.kat.labelPeran(x)})
	}
	return g.kirimKode(p, kode, "pengaturan/pengguna.html", map[string]any{"judul_sub": p.kat.JudulSub["pengguna"], "bagian_sub": "pengguna", "pengguna": daftar,
		"pilihan_peran": peran, "modul_tim": pasangan(p.kat.ModulTim), "kelompok_fitur": p.kelompokTemplat(),
		"galat": denganTambahan(galat, nil), "isian": denganTambahan(isi, nil)})
}

func galatNama(nama string) string {
	switch n := utf8.RuneCountInString(nama); {
	case n == 0:
		return "Nama lengkap wajib diisi."
	case n > 150:
		return "Nama lengkap maksimal 150 karakter."
	}
	return ""
}

func (g *gerbang) tambahAkun(p *permintaan) error {
	r := p.r
	rapi := func(nama string) string { return strings.TrimFunc(isian(r, nama), spasiPython) }
	nama, namaPengguna, peran, sandi, fitur := rapi("nama_lengkap"), rapi("nama_pengguna"), rapi("peran"), isian(r, "sandi"), p.pilihan("fitur")
	periksa := map[string]string{"nama_lengkap": galatNama(nama), "sandi": cekSandiBaru(sandi, isian(r, "konfirmasi"), namaPengguna)}
	if !namaPenggunaSah(namaPengguna) {
		periksa["nama_pengguna"] = "Gunakan huruf, angka, titik, atau garis bawah tanpa spasi (maks. 64 karakter)."
	}
	if !p.kat.peranSah(peran) {
		periksa["peran"] = "Pilih peran akun."
	}
	galat := buangKosong(periksa)
	hash := ""
	if len(galat) == 0 {
		hash = hashSandi(sandi) // di luar transaksi: ±0,1 detik tanpa menahan giliran menulis
	}
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		if galat["nama_pengguna"] == nil {
			if ada, err := namaPenggunaTerpakai(ctx, tx, namaPengguna); err != nil {
				return err
			} else if ada {
				galat["nama_pengguna"] = "Nama pengguna ini sudah dipakai akun lain."
			}
		}
		if len(galat) > 0 {
			return errBatal
		}
		var baru model.Pengguna
		if err := Pengguna.INSERT(Pengguna.NamaLengkap, Pengguna.NamaPengguna, Pengguna.SandiHash, Pengguna.SesiToken, Pengguna.Peran, Pengguna.WajibGantiSandi).
			VALUES(nama, namaPengguna, hash, tokenSesi(), peran, 1).RETURNING(Pengguna.ID).QueryContext(ctx, tx, &baru); err != nil {
			return err
		}
		rincian := namaPengguna + " (" + p.kat.labelPeran(peran) + ")"
		if peran != peranAdmin {
			diberi := p.kat.fiturSah(fitur)
			if err := aturFitur(ctx, tx, *baru.ID, diberi); err != nil {
				return err
			}
			if len(diberi) > 0 {
				rincian += "; fitur: " + p.kat.namaFitur(diberi)
			}
		}
		return p.catat(tx, "akun", "Tambah akun", rincian)
	})
	if err != nil {
		return err
	}
	if len(galat) > 0 {
		p.sesi.pesan("Akun belum dibuat."+periksaIsian, "galat")
		return g.tampilPengguna(p, galat, map[string]any{"nama_lengkap": nama, "nama_pengguna": namaPengguna, "peran": peran, "fitur": fitur}, http.StatusBadRequest)
	}
	p.sesi.pesan("Akun "+namaPengguna+" dibuat. Kata sandi sementara wajib diganti saat masuk pertama.", "sukses")
	return g.kembaliKe(p, endpointPengguna, "")
}

// hasilAksi = jawaban untuk satu tombol di baris akun.
type hasilAksi struct {
	pesan, jenis string
	galat, isi   map[string]any // terisi = kembali ke formulir
	tujuan       string         // kosong = kembali ke baris akunnya
	tanpaFokus   bool
}

func (g *gerbang) aksiAkun(p *permintaan) error {
	uid := p.nomor()
	kerjakan := map[string]func(context.Context, *sql.Tx, *permintaan, *model.Pengguna) (hasilAksi, error){
		"simpan": simpanAkun, "fitur": simpanFiturAkun, "akses": simpanAksesAkun, "nonaktif": aktifkanAkun, "aktif": aktifkanAkun, "sandi": aturUlangSandi,
	}[isian(p.r, "aksi")]
	var h hasilAksi
	ada := false
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		a, err := akunBernomor(ctx, tx, uid)
		if ada = a != nil; err != nil || !ada || kerjakan == nil {
			return err
		}
		h, err = kerjakan(ctx, tx, p, a)
		return err
	})
	switch {
	case err != nil:
		return err
	case !ada:
		return g.tidakAda(p)
	case kerjakan == nil:
		return g.tidakDikenal(p)
	}
	p.sesi.pesan(h.pesan, h.jenis)
	if len(h.galat) > 0 {
		h.galat["akun"] = uid // bagian Ubah akun ini tetap terbuka
		return g.tampilPengguna(p, h.galat, h.isi, http.StatusBadRequest)
	}
	if h.tujuan != "" {
		return g.kembaliKe(p, h.tujuan, "")
	}
	if h.tanpaFokus {
		return g.kembaliKe(p, endpointPengguna, "")
	}
	return g.kembaliKe(p, endpointPengguna, "akun-"+strconv.FormatInt(uid, 10))
}

func simpanAkun(ctx context.Context, tx *sql.Tx, p *permintaan, a *model.Pengguna) (hasilAksi, error) {
	kn, kp := "nama_"+strconv.FormatInt(*a.ID, 10), "peran_"+strconv.FormatInt(*a.ID, 10)
	nama, peran := strings.TrimFunc(isian(p.r, kn), spasiPython), isian(p.r, kp)
	galat := buangKosong(map[string]string{kn: galatNama(nama)})
	if !p.kat.peranSah(peran) {
		galat[kp] = "Pilih peran akun."
	} else if a.Peran == peranAdmin && peran != peranAdmin {
		if *a.ID == p.a.id {
			galat[kp] = "Anda tidak bisa menurunkan peran akun Anda sendiri."
		} else if lain, err := adaAdminLain(ctx, tx, *a.ID); err != nil {
			return hasilAksi{}, err
		} else if a.Aktif != 0 && !lain {
			galat[kp] = pesanAdminTerakhir
		}
	}
	if len(galat) > 0 {
		return hasilAksi{pesan: "Perubahan belum disimpan." + periksaIsian, jenis: "galat", galat: galat, isi: map[string]any{kn: nama, kp: peran}}, nil
	}
	if err := jalankanSemua(ctx, tx, Pengguna.UPDATE(Pengguna.NamaLengkap, Pengguna.Peran).SET(nama, peran).WHERE(Pengguna.ID.EQ(Int(*a.ID)))); err != nil {
		return hasilAksi{}, err
	}
	return hasilAksi{pesan: "Akun " + a.NamaPengguna + " disimpan.", jenis: "sukses"},
		p.catat(tx, "akun", "Ubah akun", a.NamaPengguna+" ("+p.kat.labelPeran(peran)+")")
}

func simpanFiturAkun(ctx context.Context, tx *sql.Tx, p *permintaan, a *model.Pengguna) (hasilAksi, error) {
	if a.Peran == peranAdmin {
		return hasilAksi{pesan: "Admin sudah bisa memakai semua fitur.", jenis: "info"}, nil
	}
	dipilih := p.pilihan("fitur_" + strconv.FormatInt(*a.ID, 10))
	diberi := p.kat.fiturSah(dipilih)
	if err := aturFitur(ctx, tx, *a.ID, diberi); err != nil {
		return hasilAksi{}, err
	}
	pesan := "Fitur " + a.NamaPengguna + " disimpan."
	if ikut := slices.DeleteFunc(slices.Clone(diberi), func(m string) bool { return slices.Contains(dipilih, m) }); len(ikut) > 0 {
		pesan += " " + p.kat.namaFitur(ikut) + " ikut diberikan karena diperlukan."
	}
	return hasilAksi{pesan: pesan, jenis: "sukses"}, p.catat(tx, "akun", "Ubah fitur akun", a.NamaPengguna+": "+p.kat.namaFitur(diberi))
}

// simpanAksesAkun mengganti seluruh akses ke data tim lain.
func simpanAksesAkun(ctx context.Context, tx *sql.Tx, p *permintaan, a *model.Pengguna) (hasilAksi, error) {
	if a.Peran == peranAdmin {
		return hasilAksi{pesan: "Admin sudah melihat data semua tim; akses tambahan tidak diperlukan.", jenis: "info"}, nil
	}
	label := map[string]string{}
	for _, m := range p.kat.ModulTim {
		label[m[0]] = m[1]
	}
	sah := [][2]string{}
	for _, x := range p.pilihan("akses_" + strconv.FormatInt(*a.ID, 10)) {
		modul, tim, _ := strings.Cut(x, ":")
		if label[modul] != "" && p.kat.peranSah(tim) && tim != a.Peran {
			sah = append(sah, [2]string{modul, tim})
		}
	}
	slices.SortFunc(sah, func(x, y [2]string) int { return slices.Compare(x[:], y[:]) })
	s, nama := []Statement{AksesTambahan.DELETE().WHERE(AksesTambahan.PenggunaID.EQ(Int(*a.ID)))}, []string{}
	for _, x := range slices.Compact(sah) {
		s = append(s, AksesTambahan.INSERT(AksesTambahan.PenggunaID, AksesTambahan.Modul, AksesTambahan.Tim).VALUES(*a.ID, x[0], x[1]))
		nama = append(nama, label[x[0]]+" – "+p.kat.labelPeran(x[1]))
	}
	if err := jalankanSemua(ctx, tx, s...); err != nil {
		return hasilAksi{}, err
	}
	rincian := "tidak ada"
	if len(nama) > 0 {
		rincian = strings.Join(nama, ", ")
	}
	return hasilAksi{pesan: "Akses tambahan " + a.NamaPengguna + " disimpan.", jenis: "sukses"}, p.catat(tx, "akun", "Ubah akses tambahan", a.NamaPengguna+": "+rincian)
}

func aktifkanAkun(ctx context.Context, tx *sql.Tx, p *permintaan, a *model.Pengguna) (hasilAksi, error) {
	ubah, hasil := Pengguna.UPDATE(Pengguna.Aktif).SET(1), "diaktifkan kembali"
	if isian(p.r, "aksi") == "nonaktif" {
		if *a.ID == p.a.id {
			return hasilAksi{pesan: "Anda tidak bisa menonaktifkan akun Anda sendiri.", jenis: "galat", tanpaFokus: true}, nil
		}
		if a.Peran == peranAdmin {
			if lain, err := adaAdminLain(ctx, tx, *a.ID); err != nil || !lain {
				return hasilAksi{pesan: pesanAdminTerakhir, jenis: "galat", tanpaFokus: true}, err
			}
		}
		if err := jalankanSemua(ctx, tx, Perangkat.DELETE().WHERE(Perangkat.PenggunaID.EQ(Int(*a.ID)))); err != nil {
			return hasilAksi{}, err
		}
		ubah, hasil = Pengguna.UPDATE(Pengguna.Aktif, Pengguna.SesiToken).SET(0, tokenSesi()), "dinonaktifkan" // langsung keluar di semua perangkat
	}
	if err := jalankanSemua(ctx, tx, ubah.WHERE(Pengguna.ID.EQ(Int(*a.ID)))); err != nil {
		return hasilAksi{}, err
	}
	return hasilAksi{pesan: "Akun " + a.NamaPengguna + " " + hasil + ".", jenis: "sukses"}, p.catat(tx, "akun", "Akun "+hasil, a.NamaPengguna)
}

func aturUlangSandi(ctx context.Context, tx *sql.Tx, p *permintaan, a *model.Pengguna) (hasilAksi, error) {
	if *a.ID == p.a.id {
		return hasilAksi{pesan: "Ganti kata sandi Anda sendiri di halaman Akun.", jenis: "galat", tujuan: "auth.akun"}, nil
	}
	id := strconv.FormatInt(*a.ID, 10)
	sandi := isian(p.r, "sandi_"+id)
	if t := cekSandiBaru(sandi, isian(p.r, "konfirmasi_"+id), a.NamaPengguna); t != "" {
		return hasilAksi{pesan: "Kata sandi belum diatur ulang." + periksaIsian, jenis: "galat", galat: map[string]any{"sandi_" + id: t}}, nil
	}
	if err := jalankanSemua(ctx, tx, Pengguna.UPDATE(Pengguna.SandiHash, Pengguna.SesiToken, Pengguna.WajibGantiSandi).SET(hashSandi(sandi), tokenSesi(), 1).
		WHERE(Pengguna.ID.EQ(Int(*a.ID)))); err != nil {
		return hasilAksi{}, err
	}
	return hasilAksi{pesan: "Kata sandi " + a.NamaPengguna + " diatur ulang. Sampaikan kata sandi sementara itu kepadanya; ia wajib menggantinya saat masuk.", jenis: "sukses"},
		p.catat(tx, "akun", "Atur ulang kata sandi", a.NamaPengguna)
}
