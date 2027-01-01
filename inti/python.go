package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
)

const (
	headerKunci  = "X-Inti-Kunci"  // rahasia Go <-> Python; lihat app/di_belakang.py
	headerAlamat = "X-Inti-Alamat" // alamat pengirim yang dilihat Go
	jalurSiap    = "/__inti/siap"

	batasMenyala  = 60 * time.Second // migrasi database di laptop lambat bisa lama
	batasMenunggu = 15 * time.Second // permintaan menunggu selama Python dinyalakan ulang
	batasBerhenti = 10 * time.Second
)

type opsiPython struct {
	akar, instance, python, perintah, alamat string
	kembang                                  bool
}

// prosesPython = aplikasi Python di belakang Go: dinyalakan, dijaga tetap hidup, dan dimatikan dari sini.
type prosesPython struct {
	opsi      opsiPython
	kunci     string
	transport *http.Transport

	ket keteranganPython // diisi sekali, saat pertama kali siap

	mu       sync.Mutex
	alamat   string // "127.0.0.1:port"
	cmd      *exec.Cmd
	napas    io.Closer     // stdin Python: tertutup = Go sudah tidak ada, Python ikut berhenti
	mati     chan struct{} // ditutup saat proses ini berakhir
	berhenti bool
}

func nyalakanPython(o opsiPython) (*prosesPython, error) {
	acak := make([]byte, 32)
	rand.Read(acak)
	p := &prosesPython{opsi: o, kunci: hex.EncodeToString(acak)}
	p.transport = &http.Transport{
		DialContext:        p.hubungi,
		DisableCompression: true, // isi diteruskan apa adanya
		// Satu sambungan per permintaan: di dalam satu komputer hampir tanpa biaya, dan sisa kiriman yang ditolak
		// Python (mis. berkas terlalu besar) tidak mungkin terbaca sebagai permintaan orang lain.
		DisableKeepAlives: true,
	}
	if o.alamat != "" { // sudah menyala: hanya disambungi
		if p.kunci = os.Getenv("SUPERAPP_KUNCI_INTI"); p.kunci == "" {
			return nil, errors.New("-python-di memerlukan SUPERAPP_KUNCI_INTI")
		}
		p.alamat = o.alamat
		return p, p.tungguSiap(o.alamat, nil)
	}
	err := p.mulai()
	for range 2 { // port yang tadi kosong keburu dipakai program lain: coba port berikutnya
		if err == nil || !dipakaiProgramLain(p.alamat) {
			break
		}
		p.matikan()
		err = p.mulai()
	}
	if err != nil {
		p.hentikan()
		return nil, err
	}
	go p.jaga()
	return p, nil
}

func (p *prosesPython) mulai() error {
	port, err := portKosong()
	if err != nil {
		return err
	}
	var argumen []string
	if p.opsi.perintah != "" {
		argumen = strings.Fields(p.opsi.perintah)
		for i := range argumen {
			argumen[i] = strings.ReplaceAll(argumen[i], "{port}", strconv.Itoa(port))
		}
	} else {
		python, err := cariPython(p.opsi.akar, p.opsi.python)
		if err != nil {
			return err
		}
		argumen = []string{python, "-m", "app.di_belakang", strconv.Itoa(port)}
		if p.opsi.instance != "" {
			instance, err := filepath.Abs(p.opsi.instance)
			if err != nil {
				return err
			}
			argumen = append(argumen, "--instance", instance)
		}
		if p.opsi.kembang {
			argumen = append(argumen, "--kembang")
		}
	}
	cmd := exec.Command(argumen[0], argumen[1:]...)
	cmd.Dir = p.opsi.akar
	// Rahasia lewat variabel lingkungan, bukan argumen: argumen terlihat di daftar proses
	cmd.Env = append(os.Environ(), "SUPERAPP_KUNCI_INTI="+p.kunci, "PYTHONUNBUFFERED=1")
	cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
	napas, err := cmd.StdinPipe()
	if err != nil {
		return err
	}

	p.mu.Lock()
	if p.berhenti {
		p.mu.Unlock()
		return errors.New("sedang berhenti")
	}
	if err := cmd.Start(); err != nil {
		p.mu.Unlock()
		return fmt.Errorf("Python tidak bisa dijalankan (%s): %w", argumen[0], err)
	}
	mati := make(chan struct{})
	p.cmd, p.napas, p.mati = cmd, napas, mati
	p.alamat = net.JoinHostPort(host, strconv.Itoa(port))
	alamat := p.alamat
	p.mu.Unlock()
	go func() { cmd.Wait(); close(mati) }()
	return p.tungguSiap(alamat, mati)
}

var (
	errBukanAplikasi = errors.New("bukan aplikasi ini atau kuncinya tidak cocok")
	klienSiap        = http.Client{Timeout: 5 * time.Second, Transport: &http.Transport{DisableKeepAlives: true}}
)

// tanya meminta setelan dan katalog dari Python.
func (p *prosesPython) tanya(alamat string) (ket keteranganPython, err error) {
	r, _ := http.NewRequest("GET", "http://"+alamat+jalurSiap, nil)
	r.Header.Set(headerKunci, p.kunci)
	j, err := klienSiap.Do(r)
	if err != nil {
		return ket, err
	}
	defer j.Body.Close()
	err = json.NewDecoder(io.LimitReader(j.Body, 4<<20)).Decode(&ket)
	if j.StatusCode != http.StatusOK || err != nil {
		return ket, fmt.Errorf("server Python menjawab %d, %w", j.StatusCode, errBukanAplikasi)
	}
	return ket, nil
}

