package main

import (
	"context"
	"fmt"
	"regexp"
	"slices"
	"strconv"
	"strings"

	. "github.com/go-jet/jet/v2/sqlite"

	. "prokopim/tabel/table"
)

// Berkas hasil semua alat untuk Beranda, Arsip, dan Direktori (padanan app/berkas.py). Membuka dan mengunduhnya tetap lewat
// alamat alatnya masing-masing, yang memeriksa hak sendiri.

// sumberBerkas = satu SELECT per alat dengan kolom yang sama. Alat baru: tambahkan di sini dan di _SUMBER (Python); selama
// belum ada di sini, halamannya dikerjakan Python.
var sumberBerkas = func() map[string]SelectStatement {
	kosong, ada := StringExp(NULL), func(k StringExpression) Expression { return k.IS_NOT_NULL() }
	// nama = nama berkas Word/Excel bila ada, selain itu PDF
	baris := func(alat string, ref, grup Expression, word, pdf StringExpression, waktu, tanggal StringExpression, pembuat IntegerExpression, tim StringExpression) SelectStatement {
		return SELECT(String(alat).AS("alat"), ref.AS("ref"), grup.AS("grup"), COALESCE(word, pdf).AS("nama"), ada(word).AS("word"),
			ada(pdf).AS("pdf"), waktu.AS("waktu"), tanggal.AS("tanggal"), pembuat.AS("pengguna_id"), tim.AS("tim"))
	}
	terisi := func(a, b StringExpression) BoolExpression { return a.IS_NOT_NULL().OR(b.IS_NOT_NULL()) }
	berisi := func(k StringExpression) BoolExpression { return k.IS_NOT_NULL().AND(k.NOT_EQ(String(""))) }
	return map[string]SelectStatement{
		"arsip_liputan": baris("arsip_liputan", Liputan.ID, NULL, Liputan.BerkasEkspor, kosong, StringExp(COALESCE(Liputan.Diekspor, Liputan.Diubah)),
			Liputan.Tanggal, Liputan.PenggunaID, Liputan.Tim).FROM(Liputan).WHERE(berisi(Liputan.BerkasEkspor)),
		"materi_podcast": baris("materi_podcast", MateriPodcast.ID, NULL, MateriPodcast.BerkasEkspor, kosong,
			StringExp(COALESCE(MateriPodcast.Diekspor, MateriPodcast.Diubah)), kosong, MateriPodcast.PenggunaID, MateriPodcast.Tim).
			FROM(MateriPodcast).WHERE(berisi(MateriPodcast.BerkasEkspor)),
		"buat_spt": baris("buat_spt", SptBuat.ID, NULL, Spt.NamaDocx, Spt.NamaPdf, SptBuat.Diubah, SptBuat.Tanggal, SptBuat.PenggunaID, kosong).
			FROM(SptBuat.INNER_JOIN(Spt, Spt.BatchID.EQ(SptBuat.BatchID))).
			WHERE(Spt.Status.NOT_EQ(String("gagal")).AND(terisi(Spt.NamaDocx, Spt.NamaPdf))),
		"daftar_hadir": baris("daftar_hadir", SptBuat.ID, NULL, SptBuat.HadirDocx, SptBuat.HadirPdf, SptBuat.Diubah, SptBuat.Tanggal, SptBuat.PenggunaID, kosong).
			FROM(SptBuat).WHERE(SptBuat.DaftarHadir.EQ(Int(1)).AND(terisi(SptBuat.HadirDocx, SptBuat.HadirPdf))),
		"pemecah_spt": baris("pemecah_spt", Spt.ID, SptBatch.ID, Spt.NamaDocx, Spt.NamaPdf, SptBatch.Dibuat, kosong, SptBatch.PenggunaID, kosong).
			FROM(Spt.INNER_JOIN(SptBatch, SptBatch.ID.EQ(Spt.BatchID))).
			WHERE(SptBatch.Jenis.EQ(String("pecah")).AND(Spt.Status.NOT_EQ(String("gagal"))).AND(terisi(Spt.NamaDocx, Spt.NamaPdf))),
		"boarding_pass": baris("boarding_pass", BoardingPass.ID, NULL, BoardingPass.NamaDocx, BoardingPass.NamaPdf, BoardingPass.Diubah,
			BoardingPass.TanggalSurat, BoardingPass.PenggunaID, kosong).FROM(BoardingPass).WHERE(terisi(BoardingPass.NamaDocx, BoardingPass.NamaPdf)),
		"jadwal_kegiatan": baris("jadwal_kegiatan", JadwalKegiatan.ID, NULL, JadwalKegiatan.NamaDocx, JadwalKegiatan.NamaPdf, JadwalKegiatan.Diubah,
			JadwalKegiatan.TanggalAwal, JadwalKegiatan.PenggunaID, kosong).FROM(JadwalKegiatan).WHERE(terisi(JadwalKegiatan.NamaDocx, JadwalKegiatan.NamaPdf)),
		"kata_sambutan": baris("kata_sambutan", KataSambutan.ID, NULL, KataSambutan.NamaDocx, KataSambutan.NamaPdf, KataSambutan.Diubah, kosong,
			KataSambutan.PenggunaID, kosong).FROM(KataSambutan).WHERE(terisi(KataSambutan.NamaDocx, KataSambutan.NamaPdf)),
		"surat_disposisi": baris("surat_disposisi", SuratDisposisi.ID, NULL, SuratDisposisi.NamaDocx, SuratDisposisi.NamaPdf, SuratDisposisi.Diubah, kosong,
			SuratDisposisi.PenggunaID, kosong).FROM(SuratDisposisi).WHERE(terisi(SuratDisposisi.NamaDocx, SuratDisposisi.NamaPdf)),
		"presensi_mandiri": baris("presensi_mandiri", PresensiBerkas.ID, PresensiPaket.ID, PresensiBerkas.NamaDocx, PresensiBerkas.NamaPdf,
			PresensiBerkas.Dibuat, kosong, PresensiPaket.PenggunaID, kosong).
			FROM(PresensiBerkas.INNER_JOIN(PresensiPaket, PresensiPaket.ID.EQ(PresensiBerkas.PaketID))),
		"absensi_os": baris("absensi_os", AbsensiOSBerkas.ID, AbsensiOS.ID, AbsensiOSBerkas.NamaAsli, AbsensiOSBerkas.NamaPdf, AbsensiOSBerkas.Dibuat, kosong,
			AbsensiOS.PenggunaID, kosong).FROM(AbsensiOSBerkas.INNER_JOIN(AbsensiOS, AbsensiOS.ID.EQ(AbsensiOSBerkas.AbsensiID))),
		"gabung_dokumen": baris("gabung_dokumen", GabungHasil.ID, NULL, kosong, GabungHasil.NamaBerkas, GabungHasil.Dibuat, kosong, GabungHasil.PenggunaID, kosong).
			FROM(GabungHasil),
	}
}()

