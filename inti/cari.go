package main

import (
	"context"
	"encoding/json"
	"fmt"
	"slices"
	"strings"
	"time"

	. "github.com/go-jet/jet/v2/sqlite"

	. "prokopim/tabel/table"
)

// Cari global (padanan app/cari/ dan penyedia_cari.py tiap alat): setiap penyedia = SATU query yang mengikuti hak akses alatnya.
// Penyedia baru di Python yang belum ada di sini membuat halaman Cari dikerjakan Python (lihat cariSemua).

const (
	saranPerKelompok = 5
	hasilPerKelompok = 20
	logPerHalaman    = 20
)

// pencarian = satu permintaan Cari.
type pencarian struct {
	ctx          context.Context
	d            *basisData
	a            *akun
	kueri        kueriCari
	kini         time.Time
	batas, mulai int64
}

type fungsiPenyedia func(*pencarian) (total int64, hasil []any, err error)

var penyedia = map[string]fungsiPenyedia{}

func init() { // diisi di sini, bukan langsung di atas: fungsinya saling memakai
	penyedia = map[string]fungsiPenyedia{"halaman": cariHalaman, "arsip-lembur": cariLembur, "spt": cariSpt, "materi": cariMateri,
		"kontak_opd": cariKontak, "boarding_pass": cariBoardingPass, "jadwal_kegiatan": cariJadwal, "kata_sambutan": cariSambutan,
		"surat_disposisi": cariDisposisi, "presensi_mandiri": cariPresensi, "absensi_os": cariAbsensi, "gabung": cariGabung, "log": cariLog}
}

// isiCari = calon hasil dari satu tabel. teks = semua yang dicari, judul = yang menaikkan peringkat.
type isiCari struct {
	jenis       string
	id, id2     Expression
	judul, teks StringExpression
	tanggal     StringExpression   // dicocokkan dengan tanggal yang dicari (boleh kosong)
	urut        StringExpression   // peringkat kedua, terbaru dulu (boleh kosong)
	tingkat     int64              // urutan antarjenis
	lain        []StringExpression // maks. 9: bahan keterangan & cuplikan
	dari        ReadableTable
	syarat      BoolExpression
}

type barisCari struct {
	Jenis                              string
	ID, ID2                            int64
	Judul                              string
	L1, L2, L3, L4, L5, L6, L7, L8, L9 string
	Total                              int64
}

func (b *barisCari) lain(i int) string {
	return *[]*string{&b.L1, &b.L2, &b.L3, &b.L4, &b.L5, &b.L6, &b.L7, &b.L8, &b.L9}[i]
}

var ( // kolom calon hasil
	qJenis, qJudul, qTeks, qTanggal, qUrut = StringColumn("jenis"), StringColumn("judul"), StringColumn("teks"), StringColumn("tanggal"), StringColumn("urut")
	qID, qID2, qTingkat                    = IntegerColumn("id"), IntegerColumn("id2"), IntegerColumn("tingkat")
)

func (i isiCari) pilih() SelectStatement {
	kosong := String("")
	teks := func(k StringExpression) StringExpression {
		if k == nil {
			return kosong
		}
		return k
	}
	id2 := i.id2
	if id2 == nil {
		id2 = Int(0)
	}
	kolom := []Projection{i.id.AS("id"), id2.AS("id2"), i.judul.AS("judul"), i.teks.AS("teks"), teks(i.tanggal).AS("tanggal"), teks(i.urut).AS("urut"),
		Int(i.tingkat).AS("tingkat")}
	for n := range 9 {
		k := StringExpression(kosong)
		if n < len(i.lain) {
			k = i.lain[n]
		}
		kolom = append(kolom, StringExp(COALESCE(k, kosong)).AS(fmt.Sprint("l", n+1)))
	}
	syarat := i.syarat
	if syarat == nil {
		syarat = Bool(true)
	}
	return SELECT(String(i.jenis).AS("jenis"), kolom...).FROM(i.dari).WHERE(syarat)
}

