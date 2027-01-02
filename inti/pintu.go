package main

import (
	"context"
	"errors"
	"log"
	"maps"
	"net"
	"net/http"
	"net/http/httputil"
	"strings"
)

// Header keamanan dasar untuk SEMUA jawaban, juga yang dari Python. Hanya dipasang bila belum ada.
var headerKeamanan = [][2]string{
	{"X-Content-Type-Options", "nosniff"},
	{"X-Frame-Options", "SAMEORIGIN"},
	{"Referrer-Policy", "same-origin"},
	{"Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"},
	{"Cross-Origin-Opener-Policy", "same-origin"},
	{"Cross-Origin-Resource-Policy", "same-origin"},
}

func pasangKeamanan(h http.Header, https bool) {
	for _, k := range headerKeamanan {
		if h.Get(k[0]) == "" {
			h.Set(k[0], k[1])
		}
	}
	if https && h.Get("Strict-Transport-Security") == "" {
		h.Set("Strict-Transport-Security", "max-age=31536000")
	}
}

// buatPenerus meneruskan permintaan ke Python apa adanya.
func buatPenerus(py *prosesPython, https bool) http.Handler {
	return &httputil.ReverseProxy{
		Transport: py.transport,
		Rewrite:   func(r *httputil.ProxyRequest) { siapkanKiriman(r, py.kunci) },
		ModifyResponse: func(j *http.Response) error {
			lengkapiJawaban(j, https)
			return nil
		},
		ErrorHandler: func(w http.ResponseWriter, r *http.Request, err error) {
			if errors.Is(err, context.Canceled) && r.Context().Err() != nil {
				return // browser sudah pergi
			}
			log.Printf("%s %s gagal diteruskan: %v", r.Method, r.URL.Path, err)
			pasangKeamanan(w.Header(), https)
			halamanMenunggu(w, r)
		},
	}
}

// lengkapiJawaban memasang header keamanan di jawaban Python. CSP hanya untuk halaman HTML (penampil PDF browser punya aturannya sendiri).
func lengkapiJawaban(j *http.Response, https bool) {
	nonce := j.Header.Get(headerNonce)
	j.Header.Del(headerNonce)
	pasangKeamanan(j.Header, https)
	if jenis, _, _ := strings.Cut(j.Header.Get("Content-Type"), ";"); strings.TrimSpace(jenis) != "text/html" {
		return
	}
	if catat, ada := j.Request.Context().Value(kunciCatat{}).(func()); ada && j.StatusCode == http.StatusOK {
		catat() // halaman sebuah alat benar-benar dibuka
	}
	kirim, _ := j.Request.Context().Value(kunciKiriman{}).(http.Header)
	if nonce == "" {
		nonce = kirim.Get(headerNonce)
	}
	j.Header.Set("Content-Security-Policy", kebijakanIsi(nonce, https))
	if kirim.Get(headerAkun) != "" && j.Header.Get("Cache-Control") == "" {
		j.Header.Set("Cache-Control", "no-store") // halaman setelah masuk berisi data pribadi: tidak disimpan browser maupun proxy
	}
	if kirim.Get(headerAkun) != "" {
		j.Header.Set(headerAturan, sumberAturan)
	}
}

// pintu = semua permintaan masuk lewat sini: berkas statis dijawab langsung, sisanya ke gerbang (login & hak akses).
func pintu(statis *berkasStatis, https bool, lainnya http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if nama, ok := strings.CutPrefix(r.URL.Path, "/static/"); ok && (r.Method == "GET" || r.Method == "HEAD") {
			if b := statis.cari(nama); b != nil {
				pasangKeamanan(w.Header(), https)
				statis.layani(w, r, b)
				return
			}
		}
		if r.URL.Path == alamatAturan && r.Method == "GET" {
			kirimAturan(w, https)
			return
		}
		layaniGzip(lainnya, w, r)
	})
}

// siapkanKiriman menyusun permintaan untuk Python: isi tetap, header yang bisa menipu Python dibuang.
func siapkanKiriman(r *httputil.ProxyRequest, kunci string) {
	r.Out.URL.Scheme, r.Out.URL.Host = "http", "python" // alamat sebenarnya dipilih prosesPython.hubungi
	r.Out.URL.RawQuery = r.In.URL.RawQuery              // apa adanya, juga yang cacat: Python yang menilai
	r.Out.Host = r.In.Host
	r.Out.Header.Del("Expect")

	pengirim, _, err := net.SplitHostPort(r.In.RemoteAddr)
	if err != nil {
		pengirim = r.In.RemoteAddr
	}
	lokal := net.ParseIP(pengirim).IsLoopback()
	for nama := range r.Out.Header {
		// WSGI menyamakan "_" dengan "-", jadi X_Inti_Kunci = X-Inti-Kunci: nama bergaris bawah dibuang semua
		if strings.Contains(nama, "_") || strings.HasPrefix(strings.ToLower(nama), "x-inti-") {
			delete(r.Out.Header, nama)
		}
	}
	// ReverseProxy membuang X-Forwarded-*; dikembalikan HANYA bila pengirimnya proxy di komputer ini (cloudflared/nginx).
	// Dari luar, header ini bisa dipalsukan untuk mengelabui pembatas percobaan masuk.
	if lokal {
		for _, n := range []string{"Forwarded", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto"} {
			if v := r.In.Header[n]; v != nil {
				r.Out.Header[n] = v
			}
		}
	} else {
		r.Out.Header.Del("Cf-Connecting-Ip")
	}
	if h, ada := r.In.Context().Value(kunciKiriman{}).(http.Header); ada { // keputusan gerbang
		maps.Copy(r.Out.Header, h)
	}
	r.Out.Header.Set(headerKunci, kunci)
	r.Out.Header.Set(headerAlamat, pengirim)
}

// halamanMenunggu tampil bila Python tidak bisa dihubungi setelah ditunggu.
func halamanMenunggu(w http.ResponseWriter, r *http.Request) {
	h := w.Header()
	h.Set("Content-Type", "text/html; charset=utf-8")
	h.Set("Cache-Control", "no-store")
	h.Set("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'")
	h.Set("Retry-After", "5")
	pesan := "Halaman ini dimuat ulang otomatis."
	if r.Method == "GET" {
		h.Set("Refresh", "5")
	} else {
		pesan = "Isian tadi mungkin belum tersimpan. Tunggu sebentar, kembali ke halaman sebelumnya, lalu coba lagi."
	}
	w.WriteHeader(http.StatusServiceUnavailable)
	w.Write([]byte(`<!doctype html><html lang="id" data-theme="light"><head><meta charset="utf-8">` +
		`<meta name="viewport" content="width=device-width, initial-scale=1"><title>Sebentar · Super App Prokopim</title>` +
		`<link rel="stylesheet" href="/static/css/app.css"></head><body class="grid min-h-dvh place-items-center p-6 text-center">` +
		`<main class="max-w-xl"><h1 class="mb-3">Aplikasi sedang dinyalakan ulang</h1><p class="text-redup">` + pesan + `</p></main></body></html>`))
}