var ( // kolom gabungan
	sAlat, sNama, sWaktu, sTanggal, sTim = StringColumn("alat"), StringColumn("nama"), StringColumn("waktu"), StringColumn("tanggal"), StringColumn("tim")
	sRef, sGrup, sWord, sPdf, sPembuat   = IntegerColumn("ref"), IntegerColumn("grup"), IntegerColumn("word"), IntegerColumn("pdf"), IntegerColumn("pengguna_id")
)

// gabungan semua sumber yang diminta; nil bila tidak ada.
func gabunganBerkas(alat []string) (SelectTable, error) {
	p := []SelectStatement{}
	for _, a := range alat {
		s := sumberBerkas[a]
		if s == nil {
			return nil, fmt.Errorf("berkas alat %q belum dikenal program inti", a)
		}
		p = append(p, s)
	}
	switch len(p) {
	case 0:
		return nil, nil
	case 1:
		return p[0].AsTable("s"), nil
	}
	return gabungPilihan(p).AsTable("s"), nil
}

func (a *akun) alatBerkas() []string {
	h := []string{}
	for _, x := range a.kat.AlatBerkas {
		if a.boleh(x) {
			h = append(h, x)
		}
	}
	return h
}

// bolehLihat = _syarat_lihat() di Python: Admin semua; data tim menurut tim; sebagian alat terbuka untuk semua pemegangnya;
// selebihnya hanya milik sendiri.
func (a *akun) bolehLihat() BoolExpression {
	if a.admin {
		return Bool(true)
	}
	tim, daftarTim := []BoolExpression{}, []Expression{}
	for _, x := range a.kat.AlatTim {
		tim = append(tim, sAlat.EQ(String(x)).AND(a.syaratTim(sTim, x)))
		daftarTim = append(daftarTim, String(x))
	}
	for _, x := range a.kat.AlatTerbuka {
		tim = append(tim, sAlat.EQ(String(x)))
	}
	return atau(append(tim, sAlat.NOT_IN(daftarTim...).AND(sPembuat.EQ(Int(a.id)))))
}

