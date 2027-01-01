package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"log"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"
)

// Halaman inti (Tahap 3): Beranda, Alat, Arsip + Direktori, Cari, Log, Panduan. Templatnya sama dengan yang dipakai Python.
//
// errPython = permintaan yang tidak biasa (alamat atau angka aneh) diserahkan ke Python, yang membalas persis seperti dulu.
// Galat lain juga diserahkan, tetapi dicatat di log: halaman tetap tampil, dan pembanding menolak bila ada satu pun.
var errPython = errors.New("dikerjakan Python")

const (
	maksPratinjau    = 5 // kartu per baris di Beranda
	historiMaks      = 10
	berkasPerHalaman = 50
	maksTerakhirAlat = 6
	maksTeksBerkas   = 100
	endpointCari     = "cari.index"
)

// permintaan = satu kunjungan ke halaman inti.
type permintaan struct {
	*kunjungan
	a        *akun
	kat      *katalog
	kueri    map[string]string
	endpoint string
	id       string // bagian alamat yang berubah (nama tutorial, id alat)
	sematan  []string
}

var (
	alamatTutorial = regexp.MustCompile(`^/panduan/tutorial/([a-z0-9-]+)$`)
	alamatModul    = regexp.MustCompile(`^/modul/([a-z0-9_-]+)$`)
	alamatBuka     = regexp.MustCompile(`^/log/([0-9]{1,18})/buka$`)
)

// cariHalamanInti mengembalikan pembuat halaman untuk alamat ini, atau nil bila milik Python.
func (g *gerbang) cariHalamanInti(jalur string) (f func(*permintaan) error, endpoint, id string) {
	switch jalur {
	case "/":
		return g.halamanBeranda, "utama.dashboard", ""
	case "/alat":
		return g.halamanAlat, "utama.alat", ""
	case "/arsip":
		return g.halamanArsip, "utama.arsip", ""
	case "/arsip/pohon":
		return g.pohonArsip, "utama.pohon_arsip", ""
	case "/log":
		return g.halamanLog, "utama.log", ""
	case "/panduan":
		return g.halamanPanduan, "utama.panduan", ""
	case "/panduan/tutorial":
		return func(p *permintaan) error {
			return g.keHalaman(p, "utama.panduan", map[string]any{"_anchor": "judul-tutorial"})
		}, "", ""
	case "/cari":
		return g.halamanCari, endpointCari, ""
	case "/cari/saran":
		return g.saranCari, "cari.saran", ""
	}
	if f, endpoint := g.cariHalamanAtur(jalur); f != nil {
		return f, endpoint, ""
	}
	if c := alamatTutorial.FindStringSubmatch(jalur); c != nil {
		return g.halamanTutorial, "utama.panduan_tutorial", c[1]
	}
	if c := alamatModul.FindStringSubmatch(jalur); c != nil {
		return g.halamanModul, "utama.modul", c[1]
	}
	return nil, "", ""
}

// layaniInti mengerjakan halaman inti. false = belum dijawab, kerjakan di Python.
func (g *gerbang) layaniInti(k *kunjungan) bool {
	f, endpoint, id := g.cariHalamanInti(k.r.URL.Path)
	if f == nil {
		return false
	}
	p, err := g.permintaan(k, endpoint, id)
	if err == nil {
		err = f(p)
	}
	if err == nil {
		return true
	}
	if !errors.Is(err, errPython) && k.r.Context().Err() == nil {
		log.Printf("halaman inti %s: %v; dikerjakan Python", k.r.URL.Path, err)
	}
	return false
}

func (g *gerbang) permintaan(k *kunjungan, endpoint, id string) (*permintaan, error) {
	if g.segarkan != nil { // mode -kembang: daftar alat & tutorial mengikuti kode Python terbaru
		if baru, err := g.segarkan(); err == nil && baru.Katalog != nil {
			g.templat.katalog.Store(baru.Katalog)
		}
	}
	kat := g.templat.katalog.Load()
	a, err := g.data.akun(k.r.Context(), kat, k.pengguna)
	if err != nil {
		return nil, err
	}
	s, err := g.data.disematkan(k.r.Context(), a.id)
	return &permintaan{kunjungan: k, a: a, kat: kat, kueri: kueriPertama(k.r.URL.RawQuery), endpoint: endpoint, id: id,
		sematan: slices.DeleteFunc(s, func(m string) bool { return !a.bolehSemat(m) })}, err
}

