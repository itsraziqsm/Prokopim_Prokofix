package main

import (
	"context"
	"database/sql"
	"net/http"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"

	. "github.com/go-jet/jet/v2/sqlite"

	"prokopim/tabel/model"
	. "prokopim/tabel/table"
)

// Halaman Pengaturan dan formulirnya (Tahap 4). Padanan app/routes.py bagian Pengaturan; halaman Pengguna ada di akun.go.
// Impor Excel, templat.xlsx, dan Email masukan tetap dikerjakan Python.

// Batas isian: SAMA dengan di Python (arsip_liputan/tokoh.py, cari_berita.py, buat_spt/pengaturan.py), dijaga test_inti.
const (
	namaMaks       = 120 // tokoh, petugas, penandatangan, pegawai OS
	sebutanMaks    = 200
	nipMaks        = 40
	pangkatMaks    = 80
	jabatanMaks    = 200
	uraianMaks     = 300
	tugasMaks      = 10
	namaSumberMaks = 80
	templatMaks    = 1000
	sumberMaks     = 50
	penandaMaks    = 40
)

const (
	tabBawaan    = "umum"
	sesiTab      = "tab_pengaturan" // tab terakhir yang dibuka
	pesanNilai   = "Ada nilai yang tidak valid pada permintaan ini. Muat ulang halaman lalu coba lagi."
	logLembur    = "arsip_liputan"
	logSpt       = "buat_spt"
	logOs        = "absensi_os"
	periksaIsian = " Periksa isian yang ditandai."
)

var halamanAtur = map[string][2]string{ // alamat -> bagian, nama halaman
	"/pengaturan/tampilan":      {"tampilan", "utama.pengaturan_tampilan"},
	"/pengaturan/arsip-lembur":  {"arsip_lembur", "utama.pengaturan_arsip_lembur"},
	"/pengaturan/cari-berita":   {"cari_berita", "utama.pengaturan_cari_berita"},
	"/pengaturan/tokoh":         {"tokoh", "utama.pengaturan_tokoh"},
	"/pengaturan/petugas":       {"petugas", "utama.pengaturan_petugas"},
	"/pengaturan/penandatangan": {"penandatangan", "utama.pengaturan_penandatangan"},
	"/pengaturan/pegawai-os":    {"pegawai_os", "utama.pengaturan_pegawai_os"},
}

var alamatBarisAtur = regexp.MustCompile(`^/pengaturan/([a-z-]+)/([0-9]{1,18})$`)

func (g *gerbang) cariHalamanAtur(jalur string) (func(*permintaan) error, string) {
	switch jalur {
	case "/pengaturan":
		return g.halamanPengaturan, "utama.pengaturan"
	case "/pengaturan/pengguna":
		return func(p *permintaan) error { return g.tampilPengguna(p, nil, nil, http.StatusOK) }, "kelola_akun.index"
	}
	if jalur == "/pengaturan/perangkat" {
		return g.halamanPerangkat, "utama.pengaturan_perangkat"
	}
	h, ada := halamanAtur[jalur]
	if !ada {
		return nil, ""
	}
	return func(p *permintaan) error {
		if h[0] == "pegawai_os" && p.kat.modul(logOs) == nil {
			return errPython // alatnya dimatikan: halaman 404
		}
		return g.tampilSub(p, h[0], nil, nil, http.StatusOK)
	}, h[1]
}

