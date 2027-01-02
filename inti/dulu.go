package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// Ambil halaman lebih dulu (Speculation Rules, HANYA prefetch): saat kursor diam di sebuah tautan atau tautan mulai ditekan, browser
// mengambil halamannya sebelum diklik. Aturannya ada di satu alamat (alamatAturan) yang disebut header Speculation-Rules setiap halaman
// setelah masuk; browser tanpa dukungan mengabaikannya.
//
// Pengguna belum tentu jadi membuka halaman itu, jadi pengambilannya TIDAK BOLEH mengubah apa pun:
//   - alamat di bukanUntukDulu ditolak sebelum dikerjakan;
//   - cookie dan pencatatan "Terakhir dipakai" dilewati;
//   - yang bukan halaman 200 (pengalihan, galat, unduhan) atau yang membawa notifikasi sekali tampil dijawab 503: browser membuangnya dan
//     mengambil halaman secara biasa saat diklik.
//
// Saat halamannya benar-benar dibuka, app.js bagian 48 mengirim POST /kunjungan (prosesKunjungan).

const (
	alamatAturan    = "/prapengambilan.json"
	alamatKunjungan = "/kunjungan"
	headerAturan    = "Speculation-Rules"
	umurDulu        = time.Minute // lebih lama dari ini, halamannya dimuat ulang saat dibuka (bisa sudah diubah orang lain)
)

// bukanUntukDulu dipakai aturan di browser DAN penolakan di server ("*" = apa saja). GET baru yang berupa berkas, atau yang mengubah
// sesuatu, WAJIB cocok dengan salah satunya (dijaga tests/test_dulu.py).
var bukanUntukDulu = []string{
	"/api/*", "/static/*", "/progres/*", "/cetak/*", "/masuk", "/siapkan",
	"/log/*/buka", "/arsip/pohon", "/cari/saran", "/akun/foto", "/buat-spt/cek-nomor", "*/status",
	"*/unduh", "*/unduh/*", "*/zip", "*/paket", "*.xlsx", "*/foto/*", "*/lembar-foto/*", "*/lampiran/*", "/liputan/spt/*",
	"/cadangan", "/cadangan/*", // pintunya punya sesi sendiri
	"/panduan/kiriman/*",                                    // menandai kiriman sudah dibaca
	"/seragamkan", "/utilitas/perkecil", "/utilitas/gabung", // membersihkan sesi lama saat dibuka
}

var polaBukanDulu = func() *regexp.Regexp {
	p := make([]string, len(bukanUntukDulu))
	for i, x := range bukanUntukDulu {
		p[i] = strings.ReplaceAll(regexp.QuoteMeta(x), `\*`, ".*")
	}
	return regexp.MustCompile("^(?:" + strings.Join(p, "|") + ")$")
}()

type objek = map[string]any

var aturanDulu, sumberAturan = func() ([]byte, string) {
	isi, err := json.Marshal(objek{"prefetch": []any{objek{"source": "document", "eagerness": "moderate", "where": objek{"and": []any{
		objek{"href_matches": "/*"},
		objek{"not": objek{"href_matches": bukanUntukDulu}},
		objek{"not": objek{"selector_matches": `[target="_blank"], [data-unduh], [download], [href^="#"]`}},
	}}}}})
	if err != nil {
		panic(err)
	}
	s := sha256.Sum256(isi)
	return isi, `"` + alamatAturan + "?v=" + hex.EncodeToString(s[:5]) + `"`
}()

func kirimAturan(w http.ResponseWriter, https bool) {
	pasangKeamanan(w.Header(), https)
	w.Header().Set("Content-Type", "application/speculationrules+json")
	w.Header().Set("Cache-Control", "public, max-age=31536000, immutable") // alamatnya ber-?v=
	w.Write(aturanDulu)
}

// diambilDulu: browser mengambil halaman ini sebelum diklik.
func diambilDulu(r *http.Request) bool {
	return strings.Contains(r.Header.Get("Sec-Purpose"), "prefetch")
}

func (g *gerbang) layaniDulu(k *kunjungan) {
	j := &jawabanDulu{ResponseWriter: k.w}
	k.w, k.dulu = j, true
	_, adaPesan := k.sesi.isi["_flashes"]
	if k.r.Method != "GET" || adaPesan || k.sesi.teks("_csrf") == "" || polaBukanDulu.MatchString(k.r.URL.Path) {
		j.WriteHeader(http.StatusServiceUnavailable)
		return
	}
	g.jalankan(k, g.jaga)
}

// jawabanDulu hanya meloloskan halaman yang berhasil, tanpa cookie.
type jawabanDulu struct {
	http.ResponseWriter
	mulai, tolak bool
}

func (j *jawabanDulu) WriteHeader(kode int) {
	if j.mulai || kode < 200 {
		return
	}
	j.mulai = true
	h := j.Header()
	if jenis, _, _ := strings.Cut(h.Get("Content-Type"), ";"); kode != http.StatusOK || strings.TrimSpace(jenis) != "text/html" {
		j.tolak = true
		clear(h)
		h.Set("Cache-Control", "no-store")
		j.ResponseWriter.WriteHeader(http.StatusServiceUnavailable)
		return
	}
	h.Del("Set-Cookie")
	h.Set("Server-Timing", fmt.Sprintf("dulu;dur=%d", time.Now().UnixMilli())) // dibaca app.js bagian 48, dikembalikan ke prosesKunjungan
	j.ResponseWriter.WriteHeader(kode)
}

func (j *jawabanDulu) Write(b []byte) (int, error) {
	j.WriteHeader(http.StatusOK)
	if j.tolak {
		return len(b), nil
	}
	return j.ResponseWriter.Write(b)
}

func (j *jawabanDulu) FlushError() error {
	return http.NewResponseController(j.ResponseWriter).Flush()
}

// prosesKunjungan: halaman yang diambil lebih dulu baru saja dibuka. Yang tadi dilewati dicatat sekarang. 205 = halamannya terlalu lama, muat ulang.
func (g *gerbang) prosesKunjungan(p *permintaan) error {
	kode := http.StatusNoContent
	waktu, _ := strconv.ParseInt(isian(p.r, "waktu"), 10, 64)
	if waktu > 0 && time.Since(time.UnixMilli(waktu)) > umurDulu {
		kode = http.StatusResetContent
	} else if u, err := url.Parse(isian(p.r, "alamat")); err == nil {
		if tab := u.Query().Get("tab"); u.Path == "/pengaturan" && p.kat.judulTab(tab) != "" && p.sesi.teks(sesiTab) != tab {
			p.sesi.pasang(sesiTab, tab)
			g.penanda.simpan(p.w, p.sesi)
		}
		if alat := g.alatDi(u.Path); alat != "" && p.a.boleh(alat) {
			g.catatKunjungan(p.kunjungan, alat)
		}
	}
	pasangKeamanan(p.w.Header(), g.ket.Https)
	p.w.Header().Set("Cache-Control", "no-store")
	p.w.WriteHeader(kode)
	return nil
}

type kunciCatat struct{}

// catatKunjungan = "Terakhir dipakai". Pencatatan ringan: kegagalannya tidak menggagalkan halaman.
func (g *gerbang) catatKunjungan(k *kunjungan, alat string) {
	if err := g.data.catatKunjungan(k.r.Context(), *k.pengguna.ID, alat); err != nil && k.r.Context().Err() == nil {
		log.Printf("catat kunjungan %s: %v", alat, err)
	}
}