// angka = request.args.get(nama, 1, type=int), paling kecil 1. Tulisan yang hanya dimengerti Python ("+2", "1_0") diserahkan.
func (p *permintaan) angka(nama string) (int64, error) {
	t := p.kueri[nama]
	if len(t) <= 9 {
		if n, err := strconv.ParseUint(t, 10, 32); err == nil {
			return max(int64(n), 1), nil
		}
	}
	if strings.ContainsAny(t, "0123456789") || utf8.RuneCountInString(t) != len(t) {
		return 0, errPython
	}
	return 1, nil
}

func (g *gerbang) keHalaman(p *permintaan, endpoint string, isi map[string]any) error {
	u, err := p.kat.alamat(endpoint, isi)
	if err == nil {
		g.alihkan(p.kunjungan, u)
	}
	return err
}

// kirim merangkai halaman beserta kerangkanya (sidebar, navigasi ponsel, dialog).
func (g *gerbang) kirim(p *permintaan, templat string, isi map[string]any) error {
	return g.kirimKode(p, http.StatusOK, templat, isi)
}

func (g *gerbang) kirimKode(p *permintaan, kode int, templat string, isi map[string]any) error {
	kerangka, err := g.kerangka(p)
	if err != nil {
		return err
	}
	for n, x := range isi {
		kerangka[n] = x
	}
	return g.halaman(p.kunjungan, kode, templat, kerangka)
}

func (g *gerbang) kerangka(p *permintaan) (map[string]any, error) {
	lonceng := int64(0)
	if p.kat.Beta && p.a.admin {
		var err error
		if lonceng, err = g.data.belumDibaca(p.r.Context(), p.a.id); err != nil {
			return nil, err
		}
	}
	baru := []any{}
	for _, id := range p.kat.BuatBaru {
		if p.a.boleh(id) {
			baru = append(baru, p.kat.modul(id))
		}
	}
	blueprint, _, _ := strings.Cut(p.endpoint, ".")
	tetap := func(x any) fungsiTemplat { return func([]any) any { return x } }
	return map[string]any{
		"g":       map[string]any{"pengguna": map[string]any{"id": p.a.id, "nama_lengkap": p.a.NamaLengkap, "nama_pengguna": p.a.NamaPengguna, "peran": p.a.Peran}},
		"request": map[string]any{"endpoint": p.endpoint, "blueprint": blueprint},
		"config":  map[string]any{"BETA_AKTIF": p.kat.Beta, "IZINKAN_BUKA_FOLDER": p.kat.BukaFolder},
		"di_alamat": fungsiTemplat(func(a []any) any {
			return len(a) == 1 && strings.HasPrefix(p.r.URL.Path, fmt.Sprint(a[0]))
		}),
		"adalah_admin":      tetap(p.a.admin),
		"boleh_fitur":       fungsiTemplat(func(a []any) any { return len(a) == 1 && p.a.boleh(fmt.Sprint(a[0])) }),
		"jumlah_notifikasi": tetap(lonceng),
		"sematan_sidebar":   tetap(p.kartu(p.sematan)),
		"akar_direktori":    tetap(p.a.akarDirektori()),
		"buat_baru":         tetap([]any{nil, baru}),
		"remah_pengaturan": fungsiTemplat(func(a []any) any {
			if len(a) != 1 {
				return nil
			}
			return p.kat.Remah[fmt.Sprint(a[0])]
		}),
		"ikon_hasil_cari": p.kat.IkonCari,
	}, nil
}

// kartu = alat dengan id ini sebagai bahan templat.
func (p *permintaan) kartu(id []string) []any {
	h := []any{}
	for _, x := range id {
		h = append(h, p.kat.modul(x))
	}
	return h
}

