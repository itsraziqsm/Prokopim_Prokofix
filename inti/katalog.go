package main

import (
	"fmt"
	"net/url"
	"regexp"
	"slices"
	"strings"
)

// Katalog = isi halaman inti yang HANYA ditulis di Python (daftar alat, alamat semua halaman, isi Panduan, daftar halaman untuk
// Cari), dikirim sekali saat Python siap: _katalog() di app/di_belakang.py. Menambah alat atau tutorial cukup di Python.

type isiModul = map[string]any // satu kartu alat dari app/modules_registry.py

type katalog struct {
	Modul          []isiModul            `json:"modul"`
	Kelompok       []kelompokAlat        `json:"kelompok"`
	Kartu          []string              `json:"kartu"`
	StatusLabel    map[string]any        `json:"status_label"`
	BuatBaru       []string              `json:"buat_baru"`
	Peran          map[string]string     `json:"peran"`
	Alamat         map[string][]string   `json:"alamat"` // nama halaman Flask -> pola alamatnya
	SumberLog      map[string]string     `json:"sumber_log"`
	Remah          map[string][]any      `json:"remah"`
	Beta           bool                  `json:"beta"`
	BukaFolder     bool                  `json:"buka_folder"`
	Tutorial       []map[string]any      `json:"tutorial"`
	Wa             string                `json:"wa"`
	Whatsapp       string                `json:"whatsapp"`
	AlatBerkas     []string              `json:"alat_berkas"`
	AlatTerbuka    []string              `json:"alat_terbuka"` // datanya terlihat semua akun yang diberi alat itu
	AlatTim        []string              `json:"alat_tim"`     // datanya milik satu tim
	RuteBerkas     map[string][7]*string `json:"rute_berkas"`
	HalamanCari    [][6]*string          `json:"halaman_cari"`
	IkonCari       []any                 `json:"ikon_cari"`
	Penyedia       []keteranganPenyedia  `json:"penyedia"`
	KelompokLama   map[string]string     `json:"kelompok_lama"`
	KolomDisposisi [][2]string           `json:"kolom_disposisi"`
	UrutanPeran    []string              `json:"urutan_peran"`
	Perlu          map[string]string     `json:"perlu"` // alat -> alat lain yang ikut diberikan
	ModulTim       [][2]string           `json:"modul_tim"`
	TabPengaturan  [][2]string           `json:"tab_pengaturan"`
	TabLama        map[string]string     `json:"tab_lama"`
	TabSub         map[string]string     `json:"tab_sub"`
	JudulSub       map[string]string     `json:"judul_sub"`
	Penanda        []string              `json:"penanda"`
	Gelar          map[string]string     `json:"gelar"`
	KataKecil      []string              `json:"kata_kecil"`
	Singkatan      []string              `json:"singkatan"`
}

type kelompokAlat struct {
	Induk isiModul   `json:"induk"` // nil = alat tanpa kelompok
	Modul []isiModul `json:"modul"`
}

type keteranganPenyedia struct{ ID, Label, Ikon, Modul string }

func (k *katalog) modul(id string) isiModul {
	for _, m := range k.Modul {
		if m["id"] == id {
			return m
		}
	}
	return nil
}

// namaSumber = nama alat atau sumber lain di tabel Log.
func (k *katalog) namaSumber(id string) string {
	if m := k.modul(id); m != nil {
		return teks(m["nama"])
	}
	if n, ada := k.SumberLog[id]; ada {
		return n
	}
	return id
}

func (k *katalog) labelPeran(id string) string {
	if n, ada := k.Peran[id]; ada {
		return n
	}
	if id == "" {
		return "—"
	}
	return id
}

func teks(x any) string { t, _ := x.(string); return t }

// alamatInti = halaman yang hanya ada di program inti.
var alamatInti = map[string][]string{
	"utama.pengaturan_perangkat": {"/pengaturan/perangkat"},
	"utama.keluarkan_perangkat":  {"/pengaturan/perangkat/<int:perangkat_id>"},
}

var penandaJalur = regexp.MustCompile(`<(?:[a-z]+:)?([a-z_]+)>`)

// Urutan parameter di alamat (?q=..&hal=..), agar tautan yang sama selalu ditulis sama. Yang lain menyusul menurut abjad.
var urutanKueri = []string{"q", "tahun", "alat", "modul", "bulan", "hal", "fokus"}

