package main

import (
	"crypto/pbkdf2"
	"crypto/rand"
	"crypto/sha256"
	"crypto/sha512"
	"crypto/subtle"
	"encoding/hex"
	"fmt"
	"hash"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode"
	"unicode/utf8"

	"golang.org/x/crypto/scrypt"
)

// Hash kata sandi memakai format werkzeug ("scrypt:32768:8:1$garam$hex") agar akun yang ada tetap berlaku dan
// python run.py / reset-sandi tetap bisa membacanya.

const (
	sandiMin  = 8
	sandiMaks = 256 // hash teks sangat panjang memakan CPU
)

// Sama dengan SANDI_UMUM di app/auth.py (dijaga uji tests/test_inti.py).
var sandiUmum = map[string]bool{
	"12345678": true, "123456789": true, "1234567890": true, "password": true, "password1": true, "password123": true,
	"qwertyuiop": true, "qwerty123": true, "11111111": true, "00000000": true, "87654321": true, "iloveyou": true,
	"admin123": true, "administrator": true, "katasandi": true, "bismillah": true, "indonesia": true, "sayangku": true,
	"abcd1234": true, "1q2w3e4r": true, "passw0rd": true, "welcome1": true, "superapp": true, "prokopim": true, "prokofix": true,
}

// Satu pemeriksaan scrypt memakai ±32 MB dan ±0,1 detik CPU. Tanpa batas ini, ratusan kiriman masuk serentak bisa
// menghabiskan memori komputer.
var giliranHash = make(chan struct{}, 4)

func hashSandi(sandi string) string {
	const huruf = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
	garam := make([]byte, 0, 16)
	for b := make([]byte, 1); len(garam) < 16; {
		if rand.Read(b); int(b[0]) < 256-256%len(huruf) { // sisa bagi dibuang agar semua huruf sama mungkinnya
			garam = append(garam, huruf[int(b[0])%len(huruf)])
		}
	}
	h, err := scrypt.Key([]byte(sandi), garam, 32768, 8, 1, 64)
	if err != nil {
		panic(err) // hanya bila angkanya salah
	}
	return fmt.Sprintf("scrypt:32768:8:1$%s$%x", garam, h)
}

func sandiCocok(simpanan, sandi string) bool {
	bagian := strings.SplitN(simpanan, "$", 3)
	if len(bagian) != 3 {
		return false
	}
	cara, garam := strings.Split(bagian[0], ":"), []byte(bagian[1])
	harap, err := hex.DecodeString(bagian[2])
	if err != nil || len(harap) == 0 {
		return false
	}
	var h []byte
	switch {
	case cara[0] == "scrypt" && (len(cara) == 1 || len(cara) == 4):
		n, r, p := 32768, 8, 1
		if len(cara) == 4 {
			n, _ = strconv.Atoi(cara[1])
			r, _ = strconv.Atoi(cara[2])
			p, _ = strconv.Atoi(cara[3])
		}
		h, err = scrypt.Key([]byte(sandi), garam, n, r, p, 64)
	case cara[0] == "pbkdf2" && len(cara) == 3: // akun yang dibuat werkzeug versi lama
		putaran, _ := strconv.Atoi(cara[2])
		sidik := map[string]func() hash.Hash{"sha256": sha256.New, "sha512": sha512.New}[cara[1]]
		if sidik == nil || putaran < 1 {
			return false
		}
		h, err = pbkdf2.Key(sidik, sandi, garam, putaran, sidik().Size())
	default:
		return false
	}
	return err == nil && subtle.ConstantTimeCompare(h, harap) == 1
}

// hashTiruan dipakai bila nama pengguna tidak ada, agar lama jawaban tidak membocorkan nama mana yang terdaftar.
var hashTiruan = sync.OnceValue(func() string { return hashSandi(acak(16)) })

