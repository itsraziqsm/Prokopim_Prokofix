package main

import (
	"database/sql"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// Dibuat Flask/werkzeug sungguhan (kunci "rahasia-contoh-hanya-untuk-uji-000", waktu 1800000000; kata sandi "Kata-sandi é 9").
const (
	cookieFlask      = ".eJwVy0EKg0AMRuGryL8eymgp2pzAO1iRVNMqahQzsxLv3ulbPvhOxGkAlQ5hm0VB4HcPh26XY2UVDaBwRHHoeWD9snbG684TKK_8v7y434pHEp-FbRQDNSeyxBpYnC0Nh5qXLXtF7-WJ9mqvH7JtJRs.a0nSAA.IHXobjJdHFpCkcimMuTMslCGwSw"
	cookieFlaskKecil = ".eJyrVirNTFGyMtdRKsnPTs1TslJKTEpW0lGKT8tJLM5ILVayiq5WUigBUkqZeWn5QJnEUTDigFJsbWwtAHYDzmI.a0nSAA.Eli59uxOQQQG9LVfEyNC_4Zn19U"
	hashScrypt       = "scrypt:32768:8:1$hCXcK3nyvVaFob0b$621f9d74eb0f47903f55a9b32718f9116e89f0f8f87462deeaf351ff3f12129daeb6e47ed62577e3dc37457b7942d6beadd5560570bd594d47a1a9f654e5744e"
	hashPbkdf2       = "pbkdf2:sha256:1000$5uIoJivA4E7RNleb$26f2d5dac9e72ae777ccfde40413e8882c3b5dd193b1360bc600cf1fcaf8f3d4"
)

func penandaUji(detik int64) *penandaSesi {
	p := buatPenanda("rahasia-contoh-hanya-untuk-uji-000", "session", 30*24*time.Hour, false)
	p.kini = func() time.Time { return time.Unix(detik, 0) }
	return p
}

func TestCookieFlaskTerbaca(t *testing.T) {
	p := penandaUji(1_800_000_000)
	isi, err := p.baca(cookieFlask)
	if err != nil {
		t.Fatal(err)
	}
	s := &sesi{isi: isi}
	if uid, _ := s.uid(); uid != 7 || s.teks("token") != "abc" || isi["_permanent"] != true || isi["cadangan_sampai"] != json.Number("1800000123.25") {
		t.Errorf("isi salah: %v", isi)
	}
	if f := s.ambilPesan(); len(f) != 1 || f[0] != [2]string{"sukses", "Halo é"} || s.isi["_flashes"] != nil {
		t.Errorf("pesan salah: %v", f)
	}
	if isi, err := p.baca(cookieFlaskKecil); err != nil || !strings.HasPrefix(cookieFlaskKecil, ".") || isi["token"] != "abc" {
		t.Errorf("cookie yang dikecilkan zlib tidak terbaca: %v", err)
	}
	// Ditulis ulang lalu dibaca: tidak ada yang hilang, termasuk milik Python yang tidak dikenal Go
	isi, _ = p.baca(cookieFlask)
	if lagi, err := p.baca(p.tulis(isi)); err != nil || fmt.Sprint(lagi) != fmt.Sprint(isi) {
		t.Errorf("berubah setelah ditulis ulang: %v %v", lagi, err)
	}
}

func TestCookiePalsuDitolak(t *testing.T) {
	p := penandaUji(1_800_000_000)
	bagian := strings.Split(cookieFlask, ".")
	admin := base64.RawURLEncoding.EncodeToString([]byte(`{"uid":1,"token":"abc"}`))
	lain := buatPenanda("kunci-lain-kunci-lain-kunci-lain-00", "session", time.Hour, false)
	lain.kini = p.kini
	for _, c := range []string{"", ".", "..", "abc", admin, admin + "." + bagian[1] + "." + bagian[2], admin + "." + bagian[1] + ".",
		cookieFlask + "A", cookieFlask[:len(cookieFlask)-2], bagian[0] + ".AAAA." + bagian[2], lain.tulis(map[string]any{"uid": 1})} {
		if isi, err := p.baca(c); err == nil {
			t.Errorf("%q diterima: %v", c, isi)
		}
	}
	for detik, sah := range map[int64]bool{1_800_000_000 + 30*86400: true, 1_800_000_001 + 30*86400: false, 1_799_999_999: false} {
		if _, err := penandaUji(detik).baca(cookieFlask); (err == nil) != sah {
			t.Errorf("umur %d: %v", detik-1_800_000_000, err)
		}
	}
}

func TestSandiLamaTetapBerlaku(t *testing.T) {
	for _, h := range []string{hashScrypt, hashPbkdf2, hashSandi("Kata-sandi é 9")} {
		if !sandiCocok(h, "Kata-sandi é 9") || sandiCocok(h, "Kata-sandi e 9") || sandiCocok(h, "") {
			t.Errorf("%.30s... salah dinilai", h)
		}
	}
	for _, h := range []string{"", "$", "$$", "scrypt:1:2:3$a$zz", "scrypt:0:0:0$a$00", "md5$a$00", "plain$$Kata", "pbkdf2:md5:1$a$00", "pbkdf2:sha256:0$a$00"} {
		if sandiCocok(h, "Kata") {
			t.Errorf("hash rusak %q diterima", h)
		}
	}
}

func TestAturanSandiBaru(t *testing.T) {
	for _, x := range []struct{ sandi, nama, pesan string }{{"Password123", "", "mudah ditebak"}, {"budisantoso", "BudiSantoso", "sama dengan nama"},
		{"aaaaaaaaaaab", "", "mudah ditebak"}, {strings.Repeat("Ab1-", 70), "", "maksimal"}, {"Ab1-xyz", "", "minimal"}, {"rahasia-Kantor-7", "budi", ""},
		{"ééééabcd", "", ""}} {
		if p := cekSandiBaru(x.sandi, x.sandi, x.nama); (x.pesan == "") != (p == "") || !strings.Contains(p, x.pesan) {
			t.Errorf("%q: %q", x.sandi, p)
		}
	}
	if cekSandiBaru("rahasia-Kantor-7", "rahasia-Kantor-8", "") == "" {
		t.Error("konfirmasi berbeda diterima")
	}
	for nama, sah := range map[string]bool{"budi": true, "budi.s_1": true, "é": true, "": false, "._": false, "a b": false, "a-b": false, "a<b": false,
		strings.Repeat("a", 65): false} {
		if namaPenggunaSah(nama) != sah {
			t.Errorf("nama pengguna %q", nama)
		}
	}
}

func TestPembatasMasuk(t *testing.T) {
	kini := time.Unix(1000, 0)
	p := buatPembatas()
	p.batasAkun, p.batasIP, p.jendela, p.kini = 3, 4, time.Minute, func() time.Time { return kini }
	for range 3 {
		p.catatGagal("budi", "1.1.1.1")
	}
	periksa := func(nama, ip string, harap int) {
		t.Helper()
		if s := p.sisaTunggu(nama, ip); s != harap {
			t.Errorf("%s %s: %d, seharusnya %d", nama, ip, s, harap)
		}
	}
	periksa("BUDI", "2.2.2.2", 60)
	periksa("ani", "1.1.1.1", 0)
	p.catatGagal("ani", "1.1.1.1")
	periksa("baru", "1.1.1.1", 60) // batas per alamat
	p.catatBerhasil("Budi")
	periksa("budi", "2.2.2.2", 0)
	periksa("budi", "1.1.1.1", 60) // berhasil masuk tidak menghapus hitungan alamatnya
	kini = kini.Add(59500 * time.Millisecond)
	periksa("baru", "1.1.1.1", 1)
	kini = kini.Add(time.Second)
	periksa("baru", "1.1.1.1", 0)
	if len(p.gagal) != 1 { // hanya "ani", yang belum ditanyakan lagi
		t.Errorf("catatan lama tidak dibuang: %v", p.gagal)
	}
}

func TestTujuanSetelahMasuk(t *testing.T) {
	for _, a := range []string{"/", "/liputan", "/pengaturan?tab=umum", "/liputan/5#hasil", "/%09/evil.com", "/.well-known/x"} {
		if !jalurLokalAman(a) {
			t.Errorf("%q seharusnya aman", a)
		}
	}
	for _, b := range []string{"//evil.com", "///evil.com", "/\\evil.com", "/\t/evil.com", "/\n/evil.com", "\\\\evil.com", "https://evil.com", "http:evil.com",
		"/.//evil.com", "/..//evil.com", "/./\tx", "", "evil.com", "/.", "/.."} {
		if jalurLokalAman(b) {
			t.Errorf("%q seharusnya ditolak", b)
		}
	}
	if a := alamatHeader("/a b\r\nSet-Cookie: x=1é"); strings.ContainsAny(a, "\r\n ") {
		t.Errorf("header bisa disisipi: %q", a)
	}
}

func TestAlamatKlien(t *testing.T) {
	for _, x := range []struct {
		proxy                    bool
		pengirim, cf, xff, harap string
	}{{false, "127.0.0.1:1", "203.0.113.9", "", "127.0.0.1"}, {true, "127.0.0.1:1", "203.0.113.9", "1.1.1.1", "203.0.113.9"},
		{true, "127.0.0.1:1", "", "1.1.1.1, 2.2.2.2", "2.2.2.2"}, {true, "127.0.0.1:1", "", "", "127.0.0.1"},
		{true, "198.51.100.1:1", "203.0.113.9", "1.1.1.1", "198.51.100.1"}} {
		r := httptest.NewRequest("POST", "/masuk", nil)
		r.RemoteAddr = x.pengirim
		r.Header.Set("CF-Connecting-IP", x.cf)
		r.Header.Set("X-Forwarded-For", x.xff)
		if a := (&gerbang{ket: keteranganPython{Proxy: x.proxy}}).alamatKlien(r); a != x.harap {
			t.Errorf("%+v: %s", x, a)
		}
	}
}

// Galat database harus menutup pintu, bukan membukanya.
func TestGalatDatabaseMenolak(t *testing.T) {
	db, _ := bukaData(filepath.Join(t.TempDir(), "tidak-ada.db"))
	if db != nil {
		t.Fatal("database yang tidak ada seharusnya tidak dibuat")
	}
	rusak, _ := sql.Open("sqlite", "file:"+filepath.ToSlash(filepath.Join(t.TempDir(), "kosong.db")))
	defer rusak.Close()
	g := &gerbang{data: &basisData{rusak}, penanda: penandaUji(1_800_000_000), pembatas: buatPembatas()}
	g.teruskan = http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		h, _ := r.Context().Value(kunciKiriman{}).(http.Header)
		if h.Get(headerTolak) != "500" || h.Get(headerPengguna) != "0" {
			t.Errorf("%s %s diteruskan tanpa penolakan: %v", r.Method, r.URL, h)
		}
	})
	for _, url := range []string{"/", "/alat", "/masuk", "/siapkan", "/liputan", "/static/tidak-ada.css"} {
		minta(g, "GET", url, "Cookie", "session="+cookieFlask)
	}
	minta(g, "POST", "/liputan/baru", "Cookie", "session="+cookieFlask)
}

