package main

import (
	"bufio"
	"context"
	"errors"
	"fmt"
	"os"
	"strings"

	"golang.org/x/term"
)

// resetSandi = perintah terminal untuk yang lupa kata sandi:  prokopim reset-sandi <nama_pengguna>
// Aplikasi boleh sedang berjalan. Semua perangkat yang masuk dengan akun itu otomatis keluar.
func resetSandi(database, namaPengguna string) error {
	data, err := bukaData(database)
	if err != nil {
		return err
	}
	defer data.db.Close()
	ctx := context.Background()
	p, err := data.penggunaBernama(ctx, namaPengguna)
	if err != nil {
		return err
	}
	if p == nil {
		return fmt.Errorf("pengguna %q tidak ditemukan", namaPengguna)
	}
	var sandi, ulang string
	if term.IsTerminal(int(os.Stdin.Fd())) { // ketikan tidak ditampilkan
		if sandi, err = tanyaSandi("Kata sandi baru: "); err != nil {
			return err
		}
		if ulang, err = tanyaSandi("Ulangi kata sandi: "); err != nil {
			return err
		}
	} else { // dikirim lewat pipa: satu baris
		baris, err := bufio.NewReader(os.Stdin).ReadString('\n')
		if baris == "" && err != nil {
			return errors.New("kata sandi baru tidak dikirim")
		}
		sandi = strings.TrimRight(baris, "\r\n")
		ulang = sandi
	}
	if pesan := cekSandiBaru(sandi, ulang, p.NamaPengguna); pesan != "" {
		return errors.New(pesan)
	}
	if err := data.gantiSandi(ctx, int64(*p.ID), hashSandi(sandi), acak(16)); err != nil {
		return err
	}
	fmt.Println("Kata sandi berhasil diatur ulang.")
	return nil
}

func tanyaSandi(pertanyaan string) (string, error) {
	fmt.Print(pertanyaan)
	isi, err := term.ReadPassword(int(os.Stdin.Fd()))
	fmt.Println()
	return string(isi), err
}
