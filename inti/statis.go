package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"io"
	"net/http"
	"os"
	"path"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Jenis berkas ditulis tetap di sini: bawaan Windows membaca registry, yang bisa salah (mis. .js = text/plain).
// Berkas berjenis lain diteruskan ke Python.
var jenisStatis = map[string]string{
	".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
	".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".mp4": "video/mp4",
}

// berkasStatis melayani app/static. Dibaca dari folder (bukan ditanam di program), jadi CSS hasil build langsung terpakai.
type berkasStatis struct {
	folder string
	sidik  sync.Map // nama -> sidikBerkas
	padat  sync.Map // nama -> berkasPadat (CSS & JS)
}

type sidikBerkas struct {
	diubah time.Time
	ukuran int64
	isi    string // SHA-256 heksa; 10 huruf pertama = tanda ?v= buatan _pasang_versi_statis() di app/__init__.py
}

type berkasPadat struct {
	sidik string
	isi   []byte
}

type berkas struct {
	nama, jalur, jenis string
	info               os.FileInfo
}

func (s *berkasStatis) cari(nama string) *berkas {
	jenis := jenisStatis[path.Ext(nama)]
	// IsLocal menolak "..", jalur absolut, serta huruf drive dan nama perangkat Windows
	if jenis == "" || strings.ContainsAny(nama, "\\:\x00") || path.Clean(nama) != nama || !filepath.IsLocal(filepath.FromSlash(nama)) {
		return nil
	}
	jalur := filepath.Join(s.folder, filepath.FromSlash(nama))
	info, err := os.Stat(jalur)
	if err != nil || !info.Mode().IsRegular() {
		return nil
	}
	return &berkas{nama, jalur, jenis, info}
}

func (s *berkasStatis) layani(w http.ResponseWriter, r *http.Request, b *berkas) {
	f, err := os.Open(b.jalur)
	if err != nil {
		http.Error(w, "Berkas tidak bisa dibaca", http.StatusInternalServerError)
		return
	}
	defer f.Close()
	h := w.Header()
	h.Set("Content-Type", b.jenis)
	h.Set("Content-Disposition", "inline; filename="+path.Base(b.nama))
	h.Set("Cache-Control", "no-cache") // = boleh disimpan, tetapi tanya ulang dulu
	sidik := s.hitungSidik(b, f)
	if sidik != "" {
		h.Set("ETag", `"`+sidik[:32]+`"`)
		if r.URL.Query().Get("v") == sidik[:10] { // alamat bertanda versi saat ini: simpan 1 tahun
			h.Set("Cache-Control", "public, max-age=31536000")
		}
	}
	if strings.HasPrefix(b.jenis, "text/") {
		h.Set("Vary", "Accept-Encoding")
		if sidik != "" && r.Header.Get("Range") == "" && terimaGzip(r) {
			if isi := s.versiPadat(b, f, sidik); isi != nil {
				h.Set("Content-Encoding", "gzip")
				h.Set("ETag", `"`+sidik[:32]+`-gzip"`)          // byte-nya berbeda, jadi penandanya juga
				h.Set("Content-Length", strconv.Itoa(len(isi))) // ServeContent tidak mengisinya untuk isi ber-Content-Encoding
				http.ServeContent(w, r, "", b.info.ModTime(), bytes.NewReader(isi))
				return
			}
		}
	}
	http.ServeContent(w, r, "", b.info.ModTime(), f) // mengurus Range (video), HEAD, dan 304
}

// hitungSidik menghitung ulang hanya bila waktu ubah atau ukuran berkas berubah.
func (s *berkasStatis) hitungSidik(b *berkas, f *os.File) string {
	if x, ok := s.sidik.Load(b.nama); ok {
		if x := x.(sidikBerkas); x.diubah.Equal(b.info.ModTime()) && x.ukuran == b.info.Size() {
			return x.isi
		}
	}
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return ""
	}
	isi := hex.EncodeToString(h.Sum(nil))
	s.sidik.Store(b.nama, sidikBerkas{b.info.ModTime(), b.info.Size(), isi})
	return isi
}

// versiPadat memadatkan berkas sekali saja per isinya.
func (s *berkasStatis) versiPadat(b *berkas, f *os.File, sidik string) []byte {
	if x, ok := s.padat.Load(b.nama); ok && x.(berkasPadat).sidik == sidik {
		return x.(berkasPadat).isi
	}
	isi := padatkan(f)
	if isi != nil {
		s.padat.Store(b.nama, berkasPadat{sidik, isi})
	}
	return isi
}

// alamat = url_for("static", filename=...): alamat bertanda versi, jadi browser mengambil ulang begitu isinya berubah.
func (s *berkasStatis) alamat(nama string) string {
	if b := s.cari(nama); b != nil {
		if f, err := os.Open(b.jalur); err == nil {
			defer f.Close()
			if sidik := s.hitungSidik(b, f); sidik != "" {
				return "/static/" + nama + "?v=" + sidik[:10]
			}
		}
	}
	return "/static/" + nama
}
