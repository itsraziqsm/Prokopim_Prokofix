package main

import (
	"context"
	"crypto/hmac"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"io"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"prokopim/tabel/model"
)

// Gerbang = login, hak fitur, dan halaman masuk (Tahap 2). Semua permintaan selain berkas statis lewat sini.
//
// Python TETAP memeriksa sendiri (login, CSRF, hak fitur, hak lihat data) untuk halaman yang dikerjakannya. Jadi yang terbuka
// hanya yang diizinkan KEDUANYA: satu lapis yang keliru tidak membuka data.

const peranAdmin = "admin"

const ( // dari Go ke Python; header bernama sama dari luar selalu dibuang (siapkanKiriman)
	headerPengguna = "X-Inti-Pengguna" // id akun yang dikenali Go, 0 = belum masuk
	headerTolak    = "X-Inti-Tolak"    // kode galat: Python hanya merangkai halaman galatnya
	headerGalat    = "X-Inti-Galat"    // galat per kolom formulir ganti sandi (JSON)
)

// keteranganPython dikirim Python saat siap: setelan dan daftar alat hanya ditulis di satu tempat.
type keteranganPython struct {
	Instance string `json:"instance"`
	Database string `json:"database"`
	Https    bool   `json:"https"`
	Proxy    bool   `json:"percaya_proxy"`
	Cookie   string `json:"cookie"`
	Umur     int64  `json:"umur_sesi"` // detik
	Alat     []struct {
		ID     string `json:"id"`
		Awalan string `json:"awalan"`
	} `json:"alat"`
	Katalog *katalog `json:"katalog"`
}

type gerbang struct {
	ket      keteranganPython
	data     *basisData
	penanda  *penandaSesi
	pembatas *pembatasMasuk
	templat  *templat
	teruskan http.Handler
	segarkan func() (keteranganPython, error) // hanya mode -kembang
}

func buatGerbang(ket keteranganPython, t *templat) (*gerbang, error) {
	rahasia, err := bacaKunci(filepath.Join(ket.Instance, "secret_key"))
	if err != nil {
		return nil, err
	}
	data, err := bukaData(ket.Database)
	if err != nil {
		return nil, err
	}
	if ket.Katalog == nil {
		ket.Katalog = &katalog{}
	}
	t.katalog.Store(ket.Katalog)
	return &gerbang{ket: ket, data: data, pembatas: buatPembatas(), templat: t,
		penanda: buatPenanda(rahasia, ket.Cookie, time.Duration(ket.Umur)*time.Second, ket.Https)}, nil
}

// kunjungan = satu permintaan beserta sesi dan akun yang sudah dikenali.
type kunjungan struct {
	w        http.ResponseWriter
	r        *http.Request
	sesi     *sesi
	pengguna *model.Pengguna // nil = belum masuk
}

func (g *gerbang) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if strings.HasPrefix(r.URL.Path, "/api/") { // aplikasi ponsel: token, bukan cookie
		g.layaniAPI(w, r)
		return
	}
	k := &kunjungan{w: w, r: r, sesi: g.penanda.buka(r)}
	baca := r.Method == "GET" || r.Method == "HEAD"
	if r.Method == "POST" { // formulir yang dikerjakan Go: token CSRF diperiksa sebelum apa pun yang lain
		if f := map[string]func(*kunjungan) error{"/masuk": g.prosesMasuk, "/siapkan": g.prosesSiapkan, "/keluar": g.prosesKeluar,
			"/akun": g.prosesSandi}[r.URL.Path]; f != nil {
			g.kirimFormulir(k, f)
			return
		}
		if f, endpoint, id := g.cariFormulir(r.URL.Path); f != nil {
			g.kirimFormulir(k, g.formulirInti(f, endpoint, id))
			return
		}
	}
	switch {
	case baca && r.URL.Path == "/masuk":
		g.jalankan(k, g.halamanMasuk)
	case baca && r.URL.Path == "/siapkan":
		g.jalankan(k, g.halamanSiapkan)
	case strings.HasPrefix(r.URL.Path, "/static/"): // berkas statis yang tidak ada: halaman 404 dari Python
		g.jalankan(k, func(k *kunjungan) error { g.kirimPython(k, nil); return nil })
	default:
		g.jalankan(k, g.jaga)
	}
}

func (g *gerbang) kirimFormulir(k *kunjungan, f func(*kunjungan) error) {
	if kode := bacaFormulir(k); kode != 0 {
		g.tolak(k, kode)
		return
	}
	g.jalankan(k, f)
}