func (g *gerbang) cariFormulirAtur(jalur string) (func(*permintaan) error, string, string) {
	type formulir struct {
		f        func(*permintaan) error
		endpoint string
	}
	tetap := map[string]formulir{
		"/pengaturan/arsip-lembur":     {g.simpanArsipLembur, "utama.simpan_pengaturan_arsip_lembur"},
		"/pengaturan/cari-berita":      {g.simpanCariBerita, "utama.simpan_pengaturan_cari"},
		"/pengaturan/sumber-cari":      {g.tambahSumber, "utama.tambah_sumber_cari"},
		"/pengaturan/tokoh":            {g.tambahTokoh, "utama.tambah_tokoh"},
		"/pengaturan/petugas":          {g.simpanPetugas, "utama.tambah_petugas"},
		"/pengaturan/petugas/hapus":    {g.hapusPetugas, "utama.hapus_petugas_terpilih"},
		"/pengaturan/penandatangan":    {g.simpanPenandatangan, "utama.tambah_penandatangan"},
		"/pengaturan/pegawai-os":       {g.pegawaiOS(g.simpanPegawaiOS), "utama.tambah_pegawai_os"},
		"/pengaturan/pegawai-os/hapus": {g.pegawaiOS(g.hapusPegawaiOS), "utama.hapus_pegawai_os_terpilih"},
		"/pengaturan/pengguna":         {g.tambahAkun, "kelola_akun.tambah"},
	}
	if x, ada := tetap[jalur]; ada {
		return x.f, x.endpoint, ""
	}
	if c := alamatPerangkat.FindStringSubmatch(jalur); c != nil {
		return g.keluarkanPerangkat, "utama.keluarkan_perangkat", c[1]
	}
	c := alamatBarisAtur.FindStringSubmatch(jalur)
	if c == nil {
		return nil, "", ""
	}
	x := map[string]formulir{
		"sumber-cari":   {g.aksiSumber, "utama.aksi_sumber_cari"},
		"tokoh":         {g.aksiTokoh, "utama.aksi_tokoh"},
		"petugas":       {g.aksiPetugas, "utama.aksi_petugas"},
		"penandatangan": {g.aksiPenandatangan, "utama.aksi_penandatangan"},
		"pegawai-os":    {g.pegawaiOS(g.aksiPegawaiOS), "utama.aksi_pegawai_os"},
		"pengguna":      {g.aksiAkun, "kelola_akun.aksi"},
	}[c[1]]
	return x.f, x.endpoint, c[2]
}

// ---------- Pembantu ----------

func (p *permintaan) nomor() int64 { n, _ := strconv.ParseInt(p.id, 10, 64); return n }

// pilihan = semua nilai isian bernama ini (kotak centang, isian berulang).
func (p *permintaan) pilihan(nama string) []string {
	h := []string{}
	for _, x := range p.r.PostForm[nama] {
		h = append(h, strings.ToValidUTF8(x, "\uFFFD"))
	}
	return h
}

var angkaBiasa = regexp.MustCompile(`^[0-9]{1,18}$`)

// angkaID: id dari isian; 0 (tidak pernah dipakai) bila bukan angka biasa.
func angkaID(t string) int64 {
	if !angkaBiasa.MatchString(t) {
		return 0
	}
	n, _ := strconv.ParseInt(t, 10, 64)
	return n
}

// idTerpilih: id baris yang dicentang, urut dan tanpa kembar.
func (p *permintaan) idTerpilih(nama string) []int64 {
	h := []int64{}
	for _, x := range p.pilihan(nama) {
		h = append(h, angkaID(x))
	}
	slices.Sort(h)
	return slices.Compact(h)
}

func kutip(t string) string { return "“" + t + "”" }

func satuAtauNol(ya bool) int64 {
	if ya {
		return 1
	}
	return 0
}

// perbarui mengerjakan satu kiriman formulir dalam satu transaksi.
func (g *gerbang) perbarui(p *permintaan, f func(ctx context.Context, tx *sql.Tx) error) error {
	ctx := p.r.Context()
	return g.data.transaksi(ctx, func(tx *sql.Tx) error { return f(ctx, tx) })
}

func (p *permintaan) catat(tx *sql.Tx, modul, aksi, rincian string) error {
	return catatRinci(p.r.Context(), tx, p.a.id, modul, aksi, "sukses", &rincian)
}

// tidakDikenal = 400: tombol atau isian yang tidak pernah dibuat halaman aslinya.
func (g *gerbang) tidakDikenal(p *permintaan) error {
	return g.kirimKode(p, http.StatusBadRequest, "galat.html", map[string]any{"kode": 400, "judul": "Permintaan tidak valid", "pesan": pesanNilai})
}

func (g *gerbang) tidakAda(p *permintaan) error {
	g.tolak(p.kunjungan, http.StatusNotFound)
	return nil
}

