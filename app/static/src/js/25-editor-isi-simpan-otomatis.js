  /* ---------- 25. Arsip Lembur: editor Isi berita (Salin, Potong, Perbesar) + Simpan otomatis ----------
     a) [data-editor-isi] = <dialog open> berisi textarea name="isi" (teks polos). Salin/Potong/Hapus bekerja pada teks
        terpilih, atau seluruh isi bila tidak ada seleksi. Potong = execCommand("cut") langsung di dalam klik; bila
        ditolak, salin lewat Clipboard API lalu hapus (HANYA setelah salin berhasil) lewat execCommand("delete") agar Ctrl+Z bawaan tetap bisa membatalkan; "Batalkan" menyisipkan kembali teksnya.
        Perbesar = showModal() pada dialog yang SAMA (textarea tidak dipindah/diklon), Esc/Tutup mengembalikan.
     b) <form data-simpan-otomatis="url">: perubahan disimpan 1 detik setelah perubahan terakhir lewat fetch (rute
        JSON simpan-otomatis). Satu permintaan pada satu waktu; perubahan selama menyimpan memicu satu simpan lagi.
        Kiriman formulir (Simpan, Buat Word, form lain di halaman) menunggu simpan yang sedang berjalan selesai. */
  var editorIsi = document.querySelector("[data-editor-isi]");
  if (editorIsi) {
    var areaIsi = editorIsi.querySelector('textarea[name="isi"]');
    var pesanIsi = editorIsi.querySelector("[data-isi-pesan]");
    var tombolBatal = editorIsi.querySelector("[data-isi-batalkan]");
    var tombolBesar = editorIsi.querySelector("[data-isi-perbesar]");
    var jedaPesan = null, potongan = null;

    var tampilPesan = function (teks, bisaBatal) {
      clearTimeout(jedaPesan);
      pesanIsi.textContent = teks;
      tombolBatal.hidden = !bisaBatal;
      jedaPesan = setTimeout(function () { pesanIsi.textContent = ""; tombolBatal.hidden = true; potongan = null; },
                             bisaBatal ? 8000 : 2500);
    };
    // Rentang kerja: seleksi di textarea (tetap tersimpan walau fokus pindah ke tombol), atau seluruh isi
    var rentang = function () {
      var a = areaIsi.selectionStart, b = areaIsi.selectionEnd;
      return a !== b ? [a, b] : [0, areaIsi.value.length];
    };
    var wadahSalin = function () { return editorIsi.hasAttribute("open") && editorIsi.getAttribute("role") !== "group" ? editorIsi : document.body; };
    // Hapus/sisip teks lewat execCommand (masuk riwayat undo browser); cadangan setRangeText + event input
    var hapusRentang = function (a, b) {
      areaIsi.focus();
      areaIsi.setSelectionRange(a, b);
      var sebelum = areaIsi.value.length, ok = false;
      try { ok = document.execCommand("delete"); } catch (e) { ok = false; }
      if (!ok || areaIsi.value.length === sebelum) {
        areaIsi.setRangeText("", a, b, "start");
        areaIsi.dispatchEvent(new Event("input", { bubbles: true }));
      }
    };
    var sisipkan = function (teks, posisi) {
      areaIsi.focus();
      areaIsi.setSelectionRange(posisi, posisi);
      var ok = false;
      try { ok = document.execCommand("insertText", false, teks); } catch (e) { ok = false; }
      if (!ok) {
        areaIsi.setRangeText(teks, posisi, posisi, "end");
        areaIsi.dispatchEvent(new Event("input", { bubbles: true }));
      }
      areaIsi.setSelectionRange(posisi, posisi + teks.length);
    };

    editorIsi.querySelector("[data-isi-salin]").addEventListener("click", function () {
      var r = rentang(), teks = areaIsi.value.slice(r[0], r[1]);
      if (!teks) { tampilPesan("Isi berita masih kosong."); return; }
      salinTeks(teks, wadahSalin()).then(function (ok) {
        tampilPesan(ok ? "Tersalin" : "Gagal menyalin. Salin manual dengan Ctrl+C.");
      });
    });
    editorIsi.querySelector("[data-isi-gunting]").addEventListener("click", function () {
      var r = rentang(), teks = areaIsi.value.slice(r[0], r[1]);
      if (!teks) { tampilPesan("Isi berita masih kosong."); return; }
      var nilaiAwal = areaIsi.value;
      // Utama: "cut" bawaan browser, langsung di dalam klik (salin + hapus dalam satu langkah, masuk riwayat Ctrl+Z).
      // Browser hanya menghapus bila penyalinan berhasil. Tanpa jeda async, sekali klik selalu cukup.
      areaIsi.focus();
      areaIsi.setSelectionRange(r[0], r[1]);
      var terpotong = false;
      try { terpotong = document.execCommand("cut"); } catch (e) { terpotong = false; }
      if (terpotong && areaIsi.value === nilaiAwal.slice(0, r[0]) + nilaiAwal.slice(r[1])) {
        potongan = { teks: teks, posisi: r[0] };
        tampilPesan("Dipotong.", true);
        return;
      }
      if (areaIsi.value !== nilaiAwal) { tampilPesan("Gagal memotong. Gunakan Ctrl+X."); return; }
      // Cadangan: salin lewat Clipboard API, lalu hapus
      salinTeks(teks, wadahSalin()).then(function (ok) {
        // Teks hanya dihapus bila sudah ada di clipboard, dan isinya belum berubah sejak tombol diklik
        if (!ok) { tampilPesan("Gagal menyalin; teks tidak dipotong."); return; }
        if (areaIsi.value !== nilaiAwal) { tampilPesan("Isi berubah sebelum dipotong; coba lagi."); return; }
        potongan = { teks: teks, posisi: r[0] };
        hapusRentang(r[0], r[1]);
        tampilPesan("Dipotong.", true);
      });
    });
    // Hapus: tanpa menyalin; bisa dikembalikan lewat "Batalkan" atau Ctrl+Z
    editorIsi.querySelector("[data-isi-hapus]").addEventListener("click", function () {
      var r = rentang(), teks = areaIsi.value.slice(r[0], r[1]);
      if (!teks) { tampilPesan("Isi berita masih kosong."); return; }
      potongan = { teks: teks, posisi: r[0] };
      hapusRentang(r[0], r[1]);
      tampilPesan("Dihapus.", true);
    });
    tombolBatal.addEventListener("click", function () {
      if (!potongan) return;
      var p = potongan;
      potongan = null;
      sisipkan(p.teks, Math.min(p.posisi, areaIsi.value.length));
      tampilPesan("Dikembalikan.");
    });

    // Perbesar: dialog yang sama jadi modal layar penuh; gulir latar dikunci; fokus kembali ke pemicu
    tombolBesar.addEventListener("click", function () {
      editorIsi.removeAttribute("open");        // showModal menolak dialog yang sudah "open" (non-modal)
      editorIsi.removeAttribute("role");        // saat modal: peran dialog bawaan
      editorIsi.showModal();
      document.documentElement.style.overflow = "hidden";
      areaIsi.focus();
    });
    editorIsi.querySelector("[data-isi-tutup]").addEventListener("click", function () { editorIsi.close(); });
    editorIsi.addEventListener("close", function () {
      // Kembali menjadi kartu biasa (atribut open tanpa show(), agar fokus tidak dipindah browser)
      editorIsi.setAttribute("open", "");
      editorIsi.setAttribute("role", "group");
      document.documentElement.style.overflow = "";
      tombolBesar.focus();
    });
  }

  var formOtomatis = document.querySelector("form[data-simpan-otomatis]");
  if (formOtomatis) {
    var urlOtomatis = formOtomatis.dataset.simpanOtomatis;
    var indikator = document.querySelectorAll("[data-indikator-simpan]");
    var potret = function () { return new URLSearchParams(new FormData(formOtomatis)).toString(); };
    var tersimpan = potret();      // keadaan terakhir yang sudah ada di server
    var timer = null, sibuk = false, lagi = false, ditahan = false, menunggu = [];

    var tulisIndikator = function (teks) {
      Array.prototype.forEach.call(indikator, function (el) { el.textContent = teks; });
    };
    var selesai = function () {
      sibuk = false;
      if (lagi && !ditahan) { lagi = false; simpanSekarang(); return; }
      lagi = false;
      var antre = menunggu; menunggu = [];
      antre.forEach(function (lanjut) { lanjut(); });
    };
    var simpanSekarang = function () {
      timer = null;
      if (ditahan) return;
      if (sibuk) { lagi = true; return; }
      var data = new FormData(formOtomatis);
      var dikirim = new URLSearchParams(data).toString();
      if (dikirim === tersimpan) { selesai(); return; }
      sibuk = true;
      tulisIndikator("Menyimpan…");
      fetch(urlOtomatis, { method: "POST", body: data, credentials: "same-origin",
                           headers: { "Accept": "application/json" } })
        .then(function (r) {
          var jenis = r.headers.get("Content-Type") || "";
          if (jenis.indexOf("application/json") === -1) throw new Error("sesi berakhir, muat ulang halaman");
          return r.json();
        })
        .then(function (hasil) {
          if (hasil.ok) {
            tersimpan = dikirim;
            tulisIndikator("Tersimpan otomatis " + hasil.waktu);
            if (potret() === tersimpan) formOtomatis.dispatchEvent(new Event("tersimpan"));
          } else {
            tulisIndikator("Belum tersimpan: " + (hasil.sebab || "galat"));
          }
        })
        .catch(function (e) {
          tulisIndikator("Belum tersimpan: " + (e && e.message && e.message.indexOf("sesi") === 0 ? e.message : "tidak terhubung ke aplikasi"));
        })
        .then(selesai);
    };
    var jadwalkan = function () {
      if (ditahan) return;
      clearTimeout(timer);
      timer = potret() === tersimpan ? null : setTimeout(simpanSekarang, 1000);
    };
    // Tunggu simpan otomatis yang sedang berjalan; `jalankanSisa` = simpan dulu perubahan yang belum terkirim
    var tunggu = function (jalankanSisa, lanjut) {
      var adaJadwal = timer !== null;
      clearTimeout(timer); timer = null;
      menunggu.push(lanjut);
      if (!jalankanSisa) { ditahan = true; lagi = false; }
      else if (adaJadwal && sibuk) lagi = true;              // perubahan terbaru dikirim setelah yang berjalan
      else if (adaJadwal) { simpanSekarang(); return; }
      if (!sibuk) selesai();
    };

    formOtomatis.addEventListener("input", jadwalkan);
    formOtomatis.addEventListener("change", jadwalkan);
    formOtomatis.addEventListener("ubah-daftar", jadwalkan);
    // Fase capture di document: berjalan sebelum penanganan kirim lain (tombol progres, konfirmasi, penjaga perubahan)
    document.addEventListener("submit", function (e) {
      var form = e.target, tombol = e.submitter || null;
      if (form === formOtomatis) {
        // Simpan manual / Buat Word membawa seluruh isian: jadwal dibatalkan, tunggu permintaan yang sedang berjalan
        if (!sibuk) { clearTimeout(timer); timer = null; ditahan = true; return; }
        e.preventDefault(); e.stopImmediatePropagation();
        tulisIndikator("Menunggu simpan otomatis…");
        tunggu(false, function () { formOtomatis.requestSubmit(tombol); });
        return;
      }
      // Formulir lain di halaman (foto, Buka Word, hapus): simpan dulu perubahan formulir kegiatan
      if (!sibuk && timer === null) return;
      e.preventDefault(); e.stopImmediatePropagation();
      tunggu(true, function () { form.requestSubmit(tombol); });
    }, true);
    window.addEventListener("pageshow", function (e) { if (e.persisted) { ditahan = false; tersimpan = potret(); } });
  }