// cariFormulir mengembalikan pengolah formulir milik Go, atau nil bila dikerjakan Python.
func (g *gerbang) cariFormulir(jalur string) (f func(*permintaan) error, endpoint, id string) {
	if jalur == "/alat/sematkan" {
		return g.prosesSematkan, "utama.sematkan_alat", ""
	}
	if c := alamatBuka.FindStringSubmatch(jalur); c != nil {
		return g.prosesBukaLokasi, "utama.buka_lokasi", c[1]
	}
	return g.cariFormulirAtur(jalur)
}

// formulirInti menjaga formulir halaman inti: harus sudah masuk, tidak sedang diwajibkan mengganti sandi, dan berhak.
func (g *gerbang) formulirInti(f func(*permintaan) error, endpoint, id string) func(*kunjungan) error {
	return func(k *kunjungan) error {
		if lanjut, err := g.sudahMasuk(k); !lanjut || err != nil {
			return err
		}
		if kode, err := g.hak(k); kode != 0 || err != nil {
			if err == nil {
				g.tolak(k, kode)
			}
			return err
		}
		p, err := g.permintaan(k, endpoint, id)
		if err != nil {
			return err
		}
		return f(p)
	}
}

// jalankan mengenali akun lebih dulu. Galat database menutup pintu, tidak pernah membukanya.
func (g *gerbang) jalankan(k *kunjungan, f func(*kunjungan) error) {
	err := g.kenali(k)
	if err == nil {
		err = f(k)
	}
	if err != nil && k.r.Context().Err() == nil {
		log.Printf("%s %s: %v", k.r.Method, k.r.URL.Path, err)
		g.tolak(k, http.StatusInternalServerError)
	}
}

// kenali mengisi k.pengguna dari sesi; sesi yang tidak berlaku lagi dikosongkan.
func (g *gerbang) kenali(k *kunjungan) error {
	uid, ada := k.sesi.uid()
	if !ada {
		return nil
	}
	p, err := g.data.pengguna(k.r.Context(), uid)
	if err != nil {
		return err
	}
	if p == nil || !hmac.Equal([]byte(k.sesi.teks("token")), []byte(p.SesiToken)) {
		k.sesi.kosongkan() // akun tidak ada, atau sandi diganti / keluar di tempat lain
		return nil
	}
	if p.Aktif == 0 { // dinonaktifkan Admin saat sedang masuk
		k.sesi.kosongkan()
		k.sesi.pesan("Akun Anda dinonaktifkan. Hubungi Admin.", "galat")
		return nil
	}
	k.pengguna = p
	return nil
}

// jaga: aturan untuk semua halaman yang masih dikerjakan Python.
func (g *gerbang) jaga(k *kunjungan) error {
	r := k.r
	if r.Method != "GET" && r.Method != "HEAD" && r.Method != "OPTIONS" {
		// Kiriman formulir: token CSRF-nya ada di badan (bisa ratusan MB) sehingga dibaca Python. Yang belum masuk ditandai 0:
		// Python menolaknya atau mengalihkannya ke halaman masuk.
		kode, err := g.hak(k)
		if err != nil {
			return err
		}
		g.kirimPython(k, func(h http.Header) {
			if kode != 0 {
				h.Set(headerTolak, strconv.Itoa(kode))
			}
		})
		return nil
	}
	if lanjut, err := g.sudahMasuk(k); !lanjut || err != nil {
		return err
	}
	kode, err := g.hak(k)
	if err != nil {
		return err
	}
	if kode == 0 && r.Method != "OPTIONS" && g.layaniInti(k) {
		return nil
	}
	g.kirimPython(k, func(h http.Header) {
		if kode != 0 {
			h.Set(headerTolak, strconv.Itoa(kode))
		}
	})
	return nil
}

// sudahMasuk = false bila permintaan dialihkan: belum ada akun, belum masuk, atau sandinya wajib diganti dulu.
func (g *gerbang) sudahMasuk(k *kunjungan) (bool, error) {
	if k.pengguna == nil {
		ada, err := g.data.adaPengguna(k.r.Context())
		if err != nil {
			return false, err
		}
		if !ada {
			g.alihkan(k, "/siapkan")
		} else {
			g.alihkan(k, "/masuk"+kueriTujuan(k.r))
		}
		return false, nil
	}
	if k.pengguna.WajibGantiSandi != 0 && k.r.URL.Path != "/akun" && k.r.URL.Path != "/akun/foto" {
		g.alihkan(k, "/akun")
		return false, nil
	}
	return true, nil
}