func (p *prosesPython) keterangan() (keteranganPython, error) {
	p.mu.Lock()
	alamat := p.alamat
	p.mu.Unlock()
	return p.tanya(alamat)
}

func (p *prosesPython) tungguSiap(alamat string, mati <-chan struct{}) error {
	batas := time.Now().Add(batasMenyala)
	for time.Now().Before(batas) {
		ket, err := p.tanya(alamat)
		if err == nil {
			if p.ket.Database == "" {
				p.ket = ket
			}
			return nil
		}
		if errors.Is(err, errBukanAplikasi) {
			return err
		}
		select {
		case <-mati:
			return errors.New("aplikasi Python berhenti saat dinyalakan; sebabnya ada di pesan di atas.\n" +
				"  Bila paketnya belum terpasang: pip install -r requirements.txt")
		case <-time.After(50 * time.Millisecond):
		}
	}
	return errors.New("aplikasi Python tidak siap dalam satu menit")
}

// jaga menyalakan ulang Python bila berhenti sendiri, dengan jeda yang makin panjang bila terus gagal.
func (p *prosesPython) jaga() {
	jeda := time.Second
	for {
		p.mu.Lock()
		mati := p.mati
		p.mu.Unlock()
		mulai := time.Now()
		<-mati
		if time.Since(mulai) > time.Minute {
			jeda = time.Second
		}
		for {
			p.mu.Lock()
			selesai := p.berhenti
			p.mu.Unlock()
			if selesai {
				return
			}
			log.Printf("aplikasi Python berhenti; dinyalakan ulang dalam %s", jeda)
			time.Sleep(jeda)
			jeda = min(jeda*2, 30*time.Second)
			if err := p.mulai(); err == nil {
				log.Print("aplikasi Python menyala lagi")
				break
			} else if p.masihHidup() { // menyala tetapi tidak siap: hentikan dulu sebelum mencoba lagi
				log.Print(err)
				p.matikan()
			}
		}
	}
}

func (p *prosesPython) masihHidup() bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.mati == nil {
		return false
	}
	select {
	case <-p.mati:
		return false
	default:
		return true
	}
}

func (p *prosesPython) hentikan() {
	p.mu.Lock()
	p.berhenti = true
	p.mu.Unlock()
	p.matikan()
}

func (p *prosesPython) matikan() {
	p.mu.Lock()
	cmd, napas, mati := p.cmd, p.napas, p.mati
	p.mu.Unlock()
	if cmd == nil {
		return
	}
	napas.Close()                       // cara yang berlaku di semua sistem operasi (app/di_belakang.py)
	cmd.Process.Signal(syscall.SIGTERM) // untuk perintah pengganti seperti gunicorn; di Windows tidak berpengaruh
	select {
	case <-mati:
	case <-time.After(batasBerhenti):
		cmd.Process.Kill()
		<-mati
	}
}

// hubungi membuka sambungan ke Python. Selama Python dinyalakan ulang (mis. kode baru saja disimpan), permintaan
// menunggu sebentar alih-alih langsung gagal. Aman diulang: belum ada apa pun yang terkirim.
func (p *prosesPython) hubungi(ctx context.Context, _, _ string) (net.Conn, error) {
	ctx, batal := context.WithTimeout(ctx, batasMenunggu)
	defer batal()
	for {
		p.mu.Lock()
		alamat := p.alamat
		p.mu.Unlock()
		var d net.Dialer
		s, err := d.DialContext(ctx, "tcp", alamat)
		if err == nil {
			return s, nil
		}
		select {
		case <-ctx.Done():
			return nil, err
		case <-time.After(100 * time.Millisecond):
		}
	}
}

// dipakaiProgramLain: Python kita gagal menyala, tetapi portnya tetap menjawab.
func dipakaiProgramLain(alamat string) bool {
	s, err := net.DialTimeout("tcp", alamat, time.Second)
	if err != nil {
		return false
	}
	s.Close()
	return true
}

func portKosong() (int, error) {
	l, err := net.Listen("tcp", host+":0")
	if err != nil {
		return 0, err
	}
	defer l.Close()
	return l.Addr().(*net.TCPAddr).Port, nil
}

// cariPython: pilihan pengguna, lalu lingkungan virtual di folder proyek, lalu yang terpasang di komputer.
func cariPython(akar, diminta string) (string, error) {
	if diminta != "" {
		return exec.LookPath(diminta)
	}
	dalam, nama := filepath.Join("bin", "python"), []string{"python3", "python"}
	if runtime.GOOS == "windows" {
		dalam, nama = filepath.Join("Scripts", "python.exe"), []string{"python", "py"}
	}
	for _, v := range []string{".venv", "venv"} {
		if j := filepath.Join(akar, v, dalam); ada(j) {
			return j, nil
		}
	}
	for _, n := range nama {
		if j, err := exec.LookPath(n); err == nil {
			return j, nil
		}
	}
	return "", errors.New("Python tidak ditemukan. Pasang Python 3.10+ atau pakai -python LOKASI")
}
