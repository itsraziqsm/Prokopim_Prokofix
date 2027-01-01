package main

import (
	"strings"
	"testing"
)

func katalogUji() *katalog {
	return &katalog{Penanda: []string{"kata_kunci", "tokoh", "kegiatan", "judul", "tanggal_dmy", "tanggal", "tanggal_iso", "penanda", "akun_ig"}}
}

func TestTemplatURL(t *testing.T) {
	k := katalogUji()
	for _, s := range []string{"https://www.instagram.com/{akun_ig}/", "https://www.google.com/search?udm=50&q={kata_kunci}+{tanggal}+{penanda}",
		"http://berita.go.id/cari?q={kata_kunci}&t={tanggal_iso}", "https://a.id/{tokoh}/{kegiatan}/{judul}/{tanggal}", "  https://a.id/?q={kata_kunci}  "} {
		if h, galat := k.periksaTemplat(s); galat != "" || h != strings.TrimSpace(s) {
			t.Errorf("%q ditolak: %q", s, galat)
		}
	}
	for s, pesan := range map[string]string{
		"":                                          "Isi templat",
		"ftp://a.id/{kata_kunci}":                   "http",
		"javascript:alert(1)//{kata_kunci}":         "http",
		"www.google.com/search?q={kata_kunci}":      "http",
		"https://{akun_ig}.com/":                    "nama situs", // nama situs wajib tertulis, bukan penanda
		"https:///jalur":                            "nama situs",
		"https://a.id/cari?q={kata_kunci} x":        "spasi",
		"https://a.id/?q={kata_kunci}&x={lain}":     "{lain} tidak dikenal",
		"https://a.id/?q={KATA_KUNCI}":              "tidak dikenal",
		"https://a.id/?q={kata_kunci}&{tbs}":        "{tbs} tidak dikenal", // penanda versi pertama
		"https://a.id/?q={kata_kunci":               "Kurung kurawal",
		"https://a.id/?q=kata_kunci}":               "Kurung kurawal",
		"https://a.id/" + strings.Repeat("x", 1000): "maksimal",
	} {
		if _, galat := k.periksaTemplat(s); !strings.Contains(galat, pesan) {
			t.Errorf("%.60q: %q, seharusnya memuat %q", s, galat, pesan)
		}
	}
}

func TestAkunDanPenandaSumber(t *testing.T) {
	for _, s := range []string{"@ProkopimMedan", "prokopimmedan", "  @prokopimmedan  ", "https://www.instagram.com/prokopimmedan/",
		"https://www.instagram.com/prokopimmedan/?hl=id", "instagram.com/prokopimmedan", "http://m.instagram.com/prokopimmedan#x",
		"https://instagram.com//prokopimmedan/reels/"} {
		if h, galat := normalkanAkunIg(s); h != "prokopimmedan" || galat != "" {
			t.Errorf("%q: %q %q", s, h, galat)
		}
	}
	for s, harap := range map[string]string{"pemko.medan_1": "pemko.medan_1", "": "", "   ": ""} {
		if h, galat := normalkanAkunIg(s); h != harap || galat != "" {
			t.Errorf("%q: %q %q", s, h, galat)
		}
	}
	for _, s := range []string{"akun dengan spasi", "akun/lain", "https://facebook.com/akun", strings.Repeat("a", 31), "@", "akun<script>"} {
		if _, galat := normalkanAkunIg(s); galat == "" {
			t.Errorf("%q diterima", s)
		}
	}
	if h, galat := normalkanPenanda("  prokopim   medan "); h != "prokopim medan" || galat != "" {
		t.Errorf("%q %q", h, galat)
	}
	for _, s := range []string{strings.Repeat("x", penandaMaks+1), "a{b}"} {
		if _, galat := normalkanPenanda(s); galat == "" {
			t.Errorf("penanda %q diterima", s)
		}
	}
	for s, sah := range map[string]bool{"Media Lokal": true, "": false, "   ": false, strings.Repeat("x", namaSumberMaks+1): false} {
		if (periksaSumber(s) == "") != sah {
			t.Errorf("nama sumber %.20q", s)
		}
	}
}

func TestJabatanBeberapaBaris(t *testing.T) {
	if h := rapikanJabatan(" Kepala  Bagian \r\n\n Protokol "); h != "Kepala Bagian\nProtokol" {
		t.Errorf("%q", h)
	}
	if h := rapikanJabatan(strings.Repeat("x\n", 9)); h != "x\nx\nx\nx\nx\nx" {
		t.Errorf("%q", h)
	}
}

func TestCuplikanCari(t *testing.T) {
	k := uraiCari("wali banjir")
	tulis := func(s []any) string { // kata yang cocok ditandai [ ]
		h := ""
		for _, x := range s {
			if p := x.(map[string]any); p["m"] == true {
				h += "[" + p["t"].(string) + "]"
			} else {
				h += p["t"].(string)
			}
		}
		return h
	}
	if h := tulis(k.segmen("Wali Kota meninjau  banjir", 0)); h != "[Wali] Kota meninjau [banjir]" {
		t.Errorf("%q", h)
	}
	h := tulis(k.segmen(strings.Repeat("awal ", 60)+"banjir di tengah "+strings.Repeat("akhir ", 60), 80))
	if !strings.HasPrefix(h, "…") || !strings.HasSuffix(h, "…") || len([]rune(h)) > 84 || !strings.Contains(h, "[banjir]") {
		t.Errorf("%q", h)
	}
	// Judul sudah memuat semua kata: tanpa keterangan bidang. Selain itu bidang dengan kata cocok terbanyak; yang tidak layak tampil dilewati.
	isi, foto, tgl := bidang{"Isi", "wali meninjau banjir", true}, bidang{"Foto", "banjir", true}, bidang{"Tanggal", "wali banjir 2026", false}
	for _, x := range []struct {
		judul  string
		daftar []bidang
		di     string
		cuplik bool
	}{{"Wali tinjau banjir", []bidang{isi}, "", true}, {"Wali", []bidang{foto, isi}, "Isi", true}, {"Apel", []bidang{tgl}, "Tanggal", false}, {"Apel", nil, "", false}} {
		if di, s := k.rangkum(x.judul, x.daftar...); di != x.di || (len(s) > 0) != x.cuplik {
			t.Errorf("%q: %q %v", x.judul, di, s)
		}
	}
}
