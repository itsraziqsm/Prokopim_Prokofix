// Program inti Super App Prokopim: satu-satunya pintu masuk aplikasi (docs/rencana-go.md).
//
//	go -C inti build -o ../bin/     membuat bin/prokopim (Windows: bin\prokopim.exe)
//	bin/prokopim                    port otomatis; atau: bin/prokopim 8080
//
// Program ini menyiapkan database, menyalakan aplikasi Python, melayani CSS/JS/gambar, mengurus login & hak akses, lalu meneruskan
// halaman lainnya ke Python.
//
//	bin/prokopim reset-sandi NAMA   lupa kata sandi
//
// python run.py = membangun lalu menjalankan program ini dengan -kembang.
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strconv"
	"syscall"
	"time"
)

const host = "127.0.0.1" // hanya dari komputer ini; dunia luar masuk lewat Cloudflare Tunnel/nginx

// Dicoba berurutan: di Windows port tertentu bisa dicadangkan Hyper-V/WSL.
var portCadangan = []int{5000, 8000, 8080, 8765, 5050, 3000, 0} // 0 = dipilihkan sistem operasi

func main() {
	log.SetFlags(log.Ltime)
	log.SetPrefix("inti: ")
	if err := jalankan(); err != nil {
		fmt.Fprintln(os.Stderr, "\n  "+err.Error())
		os.Exit(1)
	}
}

func jalankan() error {
	akarBendera := flag.String("akar", "", "folder proyek (bawaan: dicari dari letak program)")
	instance := flag.String("instance", "", "folder data (bawaan: instance/ di folder proyek)")
	python := flag.String("python", os.Getenv("SUPERAPP_PYTHON"), "program Python (bawaan: .venv, venv, lalu PATH)")
	perintah := flag.String("perintah", os.Getenv("SUPERAPP_PERINTAH_PYTHON"),
		"perintah lengkap pengganti server Python bawaan; {port} diganti otomatis")
	pythonDi := flag.String("python-di", "", "pakai server Python yang SUDAH menyala di alamat ini (127.0.0.1:PORT), dengan kunci yang sama di "+
		"SUPERAPP_KUNCI_INTI; tidak dijaga dan tidak dimatikan dari sini (dipakai uji)")
	port := flag.Int("port", 0, "port tertentu (boleh juga ditulis tanpa -port)")
	kembang := flag.Bool("kembang", false, "muat ulang Python otomatis saat kodenya diubah")
	flag.Parse()
	reset := flag.Arg(0) == "reset-sandi"
	if reset && flag.NArg() != 2 {
		return errors.New("cara memakai: prokopim reset-sandi NAMA_PENGGUNA")
	}
	if flag.NArg() > 0 && !reset {
		p, err := strconv.Atoi(flag.Arg(0))
		if err != nil || p < 1 || p > 65535 {
			return fmt.Errorf("port %q tidak sah. Contoh: prokopim 8080", flag.Arg(0))
		}
		*port = p
	}

	akar, err := cariAkar(*akarBendera)
	if err != nil {
		return err
	}
	folderData := *instance
	if folderData == "" {
		folderData = filepath.Join(akar, "instance")
	}
	if folderData, err = filepath.Abs(folderData); err != nil {
		return err
	}
	if reset {
		return resetSandi(filepath.Join(folderData, "superapp.db"), flag.Arg(1))
	}
	pendengar, err := bukaPort(*port)
	if err != nil {
		return err
	}
	defer pendengar.Close()

	// Skema database milik program ini: dibuat atau diperbarui SEBELUM Python menyala
	database, err := siapkanSkema(folderData)
	if err != nil {
		return fmt.Errorf("database tidak bisa disiapkan: %w", err)
	}

	py, err := nyalakanPython(opsiPython{akar: akar, instance: *instance, python: *python, perintah: *perintah, alamat: *pythonDi, kembang: *kembang})
	if err != nil {
		return err
	}
	defer py.hentikan()
	if !berkasSama(database, py.ket.Database) { // mis. -perintah dengan folder data lain
		return fmt.Errorf("Python memakai database lain (%s). Samakan dengan pilihan -instance", py.ket.Database)
	}

	https := py.ket.Https
	statis := &berkasStatis{folder: filepath.Join(akar, "app", "static")}
	g, err := buatGerbang(py.ket, &templat{folder: filepath.Join(akar, "app", "templates"), statis: statis, kembang: *kembang})
	if err != nil {
		return fmt.Errorf("data aplikasi tidak bisa dibuka: %w", err)
	}
	defer g.data.db.Close()
	g.teruskan = buatPenerus(py, https)
	if *kembang {
		g.segarkan = py.keterangan
	}

	server := &http.Server{
		Handler:           pintu(statis, https, g),
		ReadHeaderTimeout: 15 * time.Second, // pengirim yang sengaja lambat tidak menahan sambungan
		IdleTimeout:       2 * time.Minute,
		MaxHeaderBytes:    64 << 10,
		// Tanpa batas waktu keseluruhan: unggahan 200 MB dan pembuatan PDF memang bisa lama
	}
	berhenti, batal := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer batal()
	galat := make(chan error, 1)
	go func() { galat <- server.Serve(pendengar) }()
	fmt.Printf("\n  Super App Prokopim berjalan di:  http://%s\n  Tekan Ctrl+C untuk berhenti.\n\n", pendengar.Addr())

	select {
	case err := <-galat:
		return err
	case <-berhenti.Done():
		batal() // Ctrl+C kedua menghentikan paksa
		ctx, selesai := context.WithTimeout(context.Background(), 20*time.Second)
		defer selesai()
		if err := server.Shutdown(ctx); errors.Is(err, context.DeadlineExceeded) {
			log.Print("masih ada permintaan berjalan setelah 20 detik; dihentikan")
		}
		return nil
	}
}

func bukaPort(diminta int) (net.Listener, error) {
	daftar := portCadangan
	if diminta != 0 {
		daftar = []int{diminta}
	}
	for _, p := range daftar {
		if l, err := net.Listen("tcp", net.JoinHostPort(host, strconv.Itoa(p))); err == nil {
			return l, nil
		}
	}
	return nil, fmt.Errorf("port %d tidak bisa dipakai. Coba port lain, misalnya: prokopim 8080", diminta)
}

// cariAkar mencari folder proyek (berisi run.py dan app/) dari letak program lalu dari folder kerja, naik ke atas.
func cariAkar(diminta string) (string, error) {
	var awal []string
	if diminta != "" {
		awal = []string{diminta}
	} else {
		if p, err := os.Executable(); err == nil {
			awal = append(awal, filepath.Dir(p))
		}
		if k, err := os.Getwd(); err == nil {
			awal = append(awal, k)
		}
	}
	for _, f := range awal {
		f, err := filepath.Abs(f)
		if err != nil {
			continue
		}
		for {
			if ada(filepath.Join(f, "run.py")) && ada(filepath.Join(f, "app", "di_belakang.py")) {
				return f, nil
			}
			atas := filepath.Dir(f)
			if atas == f || diminta != "" {
				break
			}
			f = atas
		}
	}
	return "", errors.New("folder proyek tidak ditemukan. Jalankan dari folder proyek atau pakai -akar FOLDER")
}

func berkasSama(a, b string) bool {
	sa, err := os.Stat(a)
	if err != nil {
		return false
	}
	sb, err := os.Stat(b)
	return err == nil && os.SameFile(sa, sb)
}

func ada(jalur string) bool {
	_, err := os.Stat(jalur)
	return err == nil
}