// kembaliKe halaman endpoint; fokus = id tombol yang difokuskan lagi.
func (g *gerbang) kembaliKe(p *permintaan, endpoint, fokus string) error {
	isi := map[string]any{}
	if fokus != "" {
		isi["fokus"] = fokus
	}
	return g.keHalaman(p, endpoint, isi)
}

// berakhiran: {"nama": x} -> {"nama_pt_5": x}, nama kolom di formulir baris itu.
func berakhiran(isi map[string]any, akhiran string) map[string]any {
	h := map[string]any{}
	for k, v := range isi {
		h[k+akhiran] = v
	}
	return h
}

// ---------- Halaman ----------

func pasangan(d [][2]string) []any {
	h := []any{}
	for _, x := range d {
		h = append(h, []any{x[0], x[1]})
	}
	return h
}

func (g *gerbang) halamanPengaturan(p *permintaan) error {
	judul := map[string]string{}
	for _, t := range p.kat.TabPengaturan {
		judul[t[0]] = t[1]
	}
	tab := p.kueri["tab"]
	if baru, lama := p.kat.TabLama[tab]; lama {
		return g.keHalaman(p, "utama.pengaturan", map[string]any{"tab": baru})
	}
	ctx := p.r.Context()
	jumlah := map[string]any{}
	for nama, s := range map[string]SelectStatement{
		"sumber":        SELECT(COUNT(STAR).AS("hitung.n")).FROM(SumberCari).WHERE(SumberCari.Aktif.EQ(Int(1))),
		"tokoh":         SELECT(COUNT(STAR).AS("hitung.n")).FROM(Tokoh),
		"petugas":       SELECT(COUNT(STAR).AS("hitung.n")).FROM(SptPetugas).WHERE(SptPetugas.Aktif.EQ(Int(1))),
		"penandatangan": SELECT(COUNT(STAR).AS("hitung.n")).FROM(SptPenandatangan),
		"pegawai_os":    SELECT(COUNT(STAR).AS("hitung.n")).FROM(PegawaiOS),
	} {
		n, err := g.data.jumlah(ctx, s)
		if err != nil {
			return err
		}
		jumlah[nama] = n
	}
	otomatis, err := g.data.pengaturan(ctx, aturSimpanOtomatis, "0")
	if err != nil {
		return err
	}
	ponsel, err := g.data.punyaPerangkat(ctx, p.a.id) // kartunya baru muncul setelah ada ponsel yang masuk
	if err != nil {
		return err
	}
	if judul[tab] != "" {
		p.sesi.pasang(sesiTab, tab)
	} else {
		tab = p.sesi.teks(sesiTab)
		if baru, lama := p.kat.TabLama[tab]; lama { // sesi yang masih mengingat nama tab lama
			tab = baru
		}
		if judul[tab] == "" {
			tab = tabBawaan
		}
	}
	return g.kirim(p, "pengaturan/index.html", map[string]any{"tab": tab, "daftar_tab": pasangan(p.kat.TabPengaturan), "judul_tab": judul[tab],
		"tab_sub": p.kat.TabSub, "jumlah": jumlah, "perangkat_ponsel": ponsel, "ada_absensi_os": p.kat.modul(logOs) != nil, "simpan_otomatis": otomatis == "1",
		"perlu_cadangan": p.a.admin && perluCadangan(g.ket.Instance, time.Now())})
}

// tampilSub merangkai satu sub-halaman, juga saat isiannya ditolak (galat per kolom, kode 400).
func (g *gerbang) tampilSub(p *permintaan, bagian string, galat, isi map[string]any, kode int) error {
	data, err := g.isiSub(p, bagian)
	if err != nil {
		return err
	}
	data["judul_sub"], data["bagian_sub"] = p.kat.JudulSub[bagian], bagian
	data["galat"], data["isian"] = denganTambahan(galat, nil), denganTambahan(isi, nil)
	data["boleh_ubah"] = p.a.admin || bagian == "tampilan" // tampilan disimpan di browser masing-masing
	data["kueri"] = map[string]any{"tambah": p.kueri["tambah"] != "", "impor": p.kueri["impor"] != ""}
	return g.kirimKode(p, kode, "pengaturan/"+bagian+".html", data)
}