func denganTambahan(m isiModul, isi map[string]any) map[string]any {
	h := map[string]any{}
	for k, v := range m {
		h[k] = v
	}
	for k, v := range isi {
		h[k] = v
	}
	return h
}

// terakhirDipakai = alat yang terakhir dibuka akun ini; yang sudah dicabut Admin dilewati sebelum dipotong.
func (g *gerbang) terakhirDipakai(p *permintaan, maks int) ([]any, map[string]int, error) {
	baris, err := g.data.kunjungan(p.r.Context(), p.a.id)
	h, urutan := []any{}, map[string]int{}
	for _, b := range baris {
		if len(h) < maks && p.a.bolehSemat(b.ModulID) {
			urutan[b.ModulID] = len(h)
			h = append(h, denganTambahan(p.kat.modul(b.ModulID), map[string]any{"waktu": b.Terakhir}))
		}
	}
	return h, urutan, err
}

func (p *permintaan) kelompokTemplat() []any {
	h := []any{}
	for _, k := range p.a.kelompok() {
		modul := []any{}
		for _, m := range k.Modul {
			modul = append(modul, m)
		}
		var induk any // tetap nil bila alatnya tidak berkelompok
		if k.Induk != nil {
			induk = k.Induk
		}
		h = append(h, map[string]any{"induk": induk, "modul": modul})
	}
	return h
}

func teksCari(t string, maks int) string { return potong(strings.TrimFunc(t, spasiPython), maks) }

// jumlahHalaman = pembagian ke atas, paling sedikit 1.
func jumlahHalaman(total, per int64) int64 { return max((total+per-1)/per, 1) }

// ---------- Beranda ----------

func (g *gerbang) halamanBeranda(p *permintaan) error {
	kini := time.Now()
	q := teksCari(p.kueri["berkas"], maksTeksBerkas)
	berkas, total, err := g.data.berkas(p.r.Context(), p.a, saringBerkas{milikSendiri: true, q: q, batas: historiMaks})
	if err != nil {
		return err
	}
	terakhir, _, err := g.terakhirDipakai(p, maksPratinjau)
	if err != nil {
		return err
	}
	nama := p.a.NamaLengkap
	if nama == "" {
		nama = p.a.NamaPengguna
	}
	nama, _, _ = strings.Cut(nama, " ")
	return g.kirim(p, "dashboard.html", map[string]any{
		"sapaan": sapaan(kini.Hour()), "tanggal": namaHari[kini.Weekday()] + ", " + tanggalPanjang(kini), "nama_depan": nama,
		"perlu_cadangan": p.a.admin && perluCadangan(g.ket.Instance, kini), "ada_fitur": len(p.a.kelompok()) > 0,
		"disematkan": p.kartu(p.sematan), "terakhir": terakhir, "maks_pratinjau": maksPratinjau,
		"q_berkas": q, "berkas": berkas, "total_berkas": total,
	})
}

// ---------- Alat ----------

func (g *gerbang) halamanAlat(p *permintaan) error {
	_, terakhir, err := g.terakhirDipakai(p, maksTerakhirAlat)
	if err != nil {
		return err
	}
	waktu := map[string]string{}
	baris, err := g.data.kunjungan(p.r.Context(), p.a.id)
	if err != nil {
		return err
	}
	for _, b := range baris {
		waktu[b.ModulID] = b.Terakhir
	}
	// Semua alat sekali saja: yang terakhir dipakai di depan, sisanya untuk Favorit & cari (disaring app.js bagian 46)
	status, cepat := map[any]bool{}, []map[string]any{}
	for _, k := range p.a.kelompok() {
		kategori, warna := "Umum", any("biru")
		if k.Induk != nil {
			kategori = teks(k.Induk["nama"])
			if w, ada := k.Induk["warna"]; ada {
				warna = w
			}
		}
		for _, m := range k.Modul {
			status[m["status"]] = true
			isi := map[string]any{"waktu": nil, "kategori": kategori, "warna": warna}
			if _, baru := terakhir[teks(m["id"])]; baru {
				isi["waktu"] = waktu[teks(m["id"])]
			}
			cepat = append(cepat, denganTambahan(m, isi))
		}
	}
	urut := func(m map[string]any) int {
		if i, ada := terakhir[teks(m["id"])]; ada {
			return i
		}
		return len(terakhir)
	}
	slices.SortStableFunc(cepat, func(a, b map[string]any) int { return urut(a) - urut(b) })
	favorit := map[string]any{}
	for i, id := range p.sematan {
		favorit[id] = i
	}
	return g.kirim(p, "alat.html", map[string]any{"kelompok": p.kelompokTemplat(), "status_label": p.kat.StatusLabel, "status_campur": len(status) > 1,
		"disematkan": p.sematan, "cepat": cepat, "jumlah_terakhir": len(terakhir), "urutan_favorit": favorit})
}