// hak mengembalikan 403 bila akun ini tidak boleh membuka alamatnya: halaman Admin, atau alat yang belum diberikan Admin.
func (g *gerbang) hak(k *kunjungan) (int, error) {
	if k.pengguna == nil || k.pengguna.Peran == peranAdmin {
		return 0, nil
	}
	jalur := k.r.URL.Path
	if diBawah(jalur, "/cadangan") || diBawah(jalur, "/pengaturan/pengguna") ||
		k.r.Method == "POST" && strings.HasPrefix(jalur, "/pengaturan/") && // pengaturan bersama: hanya Admin yang mengubah
			!strings.HasPrefix(jalur, "/pengaturan/perangkat/") { // perangkat ponsel milik masing-masing akun
		return http.StatusForbidden, nil
	}
	for _, a := range g.ket.Alat {
		if diBawah(jalur, a.Awalan) {
			boleh, err := g.data.fiturDiberikan(k.r.Context(), *k.pengguna.ID, a.ID)
			if err != nil || boleh {
				return 0, err
			}
			return http.StatusForbidden, nil
		}
	}
	return 0, nil
}

func diBawah(jalur, awalan string) bool {
	return jalur == awalan || strings.HasPrefix(jalur, awalan+"/")
}

type kunciKiriman struct{}

// kirimPython meneruskan permintaan beserta identitas yang dikenali Go; tambah menulis header X-Inti-* lain.
func (g *gerbang) kirimPython(k *kunjungan, tambah func(http.Header)) {
	h := http.Header{}
	id := int64(0)
	if k.pengguna != nil {
		id = *k.pengguna.ID
	}
	h.Set(headerPengguna, strconv.FormatInt(id, 10))
	if tambah != nil {
		tambah(h)
	}
	g.teruskan.ServeHTTP(k.w, k.r.WithContext(context.WithValue(k.r.Context(), kunciKiriman{}, h)))
}

// tolak meminta Python merangkai halaman galat. Isian formulirnya tidak ikut, jadi Python tidak mengerjakan apa pun; hanya token CSRF
// yang sudah diperiksa di sini (formulir milik Go), karena Python memeriksa token lebih dulu daripada hak.
func (g *gerbang) tolak(k *kunjungan, kode int) {
	metode := k.r.Method
	if kode == http.StatusNotFound {
		metode = "GET" // halaman biasa: akun dikenali dulu, tanpa pemeriksaan token formulir
	}
	badan := ""
	if kode == http.StatusForbidden && k.r.PostForm != nil {
		badan = url.Values{"csrf_token": {k.r.PostForm.Get("csrf_token")}}.Encode()
	}
	g.kirimKosong(k, metode, badan, func(h http.Header) { h.Set(headerTolak, strconv.Itoa(kode)) })
}

func (g *gerbang) kirimKosong(k *kunjungan, metode, badan string, tambah func(http.Header)) {
	r := k.r.Clone(k.r.Context())
	r.Method, r.Body, r.ContentLength, r.TransferEncoding = metode, http.NoBody, 0, nil
	r.Header.Del("Content-Type")
	r.Header.Del("Content-Length")
	if badan != "" {
		r.Body, r.ContentLength = io.NopCloser(strings.NewReader(badan)), int64(len(badan))
		r.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	}
	k.r = r
	g.kirimPython(k, tambah)
}

func (g *gerbang) alihkan(k *kunjungan, tujuan string) {
	g.penanda.simpan(k.w, k.sesi)
	tujuan = alamatHeader(tujuan)
	k.w.Header().Set("Location", tujuan)
	t := lolosHTML(tujuan)
	kirimHTML(k.w, http.StatusFound, acak(16), "<!doctype html>\n<html lang=en>\n<title>Redirecting...</title>\n<h1>Redirecting...</h1>\n"+
		`<p>You should be redirected automatically to the target URL: <a href="`+t+`">`+t+"</a>. If not, click the link.\n", g.ket.Https, k.pengguna != nil)
}

