package main

import (
	"bytes"
	"compress/zlib"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha1"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"strings"
	"time"
)

// Cookie sesi memakai format Flask (itsdangerous) APA ADANYA, karena dibaca dan ditulis oleh kedua sisi: yang sudah masuk
// tidak perlu masuk ulang, dan python run.py tetap bisa dipakai kapan saja.
//
//	isi.waktu.tanda     isi = base64(JSON), diawali "." bila dikecilkan zlib; tanda = HMAC-SHA1 dengan kunci turunan
//
// Isinya bisa DIBACA pemilik cookie (hanya ditandatangani, tidak disandikan): jangan pernah menaruh rahasia di sini.

const maksIsiSesi = 64 << 10 // cookie browser maks. ±4 KB; batas ini mencegah "bom zlib"

var errSesi = errors.New("cookie sesi tidak sah")

type penandaSesi struct {
	kunci []byte        // turunan dari instance/secret_key
	umur  time.Duration // PERMANENT_SESSION_LIFETIME
	nama  string        // nama cookie
	https bool
	kini  func() time.Time
}

func buatPenanda(rahasia, nama string, umur time.Duration, https bool) *penandaSesi {
	m := hmac.New(sha1.New, []byte(rahasia))
	m.Write([]byte("cookie-session"))
	return &penandaSesi{kunci: m.Sum(nil), umur: umur, nama: nama, https: https, kini: time.Now}
}

func (p *penandaSesi) tanda(isi string) []byte {
	m := hmac.New(sha1.New, p.kunci)
	m.Write([]byte(isi))
	return m.Sum(nil)
}

func (p *penandaSesi) tulis(data map[string]any) string {
	var b bytes.Buffer
	e := json.NewEncoder(&b)
	e.SetEscapeHTML(false)
	e.Encode(data)
	mentah := bytes.TrimSpace(b.Bytes())
	var kecil bytes.Buffer
	z := zlib.NewWriter(&kecil)
	z.Write(mentah)
	z.Close()
	isi := ""
	if kecil.Len() < len(mentah)-1 {
		mentah, isi = kecil.Bytes(), "."
	}
	waktu := bytes.TrimLeft(binary.BigEndian.AppendUint64(nil, uint64(p.kini().Unix())), "\x00")
	isi += base64.RawURLEncoding.EncodeToString(mentah) + "." + base64.RawURLEncoding.EncodeToString(waktu)
	return isi + "." + base64.RawURLEncoding.EncodeToString(p.tanda(isi))
}

func (p *penandaSesi) baca(cookie string) (map[string]any, error) {
	i := strings.LastIndexByte(cookie, '.')
	if i < 0 {
		return nil, errSesi
	}
	tanda, err := base64.RawURLEncoding.DecodeString(cookie[i+1:])
	if err != nil || !hmac.Equal(tanda, p.tanda(cookie[:i])) { // isi baru dibaca SETELAH tandanya terbukti benar
		return nil, errSesi
	}
	isi := cookie[:i]
	if i = strings.LastIndexByte(isi, '.'); i < 0 {
		return nil, errSesi
	}
	waktu, err := base64.RawURLEncoding.DecodeString(isi[i+1:])
	if err != nil || len(waktu) > 8 {
		return nil, errSesi
	}
	dibuat := int64(binary.BigEndian.Uint64(append(make([]byte, 8-len(waktu)), waktu...)))
	if umur := p.kini().Unix() - dibuat; umur < 0 || umur > int64(p.umur/time.Second) {
		return nil, errSesi
	}
	isi, dikecilkan := strings.CutPrefix(isi[:i], ".")
	mentah, err := base64.RawURLEncoding.DecodeString(isi)
	if err != nil {
		return nil, errSesi
	}
	if dikecilkan {
		z, err := zlib.NewReader(bytes.NewReader(mentah))
		if err != nil {
			return nil, errSesi
		}
		if mentah, err = io.ReadAll(io.LimitReader(z, maksIsiSesi)); err != nil {
			return nil, errSesi
		}
	}
	d := json.NewDecoder(bytes.NewReader(mentah))
	d.UseNumber() // angka milik Python (mis. batas waktu Cadangan) ditulis kembali persis sama
	var data map[string]any
	if err := d.Decode(&data); err != nil || data == nil {
		return nil, errSesi
	}
	return data, nil
}

