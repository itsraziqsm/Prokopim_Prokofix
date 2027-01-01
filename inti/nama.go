package main

import (
	"regexp"
	"slices"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"

	"golang.org/x/text/cases"
	"golang.org/x/text/language"
)

// Merapikan dan mencocokkan nama. namaRapi, normalNama, dan rapikanTugas juga ada di Python (app/nama.py, arsip_liputan/tokoh.py,
// buat_spt/pengaturan.py) karena dipakai saat dokumen dibuat dan Excel diimpor: hasilnya harus SAMA (dijaga test_fungsi_sama_dengan_python).
// Daftar gelar dan singkatan tidak ditulis di sini: dikirim Python (katalog).

func hurufBesar(t string) string     { return cases.Upper(language.Und).String(t) }
func hurufRendah(t string) string    { return cases.Lower(language.Und).String(t) }
func tanpaBedaHuruf(t string) string { return cases.Fold().String(t) } // = str.casefold()

// rapikan: spasi ganda dan tepi dibuang, lalu dipotong.
func rapikan(t string, maks int) string { return potong(rapikanSpasi(t), maks) }

// rapikanJabatan: teks beberapa baris (jabatan penandatangan), paling banyak 6 baris dan 500 karakter.
func rapikanJabatan(t string) string {
	h := []string{}
	for _, b := range strings.Split(strings.ReplaceAll(t, "\r", ""), "\n") {
		if b = rapikan(b, 200); b != "" && len(h) < 6 {
			h = append(h, b)
		}
	}
	return potong(strings.Join(h, "\n"), 500)
}

// rapikanTugas: satu tugas per baris; yang kosong dan kembar dibuang.
func rapikanTugas(t string) string {
	h, ada := []string{}, map[string]bool{}
	for _, b := range strings.Split(strings.ReplaceAll(t, "\r", ""), "\n") {
		if b = rapikan(b, uraianMaks); b != "" && !ada[tanpaBedaHuruf(b)] && len(h) < tugasMaks {
			ada[tanpaBedaHuruf(b)] = true
			h = append(h, b)
		}
	}
	return strings.Join(h, "\n")
}

// normalNama = bentuk pembanding: huruf kecil, tanpa spasi dan titik ("Pj. Wali" = "pj wali").
func normalNama(t string) string {
	return hurufRendah(strings.Map(func(h rune) rune {
		if h == '.' || spasiPython(h) {
			return -1
		}
		return h
	}, t))
}

// jarakEdit = jarak Levenshtein: sisip, hapus, atau ganti satu huruf = 1.
func jarakEdit(a, b []rune) int {
	sebelum := make([]int, len(b)+1)
	for j := range sebelum {
		sebelum[j] = j
	}
	for i, ha := range a {
		kini := []int{i + 1}
		for j, hb := range b {
			ganti := sebelum[j]
			if ha != hb {
				ganti++
			}
			kini = append(kini, min(sebelum[j+1]+1, kini[j]+1, ganti))
		}
		sebelum = kini
	}
	return sebelum[len(b)]
}

// mirip mengembalikan letak nama yang kemungkinan salah ketik dari nama ini (selisih maks. 2 huruf, nama pendek 1), atau -1.
func mirip(nama string, daftar []string) int {
	n := []rune(normalNama(nama))
	terbaik, terdekat := -1, 3
	if len(n) < 3 {
		return -1
	}
	for i, d := range daftar {
		m := []rune(normalNama(d))
		if slices.Equal(m, n) || max(len(m)-len(n), len(n)-len(m)) >= terdekat {
			continue
		}
		batas := 2
		if min(len(n), len(m)) < 6 {
			batas = 1
		}
		if j := jarakEdit(n, m); j <= batas && j < terdekat {
			terbaik, terdekat = i, j
		}
	}
	return terbaik
}

// Sifat "Uppercase"/"Lowercase" Unicode, seperti str.isupper()/islower(): lebih luas dari huruf berkategori Lu/Ll.
func sifatBesar(h rune) bool { return unicode.IsUpper(h) || unicode.Is(unicode.Other_Uppercase, h) }
func sifatKecil(h rune) bool { return unicode.IsLower(h) || unicode.Is(unicode.Other_Lowercase, h) }

func semuaBesar(t string) bool {
	return strings.IndexFunc(t, sifatBesar) >= 0 && strings.IndexFunc(t, func(h rune) bool { return sifatKecil(h) || unicode.IsTitle(h) }) < 0
}

func semuaKecil(t string) bool {
	return strings.IndexFunc(t, sifatKecil) >= 0 && strings.IndexFunc(t, func(h rune) bool { return sifatBesar(h) || unicode.IsTitle(h) }) < 0
}

var tandaNama = strings.NewReplacer(".", "", " ", "")

func (k *katalog) kapitalKata(kata string) string {
	kecil := hurufRendah(kata)
	if slices.Contains(k.KataKecil, kecil) {
		return kecil
	}
	inti := strings.Trim(kata, ".,()")
	if besar := hurufBesar(inti); slices.Contains(k.Singkatan, besar) {
		return strings.ReplaceAll(kata, inti, besar)
	}
	var b strings.Builder
	awal := true
	for _, h := range kecil {
		if !unicode.IsLetter(h) {
			awal = h == '.' || h == '-' // setelah titik/tanda hubung huruf besar lagi; apostrof tidak
			b.WriteRune(h)
			continue
		}
		if awal {
			b.WriteString(hurufBesar(string(h)))
		} else {
			b.WriteRune(h)
		}
		awal = false
	}
	return b.String()
}