func TestCookieHTTPS(t *testing.T) {
	p := buatPenanda("rahasia-contoh-hanya-untuk-uji-000", "__Host-session", time.Hour, true)
	for _, x := range []struct {
		ingat bool
		harap []string
	}{{false, []string{"__Host-session=", "; Secure", "; HttpOnly", "; SameSite=Lax", "; Path=/"}}, {true, []string{"; Secure", "; Expires="}}} {
		w := httptest.NewRecorder()
		p.simpan(w, &sesi{isi: map[string]any{"uid": int64(1), "_permanent": x.ingat}, berubah: true})
		c := w.Header().Get("Set-Cookie")
		for _, h := range x.harap {
			if !strings.Contains(c, h) {
				t.Errorf("%q tidak memuat %q", c, h)
			}
		}
		if !x.ingat && strings.Contains(c, "Expires") {
			t.Errorf("tanpa \"Ingat saya\" cookie harus hilang saat browser ditutup: %q", c)
		}
	}
	w := httptest.NewRecorder()
	p.simpan(w, &sesi{isi: map[string]any{}, berubah: true})
	if c := w.Header().Get("Set-Cookie"); !strings.Contains(c, "Max-Age=0") || !strings.Contains(c, "Secure") {
		t.Errorf("sesi kosong harus menghapus cookie: %q", c)
	}
}
