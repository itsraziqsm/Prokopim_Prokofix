package main

import (
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

func kirimkan(t *testing.T, pengirim string, header map[string]string) *http.Request {
	t.Helper()
	masuk := httptest.NewRequest("POST", "http://contoh.test:5000//x/%2e%2e?a=%FF;b=%zz", strings.NewReader("isi"))
	masuk.RemoteAddr = pengirim
	for k, v := range header {
		masuk.Header[k] = []string{v}
	}
	var hasil *http.Request
	rp := &httputil.ReverseProxy{
		Rewrite: func(r *httputil.ProxyRequest) { siapkanKiriman(r, "rahasia") },
		Transport: fungsiKirim(func(r *http.Request) (*http.Response, error) {
			hasil = r
			return &http.Response{StatusCode: 200, Body: http.NoBody, Header: http.Header{}}, nil
		}),
	}
	rp.ServeHTTP(httptest.NewRecorder(), masuk)
	return hasil
}

type fungsiKirim func(*http.Request) (*http.Response, error)

func (f fungsiKirim) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestKirimanAsliDipertahankan(t *testing.T) {
	r := kirimkan(t, "127.0.0.1:9", map[string]string{"Cookie": "session=abc", "X-Forwarded-Proto": "https",
		"X-Forwarded-For": "203.0.113.9", "Cf-Connecting-Ip": "203.0.113.9"})
	if r.Host != "contoh.test:5000" || r.URL.RequestURI() != "//x/%2e%2e?a=%FF;b=%zz" {
		t.Errorf("alamat berubah: %s %s", r.Host, r.URL.RequestURI())
	}
	for k, v := range map[string]string{"Cookie": "session=abc", "X-Forwarded-Proto": "https", "X-Forwarded-For": "203.0.113.9",
		"Cf-Connecting-Ip": "203.0.113.9", headerKunci: "rahasia", headerAlamat: "127.0.0.1"} {
		if r.Header.Get(k) != v {
			t.Errorf("%s = %q, seharusnya %q", k, r.Header.Get(k), v)
		}
	}
}

func TestHeaderPalsuDariLuarDibuang(t *testing.T) {
	r := kirimkan(t, "198.51.100.7:9", map[string]string{"X-Inti-Kunci": "palsu", "X-Inti-Alamat": "127.0.0.1", "X-Inti-Lain": "1",
		"X_Inti_Alamat": "127.0.0.1", "X-Forwarded-For": "1.1.1.1", "Forwarded": "for=1.1.1.1", "Cf-Connecting-Ip": "1.1.1.1",
		"Cf_connecting_ip": "1.1.1.1"})
	if r.Header.Get(headerKunci) != "rahasia" || r.Header.Get(headerAlamat) != "198.51.100.7" {
		t.Errorf("identitas salah: %v", r.Header)
	}
	for nama := range r.Header {
		switch nama {
		case headerKunci, headerAlamat, "User-Agent":
		default:
			t.Errorf("header %s seharusnya dibuang", nama)
		}
	}
}

func pintuUji(t *testing.T, https bool) (http.Handler, string) {
	t.Helper()
	folder := t.TempDir()
	os.MkdirAll(filepath.Join(folder, "css"), 0o755)
	os.WriteFile(filepath.Join(folder, "css", "app.css"), []byte("body{}"), 0o644)
	os.WriteFile(filepath.Join(folder, "catatan.txt"), []byte("x"), 0o644)
	os.WriteFile(filepath.Join(filepath.Dir(folder), "rahasia.css"), []byte("rahasia"), 0o644)
	python := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Frame-Options", "DENY")
		w.WriteHeader(http.StatusTeapot) // penanda "dijawab Python"
	}))
	t.Cleanup(python.Close)
	p := &prosesPython{alamat: strings.TrimPrefix(python.URL, "http://")}
	p.transport = &http.Transport{DialContext: p.hubungi, DisableKeepAlives: true}
	return pintu(&berkasStatis{folder: folder}, https, buatPenerus(p, https)), folder
}

func minta(h http.Handler, metode, url string, header ...string) *httptest.ResponseRecorder {
	r := httptest.NewRequest(metode, url, nil)
	for i := 0; i+1 < len(header); i += 2 {
		r.Header.Set(header[i], header[i+1])
	}
	w := httptest.NewRecorder()
	h.ServeHTTP(w, r)
	return w
}