// jalankan mencari di semua sumber sekaligus. urut menggantikan urutan bawaan: kata di judul, terbaru, id terbesar.
func (p *pencarian) jalankan(sumber []isiCari, urut ...OrderByClause) ([]barisCari, int64, error) {
	s := []SelectStatement{}
	for _, x := range sumber {
		s = append(s, x.pilih())
	}
	dari := s[0].AsTable("q")
	if len(s) > 1 {
		dari = gabungPilihan(s).AsTable("q")
	}
	if urut == nil {
		urut = []OrderByClause{p.kueri.skor(qJudul).DESC(), qUrut.DESC(), qTingkat, qID.DESC()}
	}
	kolom := []Projection{qID.AS("baris_cari.id"), qID2.AS("baris_cari.id2"), qJudul.AS("baris_cari.judul"), COUNT(STAR).OVER().AS("baris_cari.total")}
	for n := range 9 {
		nama := fmt.Sprint("l", n+1)
		kolom = append(kolom, StringColumn(nama).AS("baris_cari."+nama))
	}
	var b []barisCari
	err := SELECT(qJenis.AS("baris_cari.jenis"), kolom...).FROM(dari).WHERE(p.kueri.syarat(qTeks, qTanggal)).
		ORDER_BY(urut...).LIMIT(p.batas).OFFSET(p.mulai).QueryContext(p.ctx, p.d.db, &b)
	if err != nil || len(b) == 0 {
		return nil, 0, err
	}
	return b, b[0].Total, nil
}

func sambung(pemisah string, k ...StringExpression) StringExpression {
	h := k[0]
	for _, x := range k[1:] {
		h = h.CONCAT(String(pemisah)).CONCAT(x)
	}
	return h
}

// teksAngka = angka sebagai teks; urutTeks = sama, tetapi dipenuhi nol di depan supaya urutannya tetap urutan angka.
func teksAngka(k Expression) StringExpression { return CAST(k).AS_TEXT() }

func urutTeks(k IntegerExpression) StringExpression {
	return SUBSTR(String("0000000000").CONCAT(teksAngka(k)), Int(-10))
}

func atauKosong(k Expression) StringExpression { return StringExp(COALESCE(k, String(""))) }

// kumpulan = isi kolom semua baris anak digabung jadi satu teks.
func kumpulan(k StringExpression, pemisah string, dari ReadableTable, syarat BoolExpression) StringExpression {
	isi := StringExp(SELECT(Func("group_concat", k, String(pemisah))).FROM(dari).WHERE(syarat))
	return atauKosong(isi.CONCAT(String(""))) // CONCAT: go-jet hanya memberi kurung pada subquery di dalam operator
}

// ---------- Bentuk hasil ----------

type bidang struct {
	label, teks string
	tampil      bool // false = tidak layak dijadikan cuplikan (mis. tanggal 2026-11-29)
}

// rangkum menentukan "ditemukan di" dan cuplikannya: bidang yang memuat kata terbanyak, kecuali semua kata sudah ada di judul.
func (k kueriCari) rangkum(judul string, daftar ...bidang) (string, []any) {
	pilihan, banyak := -1, 0
	if k.jumlahCocok(judul) < len(k.kata) {
		for i, b := range daftar {
			if n := k.jumlahCocok(b.teks); n > banyak {
				pilihan, banyak = i, n
			}
		}
	}
	label := ""
	if pilihan >= 0 {
		label = daftar[pilihan].label
		if daftar[pilihan].tampil {
			return label, k.segmen(daftar[pilihan].teks, 150)
		}
	}
	for _, b := range daftar {
		if b.tampil && strings.TrimFunc(b.teks, spasiPython) != "" {
			return label, k.segmen(b.teks, 150)
		}
	}
	return label, []any{}
}