// namaRapi membakukan nama yang diketik SELURUHNYA huruf besar (atau kecil) beserta gelarnya; nama campuran dianggap sengaja.
// Yang dinilai hanya bagian sebelum koma pertama.
func (k *katalog) namaRapi(nama string) string {
	nama = rapikanSpasi(nama)
	bagian := strings.Split(nama, ",")
	for i := range bagian {
		bagian[i] = strings.TrimFunc(bagian[i], spasiPython)
	}
	huruf := strings.Map(func(h rune) rune {
		if h == '_' || !hurufKata(h) || unicode.Is(unicode.Nd, h) {
			return -1
		}
		return h
	}, bagian[0])
	if !semuaBesar(huruf) && !semuaKecil(huruf) {
		return nama
	}
	depan := []string{}
	for _, kata := range strings.Split(bagian[0], " ") {
		kunci := hurufBesar(strings.ReplaceAll(kata, ".", ""))
		if g, ada := k.Gelar[kunci]; ada && strings.HasSuffix(kata, ".") && utf8.RuneCountInString(kunci) > 1 {
			depan = append(depan, g)
		} else {
			depan = append(depan, k.kapitalKata(kata))
		}
	}
	h := []string{strings.Join(depan, " ")}
	for _, g := range bagian[1:] {
		if g == "" {
			continue
		}
		baku, ada := k.Gelar[hurufBesar(tandaNama.Replace(g))]
		switch {
		case ada:
			h = append(h, baku)
		case strings.IndexFunc(g, sifatBesar) >= 0:
			h = append(h, g)
		default:
			h = append(h, hurufBesar(g))
		}
	}
	return strings.Join(h, ", ")
}

func (k *katalog) rapikanNama(t string, maks int) string { return k.namaRapi(rapikan(t, maks)) }

// ---------- Cari berita: sumber pencarian (dibaca app.js lewat arsip_liputan/cari_berita.py) ----------

var (
	awalSitus   = regexp.MustCompile(`(?i)^https?://`)
	dalamKurung = regexp.MustCompile(`\{([^{}]*)\}`)
	profilIg    = regexp.MustCompile(`(?i)^(?:https?://)?(?:www\.|m\.)?instagram\.com/+([^/?#\s\v\x1c-\x1f\x{85}\p{Z}]+)`)
	namaAkunIg  = regexp.MustCompile(`^[A-Za-z0-9._]{1,30}$`)
)

// periksaSumber: pesan galat nama sumber, atau kosong.
func periksaSumber(nama string) string {
	switch n := utf8.RuneCountInString(rapikanSpasi(nama)); {
	case n == 0:
		return "Isi nama sumber."
	case n > namaSumberMaks:
		return "Nama sumber maksimal " + strconv.Itoa(namaSumberMaks) + " karakter."
	}
	return ""
}

// periksaTemplat mengembalikan templat URL yang sudah dirapikan, atau pesan galatnya.
func (k *katalog) periksaTemplat(t string) (string, string) {
	t = strings.TrimFunc(t, spasiPython)
	if t == "" {
		return "", "Isi templat URL."
	}
	if utf8.RuneCountInString(t) > templatMaks {
		return "", "Templat URL maksimal " + strconv.Itoa(templatMaks) + " karakter."
	}
	awal := awalSitus.FindString(t)
	if h, _ := utf8.DecodeRuneInString(t[len(awal):]); awal == "" || len(awal) == len(t) || spasiPython(h) || strings.ContainsRune("/?#{}", h) {
		return "", "Templat URL harus diawali http:// atau https:// lalu nama situs."
	}
	if strings.IndexFunc(t, spasiPython) >= 0 {
		return "", "Templat URL tidak boleh berisi spasi. Gunakan + atau %20."
	}
	for _, c := range dalamKurung.FindAllStringSubmatch(t, -1) {
		if !slices.Contains(k.Penanda, c[1]) {
			return "", "Penanda {" + c[1] + "} tidak dikenal."
		}
	}
	if strings.ContainsAny(dalamKurung.ReplaceAllString(t, ""), "{}") {
		return "", "Kurung kurawal { } hanya untuk penanda."
	}
	return t, ""
}

// normalkanAkunIg: "@akun" atau tautan profil menjadi nama akunnya saja. Kosong = akun dihapus.
func normalkanAkunIg(t string) (string, string) {
	t = strings.TrimFunc(t, spasiPython)
	if t == "" {
		return "", ""
	}
	if c := profilIg.FindStringSubmatch(t); c != nil {
		t = c[1]
	}
	t = strings.Trim(strings.TrimLeft(strings.TrimFunc(t, spasiPython), "@"), "/")
	if !namaAkunIg.MatchString(t) {
		return "", "Akun Instagram hanya berisi huruf, angka, titik, dan garis bawah (maks. 30), mis. @akun atau tautan profilnya."
	}
	return strings.ToLower(t), ""
}

func normalkanPenanda(t string) (string, string) {
	t = rapikanSpasi(t)
	if utf8.RuneCountInString(t) > penandaMaks {
		return "", "Kata penanda maksimal " + strconv.Itoa(penandaMaks) + " karakter."
	}
	if strings.ContainsAny(t, "{}") {
		return "", "Kata penanda tidak boleh berisi kurung kurawal."
	}
	return t, ""
}
