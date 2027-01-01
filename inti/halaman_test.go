package main

import (
	"encoding/json"
	"fmt"
	"os"
	"reflect"
	"strings"
	"testing"
	"time"
)

// TestSamaDenganPython memeriksa fungsi yang ada di dua bahasa dengan masukan acak. Kasus dan jawaban benarnya dibuat dari kode
// Python yang sungguhan oleh tests/test_inti.py (UjiProgramInti.test_fungsi_sama_dengan_python).
func TestSamaDenganPython(t *testing.T) {
	berkas := os.Getenv("KASUS_PYTHON")
	if berkas == "" {
		t.Skip("dijalankan lewat tests/test_inti.py")
	}
	b, err := os.ReadFile(berkas)
	if err != nil {
		t.Fatal(err)
	}
	var kasus []struct {
		Fungsi string
		Masuk  []string
		Hasil  any
	}
	if err := json.Unmarshal(b, &kasus); err != nil {
		t.Fatal(err)
	}
	kat := &katalog{}
	if b, err = os.ReadFile(os.Getenv("KATALOG_PYTHON")); err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(b, kat); err != nil {
		t.Fatal(err)
	}
	kini := time.Date(2026, 12, 1, 10, 0, 0, 0, time.Local)
	fungsi := map[string]func(a []string) any{
		"urai": func(a []string) any {
			k := uraiCari(a[0])
			h := []any{}
			for _, x := range k.kata {
				h = append(h, map[string]any{"varian": x.varian, "iso": x.iso})
			}
			return []any{k.asli, h, k.terpotong}
		},
		"rangkum": func(a []string) any {
			di, s := uraiCari(a[0]).rangkum(a[1], bidang{"A", a[2], false}, bidang{"B", a[3], true}, bidang{"C", a[1], true})
			return []any{di, s, uraiCari(a[0]).segmen(a[3], 0)}
		},
		"polos": func(a []string) any { return jawabanPolos(a[0]) },
		"kueri": func(a []string) any { return kueriPertama(a[0]) },
		"sandi": func(a []string) any { return []any{sandi(a[0], "/"), sandiKueri(a[0])} },
		"waktu": func(a []string) any {
			return []any{waktuSingkat(a[0], kini), tanggalISO(a[0], "-"), rentangTanggal(a[1], a[2])}
		},
		"inisial": func(a []string) any { return inisial(a[0]) },
		"nama":    func(a []string) any { return []any{kat.namaRapi(a[0]), normalNama(a[0])} },
		"tugas":   func(a []string) any { return []any{rapikanTugas(a[0]), rapikanJabatan(a[0])} },
		"mirip": func(a []string) any {
			if i := mirip(a[0], a[1:]); i >= 0 {
				return a[1+i]
			}
			return nil
		},
		"sumber": func(a []string) any {
			h := []any{}
			for _, f := range []func() (string, string){func() (string, string) { return kat.periksaTemplat(a[0]) },
				func() (string, string) { return normalkanAkunIg(a[1]) }, func() (string, string) { return normalkanPenanda(a[2]) }} {
				nilai, galat := f()
				if galat != "" {
					nilai = "! " + galat
				}
				h = append(h, nilai)
			}
			return h
		},
	}
	salah := 0
	for _, k := range kasus {
		var hasil any
		b, _ := json.Marshal(fungsi[k.Fungsi](k.Masuk))
		json.Unmarshal(b, &hasil)
		if !reflect.DeepEqual(hasil, k.Hasil) {
			if salah++; salah <= 10 {
				t.Errorf("%s(%q)\n  Go     %q\n  Python %q", k.Fungsi, k.Masuk, fmt.Sprint(hasil), fmt.Sprint(k.Hasil))
			}
		}
	}
	t.Logf("%d kasus, %d berbeda", len(kasus), salah)
}

func TestAlamat(t *testing.T) {
	k := &katalog{Alamat: map[string][]string{"a.detail": {"/a/<int:id>"}, "cari.index": {"/cari"}, "a.baca": {"/a/<int:id>/baca/<jenis>"}}}
	for _, u := range []struct {
		nama  string
		isi   map[string]any
		hasil string
	}{
		{"a.detail", map[string]any{"id": 7}, "/a/7"},
		{"a.detail", map[string]any{"id": 7, "_anchor": "hasil"}, "/a/7#hasil"},
		{"a.baca", map[string]any{"id": 7, "jenis": "x/y é?"}, "/a/7/baca/x/y%20%C3%A9%3F"},
		{"cari.index", map[string]any{"modul": "log", "q": "a&b=c d+é#", "hal": nil}, "/cari?q=a%26b%3Dc+d%2B%C3%A9%23&modul=log"},
		{"cari.index", map[string]any{"q": ""}, "/cari?q="},
	} {
		if h, err := k.alamat(u.nama, u.isi); err != nil || h != u.hasil {
			t.Errorf("%s %v: %q %v, seharusnya %q", u.nama, u.isi, h, err, u.hasil)
		}
	}
	for _, nama := range []string{"tidak.ada", "a.detail"} {
		if h, err := k.alamat(nama, nil); err == nil {
			t.Errorf("%s tanpa isian: %q, seharusnya galat", nama, h)
		}
	}
}

func TestCuplikanTidakPernahBerisiHTML(t *testing.T) {
	// Potongan dikirim sebagai teks + tanda cocok; gabungannya harus persis teks aslinya
	k := uraiCari("<b> rapat")
	teks := "Rapat <b>besar</b> & RAPAT kecil"
	gabung := ""
	for _, s := range k.segmen(teks, 0) {
		gabung += s.(map[string]any)["t"].(string)
	}
	if gabung != teks {
		t.Errorf("%q", gabung)
	}
	if h := k.hasil("  ", "", "/", "", nil, ""); h["judul"] != "(tanpa judul)" {
		t.Errorf("%v", h)
	}
	if n := len(uraiCari(strings.Repeat("kata satu dua ", 50)).kata); n > maksKataCari {
		t.Errorf("%d kata", n)
	}
}