// ditolak = isian dikembalikan ke formulirnya beserta galat per kolom.
func (g *gerbang) ditolak(p *permintaan, bagian, pesan string, galat, isi map[string]any) error {
	p.sesi.pesan(pesan, "galat")
	return g.tampilSub(p, bagian, galat, isi, http.StatusBadRequest)
}

func (g *gerbang) isiSub(p *permintaan, bagian string) (map[string]any, error) {
	ctx, idUbah := p.r.Context(), any(nil)
	if n := angkaID(p.kueri["ubah"]); n != 0 { // ?ubah=<id>: modal Ubah baris itu terbuka
		idUbah = n
	}
	switch bagian {
	case "arsip_lembur":
		t, err := g.data.pengaturan(ctx, aturSimpanOtomatis, "0")
		return map[string]any{"simpan_otomatis": t == "1"}, err
	case "cari_berita":
		sumber, err := semuaSumber(ctx, g.data.db)
		if err != nil {
			return nil, err
		}
		daftar := []any{}
		for _, s := range sumber {
			daftar = append(daftar, map[string]any{"id": *s.ID, "nama": s.Nama, "templat": s.Templat, "aktif": s.Aktif, "centang_bawaan": s.CentangBawaan})
		}
		akun, err := g.data.pengaturan(ctx, aturAkunIg, "")
		if err != nil {
			return nil, err
		}
		penanda, err := g.data.pengaturan(ctx, aturPenanda, penandaBawaan)
		return map[string]any{"sumber": daftar, "akun_ig": akun, "penanda_sumber": penanda, "penanda": p.kat.Penanda}, err
	case "tokoh":
		return g.isiTokoh(ctx)
	case "petugas":
		return g.isiPetugas(ctx, idUbah)
	case "penandatangan":
		ttd, err := semuaPenandatangan(ctx, g.data.db)
		if err != nil {
			return nil, err
		}
		daftar, pilihan := []any{}, []any{}
		for _, t := range ttd {
			daftar = append(daftar, map[string]any{"id": *t.ID, "jabatan": t.Jabatan, "nama": t.Nama, "pangkat": t.Pangkat, "nip": t.Nip, "bawaan": t.Bawaan})
		}
		petugas, err := semuaPetugas(ctx, g.data.db)
		slices.SortStableFunc(petugas, func(a, b model.SptPetugas) int {
			return strings.Compare(tanpaBedaHuruf(a.Nama), tanpaBedaHuruf(b.Nama))
		})
		for _, x := range petugas {
			pilihan = append(pilihan, barisPetugas(x))
		}
		return map[string]any{"penandatangan": daftar, "petugas_pilihan": pilihan}, err
	case "pegawai_os":
		pegawai, err := semuaPegawaiOS(ctx, g.data.db)
		daftar, unit, jabatan := []any{}, []string{}, []string{}
		for _, x := range pegawai {
			daftar = append(daftar, map[string]any{"id": *x.ID, "nama": x.Nama, "bagian": x.Bagian, "uraian": x.Uraian, "jabatan": x.Jabatan})
			unit, jabatan = append(unit, x.Bagian), append(jabatan, x.Jabatan)
		}
		return map[string]any{"pegawai_os": daftar, "pilihan_bagian": pilihanSaring(unit), "pilihan_jabatan": pilihanSaring(jabatan), "id_ubah": idUbah}, err
	}
	return map[string]any{}, nil
}

// pilihanSaring = nilai berbeda untuk saringan tabel, urut abjad.
func pilihanSaring(nilai []string) []any {
	nilai = slices.DeleteFunc(slices.Clone(nilai), func(t string) bool { return t == "" })
	slices.SortFunc(nilai, func(a, b string) int {
		if n := strings.Compare(tanpaBedaHuruf(a), tanpaBedaHuruf(b)); n != 0 {
			return n
		}
		return strings.Compare(a, b)
	})
	h := []any{}
	for _, x := range slices.Compact(nilai) {
		h = append(h, []any{x, x})
	}
	return h
}

// ---------- Arsip Lembur & Cari berita ----------

