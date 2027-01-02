package main

import (
	"bytes"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/mitsuhiko/minijinja/minijinja-go/v2"
	"github.com/mitsuhiko/minijinja/minijinja-go/v2/value"
	"golang.org/x/text/cases"
	"golang.org/x/text/language"
)

const namaAplikasi = "Super App Prokopim"

// templat merangkai berkas Jinja yang SAMA dengan Python (app/templates) lewat MiniJinja.
type templat struct {
	folder  string
	statis  *berkasStatis
	kembang bool                    // baca ulang berkas templat di setiap halaman
	katalog atomic.Pointer[katalog] // diisi buatGerbang; mode -kembang menyegarkannya

	mu  sync.Mutex
	env *minijinja.Environment
}

// Karakter khusus HTML ditulis persis seperti Jinja di Python (markupsafe).
var lolosHTML = strings.NewReplacer("&", "&amp;", "<", "&lt;", ">", "&gt;", "'", "&#39;", `"`, "&#34;").Replace

func (t *templat) lingkungan() *minijinja.Environment {
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.env != nil && !t.kembang {
		return t.env
	}
	e := minijinja.NewEnvironment()
	e.SetLoader(func(nama string) (string, error) { // nama hanya berasal dari kode dan templat, bukan dari pengguna
		b, err := os.ReadFile(filepath.Join(t.folder, filepath.FromSlash(nama)))
		return strings.ReplaceAll(string(b), "\r\n", "\n"), err
	})
	e.SetFormatter(func(_ *minijinja.State, x value.Value, _ func(string) string) string {
		switch {
		case x.IsUndefined():
			return ""
		case x.IsNone():
			return "None"
		case x.IsSafe():
			return x.String()
		}
		return lolosHTML(x.String())
	})
	e.AddFunction("url_for", func(_ *minijinja.State, a []value.Value, kw map[string]value.Value) (value.Value, error) {
		if len(a) != 1 {
			return value.Undefined(), fmt.Errorf("url_for: perlu satu nama halaman")
		}
		if nama := a[0].String(); nama != "static" {
			isi := map[string]any{}
			for n, x := range kw {
				if !x.IsNone() && !x.IsUndefined() {
					isi[n] = x.String()
				}
			}
			url, err := t.katalog.Load().alamat(nama, isi)
			return value.FromString(url), err
		}
		return value.FromString(t.statis.alamat(kw["filename"].String())), nil
	})
	saring := func(nama string, f func(string) value.Value) {
		e.AddFilter(nama, func(_ minijinja.FilterState, x value.Value, _ []value.Value, _ map[string]value.Value) (value.Value, error) {
			return f(x.String()), nil
		})
	}
	saring("waktu_singkat", func(x string) value.Value { return value.FromString(waktuSingkat(x, time.Now())) })
	saring("per_baris", func(x string) value.Value { return value.FromAny(strings.Split(x, "\n")) })
	saring("inisial", func(x string) value.Value { return value.FromString(inisial(x)) })
	saring("jalur", func(x string) value.Value { // titik patah baris setelah \ dan /
		return value.FromSafeString(strings.NewReplacer(`\`, `\<wbr>`, "/", "/<wbr>").Replace(lolosHTML(x)))
	})
	saring("label_peran", func(x string) value.Value { return value.FromString(t.katalog.Load().labelPeran(x)) })
	t.env = e
	return e
}

// rangkai mengisi templat. s = sesi pembuka halaman (token CSRF & notifikasi).
func (t *templat) rangkai(nama, nonce string, s *sesi, isi map[string]any) (string, error) {
	tpl, err := t.lingkungan().GetTemplate(nama)
	if err != nil {
		return "", err
	}
	fungsi := func(f func() value.Value) value.Value {
		return value.FromCallable(pemanggil(f))
	}
	data := map[string]value.Value{
		"nama_aplikasi": value.FromString(namaAplikasi),
		"g":             value.FromAny(map[string]any{"pengguna": nil}),
		"csp_nonce":     fungsi(func() value.Value { return value.FromString(nonce) }),
		"csrf_field": fungsi(func() value.Value {
			return value.FromSafeString(`<input type="hidden" name="csrf_token" value="` + s.csrf() + `">`)
		}),
		"get_flashed_messages": fungsi(func() value.Value {
			h := []value.Value{}
			for _, p := range s.ambilPesan() {
				h = append(h, value.FromSlice([]value.Value{value.FromString(p[0]), value.FromString(p[1])}))
			}
			return value.FromSlice(h)
		}),
		"gambar_auth": fungsi(func() value.Value {
			for _, n := range []string{"masuk.jpg", "masuk.jpeg", "masuk.png", "masuk.webp"} {
				if t.statis.cari("img/"+n) != nil {
					return value.FromString(t.statis.alamat("img/" + n))
				}
			}
			return value.None()
		}),
	}
	for k, v := range isi {
		if f, fungsi := v.(fungsiTemplat); fungsi {
			data[k] = value.FromCallable(f)
		} else {
			data[k] = value.FromAny(v)
		}
	}
	return tpl.Render(data)
}

// kebijakanIsi = Content-Security-Policy: browser hanya menjalankan skrip & gaya dari aplikasi ini sendiri.
func kebijakanIsi(nonce string, https bool) string {
	a := []string{"default-src 'self'", "script-src 'self' 'nonce-" + nonce + "'", "style-src 'self'", "style-src-attr 'unsafe-inline'",
		"img-src 'self' data: blob:", "font-src 'self'", "connect-src 'self'", "frame-src 'self'", "frame-ancestors 'self'",
		"object-src 'none'", "base-uri 'self'", "form-action 'self'"}
	if https {
		a = append(a, "upgrade-insecure-requests")
	}
	return strings.Join(a, "; ")
}

// kirimHTML mengirim halaman milik Go dengan header yang sama seperti halaman Python.
func kirimHTML(w http.ResponseWriter, kode int, nonce, html string, https, sudahMasuk bool) {
	h := w.Header()
	h.Set("Content-Type", "text/html; charset=utf-8")
	h.Set("Content-Security-Policy", kebijakanIsi(nonce, https))
	if sudahMasuk {
		h.Set("Cache-Control", "no-store") // tombol Kembali setelah keluar tidak menampilkan data lagi
		h.Set(headerAturan, sumberAturan)
	}
	pasangKeamanan(h, https)
	h.Set("Content-Length", fmt.Sprint(len(html)))
	w.WriteHeader(kode)
	bytes.NewBufferString(html).WriteTo(w)
}

// inisial: "budi santoso putra" -> "BS".
func inisial(nama string) string {
	h := ""
	for i, k := range strings.FieldsFunc(nama, spasiPython) {
		if i < 2 {
			h += string([]rune(k)[:1])
		}
	}
	return cases.Upper(language.Und).String(h) // ß -> SS, seperti Python
}

// fungsiTemplat = fungsi yang dipanggil templat dengan nilai biasa.
type fungsiTemplat func([]any) any

func (f fungsiTemplat) Call(_ value.State, a []value.Value, _ map[string]value.Value) (value.Value, error) {
	b := []any{}
	for _, x := range a {
		b = append(b, x.String())
	}
	return value.FromAny(f(b)), nil
}

type pemanggil func() value.Value

func (f pemanggil) Call(value.State, []value.Value, map[string]value.Value) (value.Value, error) {
	return f(), nil
}