func (g *gerbang) prosesSematkan(p *permintaan) error {
	id := isian(p.r, "modul")
	if !p.a.bolehSemat(id) {
		g.tolak(p.kunjungan, http.StatusNotFound)
		return nil
	}
	sematkan := isian(p.r, "aksi") == "sematkan"
	if err := g.data.aturSematan(p.r.Context(), p.a.id, id, sematkan); err != nil {
		return err
	}
	pesan := " dihapus dari Favorit."
	if sematkan {
		pesan = " ditambahkan ke Favorit."
	}
	p.sesi.pesan(teks(p.kat.modul(id)["nama"])+pesan, "sukses")
	if kembali := isian(p.r, "kembali"); jalurLokalAman(kembali) {
		g.alihkan(p.kunjungan, kembali)
		return nil
	}
	return g.keHalaman(p, "utama.alat", nil)
}

// urlModul = halaman sebuah alat; yang belum jadi memakai halaman rencana fitur.
func (k *katalog) urlModul(m isiModul) (string, error) {
	if u := teks(m["url"]); u != "" {
		return u, nil
	}
	return k.alamat("utama.modul", map[string]any{"modul_id": m["id"]})
}

func (g *gerbang) halamanModul(p *permintaan) error {
	m := p.kat.modul(p.id)
	if m == nil {
		return errPython
	}
	if u := teks(m["url"]); u != "" && m["status"] != "pengembangan" {
		g.alihkan(p.kunjungan, u)
		return nil
	}
	return g.kirim(p, "modul_dev.html", map[string]any{"modul": m, "status_label": p.kat.StatusLabel})
}

// ---------- Arsip & Direktori ----------

func (g *gerbang) halamanArsip(p *permintaan) error {
	s := saringBerkas{q: teksCari(p.kueri["q"], maksTeksBerkas), alat: p.kueri["alat"], bulan: p.kueri["bulan"], batas: berkasPerHalaman}
	terlihat := p.a.alatBerkas()
	if !slices.Contains(terlihat, s.alat) {
		s.alat = ""
	}
	label := ""
	if polaBulan.MatchString(s.bulan) {
		label = periodeTeks(s.bulan)
	} else if strings.HasSuffix(s.bulan, "\n") || utf8.RuneCountInString(s.bulan) != len(s.bulan) {
		return errPython
	} else {
		s.bulan = ""
	}
	hal, err := p.angka("hal")
	if err != nil {
		return err
	}
	s.mulai = (hal - 1) * berkasPerHalaman
	berkas, total, err := g.data.berkas(p.r.Context(), p.a, s)
	if err != nil {
		return err
	}
	pilihan := []any{}
	for _, x := range terlihat {
		pilihan = append(pilihan, []any{x, p.kat.modul(x)["nama"]})
	}
	return g.kirim(p, "arsip.html", map[string]any{"berkas": berkas, "total": total, "q": s.q, "alat": s.alat, "halaman": hal, "bulan": s.bulan,
		"label_bulan": label, "jumlah_halaman": jumlahHalaman(total, berkasPerHalaman), "pilihan_alat": pilihan})
}