func (g *gerbang) simpanArsipLembur(p *permintaan) error {
	aktif := isian(p.r, "simpan_otomatis") == "1"
	keadaan, hasil := "mati", "dimatikan."
	if aktif {
		keadaan, hasil = "aktif", "diaktifkan."
	}
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		if err := jalankanSemua(ctx, tx, simpanPengaturan(aturSimpanOtomatis, strconv.FormatInt(satuAtauNol(aktif), 10))); err != nil {
			return err
		}
		return p.catat(tx, logLembur, "Ubah pengaturan Arsip Lembur", "Simpan otomatis "+keadaan)
	})
	if err != nil {
		return err
	}
	p.sesi.pesan("Simpan otomatis "+hasil, "sukses")
	for _, t := range p.kat.TabPengaturan { // hanya alamat tab Pengaturan yang diterima sebagai tujuan kembali
		u, err := p.kat.alamat("utama.pengaturan", map[string]any{"tab": t[0]})
		if err != nil {
			return err
		}
		if u == isian(p.r, "kembali") {
			g.alihkan(p.kunjungan, u)
			return nil
		}
	}
	return g.kembaliKe(p, "utama.pengaturan_arsip_lembur", "")
}

func (g *gerbang) simpanCariBerita(p *permintaan) error {
	isi := map[string]any{"akun_ig": potong(isian(p.r, "akun_ig"), 300), "penanda_sumber": potong(isian(p.r, "penanda_sumber"), 300)}
	akun, galatAkun := normalkanAkunIg(isi["akun_ig"].(string))
	penanda, galatPenanda := normalkanPenanda(isi["penanda_sumber"].(string))
	if galat := buangKosong(map[string]string{"akun_ig": galatAkun, "penanda_sumber": galatPenanda}); len(galat) > 0 {
		return g.ditolak(p, "cari_berita", "Pengaturan Cari berita belum disimpan."+periksaIsian, galat, isi)
	}
	tulisAkun, tulisPenanda := "-", "-"
	if akun != "" {
		tulisAkun = "@" + akun
	}
	if penanda != "" {
		tulisPenanda = penanda
	}
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		if err := jalankanSemua(ctx, tx, simpanPengaturan(aturAkunIg, akun), simpanPengaturan(aturPenanda, penanda)); err != nil {
			return err
		}
		return p.catat(tx, logLembur, "Ubah pengaturan Cari berita", "akun: "+tulisAkun+"; penanda: "+tulisPenanda)
	})
	if err != nil {
		return err
	}
	p.sesi.pesan("Pengaturan Cari berita disimpan.", "sukses")
	return g.kembaliKe(p, "utama.pengaturan_cari_berita", "")
}

// buangKosong menyisakan kolom yang punya galat.
func buangKosong(galat map[string]string) map[string]any {
	h := map[string]any{}
	for k, v := range galat {
		if v != "" {
			h[k] = v
		}
	}
	return h
}

func (g *gerbang) tambahSumber(p *permintaan) error {
	nama, tulisan, centang := potong(isian(p.r, "nama_baru"), 300), potong(isian(p.r, "templat_baru"), 2000), isian(p.r, "centang_baru") == "1"
	templat, galatTemplat := p.kat.periksaTemplat(tulisan)
	galat := buangKosong(map[string]string{"nama_baru": periksaSumber(nama), "templat_baru": galatTemplat})
	if len(galat) == 0 {
		err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
			ada, err := semuaSumber(ctx, tx)
			if err != nil {
				return err
			}
			if len(ada) >= sumberMaks {
				galat["nama_baru"] = "Maksimal " + strconv.Itoa(sumberMaks) + " sumber."
				return errBatal
			}
			urutan := int64(1)
			if len(ada) > 0 {
				urutan = max(ada[len(ada)-1].Urutan, 0) + 1
			}
			if err := jalankanSemua(ctx, tx, SumberCari.INSERT(SumberCari.Nama, SumberCari.Templat, SumberCari.Aktif, SumberCari.Urutan, SumberCari.CentangBawaan).
				VALUES(rapikanSpasi(nama), templat, 1, urutan, satuAtauNol(centang))); err != nil {
				return err
			}
			return p.catat(tx, logLembur, "Tambah sumber pencarian", rapikan(nama, namaSumberMaks))
		})
		if err != nil {
			return err
		}
	}
	if len(galat) > 0 {
		return g.ditolak(p, "cari_berita", "Sumber belum ditambahkan."+periksaIsian, galat,
			map[string]any{"nama_baru": nama, "templat_baru": tulisan, "centang_baru": centang})
	}
	p.sesi.pesan("Sumber pencarian ditambahkan.", "sukses")
	return g.kembaliKe(p, "utama.pengaturan_cari_berita", "")
}