func (g *gerbang) halaman(k *kunjungan, kode int, nama string, isi map[string]any) error {
	nonce := acak(16)
	html, err := g.templat.rangkai(nama, nonce, k.sesi, isi)
	if err != nil {
		return err
	}
	g.penanda.simpan(k.w, k.sesi)
	kirimHTML(k.w, kode, nonce, html, g.ket.Https, k.pengguna != nil)
	return nil
}

// bacaFormulir membaca isian kecil lalu memeriksa token CSRF. Hasil 0 = boleh diproses.
func bacaFormulir(k *kunjungan) int {
	k.r.Body = http.MaxBytesReader(k.w, k.r.Body, 256<<10)
	err := k.r.ParseForm()
	if err == nil {
		err = k.r.ParseMultipartForm(256 << 10) // formulir biasa: tidak melakukan apa-apa
	}
	var besar *http.MaxBytesError
	if errors.As(err, &besar) {
		return http.StatusRequestEntityTooLarge
	}
	if !k.sesi.csrfCocok(k.r.PostFormValue("csrf_token")) {
		return http.StatusBadRequest
	}
	return 0
}

func isian(r *http.Request, nama string) string {
	return strings.ToValidUTF8(r.PostFormValue(nama), "\uFFFD")
}

// kueriTujuan = "?next=..." berisi halaman yang tadinya dibuka, agar setelah masuk langsung ke sana.
func kueriTujuan(r *http.Request) string {
	t := "/" + strings.TrimLeft(r.URL.Path, "/") + "?" + r.URL.RawQuery
	if t = strings.TrimRight(t, "?"); t == "/" {
		return ""
	}
	// Karakter yang dibiarkan werkzeug (url_for) tetap terbaca di alamat
	return "?next=" + strings.NewReplacer("%21", "!", "%24", "$", "%27", "'", "%28", "(", "%29", ")", "%2A", "*", "%2C", ",",
		"%2F", "/", "%3A", ":", "%3B", ";", "%3F", "?", "%40", "@").Replace(url.QueryEscape(strings.ToValidUTF8(t, "\uFFFD")))
}

// alamatHeader menyandikan karakter yang tidak boleh ada di header Location.
func alamatHeader(t string) string {
	var b strings.Builder
	for i := 0; i < len(t); i++ {
		if c := t[i]; c <= ' ' || c >= 0x7f || strings.IndexByte("\"<>\\^`{|}", c) >= 0 {
			b.WriteString("%" + strings.ToUpper(hex.EncodeToString([]byte{c})))
		} else {
			b.WriteByte(c)
		}
	}
	return b.String()
}

// jalurLokalAman = jalur_lokal_aman() di app/auth.py: hanya jalur di aplikasi ini, termasuk menolak bentuk yang diringkas
// browser menjadi "//situs-lain" (karakter kontrol, garis miring terbalik, segmen titik di awal).
func jalurLokalAman(t string) bool {
	if !strings.HasPrefix(t, "/") || strings.HasPrefix(t, "//") || strings.Contains(t, `\`) ||
		strings.IndexFunc(t, func(h rune) bool { return h < 0x20 || h == 0x7f }) >= 0 {
		return false
	}
	segmen, _, _ := strings.Cut(t[1:], "/")
	return segmen != "." && segmen != ".."
}

// alamatKlien = ip_klien() di app/keamanan.py: header proxy hanya dipercaya bila diaktifkan DAN pengirimnya komputer ini.
func (g *gerbang) alamatKlien(r *http.Request) string {
	alamat, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		alamat = r.RemoteAddr
	}
	if g.ket.Proxy && net.ParseIP(alamat).IsLoopback() {
		asli := strings.TrimSpace(r.Header.Get("Cf-Connecting-Ip"))
		if asli == "" {
			for _, a := range strings.Split(strings.Join(r.Header.Values("X-Forwarded-For"), ","), ",") {
				if a = strings.TrimSpace(a); a != "" {
					asli = a // yang terakhir = ditulis proxy di komputer ini
				}
			}
		}
		if asli != "" {
			return asli[:min(len(asli), 64)]
		}
	}
	return alamat
}

func tokenSesi() string { // = secrets.token_hex(16)
	b := make([]byte, 16)
	rand.Read(b)
	return hex.EncodeToString(b)
}

func bacaKunci(jalur string) (string, error) {
	b, err := os.ReadFile(jalur)
	if err == nil && len(strings.TrimSpace(string(b))) < 32 {
		err = errors.New("instance/secret_key kosong atau terlalu pendek")
	}
	return strings.TrimSpace(string(b)), err
}
