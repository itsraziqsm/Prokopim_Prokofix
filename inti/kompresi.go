package main

import (
	"bytes"
	"compress/gzip"
	"io"
	"net/http"
	"strconv"
	"strings"
	"sync"
)

// Kompresi gzip hanya untuk CSS & JS (statis.go: sekali per isi berkas) dan halaman HTML dari Go maupun Python (di sini: setiap
// permintaan). Dokumen, ZIP, gambar, dan video sudah padat; JSON dan unduhan dikirim apa adanya (bilah unduh memakai Content-Length).
// Jawaban yang sudah ber-Content-Encoding tidak disentuh. nginx/Cloudflare di depan juga begitu, jadi tidak ada kompresi ganda.

// terimaGzip membaca Accept-Encoding, termasuk penolakan lewat q=0.
func terimaGzip(r *http.Request) bool {
	bintang := false
	for _, x := range strings.Split(strings.Join(r.Header.Values("Accept-Encoding"), ","), ",") {
		nama, sisa, _ := strings.Cut(x, ";")
		mau := true
		if k, v, ada := strings.Cut(sisa, "="); ada && strings.EqualFold(strings.TrimSpace(k), "q") {
			q, err := strconv.ParseFloat(strings.TrimSpace(v), 64)
			mau = err == nil && q > 0
		}
		switch strings.ToLower(strings.TrimSpace(nama)) {
		case "gzip":
			return mau
		case "*":
			bintang = mau
		}
	}
	return bintang
}

// padatkan = versi gzip satu berkas statis. Hasilnya disimpan, jadi dipakai tingkat terpadat.
func padatkan(f io.ReadSeeker) []byte {
	if _, err := f.Seek(0, io.SeekStart); err != nil {
		return nil
	}
	var b bytes.Buffer
	z, _ := gzip.NewWriterLevel(&b, gzip.BestCompression)
	if _, err := io.Copy(z, f); err != nil || z.Close() != nil {
		return nil
	}
	return b.Bytes()
}

var penulisGzip = sync.Pool{New: func() any { return gzip.NewWriter(nil) }}

// jawabanGzip memadatkan jawaban yang ternyata halaman HTML; jawaban lain diteruskan tanpa diubah.
type jawabanGzip struct {
	http.ResponseWriter
	terima bool // browser menerima gzip dan jawabannya boleh berisi (bukan HEAD)
	mulai  bool
	z      *gzip.Writer
}

func layaniGzip(h http.Handler, w http.ResponseWriter, r *http.Request) {
	j := &jawabanGzip{ResponseWriter: w, terima: r.Method != "HEAD" && terimaGzip(r)}
	h.ServeHTTP(j, r)
	// Tanpa defer: bila Python terputus di tengah jawaban (panic ErrAbortHandler), penutup gzip tidak ditulis supaya browser tahu isinya terpotong
	if j.z != nil {
		j.z.Close()
		penulisGzip.Put(j.z)
	}
}

func (j *jawabanGzip) Unwrap() http.ResponseWriter { return j.ResponseWriter }

func (j *jawabanGzip) WriteHeader(kode int) {
	if !j.mulai && kode >= 200 {
		j.mulai = true
		if h := j.Header(); bisaGzip(h, kode) {
			h.Set("Vary", strings.Join(append(h.Values("Vary"), "Accept-Encoding"), ", "))
			if j.terima {
				h.Set("Content-Encoding", "gzip")
				h.Del("Content-Length")
				if e := h.Get("ETag"); e != "" && !strings.HasPrefix(e, "W/") {
					h.Set("ETag", "W/"+e) // isinya sama, byte-nya tidak
				}
				j.z = penulisGzip.Get().(*gzip.Writer)
				j.z.Reset(j.ResponseWriter)
			}
		}
	}
	j.ResponseWriter.WriteHeader(kode)
}

// bisaGzip: halaman HTML utuh. Pengalihan isinya hanya sebaris; potongan (206) harus sama dengan berkas aslinya.
func bisaGzip(h http.Header, kode int) bool {
	jenis, _, _ := strings.Cut(h.Get("Content-Type"), ";")
	return strings.EqualFold(strings.TrimSpace(jenis), "text/html") && (kode == 200 || kode == 201 || kode >= 400) &&
		h.Get("Content-Encoding") == "" && !strings.HasPrefix(h.Get("Content-Disposition"), "attachment") &&
		!strings.Contains(h.Get("Cache-Control"), "no-transform")
}

func (j *jawabanGzip) Write(b []byte) (int, error) {
	if !j.mulai {
		if h := j.Header(); h.Get("Content-Type") == "" {
			h.Set("Content-Type", http.DetectContentType(b)) // sebelum dipadatkan; net/http hanya akan melihat isi gzip-nya
		}
		j.WriteHeader(http.StatusOK)
	}
	if j.z != nil {
		return j.z.Write(b)
	}
	return j.ResponseWriter.Write(b)
}

// FlushError dipakai ReverseProxy untuk jawaban Python yang panjangnya belum diketahui.
func (j *jawabanGzip) FlushError() error {
	if j.z != nil {
		if err := j.z.Flush(); err != nil {
			return err
		}
	}
	return http.NewResponseController(j.ResponseWriter).Flush()
}