func (k kueriCari) hasil(judul, meta, url, di string, segmen []any, ikon string) map[string]any {
	if judul = rapikanSpasi(judul); judul == "" {
		judul = "(tanpa judul)"
	}
	if segmen == nil {
		segmen = []any{}
	}
	h := map[string]any{"judul": judul, "judul_segmen": k.segmen(potong(judul, 200), 0), "meta": meta, "ditemukan_di": di, "segmen": segmen, "url": url}
	if ikon != "" {
		h["ikon"] = ikon
	}
	return h
}

// url tujuan hasil + ?cari= agar katanya disorot di halaman itu.
func (p *pencarian) url(nama, arg string, id int64, jangkar string, tambahan ...string) (string, error) {
	u, err := p.a.kat.alamat(nama, map[string]any{arg: id})
	u += "?" + strings.Join(append(tambahan, "cari="+sandi(p.kueri.asli, "/")), "&")
	if jangkar != "" {
		u += "#" + jangkar
	}
	return u, err
}

func gabungIsi(pemisah string, a ...string) string {
	return strings.Join(slices.DeleteFunc(a, func(x string) bool { return x == "" }), pemisah)
}

// susun mengubah baris menjadi hasil lewat satu fungsi per baris.
func susun(b []barisCari, total int64, err error, f func(*barisCari) (map[string]any, error)) (int64, []any, error) {
	h := []any{}
	for i := range b {
		x, galat := f(&b[i])
		if galat != nil {
			return 0, nil, galat
		}
		h = append(h, x)
	}
	return total, h, err
}

// ---------- Penyedia ----------

func (a *akun) terpenuhi(syarat *string) bool {
	if syarat == nil {
		return true
	}
	for _, s := range strings.Fields(*syarat) {
		jenis, id, _ := strings.Cut(s, ":")
		if !map[string]bool{"admin": a.admin, "beta": a.kat.Beta, "ada": a.kat.modul(id) != nil, "fitur": a.boleh(id)}[jenis] {
			return false
		}
	}
	return true
}

func cariHalaman(p *pencarian) (int64, []any, error) {
	type calon struct{ nama, ket, lain, url, ikon string }
	daftar, terlihat := []calon{}, map[any]bool{}
	for _, k := range p.a.kelompok() {
		if k.Induk != nil {
			terlihat[k.Induk["id"]] = true
		}
		for _, m := range k.Modul {
			terlihat[m["id"]] = true
		}
	}
	for _, m := range p.a.kat.Modul {
		if !terlihat[m["id"]] {
			continue
		}
		url, err := p.a.kat.urlModul(m)
		if err != nil {
			return 0, nil, err
		}
		daftar = append(daftar, calon{teks(m["nama"]), teks(m["deskripsi"]), strings.ReplaceAll(teks(m["id"]), "_", " "), url, teks(m["ikon"])})
	}
	for _, h := range p.a.kat.HalamanCari {
		if p.a.terpenuhi(h[5]) {
			url, err := p.a.kat.alamat(*h[3], nil)
			if err != nil {
				return 0, nil, err
			}
			daftar = append(daftar, calon{*h[0], *h[1], *h[2], url, *h[4]})
		}
	}
	daftar = slices.DeleteFunc(daftar, func(c calon) bool {
		return p.kueri.jumlahCocok(c.nama+"\n"+c.ket+"\n"+c.lain) < len(p.kueri.kata)
	})
	slices.SortStableFunc(daftar, func(a, b calon) int { return p.kueri.jumlahCocok(b.nama) - p.kueri.jumlahCocok(a.nama) })
	hasil := []any{}
	for i, c := range daftar {
		if int64(i) >= p.mulai && int64(i) < p.mulai+p.batas {
			hasil = append(hasil, p.kueri.hasil(c.nama, c.ket, c.url, "", nil, c.ikon))
		}
	}
	return int64(len(daftar)), hasil, nil
}