type barisBerkas struct {
	Alat      string
	Ref       int64
	Grup      int64
	Nama      string
	Word, Pdf int64
	Waktu     string
	Total     int64
}

type saringBerkas struct {
	milikSendiri   bool // hanya buatan akun ini (Histori berkas di Beranda), juga untuk Admin
	q, alat, bulan string
	ref            int64 // satu berkas saja (unduhan aplikasi ponsel)
	batas, mulai   int64
}

var polaBulan = regexp.MustCompile(`^[0-9]{4}-(0[1-9]|1[0-2])$`)

// berkas mengembalikan daftar siap tampil (terbaru dulu) dan jumlah seluruhnya.
func (d *basisData) berkas(ctx context.Context, a *akun, s saringBerkas) ([]any, int64, error) {
	baris, total, err := d.barisBerkas(ctx, a, s)
	hasil := []any{}
	for _, b := range baris {
		x, galat := a.kat.tampilBerkas(b)
		if galat != nil {
			return nil, 0, galat
		}
		hasil = append(hasil, x)
	}
	return hasil, total, err
}

func (d *basisData) barisBerkas(ctx context.Context, a *akun, s saringBerkas) ([]barisBerkas, int64, error) {
	alat := a.alatBerkas()
	if s.alat != "" {
		alat = []string{s.alat}
	}
	dari, err := gabunganBerkas(alat)
	if dari == nil {
		return nil, 0, err
	}
	syarat := a.bolehLihat()
	if s.milikSendiri {
		syarat = sPembuat.EQ(Int(a.id))
	}
	if s.ref != 0 {
		syarat = syarat.AND(sRef.EQ(Int(s.ref)))
	}
	if s.bulan != "" {
		syarat = syarat.AND(SUBSTR(sWaktu, Int(1), Int(7)).EQ(String(s.bulan)))
	}
	if k := uraiCari(s.q); !k.kosong() {
		syarat = syarat.AND(k.syarat(sNama, sTanggal, sWaktu))
	}
	var baris []barisBerkas
	err = SELECT(sAlat.AS("baris_berkas.alat"), sRef.AS("baris_berkas.ref"), sGrup.AS("baris_berkas.grup"), sNama.AS("baris_berkas.nama"),
		sWord.AS("baris_berkas.word"), sPdf.AS("baris_berkas.pdf"), sWaktu.AS("baris_berkas.waktu"), COUNT(STAR).OVER().AS("baris_berkas.total")).
		FROM(dari).WHERE(syarat).ORDER_BY(sWaktu.DESC(), sAlat, sRef.DESC()).LIMIT(s.batas).OFFSET(s.mulai).QueryContext(ctx, d.db, &baris)
	if err != nil || len(baris) == 0 {
		return nil, 0, err
	}
	return baris, baris[0].Total, nil
}

func (k *katalog) tampilBerkas(b barisBerkas) (map[string]any, error) {
	r, m := k.RuteBerkas[b.Alat], k.modul(b.Alat)
	id := b.Ref
	if *r[2] == "grup" {
		id = b.Grup
	}
	isi := map[string]any{*r[1]: id}
	if *r[3] != "" {
		isi["_anchor"] = strings.ReplaceAll(*r[3], "{ref}", strconv.FormatInt(b.Ref, 10))
	}
	detail, err := k.alamat(*r[0], isi)
	if err != nil {
		return nil, err
	}
	unduh := func(ada int64, jenis string) any {
		if ada == 0 || err != nil {
			return nil
		}
		isi := map[string]any{*r[5]: b.Ref}
		if r[6] != nil {
			isi["jenis"] = jenis
		}
		var u string
		u, err = k.alamat(*r[4], isi)
		return u
	}
	asli, label := "", "Word"
	if r[6] != nil {
		asli = *r[6]
	}
	if strings.HasSuffix(strings.ToLower(b.Nama), ".xlsx") {
		label = "Excel"
	}
	h := map[string]any{"alat": b.Alat, "nama_alat": m["nama"], "ikon": m["ikon"], "nama": b.Nama, "waktu": b.Waktu, "url_detail": detail,
		"url_word": unduh(b.Word, asli), "url_pdf": unduh(b.Pdf, "pdf"), "label_asli": label}
	return h, err
}

