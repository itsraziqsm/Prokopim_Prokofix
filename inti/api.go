package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"mime"
	"net/http"
	"slices"
	"strconv"
	"strings"
	"time"

	"prokopim/tabel/model"
)

// API untuk aplikasi ponsel (Tahap 5): /api/v1. Kontraknya docs/openapi.json; uji memeriksa keduanya selalu cocok.
//
// Berbeda dari halaman web: memakai token di header Authorization (perangkat.go), TIDAK PERNAH membaca atau memasang cookie.
// Karena itu tidak perlu token CSRF. Hak lihat data memakai kode yang sama dengan halaman Arsip dan Cari.

type ruteAPI struct {
	metode, pola string // {nama} = bagian yang berubah
	publik       bool   // tanpa token
	f            func(*gerbang, *permintaanAPI) error
}

var ruteV1 = []ruteAPI{
	{"POST", "/api/v1/masuk", true, apiMasuk},
	{"POST", "/api/v1/segarkan", true, apiSegarkan},
	{"POST", "/api/v1/keluar", false, apiKeluar},
	{"GET", "/api/v1/saya", false, apiSaya},
	{"GET", "/api/v1/arsip", false, apiArsip},
	{"GET", "/api/v1/cari", false, apiCari},
	{"GET", "/api/v1/berkas/{alat}/{id}/{jenis}", false, apiUnduh},
}

type permintaanAPI struct {
	w         http.ResponseWriter
	r         *http.Request
	bagian    map[string]string
	kueri     map[string]string
	pengguna  *model.Pengguna
	perangkat *model.Perangkat
	a         *akun
}

// galatAPI dikirim sebagai {"galat": {"kode", "pesan"}}. kode untuk aplikasi, pesan boleh langsung ditampilkan.
type galatAPI struct {
	status      int
	kode, pesan string
}

func (g galatAPI) Error() string { return g.kode }

var (
	apiTakAda    = galatAPI{http.StatusNotFound, "tidak_ada", "Data tidak ditemukan."}
	apiTakMasuk  = galatAPI{http.StatusUnauthorized, "token_tidak_berlaku", "Sesi berakhir. Silakan masuk lagi."}
	apiTakSah    = galatAPI{http.StatusBadRequest, "isian_tidak_sah", "Isian tidak sah."}
	apiGangguan  = galatAPI{http.StatusInternalServerError, "gangguan", "Terjadi kesalahan di server."}
	apiDitunggu  = galatAPI{http.StatusServiceUnavailable, "belum_siap", "Aplikasi sedang dinyalakan ulang. Coba lagi sebentar."}
	apiWajibUbah = galatAPI{http.StatusForbidden, "wajib_ganti_sandi", "Kata sandi sementara wajib diganti dulu lewat website."}
)

func (g *gerbang) layaniAPI(w http.ResponseWriter, r *http.Request) {
	p := &permintaanAPI{w: w, r: r, kueri: kueriPertama(r.URL.RawQuery)}
	h := w.Header()
	h.Set("Cache-Control", "no-store")
	pasangKeamanan(h, g.ket.Https)
	err := g.kerjakanAPI(p)
	if err == nil || r.Context().Err() != nil {
		return
	}
	galat, dikenal := err.(galatAPI)
	if !dikenal {
		log.Printf("%s %s: %v", r.Method, r.URL.Path, err)
		galat = apiGangguan
	}
	if galat.status == http.StatusUnauthorized {
		h.Set("WWW-Authenticate", "Bearer")
	}
	p.jawab(galat.status, map[string]any{"galat": map[string]any{"kode": galat.kode, "pesan": galat.pesan}})
}

