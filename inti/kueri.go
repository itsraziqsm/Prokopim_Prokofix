package main

import (
	"fmt"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"

	. "github.com/go-jet/jet/v2/sqlite"
	"golang.org/x/text/unicode/norm"
)

// Menguraikan teks yang dicari menjadi kata dan tanggal, lalu mencocokkannya. Padanan app/kueri.py: hasilnya harus SAMA
// (dijaga pembanding dan TestUrai), karena kolom cari di halaman alat (Python) memakai yang di sana.

const (
	minHurufCari = 2   // lebih pendek = dianggap kosong
	maksKataCari = 8   // kata setelahnya diabaikan
	maksTeksCari = 100 // sisa teks dipotong
)

var (
	singkatanBulan = map[string]int{"jan": 1, "feb": 2, "peb": 2, "mar": 3, "apr": 4, "mei": 5, "jun": 6, "jul": 7, "agu": 8, "agt": 8,
		"ags": 8, "agus": 8, "sep": 9, "sept": 9, "okt": 10, "nov": 11, "nop": 11, "des": 12}
	singkatanDicari = [][]string{{"jan"}, {"feb"}, {"mar"}, {"apr"}, {"mei"}, {"jun"}, {"jul"}, {"agu", "agt", "ags"}, {"sep", "sept"}, {"okt"}, {"nov"}, {"des"}}

	// \p{Nd} = angka dalam aksara apa pun, seperti \d di Python
	tanggalAngka = regexp.MustCompile(`^(\p{Nd}{1,2})([/.-])(\p{Nd}{1,2})([/.-])(\p{Nd}{4})`)
	tanggalHuruf = regexp.MustCompile(`^(\p{Nd}{1,2}) (` + polaNamaBulan() + `)\.? (\p{Nd}{4})`)
	bulanTahun   = regexp.MustCompile(`^(` + polaNamaBulan() + `)\.? (\p{Nd}{4})`)
	tandaTanggal = regexp.MustCompile("\x00[0-9]+\x00")
)

func polaNamaBulan() string { // yang panjang dulu: "agustus" sebelum "agu"
	n := []string{}
	for _, b := range namaBulan {
		n = append(n, strings.ToLower(b))
	}
	for s := range singkatanBulan {
		n = append(n, s)
	}
	slices.SortFunc(n, func(a, b string) int { return len(b) - len(a) })
	return strings.Join(n, "|")
}

func nomorBulan(nama string) int {
	for i, b := range namaBulan {
		if strings.EqualFold(b, nama) {
			return i + 1
		}
	}
	return singkatanBulan[nama]
}

type kataCari struct {
	varian []string // salah satu harus ada
	iso    string   // "2026-11-29" atau "2026-11": dicocokkan ke awal kolom tanggal; "" = kata biasa
}

type kueriCari struct {
	asli      string
	kata      []kataCari
	terpotong bool
}

func (k kueriCari) kosong() bool { return len(k.kata) == 0 }

func spasiPython(h rune) bool { return unicode.IsSpace(h) || h >= 0x1c && h <= 0x1f }

func hurufKata(h rune) bool { return h == '_' || unicode.IsLetter(h) || unicode.IsNumber(h) }

// hurufKecil per huruf, panjangnya tetap (agar letak sorotan tidak bergeser).
func hurufKecil(t string) string {
	return strings.Map(func(h rune) rune {
		if h == 'İ' { // huruf kecilnya dua huruf
			return h
		}
		return unicode.ToLower(h)
	}, t)
}

func rapikanSpasi(t string) string { return strings.Join(strings.FieldsFunc(t, spasiPython), " ") }

func rapikanCari(t string) string {
	return strings.TrimFunc(potong(rapikanSpasi(strings.ReplaceAll(norm.NFKC.String(t), "\x00", "")), maksTeksCari), spasiPython)
}

func varianTanggal(w time.Time) []string {
	h, b, t := w.Day(), int(w.Month()), w.Year()
	hasil := []string{}
	angka := func(pola string) {
		for _, p := range "/-." {
			hasil = append(hasil, fmt.Sprintf(pola, h, p, b, p, t))
		}
	}
	angka("%02d%c%02d%c%d")
	hari := []string{fmt.Sprint(h)}
	if h < 10 || b < 10 {
		angka("%d%c%d%c%d")
	}
	if h < 10 {
		hari = append(hari, fmt.Sprintf("%02d", h))
	}
	for _, x := range hari {
		hasil = append(hasil, fmt.Sprintf("%s %s %d", x, strings.ToLower(namaBulan[b-1]), t))
		for _, s := range singkatanDicari[b-1] {
			hasil = append(hasil, fmt.Sprintf("%s %s %d", x, s, t), fmt.Sprintf("%s %s. %d", x, s, t))
		}
	}
	return unik(hasil)
}