func cariLembur(p *pencarian) (int64, []any, error) {
	foto := kumpulan(sambung(" ", LiputanFoto.Keterangan, LiputanFoto.Sumber), "\n", LiputanFoto, LiputanFoto.LiputanID.EQ(Liputan.ID))
	l := Liputan
	b, n, err := p.jalankan([]isiCari{{id: l.ID, judul: l.Judul, tanggal: l.Tanggal, urut: l.Tanggal,
		teks: sambung("\n", l.Judul, l.Tokoh, l.Kegiatan, l.Isi, l.TautanSumber, foto, atauKosong(Spt.Nomor)),
		lain: []StringExpression{l.Isi, l.Tokoh, l.Kegiatan, l.TautanSumber, foto, Spt.Nomor, l.Tanggal},
		dari: l.LEFT_JOIN(Spt, Spt.ID.EQ(l.SptID)), syarat: p.a.syaratTim(l.Tim, "arsip_liputan")}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		di, segmen := p.kueri.rangkum(b.Judul, bidang{"Isi berita", b.L1, true}, bidang{"Tokoh", b.L2, true}, bidang{"Kegiatan", b.L3, true},
			bidang{"Tautan sumber", b.L4, true}, bidang{"Foto", b.L5, true}, bidang{"Nomor SPT", b.L6, true}, bidang{"Tanggal", b.L7, false})
		jangkar := map[string]string{"Isi berita": "f-isi", "Tautan sumber": "f-tautan_sumber", "Foto": "bagian-foto"}[di]
		url, err := p.url("arsip_liputan.detail", "liputan_id", b.ID, jangkar)
		return p.kueri.hasil(b.Judul, gabungIsi(" · ", tanggalISO(b.L7, b.L7), gabungIsi(" – ", b.L2, b.L3), b.L6), url, di, segmen, ""), err
	})
}

func cariSpt(p *pencarian) (int64, []any, error) {
	jenis := []Expression{}
	for _, x := range [][2]string{{"pecah", "pemecah_spt"}, {"buat", "buat_spt"}} {
		if p.a.boleh(x[1]) {
			jenis = append(jenis, String(x[0]))
		}
	}
	if len(jenis) == 0 {
		return 0, nil, nil
	}
	s, t := Spt, SptBatch
	b, n, err := p.jalankan([]isiCari{{id: s.ID, id2: COALESCE(SptBuat.ID, Int(0)), judul: s.Nomor, tanggal: t.Dibuat, urut: t.Dibuat,
		teks: sambung("\n", s.Nomor, atauKosong(s.Cuplikan), t.NamaBerkasAsli),
		lain: []StringExpression{s.Cuplikan, t.NamaBerkasAsli, t.Dibuat, teksAngka(t.ID)},
		dari: s.INNER_JOIN(t, t.ID.EQ(s.BatchID)).LEFT_JOIN(SptBuat, SptBuat.BatchID.EQ(t.ID)), syarat: p.a.syaratMilik(t.PenggunaID).AND(t.Jenis.IN(jenis...))}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		di, segmen := p.kueri.rangkum(b.Judul, bidang{"Cuplikan", b.L1, true}, bidang{"Berkas asal", b.L2, true}, bidang{"Tanggal", b.L3, false})
		url, err := "", error(nil)
		if b.ID2 != 0 {
			url, err = p.url("buat_spt.detail", "spt_buat_id", b.ID2, "hasil")
		} else {
			var batch int64
			if _, err := fmt.Sscan(b.L4, &batch); err != nil {
				return nil, err
			}
			url, err = p.url("pemecah_spt.batch", "batch_id", batch, fmt.Sprint("spt-", b.ID))
		}
		return p.kueri.hasil(b.Judul, waktuSingkat(b.L3, p.kini)+" · "+b.L2, url, di, segmen, ""), err
	})
}