func TestStatis(t *testing.T) {
	h, folder := pintuUji(t, true)
	w := minta(h, "GET", "/static/css/app.css")
	if w.Code != 200 || w.Body.String() != "body{}" || w.Header().Get("Cache-Control") != "no-cache" {
		t.Fatalf("%d %q %v", w.Code, w.Body, w.Header())
	}
	if w.Header().Get("X-Frame-Options") != "SAMEORIGIN" || w.Header().Get("Strict-Transport-Security") == "" {
		t.Errorf("header keamanan kurang: %v", w.Header())
	}
	etag := w.Header().Get("ETag")
	if c := minta(h, "GET", "/static/css/app.css?v="+etag[1:11]).Header().Get("Cache-Control"); c != "public, max-age=31536000" {
		t.Errorf("versi saat ini: %s", c)
	}
	if c := minta(h, "GET", "/static/css/app.css?v=lama").Header().Get("Cache-Control"); c != "no-cache" {
		t.Errorf("versi lama: %s", c)
	}
	if w := minta(h, "GET", "/static/css/app.css", "If-None-Match", etag); w.Code != 304 || w.Body.Len() != 0 {
		t.Errorf("seharusnya 304: %d", w.Code)
	}
	if w := minta(h, "GET", "/static/css/app.css", "Range", "bytes=0-3"); w.Code != 206 || w.Body.String() != "body" {
		t.Errorf("seharusnya 206: %d %q", w.Code, w.Body)
	}
	// Berkas berubah -> sidik baru
	os.WriteFile(filepath.Join(folder, "css", "app.css"), []byte("body{color:red}"), 0o644)
	if e := minta(h, "GET", "/static/css/app.css").Header().Get("ETag"); e == etag {
		t.Error("sidik tidak ikut berubah")
	}
}

func TestBukanStatisDiteruskan(t *testing.T) {
	h, _ := pintuUji(t, false)
	for _, a := range []string{"GET /", "GET /static/tidak-ada.css", "GET /static/../rahasia.css", "GET /static/%2e%2e/rahasia.css",
		"GET /static/css/..%2f..%2frahasia.css", "GET /static/..%5crahasia.css", "GET /static//css/app.css", "GET /static/css",
		"GET /static/catatan.txt", "POST /static/css/app.css"} {
		metode, url, _ := strings.Cut(a, " ")
		w := minta(h, metode, url)
		if w.Code != http.StatusTeapot {
			t.Errorf("%s dijawab %d, seharusnya diteruskan ke Python", a, w.Code)
		}
		if w.Header().Get("X-Frame-Options") != "DENY" || w.Header().Get("X-Content-Type-Options") != "nosniff" {
			t.Errorf("%s: header Python harus menang, yang kurang ditambahkan: %v", a, w.Header())
		}
		if w.Header().Get("Strict-Transport-Security") != "" {
			t.Error("HSTS tidak boleh ada tanpa HTTPS")
		}
	}
}

func TestPythonTidakAda(t *testing.T) {
	kosong, _ := portKosong()
	p := &prosesPython{alamat: "127.0.0.1:" + strconv.Itoa(kosong)}
	// Batas tunggu asli 15 detik; di uji permintaannya sendiri yang dibatasi
	p.transport = &http.Transport{DialContext: p.hubungi}
	h := http.TimeoutHandler(pintu(&berkasStatis{folder: t.TempDir()}, false, buatPenerus(p, false)), 300*time.Millisecond, "masih menunggu")
	if w := minta(h, "GET", "/"); w.Body.String() != "masih menunggu" {
		t.Errorf("permintaan seharusnya ditahan, bukan langsung gagal: %q", w.Body)
	}
	for metode, kata := range map[string]string{"GET": "dimuat ulang otomatis", "POST": "belum tersimpan"} {
		w := httptest.NewRecorder()
		halamanMenunggu(w, httptest.NewRequest(metode, "/", nil))
		if w.Code != 503 || !strings.Contains(w.Body.String(), kata) || (w.Header().Get("Refresh") != "") != (metode == "GET") {
			t.Errorf("%s: %d %s", metode, w.Code, w.Body)
		}
	}
}