func varianBulan(b, t int) []string {
	hasil := []string{fmt.Sprintf("%s %d", strings.ToLower(namaBulan[b-1]), t)}
	for _, s := range singkatanDicari[b-1] {
		hasil = append(hasil, fmt.Sprintf("%s %d", s, t), fmt.Sprintf("%s. %d", s, t))
	}
	for _, p := range "/-." {
		hasil = append(hasil, fmt.Sprintf("%c%02d%c%d", p, b, p, t))
	}
	return unik(hasil)
}

func unik(a []string) []string {
	h := []string{}
	for _, x := range a {
		if !slices.Contains(h, x) {
			h = append(h, x)
		}
	}
	return h
}

func angkaTeks(t string) int {
	n := 0
	for _, h := range t {
		nilai := 0
		for unicode.Is(unicode.Nd, h-1) { // tiap aksara punya sepuluh angka berurutan mulai dari nol
			h--
			nilai++
		}
		n = n*10 + nilai%10
	}
	return n
}

func kataTanggal(h, b, t int) (kataCari, bool) {
	w := time.Date(t, time.Month(b), h, 0, 0, 0, 0, time.UTC)
	if t < 1 || w.Day() != h || int(w.Month()) != b {
		return kataCari{}, false
	}
	return kataCari{varianTanggal(w), w.Format(time.DateOnly)}, true
}

// gantiTanggal mengganti setiap tanggal yang cocok dengan " \x00<nomor>\x00 " dan menitipkannya di *hasil. Tanggal tidak boleh
// diawali huruf yang ditolak terlarang, dan tidak boleh diikuti angka (mis. tahun lima angka).
func gantiTanggal(t string, pola *regexp.Regexp, terlarang func(rune) bool, hasil *[]kataCari, buat func(c []string) (kataCari, bool)) string {
	var b strings.Builder
	sebelum := ' '
	for len(t) > 0 {
		if c := pola.FindStringSubmatch(t); c != nil && !terlarang(sebelum) {
			n := len(c[0])
			if h, _ := utf8.DecodeRuneInString(t[n:]); !unicode.Is(unicode.Nd, h) {
				if x, ada := buat(c); ada {
					fmt.Fprintf(&b, " \x00%d\x00 ", len(*hasil))
					*hasil = append(*hasil, x)
				} else {
					b.WriteString(c[0])
				}
				sebelum, _ = utf8.DecodeLastRuneInString(c[0])
				t = t[n:]
				continue
			}
		}
		h, n := utf8.DecodeRuneInString(t)
		b.WriteString(t[:n])
		t, sebelum = t[n:], h
	}
	return b.String()
}

func uraiCari(teks string) kueriCari {
	k := kueriCari{asli: rapikanCari(teks)}
	sudah := map[string]bool{}
	tambah := func(x kataCari) {
		kunci := x.iso
		if kunci == "" {
			kunci = x.varian[0]
		}
		if !sudah[kunci] {
			sudah[kunci] = true
			k.kata = append(k.kata, x)
		}
	}
	tanggal := []kataCari{}
	bukanAngka := func(h rune) bool { return unicode.Is(unicode.Nd, h) }
	bukanHuruf := func(h rune) bool { return h != '_' && hurufKata(h) }
	t := gantiTanggal(hurufKecil(k.asli), tanggalAngka, bukanAngka, &tanggal, func(c []string) (kataCari, bool) {
		if c[2] != c[4] {
			return kataCari{}, false
		}
		return kataTanggal(angkaTeks(c[1]), angkaTeks(c[3]), angkaTeks(c[5]))
	})
	t = gantiTanggal(t, tanggalHuruf, bukanHuruf, &tanggal, func(c []string) (kataCari, bool) {
		return kataTanggal(angkaTeks(c[1]), nomorBulan(c[2]), angkaTeks(c[3]))
	})
	t = gantiTanggal(t, bulanTahun, bukanHuruf, &tanggal, func(c []string) (kataCari, bool) {
		b, th := nomorBulan(c[1]), angkaTeks(c[2])
		return kataCari{varianBulan(b, th), fmt.Sprintf("%04d-%02d", th, b)}, true
	})
	biasa := func(t string) {
		for _, x := range strings.FieldsFunc(t, func(h rune) bool { return !hurufKata(h) && h != '%' }) { // "%" dan "_" dicari apa adanya
			tambah(kataCari{varian: []string{x}})
		}
	}
	awal := 0
	for _, r := range tandaTanggal.FindAllStringIndex(t, -1) {
		biasa(t[awal:r[0]])
		n, _ := strconv.Atoi(t[r[0]+1 : r[1]-1])
		tambah(tanggal[n]) // nomornya pasti ada: \x00 dari pengguna sudah dibuang rapikanCari
		awal = r[1]
	}
	biasa(t[awal:])
	if k.terpotong = len(k.kata) > maksKataCari; k.terpotong {
		k.kata = k.kata[:maksKataCari]
	}
	jumlah := 0
	for _, x := range k.kata {
		jumlah += len([]rune(x.varian[0]))
	}
	if jumlah < minHurufCari {
		k.kata = nil
	}
	return k
}

