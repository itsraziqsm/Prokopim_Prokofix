package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

// Tanggal & sapaan Bahasa Indonesia (format waktu_singkat sama dengan app/waktu.py) dan umur cadangan terakhir.

var (
	namaHari  = []string{"Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"} // urutan time.Weekday
	namaBulan = []string{"Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"}
)

const polaWaktu = "2006-01-02 15:04:05"

func sapaan(jam int) string {
	switch {
	case jam >= 4 && jam < 11:
		return "Selamat pagi"
	case jam >= 11 && jam < 15:
		return "Selamat siang"
	case jam >= 15 && jam < 18:
		return "Selamat sore"
	}
	return "Selamat malam"
}

func tanggalPanjang(w time.Time) string { // "15 November 2026"
	return fmt.Sprintf("%d %s %d", w.Day(), namaBulan[w.Month()-1], w.Year())
}

// tanggalISO: "2026-11-15" -> "15 November 2026"; teks lain -> bawaan.
func tanggalISO(t, bawaan string) string {
	if w, err := time.Parse(time.DateOnly, t); err == nil {
		return tanggalPanjang(w)
	}
	return bawaan
}

// waktuSingkat: "Hari ini, 03.09" / "Kemarin, 03.09" / "12 Nov 2026, 03.09"; teks yang bukan waktu dikembalikan apa adanya.
func waktuSingkat(t string, kini time.Time) string {
	w, err := time.Parse(polaWaktu, t)
	if err != nil {
		return t
	}
	jam := w.Format("15.04")
	switch w.Format(time.DateOnly) {
	case kini.Format(time.DateOnly):
		return "Hari ini, " + jam
	case kini.AddDate(0, 0, -1).Format(time.DateOnly):
		return "Kemarin, " + jam
	}
	return fmt.Sprintf("%d %s %d, %s", w.Day(), namaBulan[w.Month()-1][:3], w.Year(), jam)
}

// periodeTeks: "2026-09" -> "September 2026".
func periodeTeks(bulan string) string {
	w, err := time.Parse("2006-01", bulan)
	if err != nil {
		return bulan
	}
	return fmt.Sprintf("%s %d", namaBulan[w.Month()-1], w.Year())
}

// rentangTanggal: "24 Desember 2026" | "24 - 26 Desember 2026" | "30 November - 2 Desember 2026" (rentang() di Jadwal Kegiatan).
func rentangTanggal(awal, akhir string) string {
	if awal > akhir {
		awal, akhir = akhir, awal
	}
	a, err1 := time.Parse(time.DateOnly, awal)
	b, err2 := time.Parse(time.DateOnly, akhir)
	if err1 != nil || err2 != nil {
		return ""
	}
	if a.Equal(b) {
		return tanggalPanjang(b)
	}
	t := fmt.Sprint(a.Day())
	if a.Year() != b.Year() || a.Month() != b.Month() {
		t += " " + namaBulan[a.Month()-1]
	}
	if a.Year() != b.Year() {
		t += fmt.Sprint(" ", a.Year())
	}
	return t + " - " + tanggalPanjang(b)
}

var polaCadangan = regexp.MustCompile(`^cadangan-(lengkap|database|sebelum-pulihkan)-\d{4}-\d{2}-\d{2}-\d{4}(-\d{1,3})?\.zip$`)

// perluCadangan: belum ada cadangan, atau yang terakhir lebih dari 7 hari yang lalu.
func perluCadangan(instance string, kini time.Time) bool {
	folder := filepath.Join(instance, "cadangan", "berkas")
	isi, _ := os.ReadDir(folder)
	terakhir, nama := "", ""
	for _, b := range isi {
		if !polaCadangan.MatchString(b.Name()) || !b.Type().IsRegular() {
			continue
		}
		var info struct {
			Dibuat *string `json:"dibuat_lokal"`
		}
		jalur := filepath.Join(folder, b.Name())
		if c, err := os.ReadFile(strings.TrimSuffix(jalur, ".zip") + ".json"); err == nil {
			json.Unmarshal(c, &info)
		}
		dibuat := ""
		if info.Dibuat != nil {
			dibuat = *info.Dibuat
		} else if s, err := b.Info(); err == nil {
			dibuat = s.ModTime().Format(polaWaktu)
		}
		if dibuat > terakhir || dibuat == terakhir && b.Name() > nama {
			terakhir, nama = dibuat, b.Name()
		}
	}
	w, err := time.ParseInLocation(polaWaktu, terakhir, time.Local)
	return err != nil || kini.Sub(w) > 7*24*time.Hour
}