func (g *gerbang) pohonArsip(p *permintaan) error {
	simpul, err := g.data.anakDirektori(p.r.Context(), p.a, p.kueri["simpul"])
	if err != nil {
		return err
	}
	if simpul == nil {
		return errPython
	}
	return g.halaman(p.kunjungan, http.StatusOK, "komponen/pohon.html", map[string]any{"simpul": simpul, "lebih": nil})
}

// ---------- Panduan ----------

func (g *gerbang) halamanPanduan(p *permintaan) error {
	return g.kirim(p, "panduan.html", map[string]any{"kelompok": p.kelompokTemplat(), "tutorial": p.kat.Tutorial, "wa": p.kat.Wa, "whatsapp": p.kat.Whatsapp})
}

func (g *gerbang) halamanTutorial(p *permintaan) error {
	i := slices.IndexFunc(p.kat.Tutorial, func(t map[string]any) bool { return t["slug"] == p.id })
	if i < 0 {
		return errPython
	}
	return g.kirim(p, "panduan/tutorial.html", map[string]any{"t": p.kat.Tutorial[i], "lainnya": slices.Delete(slices.Clone(p.kat.Tutorial), i, i+1)})
}

// ---------- Log ----------

func isiAtauNil(t *string) any {
	if t == nil {
		return nil
	}
	return *t
}

func (g *gerbang) halamanLog(p *permintaan) error {
	hal, err := p.angka("hal")
	if err != nil {
		return err
	}
	baris, total, err := g.data.logSaya(p.r.Context(), p.a.id, logPerHalaman, (hal-1)*logPerHalaman)
	if err != nil {
		return err
	}
	terakhir, err := g.data.logBerlokasi(p.r.Context(), p.a.id, 0)
	if err != nil {
		return err
	}
	var idTerakhir any
	if terakhir != nil {
		idTerakhir = *terakhir.ID
	}
	daftar := []any{}
	for _, b := range baris {
		daftar = append(daftar, map[string]any{"id": *b.ID, "waktu": b.Waktu, "modul": b.Modul, "aksi": b.Aksi, "status": b.Status,
			"detail": isiAtauNil(b.Detail), "lokasi": isiAtauNil(b.Lokasi)})
	}
	return g.kirim(p, "log.html", map[string]any{"log_list": daftar, "total": total, "halaman": hal, "jumlah_halaman": jumlahHalaman(total, logPerHalaman),
		"id_lokasi_terakhir": idTerakhir, "nama_sumber": fungsiTemplat(func(a []any) any {
			if len(a) != 1 {
				return ""
			}
			return p.kat.namaSumber(fmt.Sprint(a[0]))
		})})
}

// prosesBukaLokasi membuka lokasi simpan di penjelajah file komputer ini. Lokasinya dari log milik akun ini, bukan isian bebas;
// di server dimatikan (penjelajahnya akan terbuka di mesin server).
func (g *gerbang) prosesBukaLokasi(p *permintaan) error {
	id, err := strconv.ParseInt(p.id, 10, 64)
	if err != nil {
		return err
	}
	var b *string
	if p.kat.BukaFolder && id > 0 {
		x, err := g.data.logBerlokasi(p.r.Context(), p.a.id, id)
		if err != nil {
			return err
		}
		if x != nil {
			b = x.Lokasi
		}
	}
	if b == nil {
		g.tolak(p.kunjungan, http.StatusNotFound)
		return nil
	}
	switch err := bukaDiPenjelajah(*b); {
	case err == nil:
		p.sesi.pesan("Lokasi dibuka di penjelajah file.", "sukses")
	case errors.Is(err, fs.ErrNotExist):
		p.sesi.pesan("Lokasi tidak ditemukan. File mungkin sudah dipindah atau dihapus.", "galat")
	default:
		p.sesi.pesan("Lokasi tidak dapat dibuka di komputer ini.", "galat")
	}
	hal, err := strconv.Atoi(isian(p.r, "hal"))
	if err != nil {
		hal = 1
	}
	return g.keHalaman(p, "utama.log", map[string]any{"hal": hal})
}

