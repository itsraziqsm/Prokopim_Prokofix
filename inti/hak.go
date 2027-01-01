package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"slices"

	"prokopim/tabel/model"

	. "github.com/go-jet/jet/v2/sqlite"

	. "prokopim/tabel/table"
)

// Hak satu akun: alat yang boleh dipakai dan data yang boleh dilihat. Dibaca dari database di setiap permintaan, tidak pernah dari
// cookie, lalu dikirim ke Python (untukPython) yang memakainya lewat app/fitur.py dan app/akses.py.
type akun struct {
	*model.Pengguna
	id       int64
	admin    bool
	kat      *katalog
	fitur    map[string]bool
	tambahan map[string][]string // alat data tim -> tim lain yang diizinkan Admin
}

func (d *basisData) akun(ctx context.Context, kat *katalog, p *model.Pengguna) (*akun, error) {
	a := &akun{Pengguna: p, id: *p.ID, admin: p.Peran == peranAdmin, kat: kat, fitur: map[string]bool{}, tambahan: map[string][]string{}}
	if a.admin {
		return a, nil // Admin: semua alat, semua data
	}
	var f []model.AksesFitur
	if err := SELECT(AksesFitur.AllColumns).FROM(AksesFitur).WHERE(AksesFitur.PenggunaID.EQ(Int(a.id))).QueryContext(ctx, d.db, &f); err != nil {
		return nil, err
	}
	for _, x := range f {
		a.fitur[x.Modul] = true
	}
	var t []model.AksesTambahan
	err := SELECT(AksesTambahan.AllColumns).FROM(AksesTambahan).WHERE(AksesTambahan.PenggunaID.EQ(Int(a.id))).QueryContext(ctx, d.db, &t)
	for _, x := range t {
		if _, sah := kat.Peran[x.Tim]; sah && slices.Contains(kat.AlatTim, x.Modul) {
			a.tambahan[x.Modul] = append(a.tambahan[x.Modul], x.Tim)
		}
	}
	return a, err
}

// boleh: alatnya ada (beta tidak ada di server, juga untuk Admin) dan diberikan ke akun ini.
func (a *akun) boleh(id string) bool {
	return a.kat.modul(id) != nil && (a.admin || a.fitur[id])
}

// bolehSemat: kartu alat (bukan judul kelompok) yang boleh dipakai akun ini.
func (a *akun) bolehSemat(id string) bool { return slices.Contains(a.kat.Kartu, id) && a.boleh(id) }

// kelompok = kelompok alat berisi hanya kartu yang boleh dipakai; kelompok tanpa kartu tidak ikut.
func (a *akun) kelompok() []kelompokAlat {
	h := []kelompokAlat{}
	for _, k := range a.kat.Kelompok {
		m := []isiModul{}
		for _, x := range k.Modul {
			if a.boleh(teks(x["id"])) {
				m = append(m, x)
			}
		}
		if len(m) > 0 {
			h = append(h, kelompokAlat{k.Induk, m})
		}
	}
	return h
}

// timTerlihat = tim sendiri, ditambah yang diizinkan Admin untuk alat itu; urutannya sama dengan daftar peran. Tidak berlaku untuk Admin (semua).
func (a *akun) timTerlihat(alat string) []string {
	h := []string{}
	for _, t := range a.kat.UrutanPeran {
		if t == a.Peran || slices.Contains(a.tambahan[alat], t) {
			h = append(h, t)
		}
	}
	return h
}

func (a *akun) syaratTim(kolom StringExpression, alat string) BoolExpression {
	if a.admin {
		return Bool(true)
	}
	boleh := []Expression{}
	for _, t := range a.timTerlihat(alat) {
		boleh = append(boleh, String(t))
	}
	if len(boleh) == 0 { // peran yang tidak dikenal: tidak melihat data tim mana pun
		return Bool(false)
	}
	return kolom.IN(boleh...)
}

// untukPython = isi header X-Inti-Akun (base64: header hanya boleh berisi ASCII).
func (a *akun) untukPython(sematan []string) string {
	fitur, tim := []string{}, map[string][]string{}
	for _, x := range a.kat.Kartu {
		if a.boleh(x) {
			fitur = append(fitur, x)
		}
	}
	for _, x := range a.kat.AlatTim {
		tim[x] = a.timTerlihat(x)
	}
	b, _ := json.Marshal(map[string]any{"id": a.id, "admin": a.admin, "fitur": fitur, "tim": tim, "sematan": sematan})
	return base64.StdEncoding.EncodeToString(b)
}

// syaratMilik menyaring data pribadi: hanya pembuatnya; Admin melihat semua.
func (a *akun) syaratMilik(kolom IntegerExpression) BoolExpression {
	if a.admin {
		return Bool(true)
	}
	return kolom.EQ(Int(a.id))
}