// ---------- Pencocokan di database ----------

// seperti = kolom LIKE pola, dengan "%" dan "_" dari pengguna dianggap huruf biasa. Tidak membedakan huruf besar/kecil.
func seperti(kolom StringExpression, sebelum, isi, sesudah string) BoolExpression {
	isi = strings.NewReplacer(`\`, `\\`, "%", `\%`, "_", `\_`).Replace(isi)
	return BoolExp(Func("like", String(sebelum+isi+sesudah), kolom, String(`\`)))
}

func atau(a []BoolExpression) BoolExpression {
	h := a[0]
	for _, x := range a[1:] {
		h = h.OR(x)
	}
	return h
}

func (x kataCari) ada(kolom StringExpression) []BoolExpression {
	h := []BoolExpression{}
	for _, v := range x.varian {
		h = append(h, seperti(kolom, "%", v, "%"))
	}
	return h
}

// syarat: semua kata ada di kolom teks; tanggal boleh juga cocok di kolom tanggal.
func (k kueriCari) syarat(kolom StringExpression, tanggal ...StringExpression) BoolExpression {
	hasil := Bool(true)
	for _, x := range k.kata {
		a := x.ada(kolom)
		if x.iso != "" {
			for _, t := range tanggal {
				a = append(a, seperti(t, "", x.iso, "%"))
			}
		}
		hasil = hasil.AND(atau(a))
	}
	return hasil
}

// skor = jumlah kata yang ada di judul (yang lebih tinggi tampil dulu).
func (k kueriCari) skor(judul StringExpression) IntegerExpression {
	hasil := Int(0)
	for _, x := range k.kata {
		hasil = hasil.ADD(IntExp(CASE().WHEN(atau(x.ada(judul))).THEN(Int(1)).ELSE(Int(0))))
	}
	return hasil
}

// ---------- Cuplikan ----------

func (k kueriCari) jumlahCocok(teks string) int {
	t, n := hurufKecil(teks), 0
	for _, x := range k.kata {
		if slices.ContainsFunc(x.varian, func(v string) bool { return strings.Contains(t, v) }) || x.iso != "" && strings.Contains(t, x.iso) {
			n++
		}
	}
	return n
}

func (k kueriCari) rentang(teks []rune) [][2]int {
	kecil := []rune(hurufKecil(string(teks)))
	r := [][2]int{}
	for _, x := range k.kata {
		v := x.varian
		if x.iso != "" {
			v = append(slices.Clone(v), x.iso)
		}
		for _, s := range v {
			c := []rune(s)
			for i := 0; i+len(c) <= len(kecil); i++ {
				if slices.Equal(kecil[i:i+len(c)], c) {
					r = append(r, [2]int{i, i + len(c)})
				}
			}
		}
	}
	slices.SortFunc(r, func(a, b [2]int) int {
		if a[0] != b[0] {
			return a[0] - b[0]
		}
		return a[1] - b[1]
	})
	h := [][2]int{}
	for _, x := range r {
		if n := len(h); n > 0 && x[0] <= h[n-1][1] {
			h[n-1][1] = max(h[n-1][1], x[1])
		} else {
			h = append(h, x)
		}
	}
	return h
}

// segmen memotong teks menjadi [{t: teks, m: cocok?}]. panjang 0 = seluruh teks; selain itu satu potongan di sekitar kata pertama.
func (k kueriCari) segmen(teks string, panjang int) []any {
	t := []rune(rapikanSpasi(teks))
	r := k.rentang(t)
	awal, akhir := 0, len(t)
	if panjang > 0 && len(t) > panjang {
		pusat := 0
		if len(r) > 0 {
			pusat = r[0][0]
		}
		if awal = max(0, min(pusat-panjang/4, len(t)-panjang)); awal > 0 { // mulai di awal kata
			for i := awal; i >= 0 && awal-i < 15; i-- {
				if t[i] == ' ' {
					awal = i + 1
					break
				}
			}
		}
		akhir = min(len(t), awal+panjang)
	}
	hasil := []any{}
	tambah := func(t string, m bool) { hasil = append(hasil, map[string]any{"t": t, "m": m}) }
	if awal > 0 {
		tambah("…", false)
	}
	posisi := awal
	for _, x := range r {
		a, b := max(x[0], awal), min(x[1], akhir)
		if a >= b {
			continue
		}
		if a > posisi {
			tambah(string(t[posisi:a]), false)
		}
		tambah(string(t[a:b]), true)
		posisi = b
	}
	if posisi < akhir {
		tambah(string(t[posisi:akhir]), false)
	}
	if akhir < len(t) {
		tambah("…", false)
	}
	return hasil
}
