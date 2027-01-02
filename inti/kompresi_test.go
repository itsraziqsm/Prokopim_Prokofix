package main

import (
	"bytes"
	"compress/gzip"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

func bukaGzip(t *testing.T, b []byte) string {
	t.Helper()
	z, err := gzip.NewReader(bytes.NewReader(b))
	if err != nil {
		t.Fatal(err)
	}
	isi, err := io.ReadAll(z)
	if err != nil {
		t.Fatal(err)
	}
	return string(isi)
}

func TestTerimaGzip(t *testing.T) {
	for minta, harap := range map[string]bool{"": false, "identity": false, "br, zstd": false, "gzip": true, "br, GZIP": true, "gzip, deflate, br, zstd": true,
		"gzip;q=0": false, "gzip; q=0.5": true, "gzip;q=x": false, "*": true, "*;q=0": false, "gzip;q=0, *": false, "*;q=0, gzip": true} {
		r := httptest.NewRequest("GET", "/", nil)
		r.Header.Set("Accept-Encoding", minta)
		if terimaGzip(r) != harap {
			t.Errorf("%q seharusnya %v", minta, harap)
		}
	}
}

func TestStatisGzip(t *testing.T) {
	folder := t.TempDir()
	isi := strings.Repeat("body{color:red}", 200)
	jalur := filepath.Join(folder, "app.css")
	os.WriteFile(jalur, []byte(isi), 0o644)
	os.WriteFile(filepath.Join(folder, "foto.png"), []byte(isi), 0o644)
	h := pintu(&berkasStatis{folder: folder}, false, http.NotFoundHandler())

	polos := minta(h, "GET", "/static/app.css")
	etag := polos.Header().Get("ETag")
	if polos.Body.String() != isi || polos.Header().Get("Content-Encoding") != "" || polos.Header().Get("Vary") != "Accept-Encoding" {
		t.Errorf("tanpa Accept-Encoding: %v", polos.Header())
	}
	for range 2 { // kali kedua dari simpanan
		w := minta(h, "GET", "/static/app.css?v="+etag[1:11], "Accept-Encoding", "gzip")
		k := w.Header()
		if k.Get("Content-Encoding") != "gzip" || bukaGzip(t, w.Body.Bytes()) != isi || k.Get("Content-Length") != strconv.Itoa(w.Body.Len()) ||
			k.Get("Cache-Control") != "public, max-age=31536000" || k.Get("Content-Type") != "text/css; charset=utf-8" || k.Get("ETag") == etag {
			t.Errorf("gzip: %v", k)
		}
	}
	tanda := minta(h, "GET", "/static/app.css", "Accept-Encoding", "gzip").Header().Get("ETag")
	for _, e := range []string{tanda, "W/" + tanda} { // Cloudflare melemahkan penandanya
		if w := minta(h, "GET", "/static/app.css", "Accept-Encoding", "gzip", "If-None-Match", e); w.Code != 304 || w.Body.Len() != 0 || w.Header().Get("Content-Encoding") != "" {
			t.Errorf("seharusnya 304: %d %v", w.Code, w.Header())
		}
	}
	if w := minta(h, "HEAD", "/static/app.css", "Accept-Encoding", "gzip"); w.Body.Len() != 0 || w.Header().Get("Content-Encoding") != "gzip" {
		t.Errorf("HEAD: %v", w.Header())
	}
	if w := minta(h, "GET", "/static/app.css", "Accept-Encoding", "gzip", "Range", "bytes=0-3"); w.Code != 206 || w.Body.String() != "body" || w.Header().Get("Content-Encoding") != "" {
		t.Errorf("potongan harus dari berkas asli: %d %v", w.Code, w.Header())
	}
	if w := minta(h, "GET", "/static/foto.png", "Accept-Encoding", "gzip"); w.Header().Get("Content-Encoding") != "" || w.Header().Get("Vary") != "" || w.Body.String() != isi {
		t.Errorf("gambar tidak dipadatkan: %v", w.Header())
	}
	os.WriteFile(jalur, []byte("a{}"), 0o644) // isi baru: simpanan lama tidak boleh terkirim
	if w := minta(h, "GET", "/static/app.css", "Accept-Encoding", "gzip"); bukaGzip(t, w.Body.Bytes()) != "a{}" {
		t.Error("masih mengirim isi lama")
	}
}

// Lewat ReverseProxy sungguhan: hanya halaman HTML utuh yang dipadatkan.
func TestHalamanGzip(t *testing.T) {
	isi := strings.Repeat("<p>halaman</p>", 500)
	python := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		h := w.Header()
		h.Set("Content-Type", "text/html; charset=utf-8")
		h.Set("Vary", "Cookie")
		kode := 200
		switch r.URL.Path {
		case "/galat":
			kode = 404
		case "/alih":
			kode = 302
		case "/json":
			h.Set("Content-Type", "application/json")
		case "/unduh":
			h.Set("Content-Type", "application/pdf")
			h.Set("Content-Disposition", "attachment; filename=a.pdf")
		case "/unduh-html":
			h.Set("Content-Disposition", "attachment; filename=a.html")
		case "/sudah":
			h.Set("Content-Encoding", "br")
		case "/etag":
			h.Set("ETag", `"x"`)
		case "/putus":
			w.Write([]byte(isi))
			w.(http.Flusher).Flush()
			panic(http.ErrAbortHandler)
		case "/bertahap":
			for _, x := range []string{isi[:3500], isi[3500:]} {
				w.Write([]byte(x))
				w.(http.Flusher).Flush()
			}
			return
		}
		h.Set("Content-Length", strconv.Itoa(len(isi)))
		w.WriteHeader(kode)
		w.Write([]byte(isi))
	}))
	defer python.Close()
	p := &prosesPython{alamat: strings.TrimPrefix(python.URL, "http://")}
	p.transport = &http.Transport{DialContext: p.hubungi, DisableKeepAlives: true, DisableCompression: true}
	depan := httptest.NewServer(pintu(&berkasStatis{folder: t.TempDir()}, false, buatPenerus(p, false)))
	defer depan.Close()
	tanya := func(metode, url, terima string) (*http.Response, []byte, error) {
		r, _ := http.NewRequest(metode, depan.URL+url, nil)
		r.Header.Set("Accept-Encoding", terima)      // diisi sendiri, jadi klien Go tidak membuka gzip-nya
		x, err := http.DefaultTransport.RoundTrip(r) // bukan Client: pengalihan tidak diikuti
		if err != nil {
			t.Fatal(err)
		}
		defer x.Body.Close()
		b, err := io.ReadAll(x.Body)
		return x, b, err
	}

	for _, url := range []string{"/", "/galat", "/etag", "/bertahap"} {
		j, b, err := tanya("GET", url, "gzip, br")
		if err != nil || j.Header.Get("Content-Encoding") != "gzip" || bukaGzip(t, b) != isi || len(b) > len(isi)/5 {
			t.Errorf("%s seharusnya gzip: %v %v", url, err, j.Header)
		}
		if v := strings.Join(j.Header.Values("Vary"), ","); v != "Cookie, Accept-Encoding" {
			t.Errorf("%s Vary %q", url, v)
		}
		if e := j.Header.Get("ETag"); url == "/etag" && e != `W/"x"` {
			t.Errorf("ETag %q", e)
		}
	}
	for _, url := range []string{"/alih", "/json", "/unduh", "/unduh-html", "/sudah"} {
		j, b, err := tanya("GET", url, "gzip")
		if err != nil || j.Header.Get("Content-Encoding") == "gzip" || string(b) != isi || j.ContentLength != int64(len(isi)) {
			t.Errorf("%s seharusnya apa adanya: %v %v", url, err, j.Header)
		}
	}
	if j, b, _ := tanya("GET", "/", "identity"); string(b) != isi || j.ContentLength != int64(len(isi)) || j.Header.Get("Content-Encoding") != "" {
		t.Errorf("tanpa gzip: %v", j.Header)
	}
	if j, b, err := tanya("HEAD", "/", "gzip"); err != nil || len(b) != 0 || j.Header.Get("Content-Encoding") != "" {
		t.Errorf("HEAD: %v %v", err, j.Header)
	}
	if _, _, err := tanya("GET", "/putus", "gzip"); err == nil {
		t.Error("jawaban yang terputus tidak boleh tampak utuh")
	}
}