func cariMateri(p *pencarian) (int64, []any, error) {
	m, i, t := MateriPodcast, MateriInstansi, MateriPertanyaan
	tim := p.a.syaratTim(m.Tim, "materi_podcast")
	kosong := String("")
	b, n, err := p.jalankan([]isiCari{
		{jenis: "materi", tingkat: 0, id: m.ID, id2: Int(0), judul: m.Judul, teks: sambung("\n", m.Judul, m.Keterangan), tanggal: m.Diubah, urut: m.Diubah,
			lain: []StringExpression{m.Judul, kosong, m.Keterangan}, dari: m, syarat: tim},
		{jenis: "instansi", tingkat: 1, id: m.ID, id2: i.ID, judul: i.Nama, teks: i.Nama, tanggal: m.Diubah, urut: m.Diubah,
			lain: []StringExpression{m.Judul, i.Nama}, dari: i.INNER_JOIN(m, m.ID.EQ(i.MateriID)), syarat: tim},
		{jenis: "pertanyaan", tingkat: 2, id: m.ID, id2: t.ID, judul: t.Teks, teks: sambung("\n", i.Nama, t.Teks, t.Jawaban), tanggal: m.Diubah, urut: m.Diubah,
			lain: []StringExpression{m.Judul, i.Nama, kosong, t.Jawaban, urutTeks(i.ID)},
			dari: t.INNER_JOIN(i, i.ID.EQ(t.InstansiID)).INNER_JOIN(m, m.ID.EQ(i.MateriID)), syarat: tim},
	}, p.kueri.skor(qJudul).DESC(), qUrut.DESC(), qTingkat, StringColumn("l5"), qID2)
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		k := p.kueri
		switch b.Jenis {
		case "materi":
			di, segmen := k.rangkum(b.Judul, bidang{"Keterangan", b.L3, true})
			url, err := p.url("materi_podcast.detail", "materi_id", b.ID, "")
			if b.L3 == "" {
				b.L3 = "Materi"
			}
			return k.hasil(b.Judul, b.L3, url, di, segmen, ""), err
		case "instansi":
			url, err := p.url("materi_podcast.baca", "materi_id", b.ID, fmt.Sprint("instansi-", b.ID2))
			return k.hasil(b.Judul, "Instansi · "+b.L1, url, "", nil, ""), err
		}
		di, segmen := k.rangkum(b.Judul, bidang{"Jawaban", jawabanPolos(b.L4), true}, bidang{"Instansi", b.L2, true})
		url, err := p.url("materi_podcast.baca", "materi_id", b.ID, fmt.Sprint("pertanyaan-", b.ID2))
		return k.hasil(b.Judul, b.L2+" · "+b.L1, url, di, segmen, ""), err
	})
}

func cariKontak(p *pencarian) (int64, []any, error) {
	o, t, k := Opd, OpdPertanyaan, OpdKontak
	isi := sambung("\n", o.Pj, kumpulan(sambung(" ", k.Nama, k.Jabatan), ", ", k, k.OpdID.EQ(o.ID)))
	b, n, err := p.jalankan([]isiCari{
		{jenis: "opd", tingkat: 0, id: o.ID, judul: o.Nama, teks: sambung("\n", o.Nama, isi, String("")), lain: []StringExpression{isi}, dari: o},
		{jenis: "pertanyaan", tingkat: 1, id: t.ID, judul: t.Perihal, teks: sambung("\n", t.Perihal, t.Pertanyaan, t.Jawaban),
			lain: []StringExpression{t.Pertanyaan, t.Jawaban, o.Nama}, dari: t.INNER_JOIN(o, o.ID.EQ(t.OpdID))},
	})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		if b.Jenis == "opd" {
			di, segmen := p.kueri.rangkum(b.Judul, bidang{"Kontak", strings.ReplaceAll(strings.TrimFunc(b.L1, spasiPython), "\n", " · "), true})
			url, err := p.url("kontak_opd.dasbor", "opd_id", b.ID, "")
			return p.kueri.hasil(b.Judul, "OPD", url, di, segmen, "kontak"), err
		}
		di, segmen := p.kueri.rangkum(b.Judul, bidang{"Pertanyaan", b.L1, true}, bidang{"Jawaban", b.L2, true})
		url, err := p.url("kontak_opd.pertanyaan", "pertanyaan_id", b.ID, "")
		return p.kueri.hasil(b.Judul, b.L3, url, di, segmen, "tanya-jawab"), err
	})
}