func (g *gerbang) kerjakanAPI(p *permintaanAPI) error {
	metode, boleh := p.r.Method, []string{}
	if metode == "HEAD" {
		metode = "GET"
	}
	for _, x := range ruteV1 {
		bagian, cocok := cocokkan(x.pola, p.r.URL.Path)
		if !cocok {
			continue
		}
		if x.metode != metode {
			boleh = append(boleh, x.metode)
			continue
		}
		p.bagian = bagian
		if !x.publik {
			if err := g.kenaliToken(p); err != nil {
				return err
			}
		}
		return x.f(g, p)
	}
	if len(boleh) > 0 {
		p.w.Header().Set("Allow", strings.Join(boleh, ", "))
		return galatAPI{http.StatusMethodNotAllowed, "metode_salah", "Metode tidak didukung untuk alamat ini."}
	}
	return apiTakAda
}

func cocokkan(pola, jalur string) (map[string]string, bool) {
	a, b := strings.Split(pola, "/"), strings.Split(jalur, "/")
	if len(a) != len(b) {
		return nil, false
	}
	bagian := map[string]string{}
	for i, x := range a {
		if strings.HasPrefix(x, "{") {
			bagian[strings.Trim(x, "{}")] = b[i]
		} else if x != b[i] {
			return nil, false
		}
	}
	return bagian, true
}

func (g *gerbang) kenaliToken(p *permintaanAPI) error {
	skema, token, _ := strings.Cut(p.r.Header.Get("Authorization"), " ")
	if !strings.EqualFold(skema, "Bearer") || token == "" || len(token) > 200 {
		return apiTakMasuk
	}
	ctx := p.r.Context()
	x, pengguna, err := g.data.kenaliPerangkat(ctx, token, time.Now())
	if err != nil {
		return err
	}
	if pengguna == nil {
		return apiTakMasuk
	}
	p.perangkat, p.pengguna = x, pengguna
	p.a, err = g.data.akun(ctx, g.templat.katalog.Load(), pengguna)
	return err
}

func (p *permintaanAPI) jawab(status int, isi any) error {
	b, err := json.Marshal(isi)
	if err != nil {
		return err
	}
	h := p.w.Header()
	h.Set("Content-Type", "application/json; charset=utf-8")
	h.Set("Content-Length", strconv.Itoa(len(b)))
	p.w.WriteHeader(status)
	p.w.Write(b)
	return nil
}

// baca mengisi tujuan dari badan JSON kecil.
func (p *permintaanAPI) baca(tujuan any) error {
	if jenis, _, _ := mime.ParseMediaType(p.r.Header.Get("Content-Type")); jenis != "application/json" {
		return galatAPI{http.StatusUnsupportedMediaType, "jenis_isi_salah", "Kirim isian sebagai application/json."}
	}
	d := json.NewDecoder(http.MaxBytesReader(p.w, p.r.Body, 16<<10))
	err := d.Decode(tujuan)
	if err == nil {
		if _, lagi := d.Token(); lagi != io.EOF {
			err = errors.New("lebih dari satu nilai")
		}
	}
	var besar *http.MaxBytesError
	if errors.As(err, &besar) {
		return galatAPI{http.StatusRequestEntityTooLarge, "isian_terlalu_besar", "Isian terlalu besar."}
	}
	if err != nil {
		return apiTakSah
	}
	return nil
}

// hal = ?hal=, mulai 1.
func (p *permintaanAPI) hal() (int64, error) {
	t := p.kueri["hal"]
	if t == "" {
		return 1, nil
	}
	n, err := strconv.ParseUint(t, 10, 32)
	if err != nil || n == 0 || len(t) > 9 {
		return 0, galatAPI{http.StatusBadRequest, "isian_tidak_sah", "Nomor halaman tidak sah."}
	}
	return int64(n), nil
}

// waktuISO: waktu di database ("2026-12-01 10:00:00", jam setempat) menjadi RFC 3339; nil bila tidak terbaca.
func waktuISO(t string) any {
	w, err := time.ParseInLocation("2006-01-02 15:04:05", t, time.Local)
	if err != nil {
		return nil
	}
	return w.Format(time.RFC3339)
}

// ---------- Masuk ----------