// alamat = url_for() milik Flask: pola pertama yang semua bagiannya terisi; isian lain menjadi ?nama=nilai. Nilai nil dilewati.
func (k *katalog) alamat(nama string, isi map[string]any) (string, error) {
	nilai, jangkar := map[string]string{}, ""
	for n, v := range isi {
		if v == nil {
			continue
		}
		if n == "_anchor" {
			jangkar = "#" + sandi(fmt.Sprint(v), "%!#$&'()*+,/:;=?@")
		} else {
			nilai[n] = fmt.Sprint(v)
		}
	}
	pola, ada := alamatInti[nama]
	if !ada {
		pola = k.Alamat[nama]
	}
	for _, pola := range pola {
		lengkap := true
		jalur := penandaJalur.ReplaceAllStringFunc(pola, func(b string) string {
			n := penandaJalur.FindStringSubmatch(b)[1]
			v, ada := nilai[n]
			lengkap = lengkap && ada
			delete(nilai, n)
			return sandi(v, "!$&'()*+,/:;=@")
		})
		if !lengkap {
			break // tidak ada halaman inti yang polanya lebih dari satu dengan isian berbeda
		}
		sisa := []string{}
		for n := range nilai {
			sisa = append(sisa, n)
		}
		slices.SortFunc(sisa, func(a, b string) int {
			ia, ib := slices.Index(urutanKueri, a), slices.Index(urutanKueri, b)
			if ia != ib {
				return int(uint8(ia)) - int(uint8(ib)) // -1 (tidak terdaftar) menjadi 255: di belakang
			}
			return strings.Compare(a, b)
		})
		for i, n := range sisa {
			sisa[i] = n + "=" + sandiKueri(nilai[n])
		}
		if len(sisa) > 0 {
			jalur += "?" + strings.Join(sisa, "&")
		}
		return jalur + jangkar, nil
	}
	return "", fmt.Errorf("url_for(%q): halaman atau isiannya tidak dikenal", nama)
}

// sandi = quote() di Python: huruf, angka, "_.-~", dan karakter di aman dibiarkan; lainnya menjadi %XX.
func sandi(t, aman string) string {
	var b strings.Builder
	for i := 0; i < len(t); i++ {
		if c := t[i]; c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || strings.IndexByte("_.-~"+aman, c) >= 0 {
			b.WriteByte(c)
		} else {
			fmt.Fprintf(&b, "%%%02X", c)
		}
	}
	return b.String()
}

// sandiKueri = nilai di belakang "?" seperti ditulis url_for (spasi menjadi "+").
func sandiKueri(t string) string {
	return strings.ReplaceAll(sandi(strings.ToValidUTF8(t, "\uFFFD"), "!$'()*,/:;?@ "), " ", "+")
}

// kueriPertama membaca ?nama=nilai seperti request.args di Python: nilai pertama yang dipakai, "%" yang rusak dibiarkan, dan
// byte yang bukan UTF-8 ditulis kembali sebagai %XX.
func kueriPertama(mentah string) map[string]string {
	h := map[string]string{}
	for _, b := range strings.Split(mentah, "&") {
		if b == "" {
			continue
		}
		n, v, _ := strings.Cut(b, "=")
		n = bukaSandi(n)
		if _, sudah := h[n]; !sudah {
			h[n] = bukaSandi(v)
		}
	}
	return h
}

func bukaSandi(t string) string {
	t = strings.ReplaceAll(t, "+", " ")
	if h, err := url.PathUnescape(t); err == nil {
		t = h
	} else {
		var b strings.Builder
		for i := 0; i < len(t); i++ {
			if t[i] == '%' && i+2 < len(t) {
				if h, err := url.PathUnescape(t[i : i+3]); err == nil {
					b.WriteString(h)
					i += 2
					continue
				}
			}
			b.WriteByte(t[i])
		}
		t = b.String()
	}
	var b strings.Builder
	for i, h := range t {
		if h == 0xFFFD && !strings.HasPrefix(t[i:], "\uFFFD") {
			fmt.Fprintf(&b, "%%%02X", t[i])
		} else {
			b.WriteRune(h)
		}
	}
	return b.String()
}