func cariBoardingPass(p *pencarian) (int64, []any, error) {
	t := BoardingPass
	b, n, err := p.jalankan([]isiCari{{id: t.ID, judul: t.Nomor, teks: sambung(" ", t.Nomor, t.Kepada, t.Maskapai, t.Penerbangan), tanggal: t.TanggalSurat,
		lain: []StringExpression{t.TanggalSurat, t.Kepada, t.Penerbangan}, dari: t, syarat: p.a.syaratMilik(t.PenggunaID)}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		var orang []struct{ Nama string }
		if b.L3 != "" {
			if err := json.Unmarshal([]byte(b.L3), &orang); err != nil {
				return nil, err
			}
		}
		nama := []string{}
		for _, o := range orang {
			nama = append(nama, o.Nama)
		}
		url, err := p.url("boarding_pass.detail", "surat_id", b.ID, "")
		return p.kueri.hasil("Surat boarding pass "+b.Judul, gabungIsi(" · ", tanggalISO(b.L1, ""), b.L2, strings.Join(nama, ", ")), url, "", nil, ""), err
	})
}

func cariJadwal(p *pencarian) (int64, []any, error) {
	t := JadwalKegiatan
	b, n, err := p.jalankan([]isiCari{{id: t.ID, judul: t.Judul, teks: t.Cuplikan, urut: t.TanggalAwal, lain: []StringExpression{t.TanggalAwal, t.TanggalAkhir}, dari: t}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		url, err := p.url("jadwal_kegiatan.detail", "jadwal_id", b.ID, "")
		return p.kueri.hasil(b.Judul, rentangTanggal(b.L1, b.L2), url, "", nil, ""), err
	})
}

func cariSambutan(p *pencarian) (int64, []any, error) {
	t := KataSambutan
	b, n, err := p.jalankan([]isiCari{{id: t.ID, judul: t.Judul, teks: sambung(" ", t.Judul, t.Cuplikan), urut: t.Diubah, lain: []StringExpression{t.Cuplikan, t.Diubah}, dari: t}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		di, segmen := p.kueri.rangkum(b.Judul, bidang{"Isi naskah", b.L1, true})
		url, err := p.url("kata_sambutan.detail", "naskah_id", b.ID, "")
		return p.kueri.hasil(b.Judul, waktuSingkat(b.L2, p.kini), url, di, segmen, ""), err
	})
}

func cariDisposisi(p *pencarian) (int64, []any, error) {
	t := SuratDisposisi
	kolom := map[string]StringExpression{"indeks": t.Indeks, "kode": t.Kode, "nomor_urut": t.NomorUrut, "tgl_penyelesaian": t.TglPenyelesaian,
		"perihal": t.Perihal, "asal": t.Asal, "tanggal": t.Tanggal, "nomor": t.Nomor, "lampiran": t.Lampiran}
	semua, label := []StringExpression{}, []string{}
	lain := []StringExpression{}
	for _, k := range p.a.kat.KolomDisposisi {
		x := kolom[k[0]]
		if x == nil {
			return 0, nil, fmt.Errorf("kolom Surat Disposisi %q belum dikenal program inti", k[0])
		}
		semua = append(semua, x)
		if k[0] != "perihal" {
			lain, label = append(lain, x), append(label, k[1])
		}
	}
	meta := sambung("\x00", t.NomorUrut, t.Asal, t.Diubah)
	b, n, err := p.jalankan([]isiCari{{id: t.ID, judul: t.Perihal, teks: sambung(" ", semua...), urut: t.Diubah, lain: append(lain, meta), dari: t}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		isi := []bidang{}
		for i, l := range label {
			isi = append(isi, bidang{l, b.lain(i), true})
		}
		di, segmen := p.kueri.rangkum(b.Judul, isi...)
		m := strings.Split(b.lain(len(label)), "\x00")
		url, err := p.url("surat_disposisi.detail", "disposisi_id", b.ID, "")
		return p.kueri.hasil(b.Judul, gabungIsi(" · ", m[0], m[1], waktuSingkat(m[2], p.kini)), url, di, segmen, ""), err
	})
}