func (g *gerbang) isiToken(t pasanganToken, p *model.Pengguna) map[string]any {
	return map[string]any{"token_akses": t.Akses, "token_penyegar": t.Penyegar, "berlaku_detik": int(umurAkses / time.Second), "akun": g.isiAkun(p)}
}

func (g *gerbang) isiAkun(p *model.Pengguna) map[string]any {
	return map[string]any{"id": *p.ID, "nama_lengkap": p.NamaLengkap, "nama_pengguna": p.NamaPengguna, "peran": p.Peran,
		"label_peran": g.templat.katalog.Load().labelPeran(p.Peran)}
}

func apiMasuk(g *gerbang, p *permintaanAPI) error {
	var isi struct {
		NamaPengguna string `json:"nama_pengguna"`
		Sandi        string `json:"sandi"`
		Perangkat    string `json:"perangkat"`
	}
	if err := p.baca(&isi); err != nil {
		return err
	}
	ctx, ip := p.r.Context(), g.alamatKlien(p.r)
	nama := potong(strings.TrimSpace(isi.NamaPengguna), 150)
	pengguna, kode, err := g.cobaMasuk(ctx, nama, isi.Sandi, ip)
	if err != nil {
		return err
	}
	switch kode {
	case http.StatusTooManyRequests:
		tunggu := max(1, g.pembatas.sisaTunggu(nama, ip))
		p.w.Header().Set("Retry-After", strconv.Itoa(tunggu))
		return galatAPI{kode, "terlalu_sering", fmt.Sprintf("Terlalu banyak percobaan masuk yang gagal. Coba lagi dalam %d menit.", (tunggu+59)/60)}
	case http.StatusForbidden:
		return galatAPI{kode, "akun_nonaktif", "Akun ini dinonaktifkan. Hubungi Admin untuk mengaktifkannya kembali."}
	case http.StatusUnauthorized:
		return galatAPI{kode, "sandi_salah", "Nama pengguna atau kata sandi salah."}
	}
	if pengguna.WajibGantiSandi != 0 {
		return apiWajibUbah
	}
	token, err := g.data.tambahPerangkat(ctx, pengguna, namaPerangkat(isi.Perangkat), time.Now())
	if err != nil {
		return err
	}
	if err := g.data.catatMasuk(ctx, *pengguna.ID); err != nil {
		return err
	}
	return p.jawab(http.StatusOK, g.isiToken(token, pengguna))
}

func apiSegarkan(g *gerbang, p *permintaanAPI) error {
	var isi struct {
		Penyegar string `json:"token_penyegar"`
	}
	if err := p.baca(&isi); err != nil {
		return err
	}
	token, pengguna, err := g.data.segarkanPerangkat(p.r.Context(), isi.Penyegar, time.Now())
	if errors.Is(err, errToken) {
		return apiTakMasuk
	}
	if err != nil {
		return err
	}
	return p.jawab(http.StatusOK, g.isiToken(token, pengguna))
}

func apiKeluar(g *gerbang, p *permintaanAPI) error {
	if err := g.data.keluarkan(p.r.Context(), p.perangkat); err != nil {
		return err
	}
	p.w.WriteHeader(http.StatusNoContent)
	return nil
}

func apiSaya(g *gerbang, p *permintaanAPI) error {
	alat := []any{}
	for _, k := range p.a.kelompok() {
		for _, m := range k.Modul {
			alamat, err := p.a.kat.urlModul(m)
			if err != nil {
				return err
			}
			kelompok := ""
			if k.Induk != nil {
				kelompok = teks(k.Induk["nama"])
			}
			alat = append(alat, map[string]any{"id": m["id"], "nama": m["nama"], "deskripsi": teks(m["deskripsi"]), "kelompok": kelompok,
				"punya_berkas": slices.Contains(p.a.kat.AlatBerkas, teks(m["id"])), "url_web": alamat})
		}
	}
	return p.jawab(http.StatusOK, map[string]any{"akun": g.isiAkun(p.pengguna), "perangkat": p.perangkat.Nama, "alat": alat})
}