// cekSandiBaru = cek_sandi_baru() di app/auth.py. Hasil kosong = boleh dipakai.
func cekSandiBaru(sandi, konfirmasi, namaPengguna string) string {
	berbeda := map[rune]bool{}
	for _, h := range sandi {
		berbeda[h] = true
	}
	kecil := strings.ToLower(sandi)
	switch n := utf8.RuneCountInString(sandi); {
	case n < sandiMin:
		return fmt.Sprintf("Kata sandi minimal %d karakter.", sandiMin)
	case n > sandiMaks:
		return fmt.Sprintf("Kata sandi maksimal %d karakter.", sandiMaks)
	case sandiUmum[kecil] || len(berbeda) < 3:
		return "Kata sandi terlalu mudah ditebak. Gunakan gabungan kata, angka, atau simbol lain."
	case namaPengguna != "" && kecil == strings.ToLower(namaPengguna):
		return "Kata sandi tidak boleh sama dengan nama pengguna."
	case sandi != konfirmasi:
		return "Konfirmasi kata sandi tidak sama."
	}
	return ""
}

// namaPenggunaSah: huruf, angka, titik, atau garis bawah; maks. 64 karakter.
func namaPenggunaSah(nama string) bool {
	isi := strings.NewReplacer(".", "", "_", "").Replace(nama)
	return isi != "" && utf8.RuneCountInString(nama) <= 64 &&
		strings.IndexFunc(isi, func(h rune) bool { return !unicode.IsLetter(h) && !unicode.IsNumber(h) }) < 0
}

// pembatasMasuk menahan tebak-tebakan kata sandi: terlalu banyak gagal untuk satu nama pengguna ATAU dari satu alamat.
// Disimpan di memori, jadi kembali nol saat aplikasi dimulai ulang. Angkanya sama dengan app/keamanan.py.
type pembatasMasuk struct {
	batasAkun, batasIP int
	jendela            time.Duration
	kini               func() time.Time

	mu    sync.Mutex
	gagal map[[2]string][]time.Time // {"akun"|"ip", kunci} -> waktu gagal
}

func buatPembatas() *pembatasMasuk {
	return &pembatasMasuk{batasAkun: 5, batasIP: 20, jendela: 15 * time.Minute, kini: time.Now, gagal: map[[2]string][]time.Time{}}
}

func (p *pembatasMasuk) bersihkan(k [2]string) []time.Time {
	sisa := p.gagal[k]
	for len(sisa) > 0 && p.kini().Sub(sisa[0]) >= p.jendela {
		sisa = sisa[1:]
	}
	if len(sisa) == 0 {
		delete(p.gagal, k)
	} else {
		p.gagal[k] = sisa
	}
	return sisa
}

// sisaTunggu = detik sampai boleh mencoba lagi (0 = boleh sekarang).
func (p *pembatasMasuk) sisaTunggu(nama, ip string) int {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.tunggu(nama, ip)
}

func (p *pembatasMasuk) tunggu(nama, ip string) int {
	var tunggu time.Duration
	for _, x := range []struct {
		k     [2]string
		batas int
	}{{[2]string{"akun", strings.ToLower(nama)}, p.batasAkun}, {[2]string{"ip", ip}, p.batasIP}} {
		if d := p.bersihkan(x.k); len(d) >= x.batas {
			tunggu = max(tunggu, p.jendela-p.kini().Sub(d[len(d)-x.batas]))
		}
	}
	return int((tunggu + time.Second - 1) / time.Second)
}

// mulai memakai satu jatah percobaan SEBELUM sandinya diperiksa, agar kiriman serentak tidak melampaui batas. false = jatah habis.
// Jatahnya dikembalikan oleh berhasil bila sandinya ternyata benar.
func (p *pembatasMasuk) mulai(nama, ip string) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.tunggu(nama, ip) > 0 {
		return false
	}
	if len(p.gagal) > 10_000 { // penyerang yang terus berganti nama tidak boleh memenuhi memori
		for k := range p.gagal {
			p.bersihkan(k)
		}
	}
	for _, k := range [][2]string{{"akun", strings.ToLower(nama)}, {"ip", ip}} {
		p.gagal[k] = append(p.bersihkan(k), p.kini())
	}
	return true
}

func (p *pembatasMasuk) berhasil(nama, ip string) {
	p.mu.Lock()
	defer p.mu.Unlock()
	delete(p.gagal, [2]string{"akun", strings.ToLower(nama)})
	k := [2]string{"ip", ip}
	if d := p.gagal[k]; len(d) > 1 {
		p.gagal[k] = d[:len(d)-1]
	} else {
		delete(p.gagal, k)
	}
}