func cariPresensi(p *pencarian) (int64, []any, error) {
	k, o, s := PresensiPaket, PresensiPegawai, SptPetugas
	bulan := CASE(SUBSTR(k.Bulan, Int(6)))
	for i, n := range namaBulan {
		bulan = bulan.WHEN(String(fmt.Sprintf("%02d", i+1))).THEN(String(n))
	}
	judul := sambung(" ", String("presensi"), StringExp(bulan), SUBSTR(k.Bulan, Int(1), Int(4)))
	orang := kumpulan(sambung(" ", StringExp(COALESCE(s.Nama, o.Nama)), StringExp(COALESCE(s.Nip, o.Nip))), ", ",
		o.LEFT_JOIN(s, s.ID.EQ(o.PetugasID)), o.PaketID.EQ(k.ID))
	jumlah := SELECT(COUNT(STAR)).FROM(o).WHERE(o.PaketID.EQ(k.ID))
	b, n, err := p.jalankan([]isiCari{{id: k.ID, id2: jumlah, judul: judul, teks: sambung(" ", judul, k.NotaNomor, k.PengantarNomor, orang), urut: k.Bulan,
		lain: []StringExpression{k.Bulan}, dari: k, syarat: p.a.syaratMilik(k.PenggunaID)}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		url, err := p.url("presensi_mandiri.detail", "paket_id", b.ID, "")
		return p.kueri.hasil("Presensi "+periodeTeks(b.L1), fmt.Sprint(b.ID2, " pegawai"), url, "", nil, ""), err
	})
}

func cariAbsensi(p *pencarian) (int64, []any, error) {
	t := AbsensiOS
	b, n, err := p.jalankan([]isiCari{{id: t.ID, judul: t.Bulan, teks: sambung(" ", t.Cuplikan, t.Nomor), urut: t.Bulan,
		lain: []StringExpression{t.Cuplikan, t.Nomor, t.Diubah}, dari: t}}, qUrut.DESC())
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		judul := "Absensi OS " + periodeTeks(b.Judul)
		di, segmen := p.kueri.rangkum(judul, bidang{"Pegawai", b.L1, true}, bidang{"Nomor nota", b.L2, true})
		url, err := p.url("absensi_os.detail", "absensi_id", b.ID, "")
		return p.kueri.hasil(judul, waktuSingkat(b.L3, p.kini), url, di, segmen, ""), err
	})
}

func cariGabung(p *pencarian) (int64, []any, error) {
	t := GabungHasil
	b, n, err := p.jalankan([]isiCari{{id: t.ID, judul: t.NamaBerkas, teks: t.NamaBerkas, tanggal: t.Dibuat, urut: t.Dibuat,
		lain: []StringExpression{t.Dibuat, teksAngka(t.JumlahHalaman), teksAngka(t.JumlahBerkas)}, dari: t, syarat: p.a.syaratMilik(t.PenggunaID)}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		url, err := p.url("gabung_dokumen.hasil", "hasil_id", b.ID, "")
		return p.kueri.hasil(b.Judul, fmt.Sprintf("%s · %s halaman dari %s berkas", waktuSingkat(b.L1, p.kini), b.L2, b.L3), url, "", nil, ""), err
	})
}