// ---------- Arsip, Cari, unduhan ----------

func apiArsip(g *gerbang, p *permintaanAPI) error {
	s := saringBerkas{q: teksCari(p.kueri["q"], maksTeksBerkas), alat: p.kueri["alat"], bulan: p.kueri["bulan"], batas: berkasPerHalaman}
	if s.alat != "" && !slices.Contains(p.a.alatBerkas(), s.alat) {
		return galatAPI{http.StatusBadRequest, "isian_tidak_sah", "Alat itu tidak ada atau belum diberikan ke akun ini."}
	}
	if s.bulan != "" && !polaBulan.MatchString(s.bulan) {
		return galatAPI{http.StatusBadRequest, "isian_tidak_sah", "Bulan ditulis YYYY-MM."}
	}
	hal, err := p.hal()
	if err != nil {
		return err
	}
	s.mulai = (hal - 1) * berkasPerHalaman
	baris, total, err := g.data.barisBerkas(p.r.Context(), p.a, s)
	if err != nil {
		return err
	}
	berkas := []any{}
	for _, b := range baris {
		x, err := p.a.kat.tampilBerkas(b)
		if err != nil {
			return err
		}
		unduh := []any{}
		for _, j := range []struct {
			ada          int64
			jenis, label string
		}{{b.Word, "asli", teks(x["label_asli"])}, {b.Pdf, "pdf", "PDF"}} {
			if j.ada != 0 {
				unduh = append(unduh, map[string]any{"label": j.label, "alamat": fmt.Sprintf("/api/v1/berkas/%s/%d/%s", b.Alat, b.Ref, j.jenis)})
			}
		}
		berkas = append(berkas, map[string]any{"alat": b.Alat, "nama_alat": x["nama_alat"], "id": b.Ref, "nama": b.Nama, "waktu": waktuISO(b.Waktu),
			"unduh": unduh, "url_web": x["url_detail"]})
	}
	return p.jawab(http.StatusOK, map[string]any{"total": total, "halaman": hal, "jumlah_halaman": jumlahHalaman(total, berkasPerHalaman), "berkas": berkas})
}

func apiCari(g *gerbang, p *permintaanAPI) error {
	modul, batas, mulai := p.kueri["kelompok"], int64(saranPerKelompok), int64(0)
	hal, err := p.hal()
	if err != nil {
		return err
	}
	if modul != "" {
		if !slices.ContainsFunc(p.a.penyedia(), func(x keteranganPenyedia) bool { return x.ID == modul }) {
			return galatAPI{http.StatusBadRequest, "isian_tidak_sah", "Kelompok pencarian tidak dikenal."}
		}
		batas, mulai = hasilPerKelompok, (hal-1)*hasilPerKelompok
	}
	kueri, hasil, err := g.cariSemua(p.r.Context(), p.a, p.kueri["q"], batas, modul, mulai)
	if err != nil {
		return err
	}
	kelompok := []any{}
	for _, k := range hasil {
		h := []any{}
		for _, x := range k["hasil"].([]any) {
			x := x.(map[string]any)
			h = append(h, map[string]any{"judul": x["judul"], "keterangan": x["meta"], "ditemukan_di": x["ditemukan_di"], "cuplikan": polosSegmen(x["segmen"]), "url_web": x["url"]})
		}
		kelompok = append(kelompok, map[string]any{"id": k["id"], "label": k["label"], "total": k["total"], "hasil": h})
	}
	return p.jawab(http.StatusOK, map[string]any{"q": kueri.asli, "halaman": hal, "kelompok": kelompok})
}

// polosSegmen: cuplikan [{t, m}] menjadi teks biasa.
func polosSegmen(segmen any) string {
	var b strings.Builder
	daftar, _ := segmen.([]any)
	for _, s := range daftar {
		if m, ada := s.(map[string]any); ada {
			b.WriteString(teks(m["t"]))
		}
	}
	return b.String()
}