// ---------- Direktori di sidebar: alat > tahun > bulan ----------

func simpul(label string, kunci any, jumlah int64, url any, ikon, judul string) map[string]any {
	return map[string]any{"label": label, "kunci": kunci, "jumlah": jumlah, "url": url, "ikon": ikon, "judul": judul}
}

func (a *akun) akarDirektori() []any {
	h := []any{}
	for _, x := range a.alatBerkas() {
		m := a.kat.modul(x)
		h = append(h, simpul(teks(m["nama"]), x, 0, nil, teks(m["ikon"]), ""))
	}
	return h
}

var polaSimpul = regexp.MustCompile(`^([a-z_]+)(?::([0-9]{4}))?$`)

// anakDirektori: isi folder "alat" (daftar tahun) atau "alat:2026" (daftar bulan). nil = kuncinya tidak sah.
func (d *basisData) anakDirektori(ctx context.Context, a *akun, kunci string) ([]any, error) {
	c := polaSimpul.FindStringSubmatch(kunci)
	if c == nil || !slices.Contains(a.alatBerkas(), c[1]) {
		return nil, nil
	}
	alat, tahun := c[1], c[2]
	var dari ReadableTable
	var kolom StringExpression
	var syarat BoolExpression
	if alat == "arsip_liputan" { // semua kegiatan tim, menurut tanggal kegiatan
		dari, kolom, syarat = Liputan, Liputan.Tanggal, a.syaratTim(Liputan.Tim, alat)
	} else { // berkas hasil, menurut waktu dibuat
		t, err := gabunganBerkas([]string{alat})
		if err != nil {
			return nil, err
		}
		dari, kolom, syarat = t, sWaktu, a.bolehLihat()
	}
	potongan := SUBSTR(kolom, Int(1), Int(4))
	if tahun != "" {
		syarat = syarat.AND(potongan.EQ(String(tahun)))
		potongan = SUBSTR(kolom, Int(6), Int(2))
	}
	var baris []struct {
		T string `alias:"hitung.t"`
		N int64  `alias:"hitung.n"`
	}
	t := StringColumn("hitung.t")
	err := SELECT(potongan.AS("hitung.t"), COUNT(STAR).AS("hitung.n")).FROM(dari).WHERE(syarat).GROUP_BY(t).ORDER_BY(t.DESC()).QueryContext(ctx, d.db, &baris)
	if err != nil {
		return nil, err
	}
	h := []any{}
	for _, b := range baris {
		n, err := strconv.Atoi(b.T)
		if err != nil {
			continue
		}
		if tahun == "" {
			h = append(h, simpul(b.T, alat+":"+b.T, b.N, nil, "folder", ""))
			continue
		}
		if n < 1 || n > 12 {
			continue
		}
		nama, isi := "utama.arsip", map[string]any{"alat": alat, "bulan": tahun + "-" + b.T}
		if alat == "arsip_liputan" {
			nama, isi = "arsip_liputan.index", map[string]any{"tahun": tahun, "bulan": n}
		}
		url, err := a.kat.alamat(nama, isi)
		if err != nil {
			return nil, err
		}
		h = append(h, simpul(b.T+" - "+namaBulan[n-1], nil, b.N, url, "folder", namaBulan[n-1]+" "+tahun))
	}
	return h, nil
}

func gabungPilihan(p []SelectStatement) SetStatement {
	h := UNION_ALL(p[0], p[1])
	for _, x := range p[2:] {
		h = UNION_ALL(h, x)
	}
	return h
}