func cariLog(p *pencarian) (int64, []any, error) {
	l, x := LogProses, LogProses.AS("x")
	nama := CASE(l.Modul)
	for _, m := range p.a.kat.Modul {
		nama = nama.WHEN(String(teks(m["id"]))).THEN(String(teks(m["nama"])))
	}
	for id, n := range p.a.kat.SumberLog {
		nama = nama.WHEN(String(id)).THEN(String(n))
	}
	lebihBaru := SELECT(COUNT(STAR)).FROM(x).WHERE(x.PenggunaID.EQ(l.PenggunaID).AND(x.ID.GT(l.ID)))
	b, n, err := p.jalankan([]isiCari{{id: l.ID, id2: lebihBaru, judul: l.Aksi, tanggal: l.Waktu,
		teks: sambung("\n", l.Modul, StringExp(nama.ELSE(l.Modul)), l.Aksi, atauKosong(l.Detail), atauKosong(l.Lokasi)),
		lain: []StringExpression{l.Detail, l.Lokasi, l.Modul, l.Waktu, l.Status}, dari: l, syarat: l.PenggunaID.EQ(Int(p.a.id))}})
	return susun(b, n, err, func(b *barisCari) (map[string]any, error) {
		sumber := p.a.kat.namaSumber(b.L3)
		di, segmen := p.kueri.rangkum(b.Judul, bidang{"Detail", b.L1, true}, bidang{"Lokasi", b.L2, true}, bidang{"Modul", sumber, true})
		gagal := ""
		if b.L5 == "gagal" {
			gagal = "Gagal"
		}
		url, err := p.a.kat.alamat("utama.log", nil)
		url += fmt.Sprintf("?hal=%d&cari=%s#log-%d", b.ID2/logPerHalaman+1, sandi(p.kueri.asli, "/"), b.ID)
		return p.kueri.hasil(b.Judul, gabungIsi(" · ", waktuSingkat(b.L4, p.kini), sumber, gagal), url, di, segmen, ""), err
	})
}

// cariSemua menjalankan semua penyedia yang alatnya boleh dipakai. dipilih = hanya kelompok itu yang diambil hasilnya; yang lain
// cukup jumlahnya.
func (g *gerbang) cariSemua(ctx context.Context, a *akun, teks string, batas int64, dipilih string, mulai int64) (kueriCari, []map[string]any, error) {
	p := pencarian{ctx: ctx, d: g.data, a: a, kueri: uraiCari(teks), kini: time.Now()}
	hasil := []map[string]any{}
	if p.kueri.kosong() {
		return p.kueri, hasil, nil
	}
	// Berurutan: pernah dicoba serentak, tidak lebih cepat (waktunya habis di prosesor untuk menyiapkan SQL)
	for _, x := range a.penyedia() {
		f := penyedia[x.ID]
		if f == nil {
			return p.kueri, nil, fmt.Errorf("penyedia Cari %q belum dikenal program inti", x.ID)
		}
		p.batas, p.mulai = batas, mulai
		lain := dipilih != "" && dipilih != x.ID // kelompok lain hanya perlu jumlahnya
		if lain {
			p.batas, p.mulai = 1, 0
		}
		total, h, err := f(&p)
		if err != nil {
			return p.kueri, nil, fmt.Errorf("cari %s: %w", x.ID, err)
		}
		if total == 0 {
			continue
		}
		if lain {
			h = []any{}
		}
		hasil = append(hasil, map[string]any{"id": x.ID, "label": x.Label, "ikon": x.Ikon, "total": total, "hasil": h})
	}
	return p.kueri, hasil, nil
}

func (a *akun) penyedia() []keteranganPenyedia {
	h := []keteranganPenyedia{}
	for _, x := range a.kat.Penyedia {
		if x.Modul == "" || a.boleh(x.Modul) {
			h = append(h, x)
		}
	}
	return h
}