func (g *gerbang) aksiSumber(p *permintaan) error {
	id, aksi, fokus := p.nomor(), isian(p.r, "aksi"), ""
	var s *model.SumberCari
	var galat, isi map[string]any
	kenal := true
	err := g.perbarui(p, func(ctx context.Context, tx *sql.Tx) error {
		semua, err := semuaSumber(ctx, tx)
		if err != nil {
			return err
		}
		i := slices.IndexFunc(semua, func(x model.SumberCari) bool { return *x.ID == id })
		if i < 0 {
			return errBatal
		}
		s = &semua[i]
		ini := SumberCari.ID.EQ(Int(id))
		switch aksi {
		case "simpan":
			kn, kt, kc := "nama_"+p.id, "templat_"+p.id, "centang_"+p.id
			nama, tulisan, centang := potong(isian(p.r, kn), 300), potong(isian(p.r, kt), 2000), isian(p.r, kc) == "1"
			templat, galatTemplat := p.kat.periksaTemplat(tulisan)
			if galat = buangKosong(map[string]string{kn: periksaSumber(nama), kt: galatTemplat}); len(galat) > 0 {
				galat["baris"], isi = id, map[string]any{kn: nama, kt: tulisan, kc: centang}
				return errBatal
			}
			if err := jalankanSemua(ctx, tx, SumberCari.UPDATE(SumberCari.Nama, SumberCari.Templat, SumberCari.CentangBawaan).
				SET(rapikanSpasi(nama), templat, satuAtauNol(centang)).WHERE(ini)); err != nil {
				return err
			}
			return p.catat(tx, logLembur, "Ubah sumber pencarian", rapikan(nama, namaSumberMaks))
		case "aktif", "nonaktif":
			return jalankanSemua(ctx, tx, SumberCari.UPDATE(SumberCari.Aktif).SET(satuAtauNol(aksi == "aktif")).WHERE(ini))
		case "naik", "turun":
			fokus = aksi + "-sumber-" + strconv.FormatInt(id, 10)
			urut := []int64{}
			for _, x := range semua {
				urut = append(urut, *x.ID)
			}
			return geserUrutan(urut, id, arah(aksi), func(id, n int64) error {
				return jalankanSemua(ctx, tx, SumberCari.UPDATE(SumberCari.Urutan).SET(n).WHERE(SumberCari.ID.EQ(Int(id))))
			})
		case "hapus":
			if err := jalankanSemua(ctx, tx, SumberCari.DELETE().WHERE(ini)); err != nil {
				return err
			}
			return p.catat(tx, logLembur, "Hapus sumber pencarian", s.Nama)
		}
		kenal = false
		return errBatal
	})
	switch {
	case err != nil:
		return err
	case s == nil:
		return g.tidakAda(p)
	case !kenal:
		return g.tidakDikenal(p)
	case len(galat) > 0:
		return g.ditolak(p, "cari_berita", `Perubahan sumber "`+s.Nama+`" belum disimpan.`, galat, isi)
	}
	if t := map[string]string{"simpan": "Sumber pencarian disimpan.", "aktif": `Sumber "` + s.Nama + `" diaktifkan.`,
		"nonaktif": `Sumber "` + s.Nama + `" dinonaktifkan.`, "hapus": `Sumber "` + s.Nama + `" dihapus.`}[aksi]; t != "" {
		p.sesi.pesan(t, "sukses")
	}
	return g.kembaliKe(p, "utama.pengaturan_cari_berita", fokus)
}

func arah(aksi string) int {
	if aksi == "naik" {
		return -1
	}
	return 1
}
