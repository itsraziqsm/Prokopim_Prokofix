  /* ---------- 22. Tokoh terdaftar (formulir kegiatan Arsip Lembur): combobox dengan pelengkapan inline ----------
     <div data-combobox-tokoh data-tokoh="[{nama, jumlah}]"> (urut saran terbaik dari server: paling sering dipakai,
     lalu terbaru) berisi #f-tokoh, [data-bayang-tokoh] (> [data-bayang-ketik] + [data-bayang-sisa]), ul[data-saran-tokoh]
     (listbox), input tersembunyi [data-tokoh-tambah] (name="tokoh_tambah") dan [data-pesan-tokoh].
     Pola ARIA combobox (aria-autocomplete="both"): saran terbaik yang cocok AWALAN tampil sebagai teks redup di belakang
     ketikan; Tab menerima saran (penulisan terdaftar) dan kursor tetap di kolom; Tab berikutnya pindah kolom. Tab HANYA
     dicegat saat ada saran terlihat (teks redup, atau saran yang dipilih dengan panah). Panah atas/bawah = ganti saran,
     Enter = terima saran yang terlihat, Esc = tutup. Daftar maks. 5 (awalan dulu, lalu awal kata); kolom kosong difokuskan
     = 5 tokoh paling sering. Saran bisa diklik/diketuk. Perbandingan mengabaikan huruf besar-kecil, spasi, dan titik
     (sama dengan tokoh.py). Nama belum terdaftar: saat keluar kolom tampil pesan (tidak mengambil fokus) dengan tombol
     "Tambah ke daftar" (dikirim lewat tokoh_tambah, diproses saat kegiatan disimpan) dan "Pakai sekali saja"; bila mirip
     entri terdaftar (selisih maks. 2 huruf; nama < 6 huruf maks. 1) ditawarkan "Pakai <nama>". Setiap nilai yang diisi
     combobox memicu event "input" agar chip Tokoh di Cari berita (bagian 21) ikut diperbarui. */

  /* <tokoh-murni> Fungsi murni tanpa DOM; diuji tests/test_tokoh.py (UjiFungsiTokohJs, lewat node). */
  function normalTokoh(t) { return String(t || "").replace(/[\s.]+/g, "").toLowerCase(); }
  function cocokAwalKata(nama, n) {
    // Salah satu kata SETELAH kata pertama (dan sisanya) diawali n: "wali" cocok dengan "Wakil Wali"
    var kata = String(nama).split(/[\s.]+/).filter(Boolean);
    for (var i = 1; i < kata.length; i++) {
      if (normalTokoh(kata.slice(i).join("")).indexOf(n) === 0) return true;
    }
    return false;
  }
  function saranTokoh(daftar, teks, maks) {
    // daftar sudah urut saran terbaik; hasil: cocok awalan dulu, lalu cocok awal kata; maks. `maks` butir
    var n = normalTokoh(teks);
    if (!n) return daftar.slice(0, maks);
    var awalan = [], kata = [];
    daftar.forEach(function (t) {
      if (normalTokoh(t.nama).indexOf(n) === 0) awalan.push(t);
      else if (cocokAwalKata(t.nama, n)) kata.push(t);
    });
    return awalan.concat(kata).slice(0, maks);
  }
  function sisaInline(nama, teks) {
    // Bagian `nama` setelah yang sudah diketik (spasi/titik diabaikan), atau "" bila `nama` tidak diawali ketikan
    var n = normalTokoh(teks), pola = /[\s.]/;
    nama = String(nama);
    if (!n || normalTokoh(nama).indexOf(n) !== 0) return "";
    var i = 0, hitung = 0;
    while (i < nama.length && hitung < n.length) { if (!pola.test(nama.charAt(i))) hitung++; i++; }
    // Ketikan diakhiri spasi/titik: lewati pemisah di nama sampai pemisah terakhir yang sama jenisnya
    // ("Pj." + " Sekda", "pj " + "Sekda")
    var akhir = String(teks).slice(-1);
    if (pola.test(akhir)) {
      var j = i, lewat = -1;
      while (j < nama.length && pola.test(nama.charAt(j))) { if (nama.charAt(j) === akhir || /\s/.test(akhir) && /\s/.test(nama.charAt(j))) lewat = j; j++; }
      i = lewat >= 0 ? lewat + 1 : j;
    }
    return nama.slice(i);
  }
  function jarakEdit(a, b) {
    var sebelum = [], i, j;
    for (j = 0; j <= b.length; j++) sebelum.push(j);
    for (i = 1; i <= a.length; i++) {
      var kini = [i];
      for (j = 1; j <= b.length; j++) {
        kini.push(Math.min(sebelum[j] + 1, kini[j - 1] + 1, sebelum[j - 1] + (a.charAt(i - 1) === b.charAt(j - 1) ? 0 : 1)));
      }
      sebelum = kini;
    }
    return sebelum[b.length];
  }
  function tokohTerdaftar(daftar, teks) {
    var n = normalTokoh(teks);
    if (!n) return null;
    for (var i = 0; i < daftar.length; i++) if (normalTokoh(daftar[i].nama) === n) return daftar[i];
    return null;
  }
  function tokohMirip(daftar, teks) {
    // Entri paling mirip (bukan sama persis); sama dengan tokoh.mirip() di server
    var n = normalTokoh(teks);
    if (n.length < 3) return null;
    var terbaik = null, batas = 3;   // batas = jarak terbaik sejauh ini (awal: lebih dari maks. 2)
    daftar.forEach(function (t) {
      var m = normalTokoh(t.nama);
      if (m === n || Math.abs(m.length - n.length) >= batas) return;
      var jarak = jarakEdit(n, m);
      // maks. 2 huruf; bila salah satu nama < 6 huruf maks. 1
      if (jarak <= (Math.min(m.length, n.length) >= 6 ? 2 : 1) && jarak < batas) { terbaik = t; batas = jarak; }
    });
    return terbaik;
  }
  /* </tokoh-murni> */

  /* Pabrik combobox "saran Tab" (dipakai Tokoh di bagian ini dan kolom Nama petugas Buat SPT di bagian 24).
     o = {isian, bayang, bayangKetik, bayangSisa, listbox, daftar: function () -> [{nama, ...}], keterangan(t) -> teks
     redup di kanan butir (boleh ""), saatTerima(t), saatInput(e), saatBlur()}. Mengembalikan {terima, tutup, isiNilai}. */
  function pasangSaranTab(o) {
    var MAKS_SARAN = 5;
    var isian = o.isian, bayang = o.bayang, bayangKetik = o.bayangKetik, bayangSisa = o.bayangSisa, listbox = o.listbox;
    isian.setAttribute("role", "combobox");
    isian.setAttribute("aria-autocomplete", "both");
    isian.setAttribute("aria-expanded", "false");
    isian.setAttribute("aria-controls", listbox.id);

    var saran = [];         // butir yang tampil di listbox
    var aktif = -1;         // indeks saran yang disorot
    var lewatPanah = false; // saran aktif dipilih dengan panah (bukan otomatis)
    var tertutup = true;    // listbox ditutup (Esc / setelah menerima / belum ada ketikan)

    var sisaTerlihat = function () {
      if (aktif < 0 || !saran[aktif] || tertutup) return "";
      var v = isian.value;
      if (isian.selectionStart !== v.length || isian.selectionEnd !== v.length) return "";
      if (isian.scrollWidth > isian.clientWidth) return "";   // teks lebih panjang dari kolom: tanpa teks redup
      if (!lewatPanah && tokohTerdaftar(o.daftar(), v)) return "";  // ketikan sudah sama dengan nama terdaftar
      return sisaInline(saran[aktif].nama, v);
    };
    var gambarBayang = function () {
      var sisa = sisaTerlihat();
      bayang.hidden = !sisa;
      bayangKetik.textContent = sisa ? isian.value : "";
      bayangSisa.textContent = sisa;
    };
    var gambar = function () {
      var daftar = o.daftar(), v = isian.value, ada = tokohTerdaftar(daftar, v);
      saran = tertutup ? [] : saranTokoh(daftar.filter(function (t) { return !v.trim() || t !== ada; }), v, MAKS_SARAN);
      if (aktif >= saran.length) aktif = saran.length - 1;
      listbox.textContent = "";
      saran.forEach(function (t, i) {
        var li = document.createElement("li");
        li.id = listbox.id + "-" + i;
        li.setAttribute("role", "option");
        li.setAttribute("aria-selected", i === aktif ? "true" : "false");
        li.className = "flex cursor-pointer items-baseline justify-between gap-3 px-3 py-2.5 text-sm hover:bg-permukaan-2" +
          (i === aktif ? " bg-aksen-lembut! font-semibold" : "");
        var nama = document.createElement("span");
        nama.className = "min-w-0 wrap-break-word";
        nama.textContent = t.nama;
        li.appendChild(nama);
        var ket = o.keterangan ? o.keterangan(t) : "";
        if (ket) {
          var jml = document.createElement("span");
          jml.className = "shrink-0 text-xs font-normal text-redup";
          jml.textContent = ket;
          li.appendChild(jml);
        }
        // mousedown dicegah agar fokus tetap di kolom; klik/ketuk = terima
        li.addEventListener("mousedown", function (e) { e.preventDefault(); });
        li.addEventListener("click", function () { terima(t); });
        listbox.appendChild(li);
      });
      listbox.hidden = !saran.length;
      isian.setAttribute("aria-expanded", saran.length ? "true" : "false");
      if (aktif >= 0 && saran.length) isian.setAttribute("aria-activedescendant", listbox.id + "-" + aktif);
      else isian.removeAttribute("aria-activedescendant");
      gambarBayang();
    };
    var isiNilai = function (nilai) {
      isian.value = nilai;
      isian.setSelectionRange(nilai.length, nilai.length);
      isian.dispatchEvent(new Event("input", { bubbles: true }));
    };
    var terima = function (t) {
      isiNilai(t.nama);
      tertutup = true; aktif = -1; lewatPanah = false;
      gambar();
      if (o.saatTerima) o.saatTerima(t);
    };
    var tutup = function () { tertutup = true; aktif = -1; lewatPanah = false; gambar(); };

    isian.addEventListener("focus", function () {
      if (!isian.value.trim()) { tertutup = false; aktif = -1; lewatPanah = false; gambar(); }
    });
    isian.addEventListener("input", function (e) {
      if (e.isTrusted !== false) {
        tertutup = false; lewatPanah = false;
        aktif = -1;
        gambar();
        // Saran terbaik otomatis disorot bila cocok awalan (untuk teks redup)
        if (isian.value.trim() && saran.length && sisaInline(saran[0].nama, isian.value)) { aktif = 0; gambar(); }
      }
      if (o.saatInput) o.saatInput(e);
    });
    // Kursor dipindah (klik, Home, panah kiri) -> teks redup hanya tampil saat kursor di akhir
    ["click", "keyup", "select"].forEach(function (jenis) { isian.addEventListener(jenis, gambarBayang); });
    isian.addEventListener("keydown", function (e) {
      if (e.isComposing) return;
      var n = saran.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (tertutup || !n) { tertutup = false; aktif = -1; gambar(); n = saran.length; if (!n) return; }
        e.preventDefault();
        aktif = e.key === "ArrowDown" ? (aktif + 1) % n : (aktif <= 0 ? n - 1 : aktif - 1);
        lewatPanah = true;
        gambar();
      } else if (e.key === "Escape") {
        if (!listbox.hidden || !bayang.hidden) { e.preventDefault(); tutup(); }
      } else if (e.key === "Tab" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey) {
        var pilihan = aktif >= 0 ? saran[aktif] : null;
        var terlihat = pilihan && (sisaTerlihat() || (lewatPanah && !listbox.hidden && pilihan.nama !== isian.value));
        if (terlihat) { e.preventDefault(); terima(pilihan); }
      } else if (e.key === "Enter") {
        var pil = aktif >= 0 ? saran[aktif] : null;
        if (pil && !listbox.hidden && (lewatPanah || sisaTerlihat())) { e.preventDefault(); terima(pil); }
      }
    });
    isian.addEventListener("blur", function () { tutup(); if (o.saatBlur) o.saatBlur(); });
    return { terima: terima, tutup: tutup, isiNilai: isiNilai };
  }
  window.pasangSaranTab = pasangSaranTab;

  Array.prototype.forEach.call(document.querySelectorAll("[data-combobox-tokoh]"), function (wadah) {
    var daftar;
    try { daftar = JSON.parse(wadah.dataset.tokoh || "[]"); } catch (e) { return; }
    var isian = wadah.querySelector("input[data-isian-tokoh]") || wadah.querySelector("#f-tokoh");
    var listbox = wadah.querySelector("[data-saran-tokoh]");
    var tambah = wadah.querySelector("[data-tokoh-tambah]");
    var pesan = wadah.querySelector("[data-pesan-tokoh]");
    var sebutan = wadah.querySelector("[data-sebutan-tokoh]");   // Buat SPT: "Dicetak sebagai ..."
    if (!isian || !listbox) return;
    isian.setAttribute("aria-describedby", pesan.id);
    var sekaliSaja = "";    // bentuk normal nama yang dipilih "Pakai sekali saja"
    var rapi = function (t) { return String(t || "").replace(/\s+/g, " ").trim(); };

    var perbaruiSebutan = function () {
      if (!sebutan) return;
      var t = tokohTerdaftar(daftar, isian.value);
      var teks = t && t.sebutan ? t.sebutan : "";
      sebutan.hidden = !teks;
      sebutan.textContent = teks ? "Ditulis di SPT: " + teks : "";
    };

    // ---- Pesan nama belum terdaftar ----
    var tombolPesan = function (teks, kelas, aksi) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "tombol min-h-9 px-3 " + kelas;
      b.textContent = teks;
      b.addEventListener("mousedown", function (e) { e.preventDefault(); });   // jangan ambil fokus
      b.addEventListener("click", aksi);
      return b;
    };
    var tulisPesan = function (teks, tombol) {
      pesan.textContent = "";
      var kotak = document.createElement("div");
      kotak.className = "grid gap-2 rounded-lg border border-garis bg-permukaan-2 p-3";
      var p = document.createElement("p");
      p.textContent = teks;
      kotak.appendChild(p);
      if (tombol.length) {
        var baris = document.createElement("div");
        baris.className = "flex flex-wrap gap-2";
        tombol.forEach(function (b) { baris.appendChild(b); });
        kotak.appendChild(baris);
      }
      pesan.appendChild(kotak);
      pesan.hidden = false;
    };
    var sembunyikanPesan = function () { pesan.hidden = true; pesan.textContent = ""; };
    var kendali;
    var periksaNama = function () {
      var v = rapi(isian.value), n = normalTokoh(v);
      if (normalTokoh(tambah.value) !== n) tambah.value = "";
      if (!n || tokohTerdaftar(daftar, v) || sekaliSaja === n) { sembunyikanPesan(); return; }
      if (tambah.value) {
        tulisPesan("“" + v + "” ditambahkan ke daftar tokoh saat " + (wadah.dataset.saatSimpan || "kegiatan disimpan") + ".", [
          tombolPesan("Batalkan", "tombol-teks", function () { tambah.value = ""; periksaNama(); })
        ]);
        return;
      }
      var tambahkan = function () { tambah.value = v; periksaNama(); };
      var sekali = function () { sekaliSaja = n; sembunyikanPesan(); };
      var mirip = tokohMirip(daftar, v);
      if (mirip) {
        tulisPesan("Maksud Anda “" + mirip.nama + "”?", [
          tombolPesan("Pakai " + mirip.nama, "tombol-primer", function () { kendali.isiNilai(mirip.nama); sembunyikanPesan(); }),
          tombolPesan("Tambah ke daftar", "tombol-teks", tambahkan),
          tombolPesan("Pakai sekali saja", "tombol-teks", sekali)
        ]);
      } else {
        tulisPesan("“" + v + "” belum ada di daftar tokoh.", [
          tombolPesan("Tambah ke daftar", "tombol-sekunder", tambahkan),
          tombolPesan("Pakai sekali saja", "tombol-teks", sekali)
        ]);
      }
    };

    kendali = pasangSaranTab({
      isian: isian,
      bayang: wadah.querySelector("[data-bayang-tokoh]"),
      bayangKetik: wadah.querySelector("[data-bayang-ketik]"),
      bayangSisa: wadah.querySelector("[data-bayang-sisa]"),
      listbox: listbox,
      daftar: function () { return daftar; },
      keterangan: function (t) { return t.jumlah ? t.jumlah + " kegiatan" : ""; },
      saatInput: function () {
        sembunyikanPesan();
        if (normalTokoh(tambah.value) !== normalTokoh(isian.value)) tambah.value = "";
        perbaruiSebutan();
      },
      saatBlur: periksaNama
    });
    perbaruiSebutan();
    // Kembali dari validasi server dengan "Tambah ke daftar" yang sudah dipilih: tampilkan statusnya
    if (tambah.value) periksaNama();
  });