// sesi = padanan objek session di Flask untuk satu permintaan.
type sesi struct {
	isi     map[string]any
	berubah bool
}

func (p *penandaSesi) buka(r *http.Request) *sesi {
	if c, err := r.Cookie(p.nama); err == nil {
		if isi, err := p.baca(c.Value); err == nil {
			return &sesi{isi: isi}
		}
	}
	return &sesi{isi: map[string]any{}}
}

func (s *sesi) teks(nama string) string { t, _ := s.isi[nama].(string); return t }

func (s *sesi) uid() (int64, bool) {
	switch n := s.isi["uid"].(type) {
	case json.Number:
		i, err := n.Int64()
		return i, err == nil
	case int64:
		return n, true
	}
	return 0, false
}

func (s *sesi) pasang(nama string, nilai any) { s.isi[nama], s.berubah = nilai, true }

func (s *sesi) kosongkan() { s.isi, s.berubah = map[string]any{}, true }

// pesan = flash(): tampil sebagai notifikasi di halaman berikutnya, baik yang dirangkai Go maupun Python.
func (s *sesi) pesan(teks, jenis string) {
	lama, _ := s.isi["_flashes"].([]any)
	s.pasang("_flashes", append(lama, map[string]any{" t": []any{jenis, teks}})) // " t" = penanda tuple milik Flask
}

// ambilPesan = get_flashed_messages(): [[jenis, teks], ...] lalu dihapus dari sesi.
func (s *sesi) ambilPesan() [][2]string {
	daftar, ada := s.isi["_flashes"].([]any)
	if !ada {
		return nil
	}
	delete(s.isi, "_flashes")
	s.berubah = true
	var hasil [][2]string
	for _, d := range daftar {
		m, _ := d.(map[string]any)
		if t, _ := m[" t"].([]any); len(t) == 2 {
			jenis, _ := t[0].(string)
			teks, _ := t[1].(string)
			hasil = append(hasil, [2]string{jenis, teks})
		}
	}
	return hasil
}

func (s *sesi) csrf() string {
	if s.teks("_csrf") == "" {
		s.pasang("_csrf", acak(32))
	}
	return s.teks("_csrf")
}

// csrfCocok membandingkan token formulir dengan sesi; lama pembandingannya tidak bergantung pada isinya.
func (s *sesi) csrfCocok(dikirim string) bool {
	simpanan := s.teks("_csrf")
	return simpanan != "" && hmac.Equal([]byte(dikirim), []byte(simpanan))
}

// simpan menulis Set-Cookie dengan aturan Flask: bila berubah, atau selalu bila "Ingat saya" (masa berlakunya diperpanjang).
func (p *penandaSesi) simpan(w http.ResponseWriter, s *sesi) {
	w.Header().Add("Vary", "Cookie")
	ingat, _ := s.isi["_permanent"].(bool)
	if !s.berubah && !(ingat && len(s.isi) > 0) {
		return
	}
	c := &http.Cookie{Name: p.nama, Path: "/", HttpOnly: true, SameSite: http.SameSiteLaxMode, Secure: p.https}
	if len(s.isi) == 0 {
		c.MaxAge, c.Expires = -1, time.Unix(0, 0)
	} else {
		c.Value = p.tulis(s.isi)
		if ingat {
			c.Expires = p.kini().Add(p.umur)
		}
	}
	http.SetCookie(w, c)
}

// acak = secrets.token_urlsafe(n)
func acak(n int) string {
	b := make([]byte, n)
	rand.Read(b)
	return base64.RawURLEncoding.EncodeToString(b)
}