// bukaDiPenjelajah: File Explorer (Windows), Finder (macOS), atau pengelola file (Linux). Lokasi berupa berkas: folder
// induknya yang dibuka.
func bukaDiPenjelajah(lokasi string) error {
	info, err := os.Stat(lokasi)
	if err != nil {
		return err
	}
	var perintah []string
	switch {
	case runtime.GOOS == "windows" && info.IsDir():
		perintah = []string{"explorer", filepath.Clean(lokasi)}
	case runtime.GOOS == "windows":
		perintah = []string{"explorer", "/select,", filepath.Clean(lokasi)}
	case runtime.GOOS == "darwin" && info.IsDir():
		perintah = []string{"open", lokasi}
	case runtime.GOOS == "darwin":
		perintah = []string{"open", "-R", lokasi}
	case info.IsDir():
		perintah = []string{"xdg-open", lokasi}
	default:
		perintah = []string{"xdg-open", filepath.Dir(lokasi)}
	}
	cmd := exec.Command(perintah[0], perintah[1:]...)
	if err := cmd.Start(); err != nil {
		return fmt.Errorf("penjelajah file: %v", err) // %v: program yang tidak ada bukan berarti lokasinya tidak ada
	}
	go cmd.Wait()
	return nil
}

// ---------- Cari ----------

func (g *gerbang) halamanCari(p *permintaan) error {
	q, modul := p.kueri["q"], p.kueri["modul"]
	if baru, lama := p.kat.KelompokLama[modul]; lama {
		isi := map[string]any{"q": q, "modul": baru, "hal": nil}
		if p.kueri["hal"] != "" {
			hal, err := p.angka("hal")
			if err != nil || fmt.Sprint(hal) != p.kueri["hal"] {
				return errPython
			}
			isi["hal"] = hal
		}
		return g.keHalaman(p, endpointCari, isi)
	}
	if !slices.ContainsFunc(p.a.penyedia(), func(x keteranganPenyedia) bool { return x.ID == modul }) {
		modul = ""
	}
	hal, err := p.angka("hal")
	if err != nil {
		return err
	}
	mulai := int64(0)
	if modul != "" {
		mulai = (hal - 1) * hasilPerKelompok
	}
	kueri, kelompok, err := g.cariSemua(p.r.Context(), p.a, q, hasilPerKelompok, modul, mulai)
	if err != nil {
		return err
	}
	total, banyak, dipilih := int64(0), int64(1), any(nil)
	for _, k := range kelompok {
		total += k["total"].(int64)
		if k["id"] == modul {
			dipilih, banyak = k, jumlahHalaman(k["total"].(int64), hasilPerKelompok)
		}
	}
	return g.kirim(p, "cari/index.html", map[string]any{"q": kueri.asli, "kueri": map[string]any{"kosong": kueri.kosong(), "terpotong": kueri.terpotong},
		"kelompok": kelompok, "modul": modul, "dipilih": dipilih, "halaman": hal, "jumlah_halaman": banyak, "total": total})
}

// saranCari = JSON untuk panel Cari (app.js bagian 23 menampilkannya sebagai teks, bukan HTML).
func (g *gerbang) saranCari(p *permintaan) error {
	kueri, kelompok, err := g.cariSemua(p.r.Context(), p.a, p.kueri["q"], saranPerKelompok, "", 0)
	if err != nil {
		return err
	}
	for _, k := range kelompok {
		if k["url_semua"], err = p.kat.alamat(endpointCari, map[string]any{"q": kueri.asli, "modul": k["id"]}); err != nil {
			return err
		}
	}
	semua, err := p.kat.alamat(endpointCari, map[string]any{"q": kueri.asli})
	if err != nil {
		return err
	}
	isi, err := json.Marshal(map[string]any{"q": kueri.asli, "kelompok": kelompok, "url_semua": semua})
	if err != nil {
		return err
	}
	g.penanda.simpan(p.w, p.sesi)
	h := p.w.Header()
	h.Set("Content-Type", "application/json")
	h.Set("Cache-Control", "no-store")
	pasangKeamanan(h, g.ket.Https)
	h.Set("Content-Length", fmt.Sprint(len(isi)+1))
	p.w.Write(append(isi, '\n'))
	return nil
}
