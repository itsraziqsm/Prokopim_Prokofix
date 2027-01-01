package main

import (
	"regexp"
	"strings"
	"unicode/utf8"
)

// Isi jawaban Materi Podcast tanpa tanda formatnya (**tebal**, "1. ", tabel), untuk cuplikan Cari. Padanan teks_polos() di
// app/modul/data_podcast/materi/pengurai.py; susunan daftar tidak perlu dihitung karena yang dipakai hanya teksnya.

const spasi = `[\s\v\x1c-\x1f\x{85}\p{Z}]` // \s milik Python

var (
	spasiGanda    = regexp.MustCompile(`[ \t\x{a0}\x{2000}-\x{200a}\x{202f}\x{205f}\x{3000}]+`)
	butirBernomor = regexp.MustCompile(`(?s)^\p{Nd}{1,4}[.)]` + spasi + `+(.*)$`)
	butirPoin     = regexp.MustCompile(`(?s)^[-•]` + spasi + `+(.*)$`)
	pemisahTabel  = regexp.MustCompile(`^\|?` + spasi + `*:?-+:?` + spasi + `*(\|` + spasi + `*:?-+:?` + spasi + `*)*\|?$`)
)

func rapikanBaris(t string) string {
	return strings.TrimFunc(spasiGanda.ReplaceAllString(t, " "), spasiPython)
}

func jawabanPolos(teks string) string {
	hasil := []string{}
	tambah := func(t string) {
		if t = tanpaTanda(t); t != "" {
			hasil = append(hasil, t)
		}
	}
	for _, baris := range strings.Split(strings.NewReplacer("\r\n", "\n", "\r", "\n").Replace(teks), "\n") {
		if rapikanBaris(baris) == "" {
			continue
		}
		isi := strings.Trim(baris, " \t\u00a0\u202f")
		if strings.HasPrefix(isi, "|") {
			utuh := strings.TrimFunc(isi, spasiPython)
			if pemisahTabel.MatchString(utuh) && strings.Contains(isi, "-") {
				continue // garis di bawah judul tabel
			}
			utuh = strings.TrimPrefix(strings.ReplaceAll(utuh, `\|`, "\x00"), "|")
			for _, sel := range strings.Split(strings.TrimSuffix(utuh, "|"), "|") {
				tambah(strings.ReplaceAll(sel, "\x00", "|"))
			}
		} else if c := butirBernomor.FindStringSubmatch(isi); c != nil {
			tambah(c[1])
		} else if c := butirPoin.FindStringSubmatch(isi); c != nil {
			tambah(c[1])
		} else {
			tambah(isi)
		}
	}
	return strings.Join(hasil, "\n")
}

func tanpaTanda(teks string) string {
	teks = rapikanBaris(teks)
	var b strings.Builder
	for teks != "" {
		i, isi, sisa := cariTebal(teks)
		if i < 0 {
			b.WriteString(tanpaMiring(teks))
			break
		}
		b.WriteString(tanpaMiring(teks[:i]) + tanpaMiring(isi))
		teks = sisa
	}
	return b.String()
}

func hurufAwal(t string) rune  { h, _ := utf8.DecodeRuneInString(t); return h }
func hurufAkhir(t string) rune { h, _ := utf8.DecodeLastRuneInString(t); return h }

// cariTebal mencari "**isi**" pertama: isi tidak kosong dan tidak diawali atau diakhiri spasi. -1 = tidak ada.
func cariTebal(t string) (int, string, string) {
	for i := 0; i+4 < len(t); i++ {
		if t[i:i+2] != "**" || spasiPython(hurufAwal(t[i+2:])) {
			continue
		}
		for j := i + 2 + utf8.RuneLen(hurufAwal(t[i+2:])); j+2 <= len(t); j++ {
			if t[j:j+2] == "**" && !spasiPython(hurufAkhir(t[:j])) {
				return i, t[i+2 : j], t[j+2:]
			}
		}
	}
	return -1, "", ""
}

// tanpaMiring membuang tanda "*isi*"; bintang yang menempel pada huruf (2*3*4) atau tidak berpasangan dibiarkan.
func tanpaMiring(t string) string {
	var b strings.Builder
	nempel := func(h rune) bool { return h == '*' || h != utf8.RuneError && hurufKata(h) }
	mulai := 0
luar:
	for i := 0; i+2 < len(t); i++ {
		if t[i] != '*' || i > 0 && nempel(hurufAkhir(t[:i])) || t[i+1] == '*' || spasiPython(hurufAwal(t[i+1:])) {
			continue
		}
		for j := i + 2; j < len(t); j++ {
			sebelum := hurufAkhir(t[:j])
			if t[j] == '*' && sebelum != '*' && !spasiPython(sebelum) && (j+1 == len(t) || !nempel(hurufAwal(t[j+1:]))) {
				b.WriteString(t[mulai:i] + t[i+1:j])
				mulai, i = j+1, j
				continue luar
			}
		}
	}
	return b.String() + t[mulai:]
}