// apiUnduh: hak dan letak berkas diperiksa di sini, lalu diperiksa SEKALI LAGI oleh alatnya di Python, yang mengirim berkasnya.
func apiUnduh(g *gerbang, p *permintaanAPI) error {
	id, jenis, alat := angkaID(p.bagian["id"]), p.bagian["jenis"], p.bagian["alat"]
	if id == 0 || jenis != "asli" && jenis != "pdf" || !slices.Contains(p.a.alatBerkas(), alat) {
		return apiTakAda
	}
	baris, _, err := g.data.barisBerkas(p.r.Context(), p.a, saringBerkas{alat: alat, ref: id, batas: 1})
	if err != nil {
		return err
	}
	if len(baris) == 0 {
		return apiTakAda
	}
	x, err := p.a.kat.tampilBerkas(baris[0])
	if err != nil {
		return err
	}
	alamat := teks(x[map[string]string{"asli": "url_word", "pdf": "url_pdf"}[jenis]])
	if alamat == "" {
		return apiTakAda
	}
	r := p.r.Clone(p.r.Context())
	r.URL.Path, r.URL.RawPath, r.URL.RawQuery, r.Body, r.ContentLength = alamat, "", "", http.NoBody, 0
	r.Header.Del("Authorization")
	r.Header.Set("Accept-Encoding", "identity")
	// Python mengenali akun lewat cookie sesi. Yang ini hanya hidup selama satu permintaan di dalam komputer server.
	r.Header.Set("Cookie", (&http.Cookie{Name: g.penanda.nama, Value: g.penanda.tulis(map[string]any{"uid": *p.pengguna.ID, "token": p.pengguna.SesiToken})}).String())
	s := &saringUnduh{ResponseWriter: p.w}
	g.kirimPython(&kunjungan{w: s, r: r, pengguna: p.pengguna}, nil)
	return s.galat
}

// saringUnduh meneruskan jawaban Python hanya bila berupa berkas; halaman galat HTML diganti galat JSON, cookie dibuang.
type saringUnduh struct {
	http.ResponseWriter
	galat error
}

func (s *saringUnduh) Unwrap() http.ResponseWriter { return s.ResponseWriter }

func (s *saringUnduh) WriteHeader(kode int) {
	if kode >= 100 && kode < 200 {
		return
	}
	h := s.Header()
	h.Del("Set-Cookie")
	h.Set("Cache-Control", "no-store")
	switch {
	case slices.Contains([]int{http.StatusOK, http.StatusPartialContent, http.StatusNotModified, http.StatusRequestedRangeNotSatisfiable}, kode) &&
		!strings.HasPrefix(h.Get("Content-Type"), "text/html"):
		s.ResponseWriter.WriteHeader(kode)
		return
	case kode == http.StatusServiceUnavailable:
		s.galat = apiDitunggu
	case kode >= 500:
		s.galat = apiGangguan
	default: // berkasnya hilang dari folder, atau haknya dicabut pada saat yang sama
		s.galat = apiTakAda
	}
	for _, n := range []string{"Content-Length", "Content-Disposition", "Content-Security-Policy", "Content-Range", "Accept-Ranges", "Etag", "Last-Modified", "Location", "Refresh", "Vary"} {
		h.Del(n)
	}
}

func (s *saringUnduh) Write(b []byte) (int, error) {
	if s.galat != nil {
		return len(b), nil // badan halaman galat tidak ikut
	}
	return s.ResponseWriter.Write(b)
}

func (d *basisData) keluarkan(ctx context.Context, x *model.Perangkat) error {
	return d.transaksi(ctx, func(tx *sql.Tx) error {
		if err := hapusPerangkat(ctx, tx, *x.ID); err != nil {
			return err
		}
		return catatRinci(ctx, tx, x.PenggunaID, "akun", "Keluar dari aplikasi ponsel", "sukses", &x.Nama)
	})
}
