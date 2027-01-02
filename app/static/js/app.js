/* Super App Prokopim. HASIL GABUNGAN app/static/src/js/ (bagian N = berkas NN-*.js): ubah di sana, lalu npm run build:js. */
(function () {
  "use strict";

  /* ---------- 1. Tema (pilihan ada di halaman Pengaturan) ----------
     Nilai di localStorage "tema": "light" | "dark" | (kosong = ikuti sistem).
     Tema awal sudah dipasang skrip kecil di <head> base.html. */
  var akar = document.documentElement;
  var mediaGelap = window.matchMedia("(prefers-color-scheme: dark)");

  function bacaPilihan() {
    try { return localStorage.getItem("tema"); } catch (e) { return null; }
  }
  function simpanPilihan(nilai) {
    try {
      if (nilai === "sistem") localStorage.removeItem("tema");
      else localStorage.setItem("tema", nilai);
    } catch (e) { /* localStorage bisa diblokir; abaikan */ }
  }
  function terapkanTema() {
    var p = bacaPilihan();
    // Matikan animasi warna sesaat agar pergantian tema langsung & serentak
    akar.classList.add("ganti-tema");
    akar.dataset.theme = (p === "light" || p === "dark") ? p : (mediaGelap.matches ? "dark" : "light");
    void akar.offsetWidth; // paksa browser menerapkan gaya baru dulu
    requestAnimationFrame(function () { akar.classList.remove("ganti-tema"); });
  }

  // Bila memilih "Ikuti sistem", ikut berubah saat tema Windows/perangkat berubah
  mediaGelap.addEventListener("change", terapkanTema);

  var grupTema = document.querySelector("[data-pilihan-tema]");
  if (grupTema) {
    var pilihan = bacaPilihan();
    var nilaiAwal = (pilihan === "light" || pilihan === "dark") ? pilihan : "sistem";
    var radioAwal = grupTema.querySelector('input[value="' + nilaiAwal + '"]');
    if (radioAwal) radioAwal.checked = true;

    grupTema.addEventListener("change", function (e) {
      if (e.target.name !== "tema") return;
      simpanPilihan(e.target.value);
      terapkanTema();
    });
  }

  /* ---------- 2. Sidebar ringkas / lebar (md ke atas) ---------- */
  var tombolSidebar = document.getElementById("tombol-sidebar");
  function perbaruiTombolSidebar() {
    if (!tombolSidebar) return;
    var ringkas = akar.dataset.sidebar === "ringkas";
    var label = ringkas ? "Lebarkan menu" : "Ciutkan menu";
    tombolSidebar.setAttribute("aria-expanded", String(!ringkas));
    var teks = tombolSidebar.querySelector("[data-label-sidebar]");
    if (teks) teks.textContent = label;
    tombolSidebar.setAttribute("aria-label", label);
    tombolSidebar.title = label;
  }
  if (tombolSidebar) {
    tombolSidebar.addEventListener("click", function () {
      akar.dataset.sidebar = akar.dataset.sidebar === "ringkas" ? "lebar" : "ringkas";
      try { localStorage.setItem("sidebar", akar.dataset.sidebar); } catch (e) {}
      perbaruiTombolSidebar();
    });
    perbaruiTombolSidebar();
    // Ctrl+Q: ciutkan/lebarkan sidebar (sama dengan tombol). Hanya saat sidebar tampil (md ke atas).
    document.addEventListener("keydown", function (e) {
      if (!e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.isComposing || e.repeat) return;
      if (e.code !== "KeyQ" && String(e.key).toLowerCase() !== "q") return;
      if (tombolSidebar.offsetParent === null) return;
      e.preventDefault();
      tombolSidebar.click();
    });
  }

  /* ---------- 3. Notifikasi pop-up (kanan atas) ----------
     - Pesan flash dari server ditampilkan otomatis.
     - Dari JS: window.notifikasi("Pesan", "sukses" | "info" | "galat")
     - Menutup sendiri (5 dtk; galat 8 dtk); berhenti saat disorot mouse / fokus keyboard. */
  var wadah = document.getElementById("wadah-notifikasi");
  var LAMA = { sukses: 5000, info: 5000, galat: 8000 };

  function tutup(el) {
    if (el.dataset.ditutup) return;
    el.dataset.ditutup = "1";
    el.classList.add("toast-keluar");
    var hapus = function () { if (el.parentNode) el.parentNode.removeChild(el); };
    el.addEventListener("transitionend", hapus);
    setTimeout(hapus, 300); // cadangan bila transisi dimatikan (reduced motion)
  }

  function pasang(el) {
    var sisa = LAMA[el.dataset.jenis] || 5000, mulai, timer;
    function jalan() { mulai = Date.now(); timer = setTimeout(function () { tutup(el); }, sisa); }
    function jeda() { clearTimeout(timer); sisa -= Date.now() - mulai; if (sisa < 1500) sisa = 1500; }
    el.addEventListener("mouseenter", jeda);
    el.addEventListener("mouseleave", jalan);
    el.addEventListener("focusin", jeda);
    el.addEventListener("focusout", jalan);
    el.querySelector("[data-toast-tutup]").addEventListener("click", function () { tutup(el); });
    wadah.appendChild(el);
    jalan();
  }

  window.notifikasi = function (pesan, jenis) {
    var cetakan = document.getElementById("cetakan-notifikasi-" + (jenis || "info"));
    if (!cetakan || !wadah) return;
    var el = cetakan.content.firstElementChild.cloneNode(true);
    el.querySelector("[data-toast-pesan]").textContent = pesan;
    pasang(el);
  };

  // Notifikasi yang dititipkan sebelum halaman dimuat ulang (lihat bagian progres)
  try {
    var titipan = sessionStorage.getItem("notifikasi-tertunda");
    if (titipan) {
      sessionStorage.removeItem("notifikasi-tertunda");
      titipan = JSON.parse(titipan);
      setTimeout(function () { window.notifikasi(titipan.pesan, titipan.jenis); }, 150);
    }
  } catch (e) { /* sessionStorage bisa diblokir; abaikan */ }

  var awal = document.getElementById("notifikasi-awal");
  if (awal && wadah) {
    // Ditunda sedikit agar pembaca layar sempat mendaftarkan wadah aria-live
    setTimeout(function () {
      Array.prototype.forEach.call(awal.content.querySelectorAll("[data-toast]"), function (el) {
        pasang(document.importNode(el, true));
      });
    }, 150);
  }

  /* ---------- 4. Tombol salin: <button data-salin="teks yang disalin" [data-salin-pesan="Alamat disalin."]> ---------- */
  function salinCadangan(teks, wadah) {
    // Cara lama (execCommand) — dipakai bila Clipboard API tidak tersedia / ditolak. `wadah`: induk textarea
    // sementara (bawaan body; di dalam dialog modal body bersifat inert sehingga harus di dalam dialog itu).
    var area = document.createElement("textarea");
    area.value = teks; area.setAttribute("readonly", ""); area.style.position = "fixed"; area.style.opacity = "0";
    (wadah || document.body).appendChild(area); area.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    area.parentNode.removeChild(area);
    return ok;
  }
  // Salin teks ke clipboard -> Promise<boolean>. Clipboard API hanya di konteks aman (https/localhost).
  function salinTeks(teks, wadah) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(teks).then(function () { return true; },
                                                      function () { return salinCadangan(teks, wadah); });
    }
    return Promise.resolve(salinCadangan(teks, wadah));
  }
  function salin(teks, pesan) {
    salinTeks(teks).then(function (ok) {
      window.notifikasi(ok ? (pesan || "Lokasi disalin ke clipboard.") : "Gagal menyalin.", ok ? "sukses" : "galat");
    });
  }
  document.addEventListener("click", function (e) {
    var tombol = e.target.closest("[data-salin]");
    if (tombol) salin(tombol.getAttribute("data-salin"), tombol.getAttribute("data-salin-pesan"));
  });

  /* ---------- 5. Tombol progres (buat dokumen, unggah, unduh) + kirim sekali ----------
     Tombol yang diklik berubah di tempatnya: putih, lalu terisi biru dari kiri mengikuti persentase ("Membuat PDF… 48%";
     tombol sempit hanya "48%"). Persentasenya dari server (app/progres.py, GET /progres/<token>), dari byte yang terkirim
     (unggah), atau dari byte yang diterima (unduh). Tidak pernah 100% sebelum benar-benar selesai.
     a) <button type="submit" data-tombol-progres="Membuat Word…">: WAJIB untuk setiap tombol ekspor/proses. Kiriman
        berikutnya dari formulir yang sama (klik ganda, Enter, tombol lain) ditolak sampai halaman berganti.
     b) <form data-kirim-sekali data-teks-proses="Menyimpan…">: sama untuk semua tombol kirim formulir itu. Tanpa
        data-teks-proses: tombol hanya dinonaktifkan.
     c) <a data-unduh href="..."> atau <button type="submit" data-unduh>: unduhan. Bilah baru muncul bila lebih dari
        sekejap (JEDA_BILAH). Tanpa JS semuanya tetap tautan/formulir biasa. */
  var progresTombol = (function () {
    var JEDA_TANYA = 300, JEDA_BILAH = 250, PORSI_UNGGAH = 50, UNDUH_MAKS = 250 * 1024 * 1024;

    function token() {
      return Array.prototype.map.call(crypto.getRandomValues(new Uint8Array(16)), function (b) {
        return ("0" + b.toString(16)).slice(-2);
      }).join("");
    }

    // Ubah tombol/tautan menjadi bilah. Hasil: { nilai, atur(persen, teks), pantau(token), berhenti(), tuntas(lanjut), kembalikan() }
    function mulai(tombol, teksAwal) {
      if (tombol._progres) return tombol._progres;
      var kotak = tombol.getBoundingClientRect(), gaya = tombol.getAttribute("style");
      var asli = Array.prototype.slice.call(tombol.childNodes);
      var baca = document.createElement("span"), dasar = document.createElement("span"), isi = document.createElement("span");
      baca.className = "sr-only";
      baca.setAttribute("role", "status");              // pembaca layar: hanya nama tahap, bukan setiap persen
      dasar.className = "tombol-progres-teks";
      isi.className = "tombol-progres-teks tombol-progres-isi";
      dasar.setAttribute("aria-hidden", "true");
      isi.setAttribute("aria-hidden", "true");
      if (kotak.width) { tombol.style.width = kotak.width + "px"; tombol.style.height = kotak.height + "px"; }
      tombol.classList.add("tombol-progres");
      tombol.setAttribute("aria-busy", "true");
      asli.forEach(function (n) { tombol.removeChild(n); });
      [baca, dasar, isi].forEach(function (n) { tombol.appendChild(n); });

      var aktif = true, tahap = null, muat = true;
      var bilah = {
        nilai: 0,
        atur: function (persen, teks) {
          bilah.nilai = Math.max(bilah.nilai, Math.min(persen, 100));     // tidak pernah mundur
          if (teks && teks !== tahap) {
            tahap = baca.textContent = teks;
            dasar.textContent = teks + " 100%";                           // apakah teks terpanjang tahap ini muat?
            tombol.classList.remove("tombol-progres-kecil");
            if (dasar.scrollWidth > dasar.clientWidth) tombol.classList.add("tombol-progres-kecil");   // huruf lebih kecil dulu
            muat = dasar.scrollWidth <= dasar.clientWidth;
            if (!muat) tombol.classList.remove("tombol-progres-kecil");
          }
          dasar.textContent = isi.textContent = (muat ? tahap + " " : "") + Math.floor(bilah.nilai) + "%";
          tombol.style.setProperty("--progres", bilah.nilai.toFixed(1) + "%");
        },
        pantau: function (kode) {
          var dari = bilah.nilai;
          (function tanya() {
            if (!aktif) return;
            fetch("/progres/" + kode, { headers: { "Accept": "application/json" }, credentials: "same-origin", cache: "no-store" })
              .then(function (r) { return r.json(); })
              .then(function (j) {
                if (aktif && j.persen !== null && j.persen !== undefined)
                  bilah.atur(Math.min(dari + (100 - dari) * j.persen / 100, 99), j.tahap);
              })
              .catch(function () { /* coba lagi pada giliran berikutnya */ })
              .then(function () { setTimeout(tanya, JEDA_TANYA); });
          })();
        },
        berhenti: function () { aktif = false; },
        tuntas: function (lanjut) {                      // penuh sekejap, lalu lanjut
          aktif = false;
          bilah.atur(100);
          setTimeout(lanjut, 350);
        },
        kembalikan: function () {
          aktif = false;
          if (tombol._progres !== bilah) return;
          delete tombol._progres;
          tombol.textContent = "";
          asli.forEach(function (n) { tombol.appendChild(n); });
          tombol.classList.remove("tombol-progres", "tombol-progres-kecil");
          tombol.removeAttribute("aria-busy");
          if (gaya === null) tombol.removeAttribute("style"); else tombol.setAttribute("style", gaya);
          if ("disabled" in tombol) tombol.disabled = false;
        }
      };
      tombol._progres = bilah;
      bilah.atur(0, teksAwal);
      return bilah;
    }

    // Buka hasil yang dititipkan server (pengalihan atau halaman berisi galat isian)
    function lanjutkan(alamat) {
      try { sessionStorage.setItem("progres-asal", location.href); } catch (e) { /* abaikan */ }
      location.assign(alamat);
    }

    function adaBerkas(form) {
      return Array.prototype.some.call(form.querySelectorAll("input[type=file]"), function (i) { return i.files && i.files.length; });
    }

    function data(form, tombol) {
      var d = new FormData(form);
      if (tombol && tombol.name) d.append(tombol.name, tombol.value);
      return d;
    }

    function tujuan(form, tombol) {
      return (tombol && tombol.getAttribute("formaction")) || form.getAttribute("action") || location.href;
    }

    // Formulir berisi berkas: dikirim lewat XHR karena hanya XHR yang memberi tahu byte yang sudah terkirim
    function unggah(form, tombol, bilah, gagal) {
      var kode = token(), x = new XMLHttpRequest();
      x.open("POST", tujuan(form, tombol));
      x.setRequestHeader("X-Progres", kode);
      x.upload.onprogress = function (e) {
        if (e.lengthComputable) bilah.atur(PORSI_UNGGAH * e.loaded / e.total, "Mengunggah…");
      };
      x.upload.onload = function () { bilah.atur(PORSI_UNGGAH); bilah.pantau(kode); };
      x.onload = function () {
        var j = null;
        try { j = JSON.parse(x.responseText); } catch (e) { /* bukan JSON */ }
        if (j && j.lanjut) bilah.tuntas(function () { lanjutkan(j.lanjut); });
        else if (x.status === 413) gagal("Ukuran unggahan melebihi batas.");
        else gagal("Unggahan tidak dapat diproses. Muat ulang halaman lalu coba lagi.");
      };
      x.onerror = function () { gagal("Unggahan terputus. Periksa sambungan atau ukuran berkasnya, lalu coba lagi."); };
      x.send(data(form, tombol));
    }

    function namaBerkas(disposisi) {
      var m = /filename\*=UTF-8''([^;]+)/i.exec(disposisi);
      if (m) { try { return decodeURIComponent(m[1]); } catch (e) { /* pakai bentuk biasa */ } }
      m = /filename="?([^";]+)"?/i.exec(disposisi);
      return m ? m[1] : "unduhan";
    }

    function simpanBerkas(blob, nama) {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = nama;
      a.hidden = true;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 60000);
    }

    // el = tautan/tombol; badan = FormData (POST) atau null (GET)
    function unduh(el, alamat, badan) {
      if (el._unduh) return;
      el._unduh = true;
      var kode = token(), bilah = null;
      var jeda = setTimeout(function () { bilah = mulai(el, "Mengunduh…"); bilah.pantau(kode); }, JEDA_BILAH);
      function beres(lanjut) {
        clearTimeout(jeda);
        el._unduh = false;
        if (!bilah) { if (lanjut) lanjut(); return; }
        bilah.tuntas(function () { bilah.kembalikan(); if (lanjut) lanjut(); });
      }
      function batal() { clearTimeout(jeda); el._unduh = false; if (bilah) bilah.kembalikan(); }
      fetch(alamat, { method: badan ? "POST" : "GET", body: badan || undefined, credentials: "same-origin",
                      cache: "no-store", headers: { "X-Progres": kode } })
        .then(function (r) {
          var disposisi = r.headers.get("Content-Disposition") || "", total = parseInt(r.headers.get("Content-Length"), 10) || 0;
          if (!r.ok || !/attachment/i.test(disposisi)) {      // dialihkan (pesan galat), sesi habis, atau berkas hilang
            return r.json().catch(function () { return {}; }).then(function (j) {
              batal();
              if (j.lanjut) lanjutkan(j.lanjut); else location.reload();
            });
          }
          if (total > UNDUH_MAKS && !badan) {                 // sangat besar: langsung ke cakram lewat pengunduh browser
            if (r.body) r.body.cancel();
            batal();
            location.assign(alamat);
            return null;
          }
          if (bilah) bilah.berhenti();                        // server selesai; sisanya = byte yang diterima
          var dari = null, terima = 0, potongan = [], pembaca = r.body.getReader();
          return (function baca() {
            return pembaca.read().then(function (p) {
              if (p.done) return;
              potongan.push(p.value);
              terima += p.value.length;
              if (bilah && total) {
                bilah.berhenti();
                if (dari === null) dari = bilah.nilai;
                bilah.atur(Math.min(dari + (100 - dari) * terima / total, 99), "Mengunduh…");
              }
              return baca();
            });
          })().then(function () {
            simpanBerkas(new Blob(potongan, { type: r.headers.get("Content-Type") || "" }), namaBerkas(disposisi));
            beres();
          });
        })
        .catch(function () {
          batal();
          window.notifikasi("Unduhan terputus. Coba lagi.", "galat");
        });
    }

    return { mulai: mulai, token: token, unggah: unggah, unduh: unduh, adaBerkas: adaBerkas, data: data, tujuan: tujuan };
  })();

  // Halaman yang dititipkan server dibuka di /progres/<token>/lanjut (sekali pakai): kembalikan alamat halaman asalnya
  if (/^\/progres\/[^/]+\/lanjut$/.test(location.pathname)) {
    try { history.replaceState(null, "", sessionStorage.getItem("progres-asal") || "/"); } catch (e) { /* abaikan */ }
  }

  document.addEventListener("click", function (e) {
    var a = e.target.closest("a[data-unduh]");
    if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    progresTombol.unduh(a, a.href, null);
  });

  document.addEventListener("submit", function (e) {
    var form = e.target, tombol = e.submitter || null;
    if (e.defaultPrevented || !form.matches) return;
    if (tombol && tombol.formMethod === "dialog") return;         // tombol Batal/Tutup di dalam dialog
    if (form.dataset.terkirim) { e.preventDefault(); return; }    // sudah terkirim: tolak kiriman ganda
    if (tombol && tombol.hasAttribute("data-unduh")) {
      e.preventDefault();
      progresTombol.unduh(tombol, progresTombol.tujuan(form, tombol), progresTombol.data(form, tombol));
      return;
    }
    var sekali = form.matches("[data-kirim-sekali]");
    var teks = tombol && (tombol.dataset.tombolProgres || (sekali && tombol.matches(".tombol") && form.dataset.teksProses));
    if (!teks && !sekali) return;
    form.dataset.terkirim = "1";
    var bilah = teks ? progresTombol.mulai(tombol, teks) : null;
    var semua = sekali ? Array.prototype.slice.call(form.querySelectorAll("button[type=submit]")) : [];
    if (tombol && semua.indexOf(tombol) < 0) semua.push(tombol);  // tombol di luar formulir (atribut form="...")
    semua = semua.filter(function (t) { return !t.disabled; });
    // Ditunda sampai formulir mulai terkirim: tombol yang dinonaktifkan saat event submit tidak ikut mengirim
    // name/value-nya (mis. aksi="naik:<id>" pada formulir dengan banyak tombol aksi)
    setTimeout(function () { semua.forEach(function (t) { t.disabled = true; }); }, 0);

    if (bilah && progresTombol.adaBerkas(form)) {
      e.preventDefault();
      progresTombol.unggah(form, tombol, bilah, function (pesan) {
        bilah.kembalikan();
        semua.forEach(function (t) { t.disabled = false; });
        delete form.dataset.terkirim;
        if (form.hasAttribute("data-jaga-perubahan")) form.dispatchEvent(new Event("ubah-daftar"));   // isian belum tersimpan
        window.notifikasi(pesan, "galat");
      });
    } else if (bilah) {
      // Formulir biasa: dikirim browser seperti biasa; selama menunggu halaman berikutnya, progresnya ditanyakan
      var kolom = form.querySelector("input[name=_progres]") || form.appendChild(document.createElement("input"));
      kolom.type = "hidden";
      kolom.name = "_progres";
      kolom.value = progresTombol.token();
      bilah.pantau(kolom.value);
    }
  });
  // Bila halaman dibuka lagi lewat tombol Kembali browser, kembalikan tombol & formulir seperti semula
  window.addEventListener("pageshow", function (e) {
    if (!e.persisted) return;
    Array.prototype.forEach.call(document.querySelectorAll(".tombol-progres"), function (t) {
      if (t._progres) t._progres.kembalikan();
    });
    Array.prototype.forEach.call(document.querySelectorAll("form[data-terkirim]"), function (form) {
      delete form.dataset.terkirim;
      if (form.matches("[data-kirim-sekali]"))
        Array.prototype.forEach.call(form.querySelectorAll("button[type=submit]"), function (t) { t.disabled = false; });
    });
  });

  /* ---------- 6. Pilih semua (tabel dengan kolom centang) ----------
     data-pilih-semua (kotak di kepala tabel), data-pilih-item (kotak per baris; yang disabled diabaikan),
     data-jumlah-dipilih (teks jumlah), data-perlu-pilihan (tombol yang nonaktif bila belum ada pilihan). */
  var induk = document.querySelector("[data-pilih-semua]");
  if (induk) {
    var anak = Array.prototype.filter.call(document.querySelectorAll("[data-pilih-item]"), function (c) { return !c.disabled; });
    var jumlahEl = document.querySelector("[data-jumlah-dipilih]");
    var tombolProses = document.querySelectorAll("[data-perlu-pilihan]");   // bisa lebih dari satu (mis. ZIP + Buat ulang)
    // Kotak induk hanya mengenai baris yang TAMPIL (bukan yang disembunyikan saringan/halaman, bagian 11 & 34)
    var tampak = function () { return anak.filter(function (c) { return !c.closest("[hidden]"); }); };
    var perbarui = function () {
      var n = anak.filter(function (c) { return c.checked; }).length;
      var lihat = tampak(), nLihat = lihat.filter(function (c) { return c.checked; }).length;
      induk.checked = lihat.length > 0 && nLihat === lihat.length;
      induk.indeterminate = nLihat > 0 && nLihat < lihat.length;
      induk.disabled = lihat.length === 0;
      if (jumlahEl) jumlahEl.textContent = n;
      Array.prototype.forEach.call(tombolProses, function (t) { t.disabled = n === 0; });
    };
    induk.addEventListener("change", function () {
      tampak().forEach(function (c) { c.checked = induk.checked; });
      perbarui();
    });
    anak.forEach(function (c) { c.addEventListener("change", perbarui); });
    document.addEventListener("tampilan-baris", perbarui);
    perbarui();
  }

  /* ---------- 7. Nama berkas terpilih (input file bergaya tombol) ----------
     Satu berkas: namanya; beberapa (input multiple): "3 berkas: a.pdf, b.pdf, c.pdf".
     Tombol [data-butuh-berkas="<id input>"] aktif hanya bila input itu berisi berkas. */
  Array.prototype.forEach.call(document.querySelectorAll("[data-pilih-berkas]"), function (input) {
    var nama = input.parentNode.querySelector("[data-nama-berkas]");
    var awal = nama ? nama.textContent : "";
    var tombolButuh = input.id ? document.querySelectorAll('[data-butuh-berkas="' + input.id + '"]') : [];
    var perbarui = function () {
      var berkas = Array.prototype.map.call(input.files, function (f) { return f.name; });
      if (nama) nama.textContent = !berkas.length ? awal
        : berkas.length === 1 ? berkas[0] : berkas.length + " berkas: " + berkas.join(", ");
      Array.prototype.forEach.call(tombolButuh, function (t) { t.disabled = !berkas.length; });
    };
    input.addEventListener("change", perbarui);
    perbarui();
  });

  /* ---------- 8. Progres proses latar ----------
     <div data-pantau-progres="URL status JSON">: tanya progres tiap detik, perbarui bilah,
     lalu muat ulang halaman (dengan notifikasi) setelah selesai. */
  var pantau = document.querySelector("[data-pantau-progres]");
  if (pantau && window.fetch) {
    var urlStatus = pantau.getAttribute("data-pantau-progres");
    var elTahap = pantau.querySelector("[data-progres-tahap]");
    var elAngka = pantau.querySelector("[data-progres-angka]");
    var elBilah = pantau.querySelector("[data-progres-bilah]");
    var elIsi = pantau.querySelector("[data-progres-isi]");
    var elCatatan = pantau.querySelector("[data-progres-catatan]");
    var gagalBeruntun = 0;

    var tampilkan = function (d) {
      var tahap = d.selesai ? "Selesai" : d.tahap;
      if (tahap && elTahap.textContent !== tahap) elTahap.textContent = tahap;
      elAngka.textContent = d.persen + "%";
      elIsi.style.width = d.persen + "%";
      elBilah.setAttribute("aria-valuenow", d.persen);
    };

    var tanya = function () {
      fetch(urlStatus, { headers: { "Accept": "application/json" }, credentials: "same-origin", cache: "no-store" })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (d) {
          gagalBeruntun = 0;
          tampilkan(d);
          if (d.selesai) {
            try { sessionStorage.setItem("notifikasi-tertunda", JSON.stringify({ pesan: d.pesan, jenis: d.jenis })); } catch (e) {}
            setTimeout(function () { window.location.reload(); }, 400);
          } else {
            setTimeout(tanya, 1000);
          }
        })
        .catch(function () {
          gagalBeruntun += 1;
          if (gagalBeruntun < 30) {
            setTimeout(tanya, 2000);
          } else {
            elCatatan.textContent = "Progres tidak dapat dimuat. Muat ulang halaman ini secara manual.";
          }
        });
    };
    setTimeout(tanya, 500);
  }

  /* ---------- 9. Konfirmasi sebelum tindakan yang tidak bisa dibatalkan ----------
     <form data-konfirmasi="Hapus {n} riwayat?" data-konfirmasi-judul="Hapus riwayat" data-konfirmasi-tombol="Hapus">
     {n} diganti jumlah [data-pilih-item] yang dicentang di dalam form. Dialog memakai <dialog> bawaan browser:
     fokus terkunci di dalam dialog, Esc = batal. */
  var dialog = document.getElementById("dialog-konfirmasi");
  var formMenunggu = null, tombolPengirim = null, lanjutMenunggu = null, fokusSemula = null;
  function bukaKonfirmasi(judul, pesan, tombol) {
    document.getElementById("dk-judul").textContent = judul || "Konfirmasi";
    document.getElementById("dk-pesan").textContent = pesan;
    document.getElementById("dk-ya").textContent = tombol || "Ya";
    dialog.returnValue = "";
    dialog.showModal();
  }
  // Dari JS: window.konfirmasi("Pesan", { judul: "...", tombol: "Hapus" }, function () { ...bila Ya... })
  window.konfirmasi = function (pesan, opsi, lanjut) {
    if (!dialog || !dialog.showModal) { lanjut(); return; }
    opsi = opsi || {};
    lanjutMenunggu = lanjut;
    fokusSemula = document.activeElement;
    bukaKonfirmasi(opsi.judul, pesan, opsi.tombol);
  };
  if (dialog && dialog.showModal) {
    document.addEventListener("submit", function (e) {
      var form = e.target;
      // Atribut boleh di tombol pengirim (mis. tombol Hapus di dalam form besar) atau di form
      var sumber = e.submitter && e.submitter.dataset.konfirmasi ? e.submitter : form;
      if (!sumber.dataset || !sumber.dataset.konfirmasi) return;
      if (form.dataset.dikonfirmasi === "1") { delete form.dataset.dikonfirmasi; return; }
      e.preventDefault();
      var n = form.querySelectorAll("[data-pilih-item]:checked").length;
      formMenunggu = form;
      tombolPengirim = e.submitter || null;
      bukaKonfirmasi(sumber.dataset.konfirmasiJudul, sumber.dataset.konfirmasi.replace("{n}", n), sumber.dataset.konfirmasiTombol);
    }, true);   // fase capture: berjalan sebelum handler lain
    dialog.addEventListener("close", function () {
      var ya = dialog.returnValue === "ya";
      if (ya && formMenunggu) {
        formMenunggu.dataset.dikonfirmasi = "1";
        if (formMenunggu.requestSubmit) formMenunggu.requestSubmit(tombolPengirim || undefined);
        else formMenunggu.submit();
      } else if (ya && lanjutMenunggu) {
        lanjutMenunggu();
      } else if (tombolPengirim || fokusSemula) {
        (tombolPengirim || fokusSemula).focus();
      }
      formMenunggu = null;
      tombolPengirim = null;
      lanjutMenunggu = null;
      fokusSemula = null;
    });
  }

  /* ---------- 10. Zona unggah foto: pilih, seret-lepas, atau tempel (Ctrl+V) ----------
     Semua berkas dikumpulkan di satu DataTransfer lalu dipasang ke <input type=file>, sehingga
     formulir dikirim seperti biasa. data-maks-berkas = batas byte per berkas, data-sisa = sisa kuota foto. */
  var zona = document.querySelector("[data-zona-unggah]");
  if (zona && window.DataTransfer) {
    var masukan = zona.querySelector("input[type=file]");
    var daftarPratinjau = document.querySelector("[data-pratinjau-unggah]");
    var tombolUnggah = document.querySelector("[data-tombol-unggah]");
    var maksByte = parseInt(zona.dataset.maksBerkas, 10);
    var sisaKuota = parseInt(zona.dataset.sisa, 10);
    var kumpulan = new DataTransfer();
    var TIPE = ["image/jpeg", "image/png", "image/webp", "image/gif", "image/bmp"];

    var gambarPratinjau = function () {
      Array.prototype.forEach.call(daftarPratinjau.querySelectorAll("img"), function (img) { URL.revokeObjectURL(img.src); });
      daftarPratinjau.textContent = "";
      Array.prototype.forEach.call(kumpulan.files, function (berkas, i) {
        var li = document.createElement("li");
        li.className = "grid gap-1 text-xs";
        var img = document.createElement("img");
        img.src = URL.createObjectURL(berkas);
        img.alt = "Pratinjau " + berkas.name;
        img.className = "aspect-square w-full rounded-md border border-garis bg-permukaan-2 object-cover";
        var nama = document.createElement("span");
        nama.className = "truncate text-redup";
        nama.textContent = berkas.name;
        var buang = document.createElement("button");
        buang.type = "button";
        buang.className = "tombol tombol-teks min-h-8 px-2 text-xs";
        buang.textContent = "Batalkan";
        buang.setAttribute("aria-label", "Batalkan " + berkas.name);
        buang.addEventListener("click", function () {
          var baru = new DataTransfer();
          Array.prototype.forEach.call(kumpulan.files, function (b, j) { if (j !== i) baru.items.add(b); });
          kumpulan = baru;
          masukan.files = kumpulan.files;
          gambarPratinjau();
        });
        li.appendChild(img); li.appendChild(nama); li.appendChild(buang);
        daftarPratinjau.appendChild(li);
      });
      if (tombolUnggah) tombolUnggah.disabled = kumpulan.files.length === 0;
      masukan.dispatchEvent(new Event("berkas-berubah", { bubbles: true }));   // dibaca bagian 36 (presensi)
    };

    var tambah = function (berkasBaru) {
      Array.prototype.forEach.call(berkasBaru, function (berkas) {
        if (TIPE.indexOf(berkas.type) === -1) {
          window.notifikasi(berkas.name + ": bukan foto JPG, PNG, WebP, GIF, atau BMP.", "galat");
        } else if (berkas.size > maksByte) {
          window.notifikasi(berkas.name + ": lebih dari " + Math.round(maksByte / 1048576) + " MB.", "galat");
        } else if (kumpulan.files.length >= sisaKuota) {
          window.notifikasi("Batas jumlah foto tercapai; " + berkas.name + " tidak ditambahkan.", "galat");
        } else {
          kumpulan.items.add(berkas);
        }
      });
      masukan.files = kumpulan.files;
      gambarPratinjau();
    };

    masukan.addEventListener("change", function () {
      var dipilih = Array.prototype.slice.call(masukan.files);
      masukan.files = kumpulan.files;      // pilihan sebelumnya tetap ada
      tambah(dipilih);
    });
    ["dragenter", "dragover"].forEach(function (jenis) {
      zona.addEventListener(jenis, function (e) { e.preventDefault(); zona.dataset.seret = ""; });
    });
    ["dragleave", "drop"].forEach(function (jenis) {
      zona.addEventListener(jenis, function () { delete zona.dataset.seret; });
    });
    zona.addEventListener("drop", function (e) {
      e.preventDefault();
      if (e.dataTransfer && e.dataTransfer.files.length) tambah(e.dataTransfer.files);
    });
    // Tempel gambar dari clipboard di mana pun pada halaman (teks biasa tetap ditempel seperti biasa)
    document.addEventListener("paste", function (e) {
      var item = e.clipboardData ? Array.prototype.slice.call(e.clipboardData.items) : [];
      var gambar = item.filter(function (it) { return it.kind === "file" && it.type.indexOf("image/") === 0; });
      if (!gambar.length) return;
      e.preventDefault();
      tambah(gambar.map(function (it, i) {
        var b = it.getAsFile();
        var akhiran = (b.type.split("/")[1] || "png").replace("jpeg", "jpg");
        return new File([b], "tempelan-" + Date.now() + "-" + (i + 1) + "." + akhiran, { type: b.type });
      }));
      window.notifikasi(gambar.length + " gambar " + (zona.dataset.pesanTempel || "ditempel. Klik Unggah foto untuk menyimpan."), "info");
    });
    gambarPratinjau();
  }

  /* ---------- 20. Zona seret-lepas berkas umum: <div data-seret-berkas> berisi <input type=file> ----------
     Berkas yang dilepas digabung dengan pilihan sebelumnya lalu dipasang ke input (event "change" agar nama
     berkas & tombol [data-butuh-berkas] ikut diperbarui). Hanya berkas yang cocok dengan atribut accept
     yang diambil. Berbeda dari [data-zona-unggah] yang khusus foto Arsip Lembur. */
  if (window.DataTransfer) {
    Array.prototype.forEach.call(document.querySelectorAll("[data-seret-berkas]"), function (zonaBerkas) {
      var input = zonaBerkas.querySelector("input[type=file]");
      if (!input) return;
      var akhiranBoleh = (input.accept || "").split(",").map(function (a) { return a.trim().toLowerCase(); })
        .filter(function (a) { return a.charAt(0) === "."; });
      var cocok = function (f) {
        if (!akhiranBoleh.length) return true;
        var nama = f.name.toLowerCase();
        return akhiranBoleh.some(function (a) { return nama.slice(-a.length) === a; });
      };
      ["dragenter", "dragover"].forEach(function (jenis) {
        zonaBerkas.addEventListener(jenis, function (e) { e.preventDefault(); zonaBerkas.dataset.seret = ""; });
      });
      ["dragleave", "drop"].forEach(function (jenis) {
        zonaBerkas.addEventListener(jenis, function () { delete zonaBerkas.dataset.seret; });
      });
      zonaBerkas.addEventListener("drop", function (e) {
        e.preventDefault();
        if (!e.dataTransfer || !e.dataTransfer.files.length) return;
        var kumpulan = new DataTransfer();
        Array.prototype.forEach.call(input.files, function (f) { kumpulan.items.add(f); });
        var ditolak = [];
        Array.prototype.forEach.call(e.dataTransfer.files, function (f) {
          if (cocok(f)) kumpulan.items.add(f); else ditolak.push(f.name);
        });
        if (ditolak.length) window.notifikasi(ditolak.join(", ") + ": bukan berkas " + akhiranBoleh.join("/").toUpperCase().replace(/\./g, "") + ".", "galat");
        input.files = kumpulan.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });
    });
  }

  /* ---------- 19. Tampilkan/sembunyikan kata sandi: <button data-tampil-sandi="<id input>"> ----------
     Tombol dibuat makro field (ui.html) dalam keadaan hidden; baru ditampilkan di sini agar tanpa JS tidak ada
     tombol yang tidak berfungsi. Saat formulir dikirim, isian dikembalikan ke type="password". */
  document.querySelectorAll("[data-tampil-sandi]").forEach(function (tombol) {
    var isian = document.getElementById(tombol.dataset.tampilSandi);
    if (!isian) return;
    var ikonTampil = tombol.querySelector("[data-ikon-tampil]");
    var ikonSembunyi = tombol.querySelector("[data-ikon-sembunyi]");
    var labelAsli = tombol.getAttribute("aria-label");
    function atur(terlihat) {
      isian.type = terlihat ? "text" : "password";
      tombol.setAttribute("aria-pressed", terlihat ? "true" : "false");
      tombol.setAttribute("aria-label", terlihat ? labelAsli.replace(/^Tampilkan/, "Sembunyikan") : labelAsli);
      tombol.title = terlihat ? "Sembunyikan kata sandi" : "Tampilkan kata sandi";
      ikonTampil.hidden = terlihat;
      ikonSembunyi.hidden = !terlihat;
    }
    tombol.hidden = false;
    tombol.addEventListener("click", function () {
      var posisi = isian.selectionStart;
      atur(isian.type === "password");
      isian.focus();
      try { isian.setSelectionRange(posisi, posisi); } catch (e) { /* abaikan */ }
    });
    if (isian.form) isian.form.addEventListener("submit", function () { atur(false); });
  });

  /* ---------- 21. Cari berita (formulir kegiatan Arsip Lembur): beberapa tab pencarian sekali klik ----------
     <div data-cari-berita data-sumber="[{id, nama, templat, butuh_akun, bisa}]" data-bulan="[...]" data-akun-ig
     data-penanda data-maks-tab> berisi [data-kata-kunci], chip [data-pakai-tokoh] (+ [data-wadah-tokoh],
     [data-label-tokoh]), [data-pratinjau-cari] > [data-teks-pratinjau], checkbox [data-sumber-cari],
     [data-tombol-cari] > [data-label-cari], [data-syarat-cari], [data-hasil-cari] (aria-live), [data-panduan-popup].
     Kata kunci = tokoh + kegiatan (tanpa tanggal & judul), mengikuti isian sampai diketik sendiri; chip Tokoh
     mengeluarkan/memasukkan tokoh. Tanggal & kata penanda ditambahkan templat sumber ({tanggal_dmy}, {penanda}, ...).
     URL dibentuk di sini (tanpa akses jaringan dari server) secara SINKRON di dalam penangan klik, karena browser
     hanya mengizinkan pop-up langsung dari klik pengguna. URL kembar dibuka sekali; maks. data-maks-tab tab.
     Tab dibuka kosong dulu agar tab yang DIBLOKIR terdeteksi (window.open dengan "noopener" SELALU mengembalikan null
     walau berhasil), lalu opener diputus dan tab diarahkan ke URL; halaman ini dikirim dengan Referrer-Policy:
     same-origin sehingga alamatnya tidak terkirim ke situs tujuan (setara noopener + noreferrer).
     Chrome/Edge/Firefox biasanya hanya mengizinkan SATU pop-up per klik dan memblokir sisanya diam-diam. Halaman web
     tidak bisa memberi izin pop-up untuk dirinya sendiri, jadi bila ada yang diblokir tampil [data-panduan-popup]:
     tautan "Buka manual" per tab dan langkah mengizinkan pop-up SEKALI sesuai browser (chromium | firefox). */

  /* <cari-berita-murni> Fungsi murni tanpa DOM; diuji tests/test_cari_berita.py (UjiPembentukUrl, lewat node). */
  function rapiCari(t) { return String(t || "").replace(/\s+/g, " ").trim(); }
  function nilaiCari(data) {
    // data: {kataKunci, tokoh, kegiatan, judul, tanggalIso, bulan: [12 nama], penanda, akunIg}
    var cocok = /^(\d{4})-(\d{2})-(\d{2})$/.exec(data.tanggalIso || "");
    var tgl = cocok ? new Date(Date.UTC(+cocok[1], +cocok[2] - 1, +cocok[3])) : null;
    if (tgl && tgl.getUTCDate() !== +cocok[3]) tgl = null;   // tanggal tidak ada, mis. 2026-02-30
    return {
      kata_kunci: rapiCari(data.kataKunci), tokoh: rapiCari(data.tokoh), kegiatan: rapiCari(data.kegiatan),
      judul: rapiCari(data.judul),
      tanggal_dmy: tgl ? cocok[3] + "/" + cocok[2] + "/" + cocok[1] : "",
      tanggal: tgl ? tgl.getUTCDate() + " " + (data.bulan || [])[tgl.getUTCMonth()] + " " + tgl.getUTCFullYear() : "",
      tanggal_iso: tgl ? cocok[0] : "", penanda: rapiCari(data.penanda), akun_ig: rapiCari(data.akunIg)
    };
  }
  function bentukUrlCari(templat, nilai) {
    // Nilai di-URL-encode (spasi -> "+", seperti formulir pencarian); penanda tak dikenal dibiarkan
    var url = String(templat).replace(/\{([a-z_]+)\}/g, function (utuh, nama) {
      if (!Object.prototype.hasOwnProperty.call(nilai, nama)) return utuh;
      return encodeURIComponent(nilai[nama]).replace(/%20/g, "+");
    });
    // Nilai kosong: rapikan "+" berurutan / di tepi parameter, lalu "&&", "?&", dan "&"/"?" di akhir
    return url.replace(/\+{2,}/g, "+").replace(/([?&=])\+/g, "$1").replace(/\+(?=[&#]|$)/g, "")
      .replace(/&{2,}/g, "&").replace(/\?&/, "?").replace(/[?&]+$/, "");
  }
  function polaTokoh(tokoh) {
    var aman = rapiCari(tokoh).replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/ /g, "\\s+");
    return new RegExp("(^|\\s)" + aman + "(?=\\s|$)", "i");
  }
  function keluarkanTokoh(teks, tokoh) {
    // Hapus tokoh (sebagai kata utuh, huruf besar/kecil sama) dari kata kunci
    return rapiCari(tokoh) ? rapiCari(String(teks || "").replace(polaTokoh(tokoh), " ")) : rapiCari(teks);
  }
  function masukkanTokoh(teks, tokoh) {
    tokoh = rapiCari(tokoh);
    if (!tokoh || polaTokoh(tokoh).test(teks || "")) return rapiCari(teks);
    return rapiCari(tokoh + " " + (teks || ""));
  }
  function daftarTabCari(sumber, nilai) {
    // sumber: [{nama, templat}] urut -> [{nama, url}] tanpa URL kembar (yang pertama dipakai)
    var sudah = {};
    return sumber.map(function (s) { return { nama: s.nama, url: bentukUrlCari(s.templat, nilai) }; })
      .filter(function (t) { if (sudah[t.url]) return false; sudah[t.url] = true; return true; });
  }
  function kataPratinjau(tab) {
    // Kata kunci akhir = parameter q pada tab pertama yang memilikinya ("" bila tidak ada)
    for (var i = 0; i < tab.length; i++) {
      var q = "";
      try { q = new URL(tab[i].url).searchParams.get("q") || ""; } catch (e) { q = ""; }
      if (q) return q;
    }
    return "";
  }
  /* </cari-berita-murni> */

  Array.prototype.forEach.call(document.querySelectorAll("[data-cari-berita]"), function (panel) {
    var sumber, bulan;
    try {
      sumber = JSON.parse(panel.dataset.sumber || "[]");
      bulan = JSON.parse(panel.dataset.bulan || "[]");
    } catch (e) { return; }
    var petaSumber = {};
    sumber.forEach(function (s) { petaSumber[String(s.id)] = s; });
    var maks = parseInt(panel.dataset.maksTab, 10) || 6;
    var kunci = panel.querySelector("[data-kata-kunci]");
    var pakaiTokoh = panel.querySelector("[data-pakai-tokoh]");
    var wadahTokoh = panel.querySelector("[data-wadah-tokoh]");
    var labelTokoh = panel.querySelector("[data-label-tokoh]");
    var pratinjau = panel.querySelector("[data-pratinjau-cari]");
    var teksPratinjau = panel.querySelector("[data-teks-pratinjau]");
    var tombol = panel.querySelector("[data-tombol-cari]");
    var label = panel.querySelector("[data-label-cari]");
    var syarat = panel.querySelector("[data-syarat-cari]");
    var hasil = panel.querySelector("[data-hasil-cari]");
    var nilaiIsian = function (id) { var el = document.getElementById(id); return el ? el.value : ""; };
    var tokoh = function () { return rapiCari(nilaiIsian("f-tokoh")); };
    var kunciOtomatis = function () {
      return rapiCari((pakaiTokoh.checked ? tokoh() : "") + " " + nilaiIsian("f-kegiatan"));
    };
    var diubahManual = false;   // kata kunci ikut tokoh/kegiatan selama belum diketik sendiri
    var terpilih = function () {
      return Array.prototype.filter.call(panel.querySelectorAll("[data-sumber-cari]"),
        function (c) { return c.checked && !c.disabled && petaSumber[c.value]; })
        .map(function (c) { return petaSumber[c.value]; });
    };
    var tabSekarang = function () {
      var nilai = nilaiCari({
        kataKunci: kunci.value, tokoh: pakaiTokoh.checked ? tokoh() : "", kegiatan: nilaiIsian("f-kegiatan"),
        judul: nilaiIsian("f-judul"), tanggalIso: nilaiIsian("f-tanggal"), bulan: bulan,
        penanda: panel.dataset.penanda, akunIg: panel.dataset.akunIg
      });
      return daftarTabCari(terpilih(), nilai);
    };
    var perbarui = function () {
      var tab = tabSekarang(), n = tab.length, lebih = n > maks;
      label.textContent = n ? "Cari berita (" + n + " tab)" : "Cari berita";
      tombol.disabled = kunci.value.trim() === "" || n === 0 || lebih;
      syarat.textContent = lebih ? "Pilih maksimal " + maks + " tab sekali klik." : "";
      syarat.hidden = !lebih;
      var kata = kunci.value.trim() ? kataPratinjau(tab) : "";
      teksPratinjau.textContent = kata;
      pratinjau.hidden = !kata;
      pratinjau.title = kata;
      labelTokoh.textContent = tokoh();
      wadahTokoh.hidden = !tokoh();
    };

    // ---- Panduan izin pop-up + tautan "Buka manual" untuk tab yang diblokir ----
    var panduan = panel.querySelector("[data-panduan-popup]");
    var daftarManual = panel.querySelector("[data-daftar-manual]");
    var ua = navigator.userAgent;
    var jenisBrowser = /Firefox\//.test(ua) ? "firefox" : "chromium";
    var alamatPengaturan = jenisBrowser === "firefox" ? "about:preferences#privacy"
      : /Edg\//.test(ua) ? "edge://settings/content/popups" : "chrome://settings/content/popups";
    Array.prototype.forEach.call(panduan.querySelectorAll("[data-panduan-browser]"), function (ol) {
      ol.hidden = ol.dataset.panduanBrowser !== jenisBrowser;
    });
    Array.prototype.forEach.call(panduan.querySelectorAll("[data-alamat-situs]"), function (el) {
      el.textContent = location.origin;
    });
    var salinSitus = panduan.querySelector("[data-salin-situs]");
    var salinPengaturan = panduan.querySelector("[data-salin-pengaturan]");
    salinSitus.setAttribute("data-salin", location.origin);
    salinSitus.setAttribute("data-salin-pesan", "Alamat aplikasi disalin.");
    // Alamat chrome:// / edge:// / about: tidak bisa dibuka dari halaman web: salin lalu tempel di bilah alamat
    salinPengaturan.setAttribute("data-salin", alamatPengaturan);
    salinPengaturan.setAttribute("data-salin-pesan", "Disalin. Tempel di bilah alamat tab baru.");

    var bukaTab = function (url) {
      var tab = window.open("", "_blank");
      if (!tab) return false;
      try { tab.opener = null; } catch (e) { /* abaikan */ }
      tab.location.replace(url);
      return true;
    };
    var tulisHasil = function (teks, kelas) {
      hasil.textContent = "";
      var p = document.createElement("p");
      p.className = kelas;
      p.textContent = teks;
      hasil.appendChild(p);
    };
    var tampilkanHasil = function (dibuka, diblokir) {
      daftarManual.textContent = "";
      if (!diblokir.length) {
        tulisHasil(dibuka + " tab dibuka.", "text-redup");
        panduan.hidden = true;
        return;
      }
      tulisHasil("Browser memblokir " + diblokir.length + " dari " + (dibuka + diblokir.length) +
        " tab. Buka manual di bawah, atau izinkan pop-up agar semua tab terbuka sekaligus.",
        "font-medium text-bahaya-teks");
      diblokir.forEach(function (item) {
        var li = document.createElement("li");
        var a = document.createElement("a");
        a.href = item.url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.className = "font-semibold text-current underline underline-offset-4";
        a.textContent = "Buka manual: " + item.nama;
        // Tautan yang sudah diklik dihapus dari daftar (setelah browser memproses kliknya)
        a.addEventListener("click", function () {
          setTimeout(function () {
            li.remove();
            if (!daftarManual.children.length) { daftarManual.hidden = true; tulisHasil("Semua tab sudah dibuka.", "text-redup"); }
          }, 0);
        });
        li.appendChild(a);
        daftarManual.appendChild(li);
      });
      daftarManual.hidden = false;
      panduan.hidden = false;
    };

    kunci.addEventListener("input", function () { diubahManual = kunci.value.trim() !== ""; perbarui(); });
    ["f-tokoh", "f-kegiatan", "f-judul", "f-tanggal"].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      var ikuti = function () { if (!diubahManual) kunci.value = kunciOtomatis(); perbarui(); };
      el.addEventListener("input", ikuti);
      el.addEventListener("change", ikuti);
    });
    pakaiTokoh.addEventListener("change", function () {
      if (!diubahManual) kunci.value = kunciOtomatis();
      else kunci.value = pakaiTokoh.checked ? masukkanTokoh(kunci.value, tokoh()) : keluarkanTokoh(kunci.value, tokoh());
    });
    panel.addEventListener("change", perbarui);
    // Enter di kata kunci = cari, bukan mengirim formulir kegiatan
    panel.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" || !e.target.matches("input[type=search]")) return;
      e.preventDefault();
      if (!tombol.disabled) tombol.click();
    });
    tombol.addEventListener("click", function () {
      var tab = tabSekarang().slice(0, maks);
      var diblokir = tab.filter(function (item) { return !bukaTab(item.url); });
      tampilkanHasil(tab.length - diblokir.length, diblokir);
    });

    panel.hidden = false;
    if (kunci.value.trim() !== kunciOtomatis()) diubahManual = kunci.value.trim() !== "";
    perbarui();
  });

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

  /* ---------- 23. Cari global (panel gaya Spotlight) + sorotan ?cari= di halaman tujuan ----------
     Pemicu: Ctrl+F / Cmd+F (bisa dimatikan di Pengaturan: localStorage["cari-ctrl-f"] = "mati"), Ctrl+K / Cmd+K, dan
     "/" bila fokus tidak di kolom isian. TIDAK diambil alih (pencarian bawaan browser tetap jalan) bila panel sudah
     terbuka, dialog modal lain terbuka, atau fokus di dalam [data-tanpa-cari-global]. Teks terseleksi satu baris
     (<= 100 karakter) dijadikan isi kolom cari. Hasil dari GET /cari/saran?q= (JSON bersegmen, tanpa HTML) dibangun
     dengan textContent/<mark>; debounce 200 ms, permintaan lama dibatalkan (AbortController) dan respons usang
     diabaikan. Pola ARIA combobox + listbox (opsi dikelompokkan role="group"), aria-activedescendant.
     Halaman tujuan: kata dari ?cari= disorot di dalam [data-sorot-cari] (lewati script/style/textarea/input/...),
     digulir ke yang pertama; Esc menghapus sorotan. Isian textarea/input yang memuat kata (atau yang dituju #jangkar)
     difokuskan dan kemunculan pertamanya diblok. Mode baca Materi Podcast memakai pencarian bawaannya (bagian 18). */

  /* <cari-global-murni> Fungsi murni tanpa DOM; diuji tests/test_cari.py (UjiJsCari, lewat node). */
  var BULAN_CARI = ["januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus", "september", "oktober",
    "november", "desember"];
  var SINGKAT_CARI = { jan: 1, feb: 2, peb: 2, mar: 3, apr: 4, mei: 5, jun: 6, jul: 7, agu: 8, agt: 8, ags: 8, agus: 8,
    sep: 9, sept: 9, okt: 10, nov: 11, nop: 11, des: 12 };
  var SINGKAT_DATA_CARI = { 1: ["jan"], 2: ["feb"], 3: ["mar"], 4: ["apr"], 5: ["mei"], 6: ["jun"], 7: ["jul"],
    8: ["agu", "agt", "ags"], 9: ["sep", "sept"], 10: ["okt"], 11: ["nov"], 12: ["des"] };
  function rendahCari(t) {
    // huruf kecil dengan panjang tetap agar posisi karakter tidak bergeser
    return String(t || "").split("").map(function (c) { var r = c.toLowerCase(); return r.length === 1 ? r : c; }).join("");
  }
  function nomorBulanCari(nama) {
    var i = BULAN_CARI.indexOf(nama);
    return i >= 0 ? i + 1 : SINGKAT_CARI[nama];
  }
  function tanggalSahCari(h, b, t) {
    var d = new Date(Date.UTC(t, b - 1, h));
    return b >= 1 && b <= 12 && d.getUTCDate() === h && d.getUTCMonth() === b - 1;
  }
  function varianTanggalCari(h, b, t) {
    // sama dengan kueri.varian_tanggal() di server
    var dua = function (n) { return (n < 10 ? "0" : "") + n; };
    var hasil = [], pasangan = [[dua(h), dua(b)]];
    if (h < 10 || b < 10) pasangan.push([String(h), String(b)]);
    pasangan.forEach(function (p) { "/-.".split("").forEach(function (s) { hasil.push(p[0] + s + p[1] + s + t); }); });
    (h < 10 ? [String(h), dua(h)] : [String(h)]).forEach(function (hh) {
      hasil.push(hh + " " + BULAN_CARI[b - 1] + " " + t);
      SINGKAT_DATA_CARI[b].forEach(function (s) { hasil.push(hh + " " + s + " " + t, hh + " " + s + ". " + t); });
    });
    return hasil;
  }
  function istilahSorot(q) {
    // Kata & varian tanggal yang disorot di halaman tujuan; yang panjang dulu
    var teks = rendahCari(q).replace(/\s+/g, " ").trim().slice(0, 100), hasil = [];
    var nama = BULAN_CARI.concat(Object.keys(SINGKAT_CARI)).sort(function (a, b) { return b.length - a.length; }).join("|");
    teks = teks.replace(/(\d{1,2})([\/.-])(\d{1,2})\2(\d{4})/g, function (m, h, s, b, t) {
      if (!tanggalSahCari(+h, +b, +t)) return m;
      hasil = hasil.concat(varianTanggalCari(+h, +b, +t));
      return " ";
    });
    teks = teks.replace(new RegExp("(\\d{1,2})\\s+(" + nama + ")\\.?\\s+(\\d{4})", "g"), function (m, h, n, t) {
      var b = nomorBulanCari(n);
      if (!tanggalSahCari(+h, b, +t)) return m;
      hasil = hasil.concat(varianTanggalCari(+h, b, +t));
      return " ";
    });
    (teks.match(/[\p{L}\p{N}%_]+/gu) || []).forEach(function (k) { if (k.length >= 2) hasil.push(k); });
    return hasil.filter(function (x, i) { return hasil.indexOf(x) === i; })
      .sort(function (a, b) { return b.length - a.length; });
  }
  function rentangSorot(teks, istilah) {
    // [[awal, akhir], ...] kemunculan istilah (tanpa membedakan huruf besar/kecil), digabung bila bertumpuk
    var rendah = rendahCari(teks), r = [];
    istilah.forEach(function (k) {
      if (!k) return;
      for (var i = rendah.indexOf(k); i >= 0; i = rendah.indexOf(k, i + 1)) r.push([i, i + k.length]);
    });
    r.sort(function (a, b) { return a[0] - b[0] || b[1] - a[1]; });
    var gabung = [];
    r.forEach(function (x) {
      var akhir = gabung[gabung.length - 1];
      if (akhir && x[0] <= akhir[1]) akhir[1] = Math.max(akhir[1], x[1]);
      else gabung.push([x[0], x[1]]);
    });
    return gabung;
  }
  function pemicuCari(k) {
    // k: {key, ctrl, meta, alt, shift, komposisi, diIsian, panelTerbuka, modalLain, tanpaCari, ctrlFAktif}
    // -> "buka" | "fokus" (panel sudah terbuka, Ctrl+K) | null (biarkan browser)
    if (k.komposisi) return null;
    var mod = k.ctrl || k.meta, kunci = String(k.key || "").toLowerCase(), jenis = null;
    if (mod && !k.alt && !k.shift && kunci === "f") jenis = "f";
    else if (mod && !k.alt && !k.shift && kunci === "k") jenis = "k";
    else if (k.key === "/" && !mod && !k.alt && !k.diIsian) jenis = "/";
    if (!jenis) return null;
    if (k.panelTerbuka) return jenis === "k" ? "fokus" : null;
    if (k.modalLain || k.tanpaCari) return null;
    if (jenis === "f" && !k.ctrlFAktif) return null;
    return "buka";
  }
  function teksSeleksiCari(t) {
    // Seleksi satu baris (<= 100 karakter) dijadikan isi kolom cari; selain itu ""
    t = String(t || "");
    if (/[\r\n]/.test(t.replace(/^\s+|\s+$/g, ""))) return "";
    t = t.replace(/\s+/g, " ").trim();
    return t.length <= 100 ? t : "";
  }
  /* </cari-global-murni> */

  // Dialog MODAL yang terbuka (selain `kecuali`). <dialog open> non-modal (mis. kartu Isi berita Arsip Lembur)
  // tidak dihitung: ia hanya kartu biasa di halaman.
  var adaModal = function (kecuali) {
    return Array.prototype.some.call(document.querySelectorAll("dialog[open]"), function (d) {
      if (d === kecuali) return false;
      try { return d.matches(":modal"); } catch (e) { return d.getAttribute("role") !== "group"; }
    });
  };
  var KUNCI_CTRL_F = "cari-ctrl-f";
  var ctrlFAktif = function () {
    try { return localStorage.getItem(KUNCI_CTRL_F) !== "mati"; } catch (e) { return true; }
  };
  // Saklar di Pengaturan: <input type="checkbox" data-saklar-ctrl-f>
  Array.prototype.forEach.call(document.querySelectorAll("[data-saklar-ctrl-f]"), function (saklar) {
    saklar.checked = ctrlFAktif();
    saklar.addEventListener("change", function () {
      try { localStorage.setItem(KUNCI_CTRL_F, saklar.checked ? "aktif" : "mati"); } catch (e) { /* abaikan */ }
      window.notifikasi(saklar.checked ? "Ctrl+F membuka Cari." : "Ctrl+F kembali ke pencarian bawaan browser.", "info");
    });
  });
  var kurangGerak = function () { return window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches; };

  var dialogCari = document.getElementById("dialog-cari");
  if (dialogCari && dialogCari.showModal) {
    var masukanCari = document.getElementById("cari-global");
    var wadahHasilCari = dialogCari.querySelector("[data-cari-hasil]");
    var daftarCari = document.getElementById("cari-daftar");
    var kosongCari = dialogCari.querySelector("[data-cari-kosong]");
    var muatCari = dialogCari.querySelector("[data-cari-muat]");
    var statusCari = dialogCari.querySelector("[data-cari-status]");
    var urlSaran = dialogCari.dataset.urlSaran, urlSemua = dialogCari.dataset.urlSemua;
    var opsiCari = [], aktifCari = -1, fokusSebelumCari = null, pengaturCari = null, nomorCari = 0, penundaCari2 = null;

    var ikonCari = function (nama) {
      var t = dialogCari.querySelector('template[data-ikon-cari="' + nama + '"]') ||
        dialogCari.querySelector('template[data-ikon-cari="cari"]');
      return t.content.cloneNode(true);
    };
    var tulisSegmen = function (el, segmen) {
      (segmen || []).forEach(function (s) {
        if (s.m) { var m = document.createElement("mark"); m.textContent = s.t; el.appendChild(m); }
        else el.appendChild(document.createTextNode(s.t));
      });
    };
    var aturAktif = function (i, gulir) {
      if (!opsiCari.length) { aktifCari = -1; masukanCari.removeAttribute("aria-activedescendant"); return; }
      aktifCari = Math.max(0, Math.min(i, opsiCari.length - 1));
      opsiCari.forEach(function (o, n) {
        var ya = n === aktifCari;
        o.setAttribute("aria-selected", ya ? "true" : "false");
        o.classList.toggle("bg-aksen-lembut", ya);
      });
      masukanCari.setAttribute("aria-activedescendant", opsiCari[aktifCari].id);
      if (gulir) opsiCari[aktifCari].scrollIntoView({ block: "nearest" });
    };
    var buatOpsi = function (url, isi) {
      var o = document.createElement("div");
      o.id = "cari-opsi-" + opsiCari.length;
      o.setAttribute("role", "option");
      o.setAttribute("aria-selected", "false");
      o.dataset.url = url;
      o.className = "flex cursor-pointer gap-3 px-4 py-2.5";
      isi(o);
      var n = opsiCari.length;
      o.addEventListener("mousedown", function (e) { e.preventDefault(); });   // fokus tetap di kolom cari
      o.addEventListener("mousemove", function () { if (aktifCari !== n) aturAktif(n, false); });
      o.addEventListener("click", function () { pergiCari(url); });
      opsiCari.push(o);
      return o;
    };
    var opsiHasil = function (h, k) {
      return buatOpsi(h.url, function (o) {
        var ik = document.createElement("span");
        ik.className = "mt-0.5 shrink-0 text-redup";
        ik.appendChild(ikonCari(h.ikon || k.ikon));
        var teks = document.createElement("div");
        teks.className = "min-w-0 flex-1";
        var judul = document.createElement("div");
        judul.className = "truncate font-semibold";
        tulisSegmen(judul, h.judul_segmen || [{ t: h.judul, m: false }]);
        teks.appendChild(judul);
        if (h.meta) {
          var meta = document.createElement("div");
          meta.className = "truncate text-sm text-redup";
          meta.textContent = h.meta;
          teks.appendChild(meta);
        }
        if (h.segmen && h.segmen.length) {
          var cup = document.createElement("div");
          cup.className = "truncate text-sm";
          if (h.ditemukan_di) {
            var lbl = document.createElement("span");
            lbl.className = "text-redup";
            lbl.textContent = h.ditemukan_di + ": ";
            cup.appendChild(lbl);
          }
          tulisSegmen(cup, h.segmen);
          teks.appendChild(cup);
        }
        o.appendChild(ik);
        o.appendChild(teks);
      });
    };
    var opsiTautan = function (label, url) {
      return buatOpsi(url, function (o) {
        o.className += " text-sm font-medium text-aksen";
        o.textContent = label;
      });
    };
    var kosongkanCari = function () {
      daftarCari.textContent = "";
      opsiCari = [];
      aktifCari = -1;
      wadahHasilCari.hidden = true;
      kosongCari.hidden = true;
      muatCari.hidden = true;
      statusCari.textContent = "";
      masukanCari.setAttribute("aria-expanded", "false");
      masukanCari.removeAttribute("aria-activedescendant");
    };
    var tampilkanCari = function (data) {
      kosongkanCari();
      var total = 0;
      (data.kelompok || []).forEach(function (k, i) {
        total += k.total;
        var grup = document.createElement("div");
        grup.setAttribute("role", "group");
        grup.setAttribute("aria-labelledby", "cari-kelompok-" + k.id);
        grup.className = "py-1" + (i ? " border-t border-garis" : "");
        var label = document.createElement("div");
        label.id = "cari-kelompok-" + k.id;
        label.setAttribute("role", "presentation");
        label.className = "flex items-baseline justify-between gap-3 px-4 pb-1 pt-2 text-xs font-semibold text-redup";
        var nama = document.createElement("span");
        nama.textContent = k.label;
        var jml = document.createElement("span");
        jml.className = "font-normal";
        jml.textContent = k.total;
        label.appendChild(nama);
        label.appendChild(jml);
        grup.appendChild(label);
        k.hasil.forEach(function (h) { grup.appendChild(opsiHasil(h, k)); });
        if (k.total > k.hasil.length) grup.appendChild(opsiTautan("Lihat semua " + k.total + " hasil " + k.label, k.url_semua));
        daftarCari.appendChild(grup);
      });
      wadahHasilCari.hidden = false;
      if (!opsiCari.length) {
        kosongCari.textContent = "Tidak ada hasil untuk “" + data.q + "”";
        kosongCari.hidden = false;
        statusCari.textContent = "Tidak ada hasil.";
        return;
      }
      var akhir = document.createElement("div");
      akhir.setAttribute("role", "group");
      akhir.setAttribute("aria-label", "Semua hasil");
      akhir.className = "border-t border-garis py-1";
      akhir.appendChild(opsiTautan("Lihat semua hasil", data.url_semua));
      daftarCari.appendChild(akhir);
      masukanCari.setAttribute("aria-expanded", "true");
      statusCari.textContent = total + " hasil.";
      aturAktif(0, false);
      wadahHasilCari.scrollTop = 0;
    };
    var cariSekarang = function () {
      var q = masukanCari.value.trim();
      if (q.length < 2) { kosongkanCari(); return; }
      if (pengaturCari) pengaturCari.abort();
      pengaturCari = window.AbortController ? new AbortController() : null;
      var nomor = ++nomorCari;
      muatCari.hidden = false;
      fetch(urlSaran + "?q=" + encodeURIComponent(q), {
        credentials: "same-origin", headers: { Accept: "application/json" },
        signal: pengaturCari ? pengaturCari.signal : undefined
      }).then(function (r) {
        if (r.redirected || !r.ok) throw new Error("gagal");   // sesi habis -> dialihkan ke halaman masuk
        return r.json();
      }).then(function (data) {
        if (nomor !== nomorCari || !dialogCari.open) return;  // respons usang
        tampilkanCari(data);
      }).catch(function (e) {
        if (e.name === "AbortError" || nomor !== nomorCari) return;
        kosongkanCari();
        wadahHasilCari.hidden = false;
        kosongCari.textContent = "Pencarian gagal. Muat ulang halaman lalu coba lagi.";
        kosongCari.hidden = false;
      });
    };
    var jadwalkanCari = function () {
      clearTimeout(penundaCari2);
      if (masukanCari.value.trim().length < 2) {
        if (pengaturCari) pengaturCari.abort();
        nomorCari++;
        kosongkanCari();
        return;
      }
      penundaCari2 = setTimeout(cariSekarang, 200);
    };
    var bukaCari = function (isi) {
      if (!dialogCari.open) {
        fokusSebelumCari = document.activeElement;
        dialogCari.classList.remove("menutup");
        dialogCari.showModal();
      }
      masukanCari.value = isi || "";
      kosongkanCari();
      masukanCari.focus();
      masukanCari.select();
      if (masukanCari.value.trim().length >= 2) cariSekarang();
    };
    var tutupCari = function () {
      if (!dialogCari.open || dialogCari.classList.contains("menutup")) return;
      clearTimeout(penundaCari2);
      if (pengaturCari) pengaturCari.abort();
      nomorCari++;
      if (kurangGerak()) { dialogCari.close(); return; }
      dialogCari.classList.add("menutup");
      setTimeout(function () { dialogCari.classList.remove("menutup"); if (dialogCari.open) dialogCari.close(); }, 120);
    };
    var pergiCari = function (url) {
      if (!url) return;
      tutupCari();
      window.location.assign(url);
    };
    dialogCari.addEventListener("close", function () {
      kosongkanCari();
      if (fokusSebelumCari && document.contains(fokusSebelumCari) && fokusSebelumCari.focus) fokusSebelumCari.focus();
      fokusSebelumCari = null;
    });
    dialogCari.addEventListener("cancel", function (e) { e.preventDefault(); tutupCari(); });   // Esc
    dialogCari.addEventListener("click", function (e) { if (e.target === dialogCari) tutupCari(); });   // klik latar
    masukanCari.addEventListener("input", jadwalkanCari);
    masukanCari.addEventListener("keydown", function (e) {
      if (e.isComposing) return;
      var n = opsiCari.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!n) return;
        e.preventDefault();
        aturAktif(aktifCari + (e.key === "ArrowDown" ? 1 : -1), true);
      } else if ((e.key === "Home" || e.key === "End") && n) {
        e.preventDefault();
        aturAktif(e.key === "Home" ? 0 : n - 1, true);
      } else if (e.key === "Enter") {
        e.preventDefault();
        var q = masukanCari.value.trim();
        if (e.shiftKey) { if (q.length >= 2) pergiCari(urlSemua + "?q=" + encodeURIComponent(q)); }
        else if (aktifCari >= 0) pergiCari(opsiCari[aktifCari].dataset.url);
        else if (q.length >= 2) { clearTimeout(penundaCari2); cariSekarang(); }
      } else if (e.key === "Escape") {
        e.preventDefault();
        tutupCari();
      }
    });

    var diIsianCari = function (el) {
      if (!el || !el.tagName) return false;
      if (el.isContentEditable) return true;
      var tag = el.tagName.toLowerCase();
      if (tag === "textarea" || tag === "select") return true;
      return tag === "input" && !/^(checkbox|radio|button|submit|reset|file|range|color|image)$/i.test(el.type);
    };
    var seleksiSekarang = function () {
      var el = document.activeElement;
      if (el && (el.tagName === "TEXTAREA" || el.tagName === "INPUT") && typeof el.selectionStart === "number") {
        try { return el.value.slice(el.selectionStart, el.selectionEnd); } catch (e) { return ""; }
      }
      return window.getSelection ? String(window.getSelection()) : "";
    };
    document.addEventListener("keydown", function (e) {
      var hasil = pemicuCari({
        key: e.key, ctrl: e.ctrlKey, meta: e.metaKey, alt: e.altKey, shift: e.shiftKey, komposisi: e.isComposing,
        diIsian: diIsianCari(e.target), panelTerbuka: dialogCari.open,
        modalLain: adaModal(dialogCari),
        tanpaCari: !!(e.target && e.target.closest && e.target.closest("[data-tanpa-cari-global]")),
        ctrlFAktif: ctrlFAktif()
      });
      if (!hasil) return;
      e.preventDefault();
      if (hasil === "fokus") { masukanCari.focus(); masukanCari.select(); return; }
      bukaCari(teksSeleksiCari(seleksiSekarang()));
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-buka-cari]"), function (t) {
      t.addEventListener("click", function (e) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;   // buka di tab baru tetap bisa
        e.preventDefault();
        bukaCari("");
      });
    });
  }

  // ---- Sorotan di halaman tujuan: ?cari=<kueri> ----
  var kueriTujuan = new URLSearchParams(location.search).get("cari");
  if (kueriTujuan && !document.querySelector("[data-alat-baca]")) {
    var istilahTujuan = istilahSorot(kueriTujuan);
    var sorotanTujuan = [];
    var LEWATI = "script,style,textarea,input,select,option,noscript,template,dialog,mark,[data-tanpa-sorot]";
    Array.prototype.forEach.call(document.querySelectorAll("[data-sorot-cari]"), function (wadah) {
      if (!istilahTujuan.length) return;
      var simpul = [], t;
      var jalan = document.createTreeWalker(wadah, NodeFilter.SHOW_TEXT, {
        acceptNode: function (n) {
          return n.parentElement && !n.parentElement.closest(LEWATI) && n.nodeValue.trim()
            ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
        }
      });
      while ((t = jalan.nextNode())) simpul.push(t);
      simpul.forEach(function (s) {
        var r = rentangSorot(s.nodeValue, istilahTujuan);
        if (!r.length) return;
        var teks = s.nodeValue, potongan = document.createDocumentFragment(), posisi = 0;
        r.forEach(function (x) {
          potongan.appendChild(document.createTextNode(teks.slice(posisi, x[0])));
          var m = document.createElement("mark");
          m.setAttribute("data-sorot-global", "");
          m.textContent = teks.slice(x[0], x[1]);
          potongan.appendChild(m);
          sorotanTujuan.push(m);
          posisi = x[1];
        });
        potongan.appendChild(document.createTextNode(teks.slice(posisi)));
        s.parentNode.replaceChild(potongan, s);
      });
    });
    var pilihDiIsian = function (el) {
      var r = rentangSorot(el.value, istilahTujuan)[0];
      el.scrollIntoView({ block: "center", behavior: "auto" });
      el.focus({ preventScroll: true });
      if (!r) return;
      el.setSelectionRange(r[0], r[1]);
      if (el.tagName === "TEXTAREA") {   // gulir di dalam textarea ke baris kemunculan (perkiraan per baris)
        var tinggi = parseFloat(getComputedStyle(el).lineHeight) || 24;
        el.scrollTop = Math.max(0, (el.value.slice(0, r[0]).split("\n").length - 2) * tinggi);
      }
    };
    var gulirKe = function (el) { el.scrollIntoView({ block: "center", behavior: kurangGerak() ? "auto" : "smooth" }); };
    var mulaiSorot = function () {
      var tujuan = location.hash ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null;
      if (tujuan && /^(TEXTAREA|INPUT)$/.test(tujuan.tagName)) { pilihDiIsian(tujuan); return; }
      var dalam = tujuan ? sorotanTujuan.filter(function (m) { return tujuan.contains(m); })[0] : null;
      if (dalam || (!tujuan && sorotanTujuan[0])) { gulirKe(dalam || sorotanTujuan[0]); return; }
      if (tujuan) return;   // browser sudah menggulir ke #jangkar
      var isian = Array.prototype.filter.call(document.querySelectorAll("[data-sorot-cari] textarea, [data-sorot-cari] input[type=text]"),
        function (el) { return rentangSorot(el.value, istilahTujuan).length > 0; })[0];
      if (isian) pilihDiIsian(isian);
    };
    // Setelah load: agar tidak ditimpa guliran bawaan browser ke #jangkar
    if (document.readyState === "complete") mulaiSorot(); else window.addEventListener("load", mulaiSorot);
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape" || !sorotanTujuan.length || adaModal()) return;
      sorotanTujuan.forEach(function (m) {
        var induk = m.parentNode;
        if (!induk) return;
        induk.replaceChild(document.createTextNode(m.textContent), m);
        induk.normalize();
      });
      sorotanTujuan = [];
    });
  }

  /* ---------- 11. Saring daftar: <input data-saring="#wadah">, item [data-saring-teks] ----------
     Boleh digabung dengan <select data-saring-pilih="#wadah" data-saring-kunci="status">: item cocok bila
     data-saring-<kunci> (kata dipisah spasi) memuat nilai pilihan, atau sama persis (mis. jabatan). Nilai kosong =
     semua. data-saring-hitung="#id" pada isian/select = "Menampilkan N dari M". */
  var wadahSaring = [];
  Array.prototype.forEach.call(document.querySelectorAll("[data-saring], [data-saring-pilih]"), function (el) {
    var sel = el.dataset.saring || el.dataset.saringPilih;
    if (wadahSaring.indexOf(sel) === -1) wadahSaring.push(sel);
  });
  wadahSaring.forEach(function (sel) {
    var wadah = document.querySelector(sel);
    if (!wadah) return;
    var kosong = wadah.querySelector("[data-saring-kosong]");
    var isian = Array.prototype.slice.call(document.querySelectorAll('[data-saring="' + sel + '"]'));
    var pilih = Array.prototype.slice.call(document.querySelectorAll('[data-saring-pilih="' + sel + '"]'));
    var hitung = null;
    isian.concat(pilih).forEach(function (el) {
      if (!hitung && el.dataset.saringHitung) hitung = document.querySelector(el.dataset.saringHitung);
    });
    var terapkan = function () {
      var kata = isian.map(function (el) { return el.value.trim().toLowerCase(); }).join(" ").trim();
      var syarat = pilih.filter(function (el) { return el.value; });
      var tampil = 0;
      Array.prototype.forEach.call(wadah.querySelectorAll("[data-saring-teks]"), function (el) {
        var cocok = !kata || el.dataset.saringTeks.toLowerCase().indexOf(kata) !== -1;
        syarat.forEach(function (p) {
          var nilai = el.getAttribute("data-saring-" + p.dataset.saringKunci) || "";
          if (nilai !== p.value && nilai.split(" ").indexOf(p.value) === -1) cocok = false;
        });
        el.hidden = !cocok;
        el.toggleAttribute("data-tersaring", !cocok);   // dibaca pembagi halaman (bagian 34)
        tampil += cocok ? 1 : 0;
      });
      if (kosong) kosong.classList.toggle("hidden", tampil > 0 || (!kata && !syarat.length));
      if (hitung) hitung.textContent = tampil;
      wadah.dispatchEvent(new CustomEvent("tersaring", { bubbles: true }));
      document.dispatchEvent(new CustomEvent("tampilan-baris"));
    };
    isian.forEach(function (el) { el.addEventListener("input", terapkan); });
    pilih.forEach(function (el) { el.addEventListener("change", terapkan); });
    if (pilih.some(function (el) { return el.value; })) terapkan();   // pilihan bawaan dari server langsung berlaku
  });

  /* ---------- 12. Panel kelengkapan: perbarui centang/silang langsung dari isian formulir ----------
     <li data-kelengkapan data-cek="isi:ID_ELEMEN | pilih:NAMA_RADIO | nilai:NAMA_RADIO=NILAI">.
     Butir tanpa data-cek (foto, Word) hanya mengikuti data yang sudah tersimpan. */
  var butirCek = document.querySelectorAll("[data-kelengkapan][data-cek]");
  if (butirCek.length) {
    var hitungParagraf = function (teks) {
      return teks.replace(/[\u200b-\u200d\u2060\ufeff]/g, "").split(/\r?\n|\r/)
        .filter(function (b) { return b.replace(/\s/g, "") !== ""; }).length;
    };
    var nilaiRadio = function (nama) {
      var el = document.querySelector('input[name="' + nama + '"]:checked');
      return el ? el.value : "";
    };
    var periksaButir = function (li) {
      var aturan = li.dataset.cek, jenis = aturan.split(":")[0], isi = aturan.slice(jenis.length + 1);
      var lengkap = false, detail = null;
      if (jenis === "isi") {
        var el = document.getElementById(isi);
        if (!el) return;
        if (li.dataset.kelengkapan === "isi") {
          var n = hitungParagraf(el.value);
          lengkap = n > 0;
          detail = n ? n + " paragraf" : "";
        } else if (li.dataset.kelengkapan === "tautan") {
          // Sama dengan teks.rapikan_tautan di server: hanya http/https, tanpa duplikat, maks. 20
          var unik = {};
          el.value.split(/\r?\n|\r/).forEach(function (b) {
            b = b.trim();
            if (/^https?:\/\/[^\s\/?#]+\S*$/i.test(b)) unik[b] = true;
          });
          var jumlahTautan = Math.min(Object.keys(unik).length, 20);
          lengkap = jumlahTautan > 0;
          detail = jumlahTautan ? jumlahTautan + " tautan" : "";
        } else {
          lengkap = el.value.trim() !== "";
        }
      } else if (jenis === "pilih") {
        lengkap = nilaiRadio(isi) !== "";
      } else if (jenis === "nilai") {
        var bagian = isi.split("=");
        lengkap = nilaiRadio(bagian[0]) === bagian[1];
      }
      li.dataset.lengkap = lengkap ? "1" : "0";
      li.querySelector("[data-tanda-lengkap]").hidden = !lengkap;
      li.querySelector("[data-tanda-belum]").hidden = lengkap;
      li.querySelector("[data-teks-status]").textContent = lengkap ? ": lengkap"
        : (li.hasAttribute("data-wajib") ? ": belum" : ": belum diisi (opsional)");
      var elDetail = li.querySelector("[data-detail]");
      if (detail !== null && elDetail) { elDetail.textContent = detail; elDetail.hidden = !detail; }
    };
    var perbaruiPanel = function () {
      Array.prototype.forEach.call(butirCek, periksaButir);
      var penghitung = document.querySelector("[data-jumlah-wajib-lengkap]");
      var wajibLengkap = document.querySelectorAll('[data-kelengkapan][data-wajib][data-lengkap="1"]').length;
      var semuaWajib = document.querySelectorAll("[data-kelengkapan][data-wajib]").length;
      if (penghitung) penghitung.textContent = wajibLengkap;
      // Tombol "Buat Word" hanya aktif bila semua butir wajib lengkap (server tetap memeriksa ulang)
      var kurang = wajibLengkap < semuaWajib;
      Array.prototype.forEach.call(document.querySelectorAll("[data-butuh-wajib]"), function (t) { t.disabled = kurang; });
      var syarat = document.querySelector("[data-syarat-word]");
      if (syarat) syarat.hidden = !kurang;
    };
    document.addEventListener("input", perbaruiPanel);
    document.addEventListener("change", perbaruiPanel);
  }

  /* ---------- 13. Klik butir Kelengkapan: gulir halus ke isiannya ----------
     Bukan lompatan mendadak: gulir halus (kecuali pengguna memilih "kurangi animasi"),
     isian difokus tanpa lompatan kedua, lalu disorot sesaat agar mudah ditemukan. */
  var kurangiGerak = window.matchMedia("(prefers-reduced-motion: reduce)");
  document.addEventListener("click", function (e) {
    var tautan = e.target.closest("[data-kelengkapan] a[href^='#']");
    if (!tautan) return;
    var tujuan = document.getElementById(tautan.getAttribute("href").slice(1));
    if (!tujuan) return;
    e.preventDefault();
    var halus = !kurangiGerak.matches;
    tujuan.scrollIntoView({ behavior: halus ? "smooth" : "auto", block: "center" });
    // Fokus isian (agar bisa langsung diketik) tanpa memicu lompatan gulir tambahan
    var bisaFokus = tujuan.matches("input, textarea, select, button, a[href]") ? tujuan
      : tujuan.querySelector("input:not([type=hidden]), textarea, select");
    if (bisaFokus && tujuan.id !== "bagian-foto") bisaFokus.focus({ preventScroll: true });
    // Sorot sesaat
    var disorot = tujuan;
    disorot.removeAttribute("data-sorot-pudar");
    disorot.setAttribute("data-sorot", "");
    setTimeout(function () { disorot.setAttribute("data-sorot-pudar", ""); }, halus ? 900 : 600);
    setTimeout(function () { disorot.removeAttribute("data-sorot"); disorot.removeAttribute("data-sorot-pudar"); }, halus ? 1600 : 700);
    if (history.replaceState) history.replaceState(null, "", "#" + tujuan.id);
  });

  /* ---------- 14. SPT terkait: "Tanpa SPT" menyembunyikan daftar, "Dengan SPT" menampilkannya ---------- */
  var wadahSpt = document.querySelector("[data-wadah-spt]");
  if (wadahSpt) {
    document.addEventListener("change", function (e) {
      if (!e.target || e.target.name !== "pakai_spt") return;
      var pakai = e.target.value === "ya";
      wadahSpt.hidden = !pakai;
      if (pakai) {
        var cari = wadahSpt.querySelector("input[type=search]");
        if (cari) cari.focus();
      } else {
        // Lepas pilihan SPT agar yang terkirim benar-benar tanpa SPT, lalu perbarui panel Kelengkapan
        Array.prototype.forEach.call(document.querySelectorAll('input[name="spt_id"]'), function (r) { r.checked = false; });
        document.dispatchEvent(new Event("change"));
      }
    });
  }

  /* ---------- 15. Fokus kembali setelah dialihkan: ?fokus=<id elemen> ----------
     Dipakai tombol Naik/Turun instansi agar pengguna keyboard tetap di tombol yang sama setelah halaman dimuat ulang. */
  var idFokus = new URLSearchParams(location.search).get("fokus");
  if (idFokus) {
    var pasangFokus = function () {
      var elFokus = document.getElementById(idFokus);
      if (elFokus && elFokus.disabled) {
        // Tombolnya kini nonaktif (sudah di ujung daftar): pindah ke tombol lain di baris yang sama
        var baris = elFokus.closest("tr, li, section");
        elFokus = baris ? baris.querySelector("button:not([disabled])") : null;
      }
      if (elFokus) elFokus.focus();
    };
    // Dipasang setelah halaman selesai dimuat: bila alamat memuat jangkar (#...), browser memindahkan fokus ke
    // jangkar itu saat memuat halaman dan akan menimpa fokus yang dipasang lebih awal.
    if (document.readyState === "complete") setTimeout(pasangFokus, 0);
    else window.addEventListener("load", function () { setTimeout(pasangFokus, 0); });
    if (history.replaceState) history.replaceState(null, "", location.pathname + location.hash);
  }

  /* ---------- 16. Peringatan sebelum meninggalkan halaman bila ada perubahan belum disimpan ----------
     <form data-jaga-perubahan> ... <p data-tanda-berubah hidden>. Event "ubah-daftar" = perubahan dari JS. */
  Array.prototype.forEach.call(document.querySelectorAll("form[data-jaga-perubahan]"), function (form) {
    var berubah = false;
    var tanda = form.querySelector("[data-tanda-berubah]");
    function tandai(e) {
      // Isian tanpa name tidak ikut terkirim (mis. chip & kata kunci Cari berita): bukan perubahan data
      if (e && e.type !== "ubah-daftar" && e.target && e.target.form === form && !e.target.name) return;
      if (berubah) return;
      berubah = true;
      if (tanda) tanda.hidden = false;
    }
    form.addEventListener("input", tandai);
    form.addEventListener("change", tandai);
    form.addEventListener("ubah-daftar", tandai);
    form.addEventListener("submit", function () { berubah = false; });
    // Simpan otomatis (bagian 25) berhasil dan tidak ada perubahan baru sejak itu: dianggap tersimpan
    form.addEventListener("tersimpan", function () {
      berubah = false;
      if (tanda) tanda.hidden = true;
    });
    window.addEventListener("beforeunload", function (e) {
      if (!berubah) return;
      e.preventDefault();
      e.returnValue = "";   // browser menampilkan pesan bawaannya sendiri
    });
  });

  /* ---------- 17. Editor pertanyaan (halaman instansi Materi Podcast) ----------
     Tambah / naik / turun / hapus pertanyaan di browser, penomoran ulang, pratinjau jawaban langsung
     (HTML dibuat server oleh pengurai yang sama dengan ekspor Word), dan kotak "Tandai selesai"
     yang hanya aktif bila semua pertanyaan sudah berjawaban. */
  var editor = document.querySelector("[data-editor-pertanyaan]");
  if (editor) {
    var daftarTanya = editor.querySelector("[data-daftar-pertanyaan]");
    var cetakanTanya = document.getElementById("cetakan-pertanyaan");
    var kosongTanya = editor.querySelector("[data-pertanyaan-kosong]");
    var pengumuman = editor.querySelector("[data-pengumuman]");
    var tombolTambah = editor.querySelector("[data-tambah-pertanyaan]");
    var kotakSelesai = editor.querySelector("[data-tanda-selesai]");
    var infoSelesai = editor.querySelector("[data-info-selesai]");
    var maksTanya = parseInt(editor.dataset.pertanyaanMaks || "150", 10);
    var csrfTanya = editor.querySelector("input[name=csrf_token]").value;
    var penghitung = 0;
    var KOSONG_PRATINJAU = '<p class="text-redup" data-pratinjau-kosong>Belum ada jawaban.</p>';

    var semuaBaris = function () { return daftarTanya.querySelectorAll("[data-pertanyaan]"); };
    var umumkan = function (teks) {
      pengumuman.textContent = "";
      setTimeout(function () { pengumuman.textContent = teks; }, 50);
    };
    var tandaiUbah = function () { editor.dispatchEvent(new Event("ubah-daftar")); };

    var perbaruiSelesai = function () {
      if (!kotakSelesai) return;
      var baris = semuaBaris(), terjawab = 0;
      Array.prototype.forEach.call(baris, function (b) {
        if (b.querySelector("textarea[name=jawaban]").value.trim()) terjawab++;
      });
      var boleh = baris.length > 0 && terjawab === baris.length;
      kotakSelesai.disabled = !boleh;
      if (!boleh) kotakSelesai.checked = false;
      infoSelesai.textContent = "Aktif bila semua pertanyaan sudah berjawaban (" + terjawab + " dari " + baris.length + " terjawab).";
      infoSelesai.hidden = boleh;   // petunjuk hanya perlu selama kotak belum bisa dicentang
    };

    var perbaruiNomor = function () {
      var baris = semuaBaris();
      Array.prototype.forEach.call(baris, function (b, i) {
        b.querySelector("[data-nomor]").textContent = i + 1;
        Array.prototype.forEach.call(b.querySelectorAll("[data-aksi-pertanyaan]"), function (tombol) {
          tombol.querySelector("[data-label-teks]").textContent = tombol.dataset.label + " " + (i + 1);
          if (tombol.dataset.aksiPertanyaan === "naik") tombol.disabled = i === 0;
          if (tombol.dataset.aksiPertanyaan === "turun") tombol.disabled = i === baris.length - 1;
        });
      });
      kosongTanya.hidden = baris.length > 0;
      tombolTambah.disabled = baris.length >= maksTanya;
      perbaruiSelesai();
    };

    var muatPratinjau = function (sumber) {
      var target = document.getElementById(sumber.dataset.pratinjauSumber);
      if (!target) return;
      if (!sumber.value.trim()) { target.innerHTML = KOSONG_PRATINJAU; return; }
      var data = new FormData();
      data.append("csrf_token", csrfTanya);
      data.append("teks", sumber.value);
      var nomor = (sumber._permintaan || 0) + 1;
      sumber._permintaan = nomor;
      fetch(editor.dataset.pratinjauUrl, { method: "POST", body: data, credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.text() : Promise.reject(r.status); })
        .then(function (html) {
          // HTML aman: dibuat server dari hasil penguraian, semua teks pengguna sudah di-escape
          if (sumber._permintaan === nomor) target.innerHTML = html;
        })
        .catch(function () {
          target.innerHTML = '<p class="text-bahaya-teks">Pratinjau gagal dimuat. Muat ulang halaman bila berlanjut.</p>';
        });
    };

    var penunda = new WeakMap();
    daftarTanya.addEventListener("input", function (e) {
      var sumber = e.target.closest("[data-pratinjau-sumber]");
      if (!sumber) return;
      clearTimeout(penunda.get(sumber));
      penunda.set(sumber, setTimeout(function () { muatPratinjau(sumber); }, 350));
      perbaruiSelesai();
    });

    tombolTambah.addEventListener("click", function () {
      penghitung++;
      var wadahBaru = document.createElement("div");
      wadahBaru.innerHTML = cetakanTanya.innerHTML.replace(/__KUNCI__/g, "b" + penghitung);
      var baru = wadahBaru.firstElementChild;
      daftarTanya.appendChild(baru);
      perbaruiNomor();
      tandaiUbah();
      baru.querySelector("textarea[name=teks]").focus();
      umumkan("Pertanyaan " + semuaBaris().length + " ditambahkan.");
    });

    daftarTanya.addEventListener("click", function (e) {
      var tombol = e.target.closest("[data-aksi-pertanyaan]");
      if (!tombol) return;
      var b = tombol.closest("[data-pertanyaan]");
      var aksi = tombol.dataset.aksiPertanyaan;
      if (aksi === "hapus") {
        var hapus = function () {
          var tetangga = b.nextElementSibling || b.previousElementSibling;
          b.remove();
          perbaruiNomor();
          tandaiUbah();
          umumkan("Pertanyaan dihapus. Tekan Simpan untuk menyimpan perubahan.");
          (tetangga ? tetangga.querySelector("textarea[name=teks]") : tombolTambah).focus();
        };
        var berisi = b.querySelector("textarea[name=teks]").value.trim() || b.querySelector("textarea[name=jawaban]").value.trim();
        if (berisi) {
          window.konfirmasi("Hapus pertanyaan " + b.querySelector("[data-nomor]").textContent +
            " beserta jawabannya? Penghapusan tersimpan setelah Anda menekan Simpan.",
            { judul: "Hapus pertanyaan", tombol: "Hapus" }, hapus);
        } else {
          hapus();
        }
        return;
      }
      if (aksi === "naik" && b.previousElementSibling) daftarTanya.insertBefore(b, b.previousElementSibling);
      else if (aksi === "turun" && b.nextElementSibling) daftarTanya.insertBefore(b.nextElementSibling, b);
      else return;
      perbaruiNomor();
      tandaiUbah();
      umumkan("Pertanyaan dipindah ke urutan " + b.querySelector("[data-nomor]").textContent + ".");
      // Tetap di tombol yang sama; bila kini di ujung (nonaktif), pindah ke tombol arah sebaliknya
      (tombol.disabled ? b.querySelector('[data-aksi-pertanyaan="' + (aksi === "naik" ? "turun" : "naik") + '"]') : tombol).focus();
      b.scrollIntoView({ block: "nearest", behavior: kurangiGerak.matches ? "auto" : "smooth" });
    });


    /* ---------- 17b. Editor fokus jawaban (layar penuh, ala aplikasi catatan); dulu juga bernomor 19 ----------
       Tombol [data-buka-editor="<id textarea>"] membuka <dialog id="editor-fokus">. Teks disalin langsung ke
       kolom jawaban asli (event "input") sehingga pratinjau di halaman, tanda "belum disimpan", dan
       "Tandai selesai" ikut diperbarui; tetap disimpan lewat tombol Simpan.
       Pratinjau di kanan bisa disembunyikan (localStorage["editor-pratinjau"]) dan lebarnya diseret 20–50%
       (localStorage["editor-lebar-pratinjau"]); pemisah juga bisa digeser dengan panah kiri/kanan. */
    var ef = document.querySelector("[data-editor-fokus]");
    if (ef && ef.showModal) {
      var efTeks = ef.querySelector("[data-ef-teks]");
      var efBadan = ef.querySelector("[data-ef-badan]");
      var efPemisah = ef.querySelector("[data-ef-pemisah]");
      var efInfo = ef.querySelector("[data-ef-info]");
      var efTombolPratinjau = ef.querySelector("[data-ef-pratinjau-tombol]");
      var LEBAR_MIN = 20, LEBAR_MAKS = 50;
      var asal = null, tombolAsal = null;
      efTeks.dataset.pratinjauSumber = "ef-hasil";

      var simpanPilihan = function (kunci, nilai) { try { localStorage.setItem(kunci, nilai); } catch (e) {} };
      var bacaPilihan = function (kunci) { try { return localStorage.getItem(kunci); } catch (e) { return null; } };

      var aturLebar = function (persen) {
        persen = Math.round(Math.min(LEBAR_MAKS, Math.max(LEBAR_MIN, persen)));
        efBadan.style.setProperty("--lebar-pratinjau", persen + "%");
        efPemisah.setAttribute("aria-valuenow", persen);
        efPemisah.setAttribute("aria-valuetext", "Pratinjau " + persen + "% lebar layar");
        return persen;
      };
      var aturPratinjau = function (tampil) {
        if (tampil) efBadan.removeAttribute("data-tanpa-pratinjau");
        else efBadan.setAttribute("data-tanpa-pratinjau", "");
        efTombolPratinjau.setAttribute("aria-pressed", tampil ? "true" : "false");
      };
      aturLebar(parseFloat(bacaPilihan("editor-lebar-pratinjau")) || LEBAR_MAKS);
      aturPratinjau(bacaPilihan("editor-pratinjau") !== "sembunyi");

      var perbaruiInfo = function () {
        var n = efTeks.value.length;
        efInfo.textContent = n.toLocaleString("id-ID") + " / " + Number(efTeks.maxLength).toLocaleString("id-ID") + " karakter";
      };
      // Salin ke kolom asli + jadwalkan pratinjau editor
      var sinkron = function () {
        if (!asal) return;
        asal.value = efTeks.value;
        asal.dispatchEvent(new Event("input", { bubbles: true }));
        clearTimeout(penunda.get(efTeks));
        penunda.set(efTeks, setTimeout(function () { muatPratinjau(efTeks); }, 250));
        perbaruiInfo();
      };

      // Ganti teks [awal, akhir) lewat execCommand agar Ctrl+Z tetap berfungsi; cadangan setRangeText
      var ganti = function (awal, akhir, teks, pilihAwal, pilihAkhir) {
        efTeks.focus();
        efTeks.setSelectionRange(awal, akhir);
        var ok = false;
        try { ok = document.execCommand("insertText", false, teks); } catch (e) {}
        if (!ok) efTeks.setRangeText(teks, awal, akhir, "end");
        efTeks.setSelectionRange(pilihAwal, pilihAkhir === undefined ? pilihAwal : pilihAkhir);
        sinkron();
      };
      // Rentang baris penuh yang tersentuh pilihan
      var rentangBaris = function () {
        var v = efTeks.value, a = efTeks.selectionStart, b = efTeks.selectionEnd;
        if (b > a && v[b - 1] === "\n") b--;
        var awal = v.lastIndexOf("\n", a - 1) + 1;
        var akhir = v.indexOf("\n", b);
        if (akhir < 0) akhir = v.length;
        return { awal: awal, akhir: akhir, baris: v.slice(awal, akhir).split("\n") };
      };
      var bungkus = function (tanda) {
        var a = efTeks.selectionStart, b = efTeks.selectionEnd, v = efTeks.value;
        // Spasi di tepi pilihan diletakkan di luar tanda, karena "**teks **" tidak terbaca tebal
        while (a < b && /\s/.test(v[a])) a++;
        while (b > a && /\s/.test(v[b - 1])) b--;
        ganti(a, b, tanda + v.slice(a, b) + tanda, a + tanda.length, b + tanda.length);
      };
      var ubahBaris = function (fungsi) {
        var a = efTeks.selectionStart, b = efTeks.selectionEnd, r = rentangBaris();
        var hasil = r.baris.map(fungsi).join("\n");
        if (a === b) {
          // Tanpa pilihan: kursor tetap di posisi yang sama relatif terhadap akhir baris
          var posisi = Math.max(r.awal, r.awal + hasil.length - (r.akhir - a));
          ganti(r.awal, r.akhir, hasil, posisi);
        } else {
          ganti(r.awal, r.akhir, hasil, r.awal, r.awal + hasil.length);
        }
      };
      var PENANDA = /^(\s*)(\d+\.\s+|-\s+)?/;
      var format = {
        tebal: function () { bungkus("**"); },
        miring: function () { bungkus("*"); },
        judul: function () {
          ubahBaris(function (b) { var t = b.trim(); return /^\*\*.+\*\*$/.test(t) ? t.slice(2, -2) : (t ? "**" + t + "**" : b); });
        },
        nomor: function () {
          var n = 0;
          ubahBaris(function (b) { var m = b.match(PENANDA); return b.trim() ? m[1] + (++n) + ". " + b.slice(m[0].length) : b; });
        },
        poin: function () {
          ubahBaris(function (b) { var m = b.match(PENANDA); return b.trim() ? m[1] + "- " + b.slice(m[0].length) : b; });
        },
        // Menjorok: butir bernomor yang masuk menjadi anak daftar dimulai lagi dari "1."
        masuk: function () {
          var satuBaris = rentangBaris().baris.length === 1;
          ubahBaris(function (b) { return "  " + (satuBaris ? b.replace(/^(\s*)\d+\.(\s+)/, "$11.$2") : b); });
        },
        keluar: function () { ubahBaris(function (b) { return b.replace(/^(\t| {1,2})/, ""); }); },
        tabel: function () {
          var a = efTeks.selectionStart, v = efTeks.value;
          var awal = a > 0 && v[a - 1] !== "\n" ? "\n" : "";
          var tabel = awal + "| Kolom 1 | Kolom 2 |\n|---|---|\n|  |  |\n";
          var sel = a + tabel.indexOf("Kolom 1");
          ganti(a, efTeks.selectionEnd, tabel, sel, sel + "Kolom 1".length);
        },
      };
      ef.querySelector("[role=toolbar]").addEventListener("click", function (e) {
        var t = e.target.closest("[data-format]");
        if (t && format[t.dataset.format]) format[t.dataset.format]();
      });

      efTeks.addEventListener("input", sinkron);
      efTeks.addEventListener("keydown", function (e) {
        var mod = e.ctrlKey || e.metaKey;
        if (mod && !e.shiftKey && (e.key === "b" || e.key === "B")) { e.preventDefault(); format.tebal(); return; }
        if (mod && !e.shiftKey && (e.key === "i" || e.key === "I")) { e.preventDefault(); format.miring(); return; }
        if (e.key === "Tab" && !mod && !e.altKey) { e.preventDefault(); (e.shiftKey ? format.keluar : format.masuk)(); return; }
        if (e.key === "Enter" && !e.shiftKey && !mod && efTeks.selectionStart === efTeks.selectionEnd) {
          // Lanjutkan daftar: "- " atau "N. " dengan indentasi yang sama; baris penanda kosong = akhiri daftar
          var v = efTeks.value, a = efTeks.selectionStart;
          var awalBaris = v.lastIndexOf("\n", a - 1) + 1, baris = v.slice(awalBaris, a);
          var m = baris.match(/^(\s*)(\d+)\.\s+(.*)$/) || baris.match(/^(\s*)(-)\s+(.*)$/);
          if (!m) return;
          e.preventDefault();
          if (!m[3].trim()) { ganti(awalBaris, a, "", awalBaris); return; }
          var lanjut = m[2] === "-" ? "- " : (parseInt(m[2], 10) + 1) + ". ";
          var sisip = "\n" + m[1] + lanjut;
          ganti(a, a, sisip, a + sisip.length);
        }
      });

      // Seret pemisah: lebar pratinjau = jarak dari pemisah ke tepi kanan, 20–50% lebar badan editor
      efPemisah.addEventListener("pointerdown", function (e) {
        e.preventDefault();
        efPemisah.setPointerCapture(e.pointerId);
        efBadan.setAttribute("data-menyeret", "");
      });
      efPemisah.addEventListener("pointermove", function (e) {
        if (!efPemisah.hasPointerCapture(e.pointerId)) return;
        var kotak = efBadan.getBoundingClientRect();
        aturLebar((kotak.right - e.clientX) / kotak.width * 100);
      });
      var selesaiSeret = function (e) {
        if (!efPemisah.hasPointerCapture(e.pointerId)) return;
        efPemisah.releasePointerCapture(e.pointerId);
        efBadan.removeAttribute("data-menyeret");
        simpanPilihan("editor-lebar-pratinjau", efPemisah.getAttribute("aria-valuenow"));
      };
      efPemisah.addEventListener("pointerup", selesaiSeret);
      efPemisah.addEventListener("pointercancel", selesaiSeret);
      efPemisah.addEventListener("dblclick", function () { simpanPilihan("editor-lebar-pratinjau", aturLebar(LEBAR_MAKS)); });
      efPemisah.addEventListener("keydown", function (e) {
        var kini = parseFloat(efPemisah.getAttribute("aria-valuenow")), baru = null;
        if (e.key === "ArrowLeft") baru = kini + 2;        // pemisah ke kiri = pratinjau melebar
        else if (e.key === "ArrowRight") baru = kini - 2;
        else if (e.key === "Home") baru = LEBAR_MIN;
        else if (e.key === "End") baru = LEBAR_MAKS;
        if (baru === null) return;
        e.preventDefault();
        simpanPilihan("editor-lebar-pratinjau", aturLebar(baru));
      });

      efTombolPratinjau.addEventListener("click", function () {
        var tampil = efTombolPratinjau.getAttribute("aria-pressed") !== "true";
        aturPratinjau(tampil);
        simpanPilihan("editor-pratinjau", tampil ? "tampil" : "sembunyi");
        if (tampil) muatPratinjau(efTeks);
      });
      ef.querySelector("[data-ef-tutup]").addEventListener("click", function () { ef.close(); });

      document.addEventListener("click", function (e) {
        var t = e.target.closest("[data-buka-editor]");
        if (!t) return;
        var baris = t.closest("[data-pertanyaan]");
        asal = document.getElementById(t.dataset.bukaEditor);
        if (!asal) return;
        tombolAsal = t;
        ef.querySelector("[data-ef-nomor]").textContent = baris ? baris.querySelector("h2").textContent.replace("Pertanyaan", "").trim() : "";
        ef.querySelector("[data-ef-pertanyaan]").textContent = baris ? baris.querySelector("textarea[name=teks]").value.trim() : "";
        efTeks.value = asal.value;
        perbaruiInfo();
        var hasil = document.getElementById("ef-hasil");
        var pratinjauAsal = document.getElementById(asal.dataset.pratinjauSumber);
        hasil.innerHTML = pratinjauAsal ? pratinjauAsal.innerHTML : "";
        ef.showModal();
        efTeks.focus();
        efTeks.setSelectionRange(asal.selectionStart || 0, asal.selectionEnd || 0);
      });
      ef.addEventListener("close", function () {
        if (asal) {
          // Pastikan pratinjau di halaman langsung sesuai isi terakhir
          clearTimeout(penunda.get(asal));
          muatPratinjau(asal);
        }
        if (tombolAsal) tombolAsal.focus();
        asal = null;
        tombolAsal = null;
      });
    }

    perbaruiNomor();
  }

  /* ---------- 18. Mode baca Materi Podcast ----------
     Filter status, pencarian dengan sorotan <mark>, ukuran huruf (localStorage["ukuran-baca"]), dan cetak.
     Semua di browser untuk satu materi; bagian yang disembunyikan filter juga tidak ikut dicetak. */
  var alatBaca = document.querySelector("[data-alat-baca]");
  if (alatBaca) {
    var wadahBaca = document.querySelector("[data-baca]");
    var bagianBaca = document.querySelectorAll("[data-instansi-baca]");
    var inputCari = alatBaca.querySelector("[data-cari-baca]");
    var hasilBaca = alatBaca.querySelector("[data-hasil-baca]");
    var kosongBaca = document.querySelector("[data-baca-kosong]");
    var statusPilih = "semua";
    var UKURAN = ["kecil", "sedang", "besar"];

    var aturUkuran = function (ukuran) {
      if (UKURAN.indexOf(ukuran) < 0) ukuran = "sedang";
      wadahBaca.dataset.ukuran = ukuran;
      Array.prototype.forEach.call(alatBaca.querySelectorAll("[data-ukuran-baca]"), function (t) {
        t.setAttribute("aria-pressed", t.dataset.ukuranBaca === ukuran ? "true" : "false");
      });
    };
    var ukuranTersimpan = null;
    try { ukuranTersimpan = localStorage.getItem("ukuran-baca"); } catch (e) {}
    aturUkuran(ukuranTersimpan);

    alatBaca.addEventListener("click", function (e) {
      var t = e.target.closest("[data-ukuran-baca]");
      if (t) {
        aturUkuran(t.dataset.ukuranBaca);
        try { localStorage.setItem("ukuran-baca", t.dataset.ukuranBaca); } catch (err) {}
      }
      if (e.target.closest("[data-cetak]")) window.print();
    });

    var hapusSorot = function () {
      Array.prototype.forEach.call(wadahBaca.querySelectorAll("mark[data-sorot-baca]"), function (m) {
        var induk = m.parentNode;
        induk.replaceChild(document.createTextNode(m.textContent), m);
        induk.normalize();
      });
    };
    // Bungkus setiap kemunculan kata (tanpa membedakan huruf besar/kecil) dengan <mark>; kembalikan jumlahnya
    var sorot = function (el, kata) {
      if (!el) return 0;
      var jumlah = 0, simpul = [], t, kecil = kata.toLowerCase();
      var penjelajah = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      while ((t = penjelajah.nextNode())) simpul.push(t);
      simpul.forEach(function (s) {
        var teks = s.nodeValue, rendah = teks.toLowerCase(), i = rendah.indexOf(kecil);
        if (i < 0) return;
        var potongan = document.createDocumentFragment(), posisi = 0;
        while (i >= 0) {
          potongan.appendChild(document.createTextNode(teks.slice(posisi, i)));
          var m = document.createElement("mark");
          m.setAttribute("data-sorot-baca", "");
          m.textContent = teks.slice(i, i + kata.length);
          potongan.appendChild(m);
          jumlah++;
          posisi = i + kata.length;
          i = rendah.indexOf(kecil, posisi);
        }
        potongan.appendChild(document.createTextNode(teks.slice(posisi)));
        s.parentNode.replaceChild(potongan, s);
      });
      return jumlah;
    };

    var terapkan = function () {
      hapusSorot();
      var kata = inputCari.value.trim();
      var cari = kata.length >= 2;
      var totalHasil = 0, instansiCocok = 0, tampil = 0;
      Array.prototype.forEach.call(bagianBaca, function (sec) {
        var cocokStatus = statusPilih === "semua" || sec.dataset.status === statusPilih;
        var nHasil = 0;
        var pertanyaan = sec.querySelectorAll("[data-pertanyaan-baca]");
        if (cocokStatus && cari) {
          var namaCocok = sorot(sec.querySelector("h2 [data-cari-isi]"), kata) > 0;
          nHasil += namaCocok ? 1 : 0;
          Array.prototype.forEach.call(pertanyaan, function (art) {
            var n = 0;
            Array.prototype.forEach.call(art.querySelectorAll("[data-cari-isi]"), function (el) { n += sorot(el, kata); });
            art.hidden = !(n > 0 || namaCocok);
            nHasil += n;
          });
        } else {
          Array.prototype.forEach.call(pertanyaan, function (art) { art.hidden = false; });
        }
        var terlihat = cocokStatus && (!cari || nHasil > 0);
        sec.hidden = !terlihat;
        Array.prototype.forEach.call(document.querySelectorAll('[data-isi-instansi="' + sec.dataset.instansiBaca + '"]'),
          function (li) { li.hidden = !terlihat; });
        if (terlihat) tampil++;
        totalHasil += nHasil;
        if (nHasil) instansiCocok++;
      });
      kosongBaca.hidden = tampil > 0;
      if (cari) {
        hasilBaca.textContent = totalHasil ? totalHasil + " hasil di " + instansiCocok + " instansi." : "Tidak ada hasil untuk “" + kata + "”.";
      } else if (kata) {
        hasilBaca.textContent = "Ketik minimal 2 huruf.";
      } else {
        hasilBaca.textContent = statusPilih === "semua" ? "" : "Menampilkan " + tampil + " dari " + bagianBaca.length + " instansi.";
      }
    };

    var penundaCari = null;
    inputCari.addEventListener("input", function () {
      clearTimeout(penundaCari);
      penundaCari = setTimeout(terapkan, 200);
    });
    alatBaca.addEventListener("change", function (e) {
      if (!e.target.matches("[data-saring-status]")) return;
      statusPilih = e.target.value;
      terapkan();
    });
    // Datang dari Cari global (?cari=...): isi kolom cari bawaan lalu langsung saring & sorot.
    // Mode baca mencari satu frasa utuh: coba seluruh kueri dulu, bila tak ada hasil pakai kata terpanjangnya.
    var dariCari = new URLSearchParams(location.search).get("cari");
    if (dariCari && dariCari.trim()) {
      inputCari.value = dariCari.trim().replace(/\s+/g, " ");
      terapkan();
      if (!wadahBaca.querySelector("mark[data-sorot-baca]")) {
        inputCari.value = inputCari.value.split(" ").sort(function (a, b) { return b.length - a.length; })[0];
        terapkan();
      }
      var tujuan = location.hash ? document.getElementById(location.hash.slice(1)) : null;
      var pertama = tujuan || wadahBaca.querySelector("mark[data-sorot-baca]");
      if (pertama) pertama.scrollIntoView({ block: "center", behavior: "auto" });
    }
  }

  /* ---------- 24. Buat SPT: editor tabel petugas + peringatan nomor kembar ----------
     <section data-editor-petugas data-petugas="[{id, nama, nip, jabatan, uraian, tugas}]"> (petugas AKTIF dari Pengaturan)
     berisi tbody[data-daftar-petugas] dengan baris tr[data-baris-petugas] dan <template id="cetakan-petugas">.
     Kolom Nama = combobox saran Tab yang sama dengan Tokoh (pasangSaranTab, bagian 22): memilih petugas mengisi
     Jabatan & Uraian (tetap bisa diubah untuk SPT ini saja) + id tersembunyi, NIP tampil di bawah nama. Uraian =
     tugas pertama; bila petugas punya beberapa tugas tersimpan, tombol panah di kolom Uraian membuka pilihannya. Nama yang
     tidak terdaftar = baris "Sekali pakai" (tanda redup); formulir TIDAK menambah/mengubah daftar petugas.
     Tab di sel terakhir baris terakhir = tambah baris. Tempel beberapa baris teks di kolom Nama = satu baris per nama
     (dicocokkan dengan bentuk normal yang sama, yang tidak cocok menjadi sekali pakai). Nomor urut otomatis.
     Server tetap mencocokkan ulang semua baris (routes._baris_petugas). */
  /* <petugas-murni> Fungsi murni tanpa DOM; diuji tests/test_buat_spt.py lewat node. */
  function pecahNamaTempel(teks) {
    // Teks tempel -> daftar nama (baris kosong dibuang, spasi dirapikan, penomoran "1." / "1)" / "-" di depan dibuang)
    return String(teks || "").split(/\r?\n/).map(function (b) {
      return b.replace(/\t.*$/, "").replace(/^\s*(?:\d+[.)]|[-•*])\s+/, "").replace(/\s+/g, " ").trim();
    }).filter(Boolean);
  }
  /* </petugas-murni> */

  Array.prototype.forEach.call(document.querySelectorAll("[data-editor-petugas]"), function (editorPt) {
    var terdaftar;
    try { terdaftar = JSON.parse(editorPt.dataset.petugas || "[]"); } catch (e) { return; }
    var tbody = editorPt.querySelector("[data-daftar-petugas]");
    var cetakan = document.getElementById("cetakan-petugas");
    var kosong = editorPt.querySelector("[data-petugas-kosong]");
    var pengumuman = editorPt.querySelector("[data-pengumuman-petugas]");
    var wadahTambah = editorPt.querySelector("[data-tombol-tambah-wadah]");
    if (!tbody || !cetakan) return;
    var penghitung = 0;
    var form = editorPt.closest("form");
    var tandaiUbah = function () { if (form) form.dispatchEvent(new Event("ubah-daftar")); };
    var umumkan = function (t) { if (pengumuman) { pengumuman.textContent = ""; pengumuman.textContent = t; } };
    var semua = function () { return Array.prototype.slice.call(tbody.querySelectorAll("[data-baris-petugas]")); };
    var cariId = function (id) {
      for (var i = 0; i < terdaftar.length; i++) if (String(terdaftar[i].id) === String(id)) return terdaftar[i];
      return null;
    };

    var nomori = function () {
      var baris = semua();
      baris.forEach(function (tr, i) {
        var no = i + 1;
        tr.querySelector("[data-nomor-baris]").textContent = no;
        [["[data-nama-petugas]", "Nama petugas "], ["[data-jabatan-petugas]", "Jabatan petugas "],
         ["[data-uraian-petugas]", "Uraian tugas petugas "], ["[data-naik-baris]", "Naikkan petugas "],
         ["[data-turun-baris]", "Turunkan petugas "], ["[data-hapus-baris]", "Hapus petugas "]].forEach(function (p) {
          var el = tr.querySelector(p[0]);
          if (el) el.setAttribute("aria-label", p[1] + no);
        });
        tr.querySelector("[data-naik-baris]").disabled = i === 0;
        tr.querySelector("[data-turun-baris]").disabled = i === baris.length - 1;
      });
      if (kosong) kosong.hidden = baris.length > 0;
    };

    // Status baris: terdaftar (id + NIP) atau sekali pakai
    var tandaiBaris = function (tr, petugas) {
      var id = tr.querySelector("[data-id-petugas]");
      var nip = tr.querySelector("[data-nip-petugas]");
      var sekali = tr.querySelector("[data-sekali-pakai]");
      var nama = tr.querySelector("[data-nama-petugas]").value.trim();
      id.value = petugas ? petugas.id : "";
      nip.hidden = !(petugas && petugas.nip);
      nip.textContent = petugas && petugas.nip ? "NIP " + petugas.nip : "";
      sekali.hidden = !!petugas || !nama;
      pasangMenuTugas(tr, petugas);
    };
    // Menu tugas tersimpan di kolom Uraian: tampil hanya bila petugas terdaftar punya > 1 tugas.
    // Tugas pertama tetap bawaan; isian bebas diketik (hanya untuk SPT ini).
    var pasangMenuTugas = function (tr, petugas) {
      var menu = tr.querySelector("[data-menu-tugas]");
      if (!menu) return;
      var ur = tr.querySelector("[data-uraian-petugas]");
      var daftar = petugas && petugas.tugas ? petugas.tugas : [];
      var wadah = menu.querySelector("[data-daftar-tugas]");
      wadah.textContent = "";
      daftar.forEach(function (t, i) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "px-3 py-2 text-left text-sm hover:bg-permukaan-2 focus-visible:bg-permukaan-2";
        b.textContent = t;
        b.title = "Tugas " + (i + 1);
        b.addEventListener("click", function () {
          ur.value = t;
          menu.open = false;
          ur.focus();
          ur.dispatchEvent(new Event("input", { bubbles: true }));
          tandaiUbah();
        });
        wadah.appendChild(b);
      });
      var ada = daftar.length > 1;
      menu.hidden = !ada;
      if (!ada) menu.open = false;
      ur.classList.toggle("rounded-r-none", ada);
    };
    var isiDari = function (tr, petugas, timpa) {
      var jab = tr.querySelector("[data-jabatan-petugas]"), ur = tr.querySelector("[data-uraian-petugas]");
      if (timpa || !jab.value.trim()) jab.value = petugas.jabatan || "";
      if (timpa || !ur.value.trim()) ur.value = petugas.uraian || "";
      tandaiBaris(tr, petugas);
    };
    var periksaBaris = function (tr) {
      // Setelah keluar kolom Nama: cocokkan ketikan dengan daftar (bentuk normal)
      var masukan = tr.querySelector("[data-nama-petugas]");
      var cocok = tokohTerdaftar(terdaftar, masukan.value);
      if (cocok) {
        if (masukan.value !== cocok.nama) masukan.value = cocok.nama;
        isiDari(tr, cocok, false);
      } else tandaiBaris(tr, null);
    };

    var pasangBaris = function (tr) {
      penghitung += 1;
      var masukan = tr.querySelector("[data-nama-petugas]");
      var listbox = tr.querySelector("[data-saran-petugas]");
      listbox.id = "saran-petugas-" + penghitung;
      tr.querySelector("[data-aksi-baris]").hidden = false;
      var kendali = pasangSaranTab({
        isian: masukan,
        bayang: tr.querySelector("[data-bayang-petugas]"),
        bayangKetik: tr.querySelector("[data-bayang-ketik]"),
        bayangSisa: tr.querySelector("[data-bayang-sisa]"),
        listbox: listbox,
        daftar: function () { return terdaftar; },
        keterangan: function (t) { return t.jabatan || ""; },
        saatTerima: function (t) { isiDari(tr, t, true); tandaiUbah(); },
        saatInput: function () {
          var idLama = cariId(tr.querySelector("[data-id-petugas]").value);
          if (idLama && normalTokoh(idLama.nama) !== normalTokoh(masukan.value)) tandaiBaris(tr, null);
        },
        saatBlur: function () { periksaBaris(tr); }
      });
      // Tempel beberapa nama sekaligus: satu baris per nama
      masukan.addEventListener("paste", function (e) {
        var teks = e.clipboardData ? e.clipboardData.getData("text") : "";
        var nama = pecahNamaTempel(teks);
        if (nama.length < 2) return;
        e.preventDefault();
        var sekarang = tr;
        nama.forEach(function (n, i) {
          var target = i === 0 ? tr : tambahBaris(sekarang);
          target.querySelector("[data-nama-petugas]").value = n;
          periksaBaris(target);
          sekarang = target;
        });
        kendali.tutup();
        nomori();
        tandaiUbah();
        umumkan(nama.length + " petugas ditempel.");
        sekarang.querySelector("[data-nama-petugas]").focus();
      });
      // Tab di sel terakhir baris terakhir = baris baru
      tr.querySelector("[data-uraian-petugas]").addEventListener("keydown", function (e) {
        if (e.key !== "Tab" || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey || e.isComposing) return;
        var baris = semua();
        if (baris[baris.length - 1] !== tr) return;
        e.preventDefault();
        var baru = tambahBaris(tr);
        nomori();
        tandaiUbah();
        baru.querySelector("[data-nama-petugas]").focus();
      });
      tr.querySelector("[data-hapus-baris]").addEventListener("click", function () {
        var baris = semua(), i = baris.indexOf(tr);
        tr.remove();
        nomori();
        tandaiUbah();
        umumkan("Petugas " + (i + 1) + " dihapus.");
        var sisa = semua();
        var fokus = sisa[Math.min(i, sisa.length - 1)];
        if (fokus) fokus.querySelector("[data-hapus-baris]").focus();
        else editorPt.querySelector("[data-tambah-petugas]").focus();
      });
      ["naik", "turun"].forEach(function (arah) {
        tr.querySelector("[data-" + arah + "-baris]").addEventListener("click", function (e) {
          var tetangga = arah === "naik" ? tr.previousElementSibling : tr.nextElementSibling;
          if (!tetangga) return;
          if (arah === "naik") tbody.insertBefore(tr, tetangga); else tbody.insertBefore(tetangga, tr);
          nomori();
          tandaiUbah();
          var tombol = e.currentTarget.disabled ? tr.querySelector("[data-" + (arah === "naik" ? "turun" : "naik") + "-baris]") : e.currentTarget;
          tombol.focus();
          umumkan("Petugas dipindah ke nomor " + (semua().indexOf(tr) + 1) + ".");
        });
      });
      // Baris dari server: id tersimpan dipercaya (petugas nonaktif tetap terdaftar); selain itu cocokkan nama
      var idAwal = tr.querySelector("[data-id-petugas]").value;
      if (!idAwal && masukan.value.trim()) periksaBaris(tr);
      else if (idAwal) pasangMenuTugas(tr, cariId(idAwal));
    };
    var tambahBaris = function (setelah) {
      var tr = cetakan.content.firstElementChild.cloneNode(true);
      if (setelah && setelah.nextSibling) tbody.insertBefore(tr, setelah.nextSibling);
      else tbody.appendChild(tr);
      pasangBaris(tr);
      return tr;
    };

    semua().forEach(pasangBaris);
    if (wadahTambah) wadahTambah.hidden = false;
    editorPt.querySelector("[data-tambah-petugas]").addEventListener("click", function () {
      var tr = tambahBaris(null);
      nomori();
      tandaiUbah();
      tr.querySelector("[data-nama-petugas]").focus();
    });
    nomori();
  });

  // Peringatan nomor surat kembar (nama berkas sama): GET [data-cek-nomor]?nomor=&kecuali=
  Array.prototype.forEach.call(document.querySelectorAll("[data-cek-nomor]"), function (wadah) {
    var isian = wadah.querySelector("input[name=nomor]");
    var pesan = wadah.querySelector("[data-peringatan-nomor]");
    if (!isian || !pesan || !window.fetch) return;
    var jeda = null, urut = 0;
    var periksa = function () {
      var nomor = isian.value.trim(), ke = ++urut;
      if (!nomor) { pesan.hidden = true; return; }
      var url = wadah.dataset.cekNomor + "?nomor=" + encodeURIComponent(nomor) +
        (wadah.dataset.kecuali ? "&kecuali=" + encodeURIComponent(wadah.dataset.kecuali) : "");
      fetch(url, { headers: { "Accept": "application/json" }, credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (ke !== urut || !data) return;
          pesan.hidden = !data.jumlah;
          pesan.textContent = data.jumlah ? "Nomor ini sudah dipakai " + data.jumlah + " SPT lain. Nama berkasnya akan sama." : "";
        })
        .catch(function () { /* diam: peringatan saja */ });
    };
    isian.addEventListener("input", function () { clearTimeout(jeda); jeda = setTimeout(periksa, 300); });
    if (isian.value.trim() && !wadah.dataset.kecuali) periksa();
  });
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

  /* ---------- 26. Protokol > Penggantian Boarding Pass: tabel penerbangan ----------
     [data-editor-penerbangan]: tombol "Tambah baris" (baris baru dari <template id="cetakan-penerbangan">) dan Hapus
     per baris, nomor urut otomatis. Tanpa JS: baris yang ada tetap bisa diisi (tombol tersembunyi). Baris terakhir tidak
     dihapus, melainkan dikosongkan. Perubahan memicu "ubah-daftar" untuk penjaga data-jaga-perubahan. */
  var editorTerbang = document.querySelector("[data-editor-penerbangan]");
  if (editorTerbang) {
    var badanTerbang = editorTerbang.querySelector("[data-daftar-penerbangan]");
    var cetakanTerbang = document.getElementById("cetakan-penerbangan");
    var umumTerbang = editorTerbang.querySelector("[data-pengumuman-penerbangan]");
    var formTerbang = editorTerbang.closest("form");
    var nomoriTerbang = function () {
      Array.prototype.forEach.call(badanTerbang.querySelectorAll("[data-baris-penerbangan]"), function (tr, i) {
        var no = i + 1;
        tr.querySelector("[data-nomor-baris]").textContent = no;
        Array.prototype.forEach.call(tr.querySelectorAll("[aria-label]"), function (el) {
          el.setAttribute("aria-label", el.getAttribute("aria-label").replace(/\d+$/, no));
        });
      });
    };
    var pasangBaris = function (tr) {
      var tombol = tr.querySelector("[data-hapus-penerbangan]");
      tombol.hidden = false;
      tombol.addEventListener("click", function () {
        var semua = badanTerbang.querySelectorAll("[data-baris-penerbangan]");
        if (semua.length > 1) {
          var ganti = tr.nextElementSibling || tr.previousElementSibling;
          tr.remove();
          nomoriTerbang();
          (ganti.querySelector("[data-hapus-penerbangan]") || ganti.querySelector("input")).focus();
          umumTerbang.textContent = "Baris dihapus.";
        } else {
          Array.prototype.forEach.call(tr.querySelectorAll("input"), function (el) { el.value = ""; });
          tr.querySelector("input").focus();
          umumTerbang.textContent = "Baris dikosongkan.";
        }
        if (formTerbang) formTerbang.dispatchEvent(new Event("ubah-daftar"));
      });
    };
    Array.prototype.forEach.call(badanTerbang.querySelectorAll("[data-baris-penerbangan]"), pasangBaris);
    editorTerbang.querySelector("[data-tambah-wadah]").hidden = false;
    editorTerbang.querySelector("[data-tambah-penerbangan]").addEventListener("click", function () {
      var tr = cetakanTerbang.content.firstElementChild.cloneNode(true);
      badanTerbang.appendChild(tr);
      pasangBaris(tr);
      nomoriTerbang();
      tr.querySelector("input").focus();
      umumTerbang.textContent = "Baris baru ditambahkan.";
      if (formTerbang) formTerbang.dispatchEvent(new Event("ubah-daftar"));
    });
  }
  /* ---------- 27. Direktori di sidebar (pohon berkas gaya VS Code) ----------
     Folder = <details data-simpul data-url>. Isinya dimuat SEKALI saat pertama dibuka (GET /arsip/pohon, fragmen HTML
     dari server yang sama). Folder yang terbuka diingat di localStorage["direktori-terbuka"] agar tetap terbuka
     setelah pindah halaman; folder bulan yang sedang dibuka ditandai aria-current.
     Isi folder juga disimpan di sessionStorage (per pengguna, per tab) dan langsung ditampilkan saat pindah halaman,
     lalu diperbarui diam-diam dari server. Tanpa ini setiap halaman menunggu "Memuat…" (bolak-balik lewat tunnel,
     berurutan untuk folder bertingkat). Cache dihapus saat Keluar. */
  var AWALAN_CACHE_POHON = "pohon:";
  function hapusCachePohon() {
    try {
      for (var k = sessionStorage.length - 1; k >= 0; k--) {
        var kunci = sessionStorage.key(k);
        if (kunci && kunci.indexOf(AWALAN_CACHE_POHON) === 0) sessionStorage.removeItem(kunci);
      }
    } catch (e) {}
  }
  document.addEventListener("submit", function (e) {
    var f = e.target;
    if (f instanceof HTMLFormElement && /\/keluar$/.test(new URL(f.action, location.href).pathname)) hapusCachePohon();
  }, true);
  var wadahDirektori = document.querySelector("[data-direktori]");
  if (!wadahDirektori && document.querySelector("form[action$='/masuk']")) hapusCachePohon();   // sesi berakhir
  if (wadahDirektori) {
    var KUNCI_TERBUKA = "direktori-terbuka";
    var terbuka = [];
    try { terbuka = JSON.parse(localStorage.getItem(KUNCI_TERBUKA) || "[]"); } catch (e) { terbuka = []; }
    if (!Array.isArray(terbuka)) terbuka = [];
    function simpanTerbuka() {
      try { localStorage.setItem(KUNCI_TERBUKA, JSON.stringify(terbuka.slice(-50))); } catch (e) {}
    }
    function tandaiAktif(lingkup) {
      lingkup.querySelectorAll("a.pohon-daun").forEach(function (a) {
        // Folder bulan = halaman + ?query bulan itu; aktif hanya bila alamatnya sama persis
        if (a.origin + a.pathname + a.search === location.origin + location.pathname + location.search) {
          a.setAttribute("aria-current", "page");
        }
      });
    }
    function bukaTersimpan(lingkup) {
      lingkup.querySelectorAll("details[data-simpul]").forEach(function (d) {
        if (terbuka.indexOf(d.dataset.simpul) !== -1) d.open = true;   // memicu "toggle" -> muat
      });
    }
    var kunciPengguna = AWALAN_CACHE_POHON + (wadahDirektori.dataset.pengguna || "") + ":";
    function bacaCache(url) {
      try { return sessionStorage.getItem(kunciPengguna + url); } catch (e) { return null; }
    }
    function tulisCache(url, html) {
      try { sessionStorage.setItem(kunciPengguna + url, html); } catch (e) {}
    }
    function pasangIsi(anak, html) {
      // Fragmen berasal dari server aplikasi ini (templat Jinja, teks sudah di-escape)
      anak.innerHTML = html;
      tandaiAktif(anak);
      bukaTersimpan(anak);
    }
    function muat(d) {
      var anak = d.querySelector("[data-anak]");
      if (!anak || d.dataset.dimuat) return;
      d.dataset.dimuat = "1";
      var url = d.dataset.url;
      var tersimpan = bacaCache(url);
      if (tersimpan !== null) pasangIsi(anak, tersimpan);   // tampil seketika, diperbarui di bawah
      else anak.innerHTML = '<p class="py-1 pl-6 text-xs text-redup">Memuat…</p>';
      fetch(url, { headers: { "Accept": "text/html" }, credentials: "same-origin" })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (html) {
          tulisCache(url, html);
          if (html !== tersimpan) pasangIsi(anak, html);   // hanya bila berubah (anak terbuka dimuat dari cache)
        })
        .catch(function () {
          if (tersimpan !== null) return;   // tetap tampilkan isi tersimpan
          delete d.dataset.dimuat;
          anak.innerHTML = '<p class="py-1 pl-6 text-xs text-bahaya-teks">Gagal memuat.</p>';
        });
    }
    // "toggle" tidak menggelembung: tangkap di fase capture
    wadahDirektori.addEventListener("toggle", function (e) {
      var d = e.target;
      if (!(d instanceof HTMLDetailsElement) || !d.dataset.simpul) return;
      var i = terbuka.indexOf(d.dataset.simpul);
      if (d.open) {
        if (i === -1) { terbuka.push(d.dataset.simpul); simpanTerbuka(); }
        muat(d);
      } else if (i !== -1) {
        terbuka.splice(i, 1);
        simpanTerbuka();
      }
    }, true);
    bukaTersimpan(wadahDirektori);
  }

  /* ---------- 28. Buat baru: Alt+Shift+N ----------
     (Ctrl+N tidak bisa dipakai: Chrome/Edge selalu membuka jendela baru.) Di halaman alat yang punya url_baru
     (registry) langsung ke halaman "baru" alat itu; di halaman lain membuka #dialog-buat-baru untuk memilih jenis.
     Pakai e.code agar tetap jalan di macOS (Option+Shift+N menghasilkan karakter lain). Panah atas/bawah memindah
     fokus di dialog; Enter mengikuti tautan; Esc menutup. Tidak aktif bila dialog modal lain sedang terbuka. */
  var dialogBaru = document.getElementById("dialog-buat-baru");
  if (dialogBaru) {
    document.addEventListener("keydown", function (e) {
      if (!e.altKey || !e.shiftKey || e.ctrlKey || e.metaKey || e.code !== "KeyN" || e.isComposing || e.repeat) return;
      if (dialogBaru.open || adaModal(dialogBaru)) return;
      e.preventDefault();
      var tujuan = dialogBaru.dataset.urlKonteks;
      if (tujuan) { location.assign(tujuan); return; }
      dialogBaru.showModal();
      var pertama = dialogBaru.querySelector("[data-pilihan-baru] a");
      if (pertama) pertama.focus();
    });
    dialogBaru.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      var tautan = Array.prototype.slice.call(dialogBaru.querySelectorAll("[data-pilihan-baru] a"));
      if (!tautan.length) return;
      e.preventDefault();
      var i = tautan.indexOf(document.activeElement);
      i = e.key === "ArrowDown" ? (i + 1) % tautan.length : (i <= 0 ? tautan.length - 1 : i - 1);
      tautan[i].focus();
    });
  }

  /* ---------- 29. Cetak langsung: Ctrl+P / Cmd+P ----------
     Halaman dokumen menandai formulirnya dengan data-cetak-url (kegiatan Lembur, SPT, Boarding Pass, hasil Gabungkan PDF).
     Ctrl+P mengirim isian formulir itu (POST + csrf) -> server menyimpan, MEMBUAT ULANG Word, lalu membuat PDF sementara
     (app/cetak.py) -> PDF dimuat di iframe tersembunyi dan print() dipanggil: pratinjau cetak browser berisi dokumen
     dengan tata letak Word. Gagal mencetak dari iframe -> PDF dibuka di tab baru. Halaman tanpa data-cetak-url, saklar
     mati (Pengaturan › Tampilan, localStorage["cetak-ctrl-p"] = "mati"), atau dialog modal terbuka = Ctrl+P bawaan. */
  var KUNCI_CTRL_P = "cetak-ctrl-p";
  var ctrlPAktif = function () {
    try { return localStorage.getItem(KUNCI_CTRL_P) !== "mati"; } catch (e) { return true; }
  };
  Array.prototype.forEach.call(document.querySelectorAll("[data-saklar-ctrl-p]"), function (saklar) {
    saklar.checked = ctrlPAktif();
    saklar.addEventListener("change", function () {
      try { localStorage.setItem(KUNCI_CTRL_P, saklar.checked ? "aktif" : "mati"); } catch (e) { /* abaikan */ }
      window.notifikasi(saklar.checked ? "Ctrl+P mencetak dokumen Word halaman itu." : "Ctrl+P kembali mencetak halaman web.", "info");
    });
  });
  var formCetak = document.querySelector("form[data-cetak-url]");
  if (formCetak) {
    var sedangCetak = false;
    var cetakDiIframe = function (url) {
      var lama = document.getElementById("bingkai-cetak");
      if (lama) lama.remove();
      var bingkai = document.createElement("iframe");
      bingkai.id = "bingkai-cetak";
      bingkai.title = "Dokumen untuk dicetak";
      bingkai.setAttribute("aria-hidden", "true");
      bingkai.tabIndex = -1;
      // Tetap "terlihat" bagi browser (bukan display:none) agar penampil PDF-nya dimuat
      bingkai.style.cssText = "position:fixed;right:0;bottom:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none";
      bingkai.addEventListener("load", function () {
        setTimeout(function () {
          try { bingkai.contentWindow.focus(); bingkai.contentWindow.print(); }
          catch (e) { window.open(url, "_blank"); }
        }, 400);
      });
      bingkai.src = url;
      document.body.appendChild(bingkai);
    };
    var mulaiCetak = function () {
      if (sedangCetak) return;
      sedangCetak = true;
      document.documentElement.style.cursor = "progress";
      var kode = progresTombol.token(), tombol = document.querySelector("[data-tombol-cetak]"), bilah = null;
      if (tombol && tombol.offsetWidth) {                // tombolnya sendiri menjadi bilah progres (bagian 5)
        tombol.disabled = true;
        bilah = progresTombol.mulai(tombol, "Menyiapkan cetak…");
        bilah.pantau(kode);
      } else window.notifikasi("Membuat ulang Word dan menyiapkan cetak…", "info");
      fetch(formCetak.dataset.cetakUrl, { method: "POST", body: new FormData(formCetak), credentials: "same-origin",
                                          headers: { "Accept": "application/json", "X-Progres": kode } })
        .then(function (r) { return r.json().catch(function () { return { ok: false, pesan: "Gagal menyiapkan cetak." }; }); })
        .then(function (j) {
          if (!j.ok) { window.notifikasi(j.pesan || "Gagal menyiapkan cetak.", "galat"); return; }
          if (bilah) { bilah.tuntas(bilah.kembalikan); bilah = null; }
          // Isian sudah tersimpan di server: penjaga "perubahan belum disimpan" (bagian 16) direset
          if (formCetak.hasAttribute("data-jaga-perubahan")) formCetak.dispatchEvent(new Event("tersimpan"));
          if (j.pesan) window.notifikasi(j.pesan, "sukses");
          cetakDiIframe(j.url);
        })
        .catch(function () { window.notifikasi("Gagal menyiapkan cetak. Periksa apakah aplikasi masih berjalan.", "galat"); })
        .then(function () {
          sedangCetak = false;
          document.documentElement.style.cursor = "";
          if (bilah) bilah.kembalikan();
        });
    };
    document.addEventListener("keydown", function (e) {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.code !== "KeyP" || e.isComposing) return;
      if (!ctrlPAktif() || adaModal()) return;
      e.preventDefault();
      mulaiCetak();
    });
    // Tombol "Cetak dokumen" (panel Hasil) = alur yang sama, tidak bergantung pada saklar Ctrl+P
    Array.prototype.forEach.call(document.querySelectorAll("[data-tombol-cetak]"), function (tombol) {
      tombol.hidden = false;
      tombol.addEventListener("click", mulaiCetak);
    });
  }

  /* ---------- 45. Buka Pratinjau: [data-tombol-pratinjau="<url>"] + data-form-pratinjau="<id form>" ----------
     Isian formulir dikirim (POST + csrf); server menyusun dokumennya sebagai PDF sementara TANPA menyimpan, lalu dijawab
     {ok, dokumen: [{label, url}]} dan dibuka di <dialog id="dialog-pratinjau"> selayar penuh. Formulir tidak berubah, jadi
     penjaga "belum disimpan" tetap berlaku. Browser yang tidak bisa menampilkan PDF di dalam halaman (ponsel) mendapat
     tombol per dokumen yang membuka tab baru: tab yang dibuka otomatis setelah menunggu server akan diblokir. */
  var dialogPratinjau = document.getElementById("dialog-pratinjau");
  if (dialogPratinjau && dialogPratinjau.showModal) (function () {
    var bingkai = dialogPratinjau.querySelector("[data-bingkai-pratinjau]");
    var pilihan = dialogPratinjau.querySelector("[data-pilih-pratinjau]");
    var tabBaru = dialogPratinjau.querySelector("[data-pratinjau-tab]");
    // iOS mengaku bisa menampilkan PDF, tetapi di dalam halaman hanya halaman pertamanya yang tampil
    var iOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1);
    var bisaPdf = navigator.pdfViewerEnabled !== false && !iOS;

    function tampilkan(d) {
      // iframe BARU untuk tiap dokumen: mengganti src menambah riwayat, sehingga tombol Kembali tidak langsung keluar halaman
      var i = document.createElement("iframe");
      i.title = d.label;
      i.src = d.url;
      bingkai.replaceChildren(i);
      tabBaru.href = d.url;
      Array.prototype.forEach.call(pilihan.children, function (t) {
        var ini = t._dokumen === d;
        t.setAttribute("aria-pressed", ini);
        t.classList.toggle("bg-aksen-lembut", ini);
      });
    }
    function buka(dokumen) {
      pilihan.textContent = "";
      tabBaru.hidden = !bisaPdf;
      if (bisaPdf) {
        if (dokumen.length > 1) dokumen.forEach(function (d) {
          var t = document.createElement("button");
          t.type = "button";
          t.className = "tombol tombol-teks";
          t.textContent = d.label;
          t._dokumen = d;
          t.addEventListener("click", function () { tampilkan(d); });
          pilihan.appendChild(t);
        });
        tampilkan(dokumen[0]);
      } else {
        var daftar = document.createElement("div");
        daftar.className = "mx-auto grid max-w-md gap-3 p-6";
        dokumen.forEach(function (d) {
          var a = document.createElement("a");
          a.href = d.url;
          a.target = "_blank";
          a.rel = "noopener";
          a.className = "tombol tombol-primer w-full";
          a.textContent = "Buka " + d.label;
          daftar.appendChild(a);
        });
        bingkai.replaceChildren(daftar);
      }
      dialogPratinjau.showModal();
    }
    dialogPratinjau.addEventListener("close", function () { bingkai.textContent = ""; });

    Array.prototype.forEach.call(document.querySelectorAll("[data-tombol-pratinjau]"), function (tombol) {
      var form = document.getElementById(tombol.dataset.formPratinjau);
      if (!form) return;
      tombol.hidden = false;
      tombol.addEventListener("click", function () {
        var kode = progresTombol.token(), badan = new FormData(form);
        var bilah = progresTombol.mulai(tombol, "Menyusun…");
        tombol.disabled = true;
        bilah.pantau(kode);
        fetch(tombol.dataset.tombolPratinjau, { method: "POST", body: badan, credentials: "same-origin",
                                                headers: { "Accept": "application/json", "X-Progres": kode } })
          .then(function (r) { return r.json().catch(function () { return {}; }); })
          .then(function (j) {
            if (j.ok) { bilah.tuntas(function () {
              bilah.kembalikan();
              tombol.focus();                  // fokusnya hilang saat tombol dinonaktifkan; dialog mengembalikannya ke sini
              buka(j.dokumen);
            }); return; }
            bilah.kembalikan();
            window.notifikasi(j.pesan || "Pratinjau gagal dibuat. Muat ulang halaman lalu coba lagi.", "galat");
          })
          .catch(function () {
            bilah.kembalikan();
            window.notifikasi("Pratinjau gagal dibuat. Periksa apakah aplikasi masih berjalan.", "galat");
          });
      });
    });
  })();

  /* ---------- 31. Urutkan tabel di browser: <select data-urut-pilih="#tabel"> ----------
     Nilai "" = urutan semula (dari server), "naik" = A–Z, "turun" = Z–A menurut tr[data-urut-nilai] (abjad, bahasa
     Indonesia, angka alami). Hanya tampilan; urutan tersimpan tetap diatur tombol Naik/Turun. */
  Array.prototype.forEach.call(document.querySelectorAll("select[data-urut-pilih]"), function (pilih) {
    var tabel = document.querySelector(pilih.dataset.urutPilih);
    var badan = tabel && tabel.tBodies[0];
    if (!badan) return;
    var semula = Array.prototype.slice.call(badan.rows);
    pilih.addEventListener("change", function () {
      var arah = pilih.value, baris = semula.slice();
      if (arah) baris.sort(function (a, b) {
        var hasil = (a.dataset.urutNilai || "").localeCompare(b.dataset.urutNilai || "", "id", { numeric: true, sensitivity: "base" });
        return arah === "turun" ? -hasil : hasil;
      });
      baris.forEach(function (b) { badan.appendChild(b); });
      tabel.dispatchEvent(new CustomEvent("terurut", { bubbles: true }));
    });
  });

  /* ---------- 32. Dialog formulir: [data-buka-dialog="#id"] membuka <dialog> sebagai modal ----------
     Tanpa JS tautannya memuat halaman yang merender dialog terbuka. <dialog open data-dialog-awal> (dibuka server:
     ?tambah=1, ?ubah=<id>, ?impor=1, atau isian ditolak) diubah jadi modal; ditutup -> ?tambah/?ubah dibuang dari alamat. */
  Array.prototype.forEach.call(document.querySelectorAll("[data-buka-dialog]"), function (pemicu) {
    var dialog = document.querySelector(pemicu.dataset.bukaDialog);
    if (!dialog || !dialog.showModal) return;
    pemicu.addEventListener("click", function (e) {
      e.preventDefault();
      if (!dialog.open) dialog.showModal();
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll("dialog[data-dialog-awal]"), function (dialog) {
    if (!dialog.showModal) return;
    dialog.close();
    dialog.showModal();
    var galat = dialog.querySelector("[aria-invalid=true]");
    if (galat) galat.focus();
    dialog.addEventListener("close", function () {
      try {
        var u = new URL(location.href);
        u.searchParams.delete("tambah");
        u.searchParams.delete("ubah");
        u.searchParams.delete("impor");
        history.replaceState(null, "", u.pathname + u.search + u.hash);
      } catch (e) {}
    }, { once: true });
  });

  /* ---------- 33. Daftar tugas petugas: [data-daftar-tugas-petugas] ----------
     Satu isian per tugas. "Tambah tugas" menyalin <template data-cetakan-tugas> lalu memfokuskan isian baru (maks.
     data-maks); tombol hapus per baris (baris satu-satunya dikosongkan, bukan dihapus). Nomor & aria-label diperbarui. */
  Array.prototype.forEach.call(document.querySelectorAll("[data-daftar-tugas-petugas]"), function (kotak) {
    var wadah = kotak.querySelector("[data-wadah-tugas]");
    var cetakan = kotak.querySelector("template[data-cetakan-tugas]");
    var tambah = kotak.querySelector("[data-tambah-tugas]");
    var maks = parseInt(kotak.dataset.maks, 10) || 10;
    if (!wadah || !cetakan || !tambah) return;
    var baris = function () { return Array.prototype.slice.call(wadah.querySelectorAll("[data-baris-tugas]")); };
    var perbarui = function () {
      baris().forEach(function (li, i) {
        li.querySelector("[data-nomor-tugas]").textContent = (i + 1) + ".";
        li.querySelector("[data-isian-tugas]").setAttribute("aria-label", "Tugas " + (i + 1));
        var hapus = li.querySelector("[data-hapus-tugas]");
        hapus.hidden = false;
        hapus.setAttribute("aria-label", "Hapus tugas " + (i + 1));
      });
      tambah.disabled = baris().length >= maks;
    };
    var pasang = function (li) {
      li.querySelector("[data-hapus-tugas]").addEventListener("click", function () {
        var semua = baris(), i = semua.indexOf(li);
        if (semua.length === 1) {
          var isian = li.querySelector("[data-isian-tugas]");
          isian.value = "";
          isian.focus();
        } else {
          li.remove();
          var sisa = baris();
          sisa[Math.min(i, sisa.length - 1)].querySelector("[data-isian-tugas]").focus();
        }
        perbarui();
      });
    };
    baris().forEach(pasang);
    tambah.hidden = false;
    tambah.addEventListener("click", function () {
      if (baris().length >= maks) return;
      var li = cetakan.content.firstElementChild.cloneNode(true);
      li.querySelector("[data-isian-tugas]").removeAttribute("placeholder");
      wadah.appendChild(li);
      pasang(li);
      perbarui();
      li.querySelector("[data-isian-tugas]").focus();
    });
    // Enter di isian tugas = tambah tugas berikutnya (bukan mengirim formulir)
    wadah.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" || e.isComposing || !e.target.matches("[data-isian-tugas]")) return;
      e.preventDefault();
      var semua = baris();
      if (semua[semua.length - 1].contains(e.target) && e.target.value.trim() && !tambah.disabled) tambah.click();
      else {
        var i = semua.findIndex(function (li) { return li.contains(e.target); });
        if (semua[i + 1]) semua[i + 1].querySelector("[data-isian-tugas]").focus();
      }
    });
    perbarui();
  });

  /* ---------- 30. Menu tarik-turun <details data-menu> ----------
     Tanpa JS tetap bisa dibuka/ditutup lewat <summary>. Dengan JS: tertutup saat klik di luar, Esc (fokus kembali
     ke summary). */
  // Didelegasikan ke document agar juga berlaku untuk menu di baris yang ditambah belakangan (mis. editor petugas)
  document.addEventListener("click", function (e) {
    Array.prototype.forEach.call(document.querySelectorAll("details[data-menu][open]"), function (m) {
      if (!m.contains(e.target)) m.open = false;
    });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var m = e.target.closest && e.target.closest("details[data-menu][open]");
    if (!m) return;
    e.preventDefault();
    m.open = false;
    m.querySelector("summary").focus();
  });

  /* ---------- 34. Halaman tabel di browser: <nav data-halaman-tabel="#tabel"> ----------
     Membagi baris tbody menjadi halaman. Baris yang disembunyikan saringan (bagian 11: [data-tersaring]) tidak
     dihitung; urutan mengikuti DOM (bagian 31). Kendali di dalam nav: select[data-ukuran-halaman] (0 = semua),
     [data-halaman-sebelum], [data-halaman-berikut], [data-halaman-info] ("1–10 dari 23"). Ukuran diingat di
     localStorage[data-ingat]. Tanpa JS nav tetap hidden dan semua baris tampil. */
  Array.prototype.forEach.call(document.querySelectorAll("[data-halaman-tabel]"), function (nav) {
    var tabel = document.querySelector(nav.dataset.halamanTabel);
    var badan = tabel && tabel.tBodies[0];
    if (!badan) return;
    var ukuranEl = nav.querySelector("[data-ukuran-halaman]");
    var sebelum = nav.querySelector("[data-halaman-sebelum]"), berikut = nav.querySelector("[data-halaman-berikut]");
    var info = nav.querySelector("[data-halaman-info]");
    var kunci = nav.dataset.ingat, halaman = 1;
    if (kunci && ukuranEl) {
      try {
        var simpan = localStorage.getItem(kunci);
        if (simpan !== null && ukuranEl.querySelector('option[value="' + simpan + '"]')) ukuranEl.value = simpan;
      } catch (e) { /* penyimpanan diblokir: pakai bawaan */ }
    }
    var terapkan = function () {
      var ukuran = parseInt(ukuranEl ? ukuranEl.value : "0", 10) || 0;
      var baris = Array.prototype.filter.call(badan.rows, function (r) { return !r.hasAttribute("data-tersaring"); });
      var jumlahHal = ukuran ? Math.max(1, Math.ceil(baris.length / ukuran)) : 1;
      halaman = Math.min(Math.max(1, halaman), jumlahHal);
      var awal = ukuran ? (halaman - 1) * ukuran : 0, akhir = ukuran ? awal + ukuran : baris.length;
      baris.forEach(function (r, i) { r.hidden = i < awal || i >= akhir; });
      if (info) info.textContent = baris.length ? (awal + 1) + "–" + Math.min(akhir, baris.length) + " dari " + baris.length : "0 dari 0";
      if (sebelum) sebelum.disabled = halaman <= 1;
      if (berikut) berikut.disabled = halaman >= jumlahHal;
      nav.hidden = false;
      document.dispatchEvent(new CustomEvent("tampilan-baris"));
    };
    var keHalaman = function (arah) {
      halaman += arah;
      terapkan();
      var tujuan = arah < 0 ? sebelum : berikut;
      if (tujuan && tujuan.disabled) (arah < 0 ? berikut : sebelum).focus();
    };
    if (ukuranEl) ukuranEl.addEventListener("change", function () {
      halaman = 1;
      try { if (kunci) localStorage.setItem(kunci, ukuranEl.value); } catch (e) { /* abaikan */ }
      terapkan();
    });
    if (sebelum) sebelum.addEventListener("click", function () { keHalaman(-1); });
    if (berikut) berikut.addEventListener("click", function () { keHalaman(1); });
    document.addEventListener("tersaring", function (e) {
      if (e.target.contains(tabel)) { halaman = 1; terapkan(); }
    });
    tabel.addEventListener("terurut", function () { halaman = 1; terapkan(); });
    terapkan();
    // Baris yang dituju jangkar (#id) atau ?fokus=<id tombol> (mis. setelah Naik/Turun) dibuka halamannya
    // idFokus = nilai ?fokus= yang dibaca bagian 15 (alamatnya sudah dibersihkan di sana)
    var target = document.getElementById(idFokus || location.hash.slice(1) || "-");
    var barisTarget = target && target.closest("tr");
    var ukuranAwal = parseInt(ukuranEl ? ukuranEl.value : "0", 10) || 0;
    if (barisTarget && barisTarget.parentNode === badan && barisTarget.hidden && ukuranAwal) {
      var urut = Array.prototype.filter.call(badan.rows, function (r) { return !r.hasAttribute("data-tersaring"); });
      halaman = Math.floor(urut.indexOf(barisTarget) / ukuranAwal) + 1;
      terapkan();
    }
  });

  /* ---------- 35. Penandatangan dari daftar petugas: select[data-isi-dari-petugas="<akhiran>"] ----------
     Memilih petugas langsung mengisi Nama, NIP, Pangkat, dan Jabatan formulir yang sama (kolom bernama
     <kolom><akhiran>; isian yang sudah diketik ditimpa karena pengguna memilih dengan sengaja). Name select dilepas
     agar server tidak mengisi ulang kolom yang sengaja dikosongkan setelahnya (tanpa JS server yang mengisi). */
  Array.prototype.forEach.call(document.querySelectorAll("select[data-isi-dari-petugas]"), function (pilih) {
    var akhiran = pilih.dataset.isiDariPetugas;
    var form = pilih.form;
    if (!form) return;
    pilih.removeAttribute("name");
    pilih.addEventListener("change", function () {
      var opsi = pilih.options[pilih.selectedIndex];
      if (!opsi || !opsi.value) return;
      ["nama", "nip", "pangkat", "jabatan"].forEach(function (kolom) {
        var isian = form.elements[kolom + akhiran];
        if (!isian) return;
        isian.value = opsi.getAttribute("data-" + kolom) || "";
        isian.dispatchEvent(new Event("input", { bubbles: true }));
      });
    });
  });

  /* ---------- 36. Presensi mandiri: form[data-presensi] ----------
     Tanggal tiap foto dipilih di #dialog-pasangan, dibuka tombol [data-pilih-pasangan]; nilainya di isian tersembunyi
     [data-pasangan-foto]. Modal HANYA memuat presensi yang dicentang di kalender (input[data-hari], tanpa menyimpan dulu)
     dan belum dipakai foto mana pun. Tanggal yang dilepas dari kalender -> fotonya kembali "Pilih tanggal". */
  var presensi = document.querySelector("form[data-presensi]");
  if (presensi) {
    var hariSemua = Array.prototype.slice.call(presensi.querySelectorAll("input[data-hari]"));
    var fotoSemua = Array.prototype.slice.call(presensi.querySelectorAll("input[data-pasangan-foto]"));
    var jumlahHari = presensi.querySelector("[data-jumlah-hari]");
    var tanpaFoto = presensi.querySelector("[data-tanpa-foto]");
    var kotakSelisih = presensi.querySelector("[data-selisih-foto]");
    var isianFotoBaru = presensi.querySelector("input[type=file][name=foto]");
    var hariDicentang = function () { return hariSemua.filter(function (el) { return el.checked; }); };
    var hariTanpaFoto = function () {
      var berfoto = fotoSemua.map(function (f) { return f.value; });
      return hariDicentang().filter(function (el) { return berfoto.indexOf(el.value) === -1; });
    };
    var perbaruiPresensi = function () {
      var aktif = hariDicentang();
      fotoSemua.forEach(function (isian) {
        var hari = aktif.filter(function (el) { return el.value === isian.value; })[0];
        if (!hari) isian.value = "";
        var tombol = isian.parentNode.querySelector("[data-pilih-pasangan]");
        tombol.textContent = hari ? hari.dataset.label : "Pilih tanggal";
        tombol.setAttribute("aria-label", tombol.dataset.awalanLabel + (hari ? hari.dataset.label : "belum dipilih"));
      });
      var sisa = hariTanpaFoto();
      // Jumlah foto harus sama dengan jumlah presensi (peringatan saja; kalimat = layanan.teks_selisih)
      var banyakFoto = fotoSemua.length + (isianFotoBaru ? isianFotoBaru.files.length : 0), selisih = banyakFoto - aktif.length;
      if (jumlahHari) {
        jumlahHari.textContent = (aktif.length ? aktif.length + " presensi" : "Belum ada tanggal dicentang") + " · " + banyakFoto + " foto";
      }
      if (kotakSelisih) {
        kotakSelisih.hidden = !selisih;
        if (selisih) {
          kotakSelisih.querySelector("[data-teks-selisih]").textContent = banyakFoto + " foto untuk " + aktif.length + " presensi, " +
            (selisih > 0 ? "lebih " : "kurang ") + Math.abs(selisih);
        }
      }
      if (tanpaFoto) {
        tanpaFoto.hidden = !sisa.length;
        tanpaFoto.textContent = "Tanpa foto: " + sisa.map(function (el) { return el.dataset.label; }).join(", ");
      }
    };
    presensi.addEventListener("change", function (e) {
      if (e.target.matches("[data-hari], [data-pasangan-foto]")) perbaruiPresensi();
    });
    presensi.addEventListener("berkas-berubah", perbaruiPresensi);
    perbaruiPresensi();

    var dialogPasangan = document.getElementById("dialog-pasangan");
    if (dialogPasangan && dialogPasangan.showModal) {
      var isianPasangan = null;      // isian tersembunyi milik foto yang sedang diatur
      var daftarPasangan = dialogPasangan.querySelector("[data-daftar-pasangan]");
      var cetakanPasangan = dialogPasangan.querySelector("[data-cetakan-pasangan]");
      var kosongPasangan = dialogPasangan.querySelector("[data-pasangan-kosong]");
      var pasangTanggal = function (nilai) {
        isianPasangan.value = nilai;
        isianPasangan.dispatchEvent(new Event("change", { bubbles: true }));   // juga menandai "belum disimpan"
        dialogPasangan.close();
      };
      var isiDialogPasangan = function () {
        var sisa = hariTanpaFoto(), baris = {};
        daftarPasangan.textContent = "";
        sisa.forEach(function (el) {                                            // satu baris per tanggal: Masuk dan/atau Pulang
          var kunci = el.dataset.tanggal, tombol;
          if (!baris[kunci]) {
            var li = cetakanPasangan.content.firstElementChild.cloneNode(true);
            li.querySelector("[data-nama-tanggal]").textContent = kunci;
            baris[kunci] = li.querySelector("[data-wadah-sesi]");
            tombol = baris[kunci].firstElementChild;
            daftarPasangan.appendChild(li);
          } else {
            tombol = baris[kunci].appendChild(baris[kunci].firstElementChild.cloneNode(true));
          }
          tombol.textContent = el.dataset.sesi;
          tombol.setAttribute("aria-label", kunci + ", " + el.dataset.sesi);
          tombol.dataset.nilai = el.value;
        });
        kosongPasangan.hidden = !!sisa.length;
        kosongPasangan.textContent = hariDicentang().length
          ? "Semua tanggal yang dicentang sudah punya foto." : "Centang dulu tanggalnya di kalender.";
        dialogPasangan.querySelector("[data-lepas-pasangan]").hidden = !isianPasangan.value;
      };
      presensi.addEventListener("click", function (e) {
        var pemicu = e.target.closest("[data-pilih-pasangan]");
        if (!pemicu) return;
        isianPasangan = pemicu.parentNode.querySelector("[data-pasangan-foto]");
        var foto = pemicu.closest("li").querySelector("img"), pratinjau = dialogPasangan.querySelector("[data-pratinjau-pasangan]");
        pratinjau.src = foto.src;
        pratinjau.alt = foto.alt;
        isiDialogPasangan();
        dialogPasangan.showModal();
        daftarPasangan.parentNode.scrollTop = 0;
      });
      dialogPasangan.addEventListener("click", function (e) {
        var pilihan = e.target.closest("[data-nilai]");
        if (pilihan) pasangTanggal(pilihan.dataset.nilai);
        else if (e.target.closest("[data-lepas-pasangan]")) pasangTanggal("");
        else if (e.target === dialogPasangan || e.target.closest("[data-tutup-pasangan]")) dialogPasangan.close();
      });
    }
  }

  /* ---------- 37. Protokol > Jadwal Kegiatan: tanggal berisi beberapa kegiatan ----------
     form[data-editor-jadwal]: [data-hari] (satu tanggal) > [data-kegiatan]. Tambah dari <template>, naik/turun, hapus
     (bertanya dulu bila sudah ada isinya; yang terakhir dikosongkan, bukan dihapus). nomori() memperbarui nomor (mulai
     dari 1 di tiap tanggal) dan isian tersembunyi jk_hari = urutan tanggal pemilik kegiatan, yang dibaca server.
     Tahun di ujung judul mengikuti tanggal selama belum diganti pengguna. Tanpa JS: isian yang ada tetap bisa dipakai. */
  var jadwal = document.querySelector("form[data-editor-jadwal]");
  if (jadwal) {
    var wadahHari = jadwal.querySelector("[data-daftar-hari]");
    var umumJadwal = jadwal.querySelector("[data-pengumuman-jadwal]");
    var judulJadwal = jadwal.querySelector("[data-judul-jadwal]");
    var tambahHari = jadwal.querySelector("[data-tambah-hari]");
    var semuaEl = function (akar, pemilih) { return Array.prototype.slice.call(akar.querySelectorAll(pemilih)); };
    var isianTerlihat = function (akar) { return semuaEl(akar, "input:not([type=hidden]), textarea"); };
    var berisi = function (akar) { return isianTerlihat(akar).some(function (el) { return el.value.trim(); }); };
    var kabari = function (teks) {
      umumJadwal.textContent = teks;
      jadwal.dispatchEvent(new Event("ubah-daftar"));
    };
    var nomoriJadwal = function () {
      var hari = semuaEl(wadahHari, "[data-hari]");
      hari.forEach(function (h, i) {
        h.setAttribute("aria-label", "Tanggal " + (i + 1));
        h.querySelector("[data-hapus-hari]").hidden = false;
        h.querySelector("[data-wadah-tambah-kegiatan]").hidden = false;
        var daftar = semuaEl(h, "[data-kegiatan]");
        daftar.forEach(function (k, j) {
          k.querySelector("[name=jk_hari]").value = i;
          k.querySelector("[data-nomor-kegiatan]").textContent = j + 1;
          k.querySelector("[data-aksi-kegiatan]").hidden = false;
          k.querySelector("[data-naik-kegiatan]").disabled = j === 0;
          k.querySelector("[data-turun-kegiatan]").disabled = j === daftar.length - 1;
          semuaEl(k, "button[aria-label]").forEach(function (b) {
            b.setAttribute("aria-label", b.getAttribute("aria-label").replace(/\d+$/, j + 1));
          });
        });
      });
      var penuh = semuaEl(wadahHari, "[data-kegiatan]").length >= +jadwal.dataset.maksKegiatan;
      semuaEl(wadahHari, "[data-tambah-kegiatan]").forEach(function (b) { b.disabled = penuh; });
      tambahHari.disabled = penuh || hari.length >= +jadwal.dataset.maksHari;
    };
    // Judul "KEGIATAN WALIKOTA 2026": tahun di ujung ikut tanggal selama masih sama dengan yang terakhir dipasang
    var tahunJadwal = function () {
      var tahun = semuaEl(wadahHari, "[name=jk_tanggal]").map(function (el) { return el.value.slice(0, 4); })
        .filter(function (t) { return /^[12]\d{3}$/.test(t); }).sort();
      if (!tahun.length) return "";
      return tahun[0] === tahun[tahun.length - 1] ? tahun[0] : tahun[0] + "-" + tahun[tahun.length - 1];
    };
    var tahunJudul = (judulJadwal.value.match(/(\d{4}(-\d{4})?)$/) || [""])[0];
    var samakanTahun = function () {
      var baru = tahunJadwal();
      if (!baru || !tahunJudul || baru === tahunJudul || !judulJadwal.value.endsWith(tahunJudul)) return;
      judulJadwal.value = judulJadwal.value.slice(0, -tahunJudul.length) + baru;
      tahunJudul = baru;
    };
    var esok = function (iso) {
      var d = new Date(iso + "T00:00:00Z");
      if (isNaN(d)) return "";
      d.setUTCDate(d.getUTCDate() + 1);
      return d.toISOString().slice(0, 10);
    };
    // Hapus satu tanggal/kegiatan; satu-satunya yang tersisa dikosongkan
    var buangJadwal = function (el, saudara, apa) {
      var lakukan = function () {
        var lain = el.nextElementSibling || el.previousElementSibling;
        if (saudara.length > 1) {
          el.remove();
        } else {
          semuaEl(el, "[data-kegiatan]").slice(1).forEach(function (k) { k.remove(); });
          isianTerlihat(el).forEach(function (i) { i.value = ""; });
          lain = el;
        }
        nomoriJadwal();
        samakanTahun();
        isianTerlihat(lain)[0].focus();
        kabari(apa + (saudara.length > 1 ? " dihapus." : " dikosongkan."));
      };
      var kegiatan = el.matches("[data-kegiatan]") ? [el] : semuaEl(el, "[data-kegiatan]");
      if (!kegiatan.some(berisi)) { lakukan(); return; }
      window.konfirmasi(apa + " ini sudah berisi. Hapus isinya?", { judul: "Hapus " + apa.toLowerCase(), tombol: "Hapus" }, lakukan);
    };
    jadwal.addEventListener("click", function (e) {
      var tombol = e.target.closest("button[type=button]");
      if (!tombol) return;
      var h = tombol.closest("[data-hari]"), k = tombol.closest("[data-kegiatan]"), baru;
      if (tombol === tambahHari) {
        var terakhir = semuaEl(wadahHari, "[name=jk_tanggal]").map(function (i) { return i.value; }).sort().pop();
        baru = document.getElementById("cetakan-hari").content.firstElementChild.cloneNode(true);
        wadahHari.appendChild(baru);
        baru.querySelector("[name=jk_tanggal]").value = terakhir ? esok(terakhir) : "";
        nomoriJadwal();
        samakanTahun();
        baru.querySelector("[name=jk_tanggal]").focus();
        kabari("Tanggal baru ditambahkan.");
      } else if (tombol.matches("[data-tambah-kegiatan]")) {
        baru = document.getElementById("cetakan-kegiatan").content.firstElementChild.cloneNode(true);
        h.querySelector("[data-daftar-kegiatan]").appendChild(baru);
        nomoriJadwal();
        baru.querySelector("[name=jk_waktu]").focus();
        kabari("Kegiatan baru ditambahkan.");
      } else if (tombol.matches("[data-hapus-kegiatan]")) {
        buangJadwal(k, semuaEl(h, "[data-kegiatan]"), "Kegiatan");
      } else if (tombol.matches("[data-hapus-hari]")) {
        buangJadwal(h, semuaEl(wadahHari, "[data-hari]"), "Tanggal");
      } else if (tombol.matches("[data-naik-kegiatan], [data-turun-kegiatan]")) {
        if (tombol.matches("[data-naik-kegiatan]")) k.parentNode.insertBefore(k, k.previousElementSibling);
        else k.parentNode.insertBefore(k.nextElementSibling, k);
        nomoriJadwal();
        // Tombol yang jadi nonaktif di ujung daftar kehilangan fokus: pindah ke pasangannya
        (tombol.disabled ? k.querySelector("[data-aksi-kegiatan] button:not(:disabled)") : tombol).focus();
        k.scrollIntoView({ block: "nearest" });
        kabari("Kegiatan dipindahkan ke nomor " + k.querySelector("[data-nomor-kegiatan]").textContent + ".");
      }
    });
    jadwal.addEventListener("change", function (e) { if (e.target.name === "jk_tanggal") samakanTahun(); });
    jadwal.querySelector("[data-wadah-tambah-hari]").hidden = false;
    nomoriJadwal();
  }

  /* ---------- 38. Video tutorial Panduan: <video data-video-panduan autoplay muted loop> TANPA bilah kendali ----------
     Klik (atau Spasi/Enter saat terfokus) = jeda / putar. Tidak berputar sendiri bila pengguna memilih "kurangi gerakan". */
  (function () {
    var tenang = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.querySelectorAll("video[data-video-panduan]").forEach(function (v) {
      var ganti = function () {
        if (v.paused) v.play().catch(function () {});
        else v.pause();
      };
      if (tenang) { v.autoplay = false; v.pause(); }
      v.addEventListener("click", ganti);
      v.addEventListener("keydown", function (e) {
        if (e.key !== " " && e.key !== "Enter") return;
        e.preventDefault();
        ganti();
      });
    });
  })();

  /* ---------- 39. Checklist anjuran kata sandi: <ul class="syarat-sandi" data-syarat-sandi="#input"> ----------
     Menilai langsung saat mengetik (titik abu-abu -> hijau). ANJURAN saja: tidak menonaktifkan tombol. */
  document.querySelectorAll("ul.syarat-sandi[data-syarat-sandi]").forEach(function (ul) {
    var input = document.querySelector(ul.getAttribute("data-syarat-sandi"));
    if (!input) return;
    var uji = {
      min: function (v) { return v.length >= 12; },
      besar: function (v) { return /[A-Z]/.test(v); },
      kecil: function (v) { return /[a-z]/.test(v); },
      angka: function (v) { return /[0-9]/.test(v); },
      simbol: function (v) { return /[^A-Za-z0-9]/.test(v); },
    };
    var nilai = function () {
      var v = input.value;
      ul.querySelectorAll("li[data-syarat]").forEach(function (li) {
        var f = uji[li.getAttribute("data-syarat")];
        li.setAttribute("data-ok", f && f(v) ? "1" : "0");
      });
    };
    input.addEventListener("input", nilai);
    nilai();
  });

  /* ---------- 40. Atur letak foto di kartu profil (/akun): <div class="kp-foto" data-atur-foto="URL simpan"> ----------
     Tombol [data-geser-foto]: diseret = foto ikut bergeser; diklik = mode atur (seret fotonya langsung + bilah Perbesar),
     klik lagi = selesai; tombol panah = geser halus. Letak disimpan sendiri setiap kali dilepas.
     Nilainya CSS variable --fx, --fy (persen) & --fz (pembesaran) pada .kp-foto. */
  (function () {
    var wadah = document.querySelector("[data-atur-foto]");
    var img = wadah && wadah.querySelector("img"), tombol = wadah && wadah.querySelector("[data-geser-foto]");
    if (!img || !tombol || !window.PointerEvent) return;
    var kotakZoom = wadah.querySelector("[data-zoom-foto]"), zoom = kotakZoom.querySelector("input");
    var token = document.querySelector("input[name=csrf_token]").value;
    var gaya = getComputedStyle(img);
    var letak = { x: +gaya.getPropertyValue("--x"), y: +gaya.getPropertyValue("--y"), z: +gaya.getPropertyValue("--z") };
    var mode = false, seret = null, baruDiseret = false, jeda = null, antre = Promise.resolve();

    var jepit = function (n) { return Math.max(0, Math.min(100, n)); };
    var terapkan = function () {
      wadah.style.setProperty("--fx", letak.x);
      wadah.style.setProperty("--fy", letak.y);
      wadah.style.setProperty("--fz", letak.z);
    };
    // Geser sejauh dx, dy piksel. Bagian foto yang tersembunyi (lebih) = 100%, jadi foto tepat mengikuti kursor.
    var geser = function (dari, dx, dy) {
      if (!img.naturalWidth) return;
      var L = wadah.clientWidth, T = wadah.clientHeight;
      var skala = Math.max(L / img.naturalWidth, T / img.naturalHeight) * letak.z;
      var lebihX = img.naturalWidth * skala - L, lebihY = img.naturalHeight * skala - T;
      if (lebihX > 1) letak.x = jepit(dari.x - dx / lebihX * 100);
      if (lebihY > 1) letak.y = jepit(dari.y - dy / lebihY * 100);
      terapkan();
    };
    // Simpan berurutan (yang terakhir selalu menang); ditunda sebentar agar tombol panah tidak mengirim berkali-kali
    var simpan = function (tunda) {
      clearTimeout(jeda);
      jeda = setTimeout(function () {
        var data = new FormData();
        data.append("csrf_token", token);
        data.append("x", letak.x); data.append("y", letak.y); data.append("zoom", letak.z);
        antre = antre.then(function () {
          return fetch(wadah.getAttribute("data-atur-foto"), { method: "POST", body: data, credentials: "same-origin", keepalive: true });
        }).then(function (r) { return r.json(); }).then(function (j) { if (!j.ok) throw new Error(); })
          .catch(function () { window.notifikasi("Posisi foto gagal disimpan. Muat ulang halaman lalu coba lagi.", "galat"); });
      }, tunda || 0);
    };
    var aturMode = function (nyala) {
      mode = nyala;
      wadah.classList.toggle("kp-atur", mode);
      tombol.setAttribute("aria-pressed", mode ? "true" : "false");
      tombol.title = mode ? "Selesai" : "Atur posisi foto";
      tombol.querySelector("[data-ikon-geser]").hidden = mode;
      tombol.querySelector("[data-ikon-selesai]").hidden = !mode;
      kotakZoom.hidden = !mode;
    };

    wadah.addEventListener("pointerdown", function (e) {
      var diTombol = tombol.contains(e.target);
      baruDiseret = false;
      if (e.button || seret || kotakZoom.contains(e.target) || !(diTombol || mode)) return;
      seret = { id: e.pointerId, px: e.clientX, py: e.clientY, x: letak.x, y: letak.y, jalan: false };
      (diTombol ? tombol : wadah).setPointerCapture(e.pointerId);
    });
    wadah.addEventListener("pointermove", function (e) {
      if (!seret || e.pointerId !== seret.id) return;
      var dx = e.clientX - seret.px, dy = e.clientY - seret.py;
      if (!seret.jalan && Math.abs(dx) + Math.abs(dy) < 4) return;    // getaran kecil tetap dianggap klik
      seret.jalan = true;
      wadah.classList.add("kp-seret");
      geser(seret, dx, dy);
    });
    var lepas = function (e) {
      if (!seret || e.pointerId !== seret.id) return;
      baruDiseret = seret.jalan;
      seret = null;
      wadah.classList.remove("kp-seret");
      if (baruDiseret) simpan();
    };
    wadah.addEventListener("pointerup", lepas);
    wadah.addEventListener("pointercancel", lepas);
    tombol.addEventListener("click", function (e) {
      if (baruDiseret && e.detail) { baruDiseret = false; return; }   // klik bawaan browser setelah menyeret
      aturMode(!mode);
    });
    tombol.addEventListener("keydown", function (e) {
      var arah = { ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10] }[e.key];
      if (arah) { e.preventDefault(); geser({ x: letak.x, y: letak.y }, arah[0], arah[1]); simpan(400); }
      else if (e.key === "Escape" && mode) aturMode(false);
    });
    zoom.addEventListener("input", function () { letak.z = +zoom.value; terapkan(); simpan(400); });
    tombol.hidden = false;
  })();

  /* ---------- 41. Formulir berlangkah: <form data-form-langkah> (Sarankan Fitur Baru) ----------
     [data-langkah="n"] = isi tiap langkah, [data-nav-langkah] > [data-ke-langkah] = penunjuk langkah, tombol
     [data-langkah-kembali|lanjut|kirim]. Maju hanya bila isian langkah sebelumnya sah (validasi bawaan browser).
     Langkah terakhir menampilkan [data-isi-ringkasan] dari elemen [data-ringkas="Label"]. Tanpa JS semua langkah
     tampil sekaligus. Setelah ditolak server, dibuka di langkah pertama yang ada galatnya. */
  (function () {
    var form = document.querySelector("form[data-form-langkah]");
    if (!form) return;
    var langkah = Array.prototype.slice.call(form.querySelectorAll("[data-langkah]"));
    var nav = Array.prototype.slice.call(form.querySelectorAll("[data-ke-langkah]"));
    var kembali = form.querySelector("[data-langkah-kembali]"), lanjut = form.querySelector("[data-langkah-lanjut]");
    var kirim = form.querySelector("[data-langkah-kirim]"), kotak = form.querySelector("[data-isi-ringkasan]");
    var akhir = langkah.length - 1, kini = 0;

    function nilai(el) {
      if (el.matches("fieldset")) {
        var pilih = el.querySelector("input:checked");
        return pilih ? pilih.parentNode.textContent.trim() : "";
      }
      var berkas = el.querySelector("input[type=file]");
      if (berkas) return Array.prototype.map.call(berkas.files, function (f) { return f.name; }).join(", ");
      return el.value.trim();
    }

    function buat(tag, kelas, teks) {
      var el = document.createElement(tag);
      el.className = kelas;
      if (teks) el.textContent = teks;
      return el;
    }

    function susunRingkasan() {
      kotak.textContent = "";
      langkah.slice(0, akhir).forEach(function (bagian, i) {
        var isi = buat("div", "grid gap-3 p-4"), kepala = buat("div", "flex items-center justify-between gap-3");
        var nama = nav[i].lastElementChild.textContent;
        var ubah = buat("button", "tombol tombol-teks min-h-8 px-2 text-aksen", "Ubah");
        ubah.type = "button";
        ubah.setAttribute("aria-label", "Ubah " + nama);
        ubah.addEventListener("click", function () { buka(i, true); });
        kepala.appendChild(buat("p", "font-semibold", nama));
        kepala.appendChild(ubah);
        isi.appendChild(kepala);
        var dl = buat("dl", "grid gap-2 text-sm");
        Array.prototype.forEach.call(bagian.querySelectorAll("[data-ringkas]"), function (el) {
          var n = nilai(el);
          if (!n) return;
          var baris = buat("div", "grid gap-x-4 sm:grid-cols-3");
          baris.appendChild(buat("dt", "text-redup", el.getAttribute("data-ringkas")));
          baris.appendChild(buat("dd", "whitespace-pre-line wrap-anywhere sm:col-span-2", n));
          dl.appendChild(baris);
        });
        isi.appendChild(dl.childNodes.length ? dl : buat("p", "text-sm text-redup", "Tidak diisi"));
        kotak.appendChild(isi);
      });
    }

    function buka(n, fokus) {
      kini = n;
      langkah.forEach(function (el, i) { el.hidden = i !== n; });
      nav.forEach(function (t, i) {
        if (i === n) t.setAttribute("aria-current", "step"); else t.removeAttribute("aria-current");
        t.toggleAttribute("data-lewat", i < n);
      });
      kembali.hidden = n === 0;
      lanjut.hidden = n === akhir;
      kirim.hidden = n !== akhir;
      if (n === akhir) susunRingkasan();
      if (fokus) {
        form.scrollIntoView({ block: "start" });
        langkah[n].querySelector("h2").focus({ preventScroll: true });
      }
    }

    // Langkah pertama sebelum `n` yang isiannya belum sah dibuka dan ditandai; true bila semuanya sah
    function sahSampai(n) {
      for (var i = 0; i < n; i++) {
        var salah = Array.prototype.filter.call(langkah[i].querySelectorAll("input, textarea, select"), function (el) {
          // Isian wajib yang hanya berisi spasi dianggap kosong, sama seperti di server
          if (el.matches("textarea, input[type=text]")) el.setCustomValidity(el.required && !el.value.trim() ? "Isi kolom ini." : "");
          return !el.checkValidity();
        })[0];
        if (!salah) continue;
        if (kini !== i) buka(i);
        salah.reportValidity();
        return false;
      }
      return true;
    }
    form.addEventListener("input", function (e) { if (e.target.setCustomValidity) e.target.setCustomValidity(""); });

    function ke(n) { if (n <= kini || sahSampai(n)) buka(n, true); }
    nav.forEach(function (t, i) { t.addEventListener("click", function () { ke(i); }); });
    kembali.addEventListener("click", function () { ke(kini - 1); });
    lanjut.addEventListener("click", function () { ke(kini + 1); });
    // Penangkap (capture) agar berjalan sebelum penjaga kirim-sekali: Enter di langkah awal = Berikutnya
    document.addEventListener("submit", function (e) {
      if (e.target !== form || (kini === akhir && sahSampai(akhir + 1))) return;
      e.preventDefault();
      e.stopPropagation();
      if (kini !== akhir) ke(kini + 1);
    }, true);

    form.noValidate = true;               // isian wajib di langkah yang tersembunyi diperiksa sahSampai()
    form.querySelector("[data-nav-langkah]").hidden = false;
    form.querySelector("[data-ringkasan]").hidden = false;
    var galat = form.querySelector("[aria-invalid=true], .galat-field");
    buka(galat ? langkah.indexOf(galat.closest("[data-langkah]")) : 0);
  })();

  /* ---------- 42. Editor & pratinjau Kata Sambutan ----------
     form[data-editor-naskah]: editor contenteditable -> JSON paragraf di isian tersembunyi [data-isi-naskah] (bentuknya di
     app/modul/protokol/kata_sambutan/naskah.py). Pratinjau dibangun dari JSON yang SAMA lewat textContent (tanpa innerHTML)
     di atas gambar kertas berkop. Pembagian halaman meniru Word: baris sama tinggi, paragraf yang tidak muat pindah utuh. */

  /* <naskah-murni> Fungsi murni tanpa DOM; diuji tests/test_kata_sambutan.py lewat node. */
  // jumlahBaris[p] = baris paragraf p. Hasil: halaman -> [{p, awal, n}] (n baris mulai baris ke-awal).
  function bagiHalaman(jumlahBaris, muatPertama, muatLain) {
    var halaman = [[]], sisa = muatPertama;
    function baru() { halaman.push([]); sisa = muatLain; }
    jumlahBaris.forEach(function (total, p) {
      if (total > sisa && halaman[halaman.length - 1].length) baru();
      for (var awal = 0; awal < total;) {
        if (!sisa) baru();
        var n = Math.min(sisa, total - awal);
        halaman[halaman.length - 1].push({ p: p, awal: awal, n: n });
        awal += n;
        sisa -= n;
      }
    });
    return halaman;
  }
  // Buang paragraf kosong di awal & akhir (sama dengan naskah.urai di server)
  function pangkasNaskah(isi) {
    var a = 0, b = isi.length;
    function kosong(p) { return !p.potongan.some(function (x) { return x.t.trim(); }); }
    while (a < b && kosong(isi[a])) a++;
    while (b > a && kosong(isi[b - 1])) b--;
    return isi.slice(a, b);
  }
  /* </naskah-murni> */

  (function () {
    var form = document.querySelector("form[data-editor-naskah]");
    if (!form) return;
    var editor = form.querySelector("[data-isi-editor]"), simpanan = form.querySelector("[data-isi-naskah]");
    var panel = document.querySelector("[data-pratinjau-naskah]"), wadah = panel.querySelector("[data-daftar-halaman]");
    var info = panel.querySelector("[data-jumlah-halaman]"), panjang = panel.querySelector("[data-paragraf-panjang]");
    var cetakan = document.getElementById("cetakan-halaman");
    var RATA_CSS = { kiri: "left", tengah: "center", kanan: "right", penuh: "justify" };
    var RATA_DARI = { left: "kiri", start: "kiri", center: "tengah", right: "kanan", end: "kanan", justify: "penuh" };
    var BLOK = /^(P|DIV|H[1-6]|LI|UL|OL|BLOCKQUOTE|PRE|TABLE|THEAD|TBODY|TR|TD|TH|SECTION|ARTICLE|HEADER|FOOTER|DL|DT|DD)$/;
    var PX_PER_CM = 96 / 2.54;

    // DOM (editor atau tempelan) -> daftar paragraf. tempel = HTML dari luar: spasi & baris barunya tidak berarti.
    function baca(akar, tempel) {
      var hasil = [], kini = null, putus = 0;
      function mulai(rata) { kini = { rata: rata, potongan: [] }; hasil.push(kini); }
      function tulis(t, gaya, rata) {
        if (!t) return;
        if (!kini) mulai(rata);
        for (; putus; putus--) mulai(kini.rata);
        var akhir = kini.potongan[kini.potongan.length - 1];
        if (akhir && !akhir.b === !gaya.b && !akhir.i === !gaya.i && !akhir.u === !gaya.u) { akhir.t += t; return; }
        var x = { t: t };
        ["b", "i", "u"].forEach(function (k) { if (gaya[k]) x[k] = 1; });
        kini.potongan.push(x);
      }
      function jalan(node, gaya, rata) {
        if (node.nodeType === 3) {
          var t = node.data.replace(/\u00a0/g, " ").replace(/\u200b/g, "");
          if (tempel) {
            t = t.replace(/\s+/g, " ");
            if (t === " " && (!kini || !kini.potongan.length)) return;
            tulis(t, gaya, rata);
          } else t.split("\n").forEach(function (baris, i) { if (i) { if (!kini) mulai(rata); putus++; } tulis(baris, gaya, rata); });
          return;
        }
        if (node.nodeType !== 1 && node.nodeType !== 11) return;
        var nama = node.nodeName.toUpperCase();
        if (/^(STYLE|SCRIPT|HEAD|TITLE|META|LINK|TEMPLATE|IMG|SVG)$/.test(nama)) return;
        if (nama === "BR") { if (!kini) mulai(rata); putus++; return; }
        var s = node.style || {};
        if (/^(B|STRONG|H[1-6]|TH)$/.test(nama)) gaya = { b: 1, i: gaya.i, u: gaya.u };
        if (/^(I|EM)$/.test(nama)) gaya = { b: gaya.b, i: 1, u: gaya.u };
        if (/^(U|INS)$/.test(nama)) gaya = { b: gaya.b, i: gaya.i, u: 1 };
        if (s.fontWeight || s.fontStyle || s.textDecoration || s.textDecorationLine) {
          var garis = s.textDecorationLine || s.textDecoration;
          gaya = { b: s.fontWeight ? (s.fontWeight === "bold" || +s.fontWeight >= 600) : gaya.b,
                   i: s.fontStyle ? s.fontStyle !== "normal" : gaya.i,
                   u: garis ? (gaya.u || /underline/.test(garis)) : gaya.u };
        }
        if (tempel && /mso-tab-count/.test(node.getAttribute && node.getAttribute("style") || "")) { tulis("\t", gaya, rata); return; }
        if (!BLOK.test(nama)) { Array.prototype.forEach.call(node.childNodes, function (a) { jalan(a, gaya, rata); }); return; }
        rata = RATA_DARI[(s.textAlign || node.getAttribute("align") || "").toLowerCase()] || rata;
        kini = null;
        putus = 0;
        if (!Array.prototype.some.call(node.children, function (a) { return BLOK.test(a.nodeName); }) &&
            (!tempel || node.childNodes.length)) mulai(rata);
        if (nama === "LI" && kini) {
          var nomor = node.parentNode && node.parentNode.nodeName === "OL" ? Array.prototype.indexOf.call(node.parentNode.children, node) + 1 + "." : "•";
          tulis(nomor + "\t", {}, rata);
        }
        Array.prototype.forEach.call(node.childNodes, function (a) { jalan(a, gaya, rata); });
        kini = null;
        putus = 0;
      }
      Array.prototype.forEach.call(akar.childNodes, function (a) { jalan(a, {}, "penuh"); });
      return hasil;
    }

    function isiPotongan(induk, potongan) {
      potongan.forEach(function (x) {
        var el = document.createTextNode(x.t);
        ["u", "i", "b"].forEach(function (k) { if (x[k]) { var b = document.createElement(k); b.appendChild(el); el = b; } });
        induk.appendChild(el);
      });
    }
    function bangun(p) {
      var el = document.createElement("p");
      el.style.textAlign = RATA_CSS[p.rata] || "justify";
      isiPotongan(el, p.potongan);
      if (!p.potongan.length) el.appendChild(document.createElement("br"));
      return el;
    }

    // ----- Pratinjau -----
    var ukur = document.createElement("div");       // tempat menghitung baris: lebar & huruf sama dengan kertas, tidak terlihat
    ukur.className = "kertas-ukur";
    ukur.setAttribute("aria-hidden", "true");
    function cm(nama) { return parseFloat(wadah.style.getPropertyValue(nama)); }

    function gambar(isi, sorot) {
      var ukuran = +form.elements.ukuran.value, spasi = +form.elements.spasi.value, berkop = form.elements.lanjutan.value === "berkop";
      var tinggiBaris = Math.round(ukuran * 23 * spasi) / 15;               // twip -> px; sama dengan naskah.tinggi_baris()
      wadah.style.setProperty("--baris", tinggiBaris + "px");
      wadah.style.setProperty("--huruf", '"' + form.elements.huruf.value + '", ' + (form.elements.huruf.value === "Arial" ? '"Liberation Sans", sans-serif' : '"Liberation Serif", Tinos, serif'));
      wadah.style.setProperty("--ukuran", ukuran + "pt");
      function muat(atas) { return Math.floor((cm("--tinggi") - cm(atas) - cm("--bawah")) * PX_PER_CM / tinggiBaris + 0.001); }

      wadah.replaceChildren(ukur);
      ukur.replaceChildren.apply(ukur, isi.map(bangun));
      var baris = Array.prototype.map.call(ukur.children, function (el) {
        return Math.max(1, Math.round(el.getBoundingClientRect().height / tinggiBaris));
      });
      var muatPertama = muat("--atas-berkop"), muatLain = muat(berkop ? "--atas-berkop" : "--atas-polos");
      var halaman = bagiHalaman(baris, muatPertama, muatLain), tuju = null;
      halaman.forEach(function (isiHalaman, h) {
        var f = cetakan.content.firstElementChild.cloneNode(true), polos = h > 0 && !berkop;
        if (polos) f.querySelector(".kertas-kop").remove();
        var area = f.querySelector(".kertas-teks");
        area.style.top = "var(" + (polos ? "--atas-polos" : "--atas-berkop") + ")";
        isiHalaman.forEach(function (b) {
          var jendela = document.createElement("div");                     // jendela setinggi n baris; sisa paragraf di halaman lain
          jendela.style.height = b.n * tinggiBaris + "px";
          var el = bangun(isi[b.p]);
          el.style.marginTop = -b.awal * tinggiBaris + "px";
          jendela.appendChild(el);
          area.appendChild(jendela);
          if (b.p === sorot) tuju = f;
        });
        f.querySelector("figcaption").textContent = "Halaman " + (h + 1);
        wadah.appendChild(f);
      });
      ukur.remove();
      info.textContent = halaman.length + " halaman";
      var lebih = baris.map(function (n, p) { return n > Math.min(muatPertama, muatLain) ? p : -1; }).filter(function (p) {
        return p >= 0 && halaman.filter(function (h) { return h.some(function (b) { return b.p === p; }); }).length > 1;
      });
      panjang.hidden = !lebih.length;
      panjang.replaceChildren.apply(panjang, lebih.map(function (p) {
        var el = document.createElement("p"), awal = isi[p].potongan.map(function (x) { return x.t; }).join("").trim();
        el.textContent = "Paragraf “" + awal.split(/\s+/).slice(0, 5).join(" ") + "…” lebih panjang dari satu halaman, jadi terbagi.";
        return el;
      }));
      skala();
      if (tuju && (tuju.offsetTop + tuju.offsetHeight < wadah.scrollTop + 80 || tuju.offsetTop > wadah.scrollTop + wadah.clientHeight - 80)) wadah.scrollTop = tuju.offsetTop - 16;
    }
    function skala() {
      var gaya = getComputedStyle(wadah), lebar = wadah.clientWidth - parseFloat(gaya.paddingLeft) - parseFloat(gaya.paddingRight);
      if (lebar > 0) wadah.style.setProperty("--skala", Math.min(1.25, lebar / (cm("--lebar") * PX_PER_CM)));
    }

    // ----- Editor -----
    var jeda = null;
    function sinkron() {
      var isi = baca(editor, false);
      simpanan.value = JSON.stringify(isi);
      editor.toggleAttribute("data-kosong", !pangkasNaskah(isi).length && isi.length < 2);
      return isi;
    }
    function letakKursor() {                        // urutan paragraf tempat kursor berada (setelah paragraf kosong di awal dibuang)
      var pilih = getSelection();
      if (!pilih.rangeCount || !editor.contains(pilih.anchorNode)) return -1;
      var r = document.createRange();
      r.setStart(editor, 0);
      r.setEnd(pilih.anchorNode, pilih.anchorOffset);
      var sebelum = baca(r.cloneContents(), false), awal = 0;
      while (awal < sebelum.length && !sebelum[awal].potongan.length) awal++;
      return sebelum.length - 1 - awal;
    }
    function segarkan() { gambar(pangkasNaskah(JSON.parse(simpanan.value || "[]")), letakKursor()); }
    function berubah() { sinkron(); clearTimeout(jeda); jeda = setTimeout(segarkan, 150); }
    function blokKursor() {
      var n = getSelection().anchorNode;
      if (!n || !editor.contains(n)) return null;
      n = n.nodeType === 1 ? n : n.parentElement;
      return n === editor ? n.firstElementChild || n : n;
    }
    function tombolAktif() {
      var blok = blokKursor();
      if (!blok) return;
      var rata = RATA_DARI[getComputedStyle(blok).textAlign] || "penuh";
      Array.prototype.forEach.call(form.querySelectorAll("[data-perintah]"), function (t) {
        t.setAttribute("aria-pressed", String(t.dataset.rata ? t.dataset.rata === rata : document.queryCommandState(t.dataset.perintah)));
      });
    }

    var awal = [];
    try { awal = JSON.parse(simpanan.value || "[]"); } catch (e) { /* isian ditolak server: mulai kosong */ }
    editor.replaceChildren.apply(editor, (awal.length ? awal : [{ rata: "penuh", potongan: [] }]).map(bangun));
    form.querySelector("[data-wadah-editor]").hidden = false;
    panel.hidden = false;
    try {
      document.execCommand("defaultParagraphSeparator", false, "p");
      document.execCommand("styleWithCSS", false, false);
    } catch (e) { /* abaikan */ }

    // Chrome menghidupkan lagi tebal/miring yang baru dimatikan setelah Enter: samakan dengan keadaan sebelum Enter
    var GAYA = ["bold", "italic", "underline"], sebelumEnter = null;
    function gayaKini() { return GAYA.map(function (k) { return document.queryCommandState(k); }); }
    function pulihkanGaya(gaya) {
      if (gaya) GAYA.forEach(function (k, i) { if (document.queryCommandState(k) !== gaya[i]) document.execCommand(k); });
    }
    editor.addEventListener("beforeinput", function (e) {
      sebelumEnter = e.inputType === "insertParagraph" ? gayaKini() : null;
    });
    editor.addEventListener("input", function () {
      pulihkanGaya(sebelumEnter);
      sebelumEnter = null;
      if (!editor.firstElementChild) {              // semua dihapus: selalu sisakan satu paragraf agar Enter membuat <p>
        var teks = editor.textContent, p = bangun({ rata: "penuh", potongan: teks ? [{ t: teks }] : [] });
        editor.replaceChildren(p);
        getSelection().collapse(p, teks ? 1 : 0);
      }
      berubah();
      tombolAktif();
    });
    editor.addEventListener("keydown", function (e) {
      if (e.key === "Tab" && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey) {
        e.preventDefault();
        document.execCommand("insertText", false, "\t");
      } else if (e.key === "Enter" && e.shiftKey && !e.isComposing) {       // satu jenis Enter saja: paragraf baru
        e.preventDefault();
        document.execCommand("insertParagraph");
      }
    });
    editor.addEventListener("drop", function (e) { if (!e.dataTransfer.types.includes("text/html")) return; e.preventDefault(); });
    editor.addEventListener("paste", function (e) {                         // dari Word/web: hanya teks, tebal/miring/garis bawah, dan rata
      var html = e.clipboardData.getData("text/html"), polos = e.clipboardData.getData("text/plain"), isi;
      if (!html && !polos) return;
      e.preventDefault();
      if (html) {
        isi = baca(new DOMParser().parseFromString(html, "text/html").body, true);
        isi.forEach(function (p) {
          var a = p.potongan[0], z = p.potongan[p.potongan.length - 1];
          if (a) { a.t = a.t.replace(/^ +/, ""); z.t = z.t.replace(/ +$/, ""); }
          p.potongan = p.potongan.filter(function (x) { return x.t; });
        });
      }
      if (!isi || !isi.length) isi = polos.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n").map(function (t) { return { rata: "penuh", potongan: t ? [{ t: t }] : [] }; });
      var kotak = document.createElement("div");
      if (isi.length === 1) isiPotongan(kotak, isi[0].potongan);
      else isi.forEach(function (p) { kotak.appendChild(bangun(p)); });
      document.execCommand("insertHTML", false, kotak.innerHTML);           // dibangun sendiri dari teks (sudah di-escape); Ctrl+Z tetap jalan
    });
    form.querySelector("[role=toolbar]").addEventListener("mousedown", function (e) { e.preventDefault(); });   // pilihan teks tidak hilang
    form.querySelector("[role=toolbar]").addEventListener("click", function (e) {
      var t = e.target.closest("[data-perintah]");
      if (!t) return;
      if (!editor.contains(getSelection().anchorNode)) editor.focus();
      var gaya = t.dataset.rata && getSelection().isCollapsed ? gayaKini() : null;       // mengubah rata tidak mengubah tebal/miring
      document.execCommand(t.dataset.perintah);
      pulihkanGaya(gaya);
      berubah();
      form.dispatchEvent(new Event("ubah-daftar"));
      tombolAktif();
    });
    document.addEventListener("selectionchange", function () { if (document.activeElement === editor) tombolAktif(); });
    ["huruf", "ukuran", "spasi", "lanjutan"].forEach(function (k) { form.elements[k].addEventListener("change", function () { hurufEditor(); segarkan(); }); });
    function hurufEditor() {
      editor.style.fontFamily = form.elements.huruf.value === "Arial" ? 'Arial, "Liberation Sans", sans-serif' : '"Times New Roman", "Liberation Serif", serif';
    }

    hurufEditor();
    sinkron();
    segarkan();
    if (window.ResizeObserver) new ResizeObserver(skala).observe(wadah);
    else window.addEventListener("resize", skala);
  })();

  /* ---------- 43. Absensi OS: form[data-absensi-os] ----------
     Hari kerja (kalender libur) & kolom Hadir dihitung langsung; server tetap menghitung ulang saat disimpan. */
  document.querySelectorAll("form[data-absensi-os]").forEach(function (form) {
    var hari = form.querySelector("[data-hari-kerja]"), libur = form.querySelectorAll("[data-libur]");
    function hitung() {
      var kerja = Array.prototype.filter.call(libur, function (k) { return !k.checked; }).length;
      hari.textContent = kerja;
      form.querySelectorAll("[data-baris-pegawai]").forEach(function (baris) {
        var absen = 0, sel = baris.querySelector("[data-hadir]"), ikut = baris.querySelector("[data-ikut]").checked;
        baris.querySelectorAll("[data-absen]").forEach(function (i) { absen += parseInt(i.value, 10) || 0; });
        sel.textContent = ikut ? kerja - absen : "–";
        sel.classList.toggle("text-bahaya-teks", ikut && absen > kerja);
      });
    }
    form.addEventListener("input", hitung);
    form.addEventListener("change", hitung);
    hitung();
  });

  /* ---------- 44. Surat Disposisi: form[data-editor-disposisi] ----------
     Pratinjau isi kolom di atas gambar formulir kosong + sisa tempat tiap kolom. Letak kolom & lebar huruf dari server
     (data-lembar = lembar.data_js()); server menghitung ulang dan menolak kolom yang tidak muat. */

  /* <disposisi-murni> Fungsi murni tanpa DOM; SAMA dengan bagi_baris()/muat() di surat_disposisi/lembar.py (dijaga uji). */
  function lebarTeks(teks, L, k, huruf, ukuran) {
    var t = L.huruf[huruf][L.kolom[k].tebal], n = 0;
    Array.from(teks).forEach(function (c) { var o = c.codePointAt(0); n += o >= 32 && o < 127 ? t[o - 32] : L.lain; });
    return n * ukuran / 2048;
  }
  function bagiBaris(teks, L, k, huruf, ukuran) {
    var hasil = [];
    function cukup(t) { return lebarTeks(t, L, k, huruf, ukuran) <= L.kolom[k].lebar; }
    if (!teks.trim()) return hasil;
    teks.trim().split(/\r\n?|\n/).forEach(function (paragraf) {
      var baris = "";
      paragraf.split(/\s+/).filter(Boolean).forEach(function (kata) {
        var coba = baris ? baris + " " + kata : kata;
        if (cukup(coba)) { baris = coba; return; }
        if (baris) hasil.push(baris);
        kata = Array.from(kata);
        while (kata.length && !cukup(kata.join(""))) {
          var n = kata.length - 1;
          while (n > 1 && !cukup(kata.slice(0, n).join(""))) n--;
          n = Math.max(kata.slice(0, n).lastIndexOf("/"), kata.slice(0, n).lastIndexOf("-")) + 1 || Math.max(n, 1);
          hasil.push(kata.slice(0, n).join(""));
          kata = kata.slice(n);
        }
        baris = kata.join("");
      });
      hasil.push(baris);
    });
    return hasil;
  }
  function barisMuat(L, k, ukuran) { return Math.floor(L.kolom[k].tinggi / (ukuran * L.baris)); }
  // Jarak (pt) dari atas area ke baris pertama: teks di tengah kotak tanpa keluar dari area aman (kolom rata kiri: 0)
  function jarakAtas(L, k, jumlah, ukuran) {
    var K = L.kolom[k], tinggi = jumlah * ukuran * L.baris;
    return K.pusat === null ? 0 : Math.max(0, Math.min(K.pusat - tinggi / 2, K.tinggi - tinggi));
  }
  // {baris, tersedia, sisa: perkiraan huruf yang masih muat, saran: ukuran huruf terbesar yang muat | null}
  function periksaKolom(teks, L, k, huruf, ukuran) {
    var baris = bagiBaris(teks, L, k, huruf, ukuran), tersedia = barisMuat(L, k, ukuran), saran = null;
    if (baris.length > tersedia) L.ukuran.forEach(function (u) {
      if (u < ukuran && bagiBaris(teks, L, k, huruf, u).length <= barisMuat(L, k, u)) saran = u;
    });
    var rata = lebarTeks("Rapat koordinasi 12/2026", L, k, huruf, ukuran) / 24;
    var akhir = baris.length ? lebarTeks(baris[baris.length - 1], L, k, huruf, ukuran) : 0;
    var ruang = (tersedia - Math.max(baris.length, 1)) * L.kolom[k].lebar * 0.9 + L.kolom[k].lebar - akhir;
    return { baris: baris, tersedia: tersedia, sisa: Math.max(0, Math.floor(ruang / rata)), saran: saran };
  }
  /* </disposisi-murni> */

  document.querySelectorAll("form[data-editor-disposisi]").forEach(function (form) {
    var L = JSON.parse(form.dataset.lembar), panel = document.querySelector("[data-pratinjau-disposisi]");
    var wadah = panel.querySelector("[data-wadah-kertas]"), ringkas = panel.querySelector("[data-ringkas-muat]");
    function gambar() {
      var huruf = form.elements.huruf.value, ukuran = Number(form.elements.ukuran.value), penuh = [];
      Object.keys(L.kolom).forEach(function (k) {
        var isian = form.elements[k], h = periksaKolom(isian.value, L, k, huruf, ukuran), lebih = h.baris.length > h.tersedia;
        var kotak = panel.querySelector('[data-kolom="' + k + '"]'), info = form.querySelector('[data-muat="' + k + '"]');
        var lama = document.getElementById("g-" + k);
        kotak.style.fontFamily = huruf === "Arial" ? 'Arial, "Liberation Sans", sans-serif' : '"Times New Roman", "Liberation Serif", serif';
        kotak.style.paddingTop = jarakAtas(L, k, h.baris.length, ukuran) + "pt";
        kotak.style.fontSize = ukuran + "pt";
        kotak.style.lineHeight = ukuran * L.baris + "pt";
        kotak.style.fontWeight = L.kolom[k].tebal ? "700" : "400";
        kotak.replaceChildren.apply(kotak, h.baris.map(function (b, i) {
          var d = document.createElement("div");
          d.textContent = b || "\u00a0";
          if (i >= h.tersedia) d.className = "lebih";
          return d;
        }));
        kotak.toggleAttribute("data-penuh", lebih);
        info.className = lebih ? "galat-field" : "petunjuk tabular-nums";
        info.textContent = lebih
          ? "Tidak muat: perlu " + h.baris.length + " baris, tersedia " + h.tersedia + ". Ringkas isinya" + (h.saran ? " atau pakai ukuran huruf " + h.saran + "." : ".")
          : h.baris.length ? "Baris " + h.baris.length + " dari " + h.tersedia + (h.sisa ? ", sisa sekitar " + h.sisa + " huruf" : ", sudah penuh") : "";
        if (lama && lama.hasAttribute("data-galat-muat")) lama.hidden = true;            // digantikan pesan langsung di atas
        if (lebih) { isian.setAttribute("aria-invalid", "true"); penuh.push(form.querySelector('label[for="f-' + k + '"]').textContent); }
        else if (!lama || lama.hidden) isian.removeAttribute("aria-invalid");
      });
      ringkas.textContent = penuh.length ? "Tidak muat: " + penuh.join(", ") : "Semua kolom muat";
      ringkas.classList.toggle("text-bahaya-teks", penuh.length > 0);
      ringkas.classList.toggle("text-redup", !penuh.length);
    }
    function skala() {                                                                    // satu lembar selalu terlihat utuh
      var kertas = wadah.querySelector(".kertas"), lebar = (wadah.clientWidth - 32) / kertas.offsetWidth;
      var tinggi = matchMedia("(min-width: 64rem)").matches ? Math.max(0.5, (window.innerHeight - 130) / kertas.offsetHeight) : 1;
      wadah.style.setProperty("--skala", Math.min(1, lebar, tinggi));
    }
    panel.hidden = false;
    form.addEventListener("input", gambar);
    form.addEventListener("change", gambar);
    gambar();
    skala();
    window.addEventListener("resize", skala);
    if (window.ResizeObserver) new ResizeObserver(skala).observe(wadah);
  });

  /* ---------- 46. Halaman Alat: kartu kategori + akses cepat ----------
     Kategori terbuka = jangkar alamat (#protokol), sehingga tautan /alat#protokol dan tombol Kembali browser berlaku.
     Animasi: kartu yang diklik digeser & diubah ukurannya dari letak lama ke letak baru (width/height/translate, tanpa
     scale agar tulisan tidak gepeng), kartu lain memudar di tempat, kartu alat masuk bergiliran dari kanan. */
  var wadahKategori = document.querySelector("[data-kategori-alat]");
  if (wadahKategori) (function () {
    var kartu = Array.prototype.slice.call(wadahKategori.querySelectorAll("[data-kartu-kategori]"));
    var panel = Array.prototype.slice.call(wadahKategori.querySelectorAll("[data-panel-kategori]"));
    var aktif = null, berjalan = [], beres = [];
    var KURVA = "cubic-bezier(.22, .8, .24, 1)", LAMA = 460;

    function hentikan() {
      berjalan.splice(0).forEach(function (a) { a.cancel(); });
      beres.splice(0).forEach(function (f) { f(); });
    }
    function animasikan(el, bingkai, opsi) {
      var a = el.animate(bingkai, Object.assign({ duration: LAMA, easing: KURVA, fill: "backwards" }, opsi));
      berjalan.push(a);
      return a;
    }
    function letak(el) {
      var w = wadahKategori.getBoundingClientRect(), r = el.getBoundingClientRect();
      return { x: r.left - w.left, y: r.top - w.top, w: r.width, h: r.height };
    }
    // Ukuran ikon & nama kategori ikut berubah perlahan, bukan melompat
    function ukuranIsi(k) {
      var i = k.querySelector(".ikon"), n = k.querySelector(".kat-nama"), gaya = getComputedStyle(n);
      return [[i, { width: i.getBoundingClientRect().width + "px", height: i.getBoundingClientRect().height + "px" }],
              [n, { fontSize: gaya.fontSize, marginTop: gaya.marginTop }]];
    }
    function kartuDari(id) { return kartu.filter(function (k) { return k.dataset.kartuKategori === id; })[0]; }
    function pasang(id) {
      aktif = id;
      wadahKategori.toggleAttribute("data-terbuka", !!id);
      kartu.forEach(function (k) {
        var ini = k.dataset.kartuKategori === id;
        k.toggleAttribute("data-aktif", ini);
        k.setAttribute("aria-expanded", ini);
      });
      panel.forEach(function (p) { p.toggleAttribute("data-aktif", p.id === id); });
    }
    // Elemen yang sudah "hilang" ditahan di letak lamanya selama memudar
    function pudarkan(el, l, geser, selesai) {
      el.style.cssText = "display:flex!important;position:absolute;margin:0;max-width:none;min-height:0;pointer-events:none;left:" +
        l.x + "px;top:" + l.y + "px;width:" + l.w + "px;height:" + l.h + "px";
      if (el.matches("[data-panel-kategori]")) el.style.setProperty("display", "block", "important");
      beres.push(function () { el.style.cssText = ""; });
      var a = animasikan(el, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: geser || "none" }],
                         { duration: 200, easing: "ease-out", fill: "both" });
      if (selesai) beres.push(selesai);
      a.onfinish = function () { el.style.cssText = ""; if (selesai) selesai(); };
    }
    // Pindah dari kategori terbuka ke kategori lain, searah urutan kartunya: ke berikutnya (arah 1) = yang lama keluar
    // ke kiri & yang baru masuk dari kanan; ke sebelumnya (arah -1) = kebalikannya.
    function geser(lama, id, arah) {
      var kLama = kartuDari(lama), pLama = document.getElementById(lama), kBaru = kartuDari(id);
      var tinggi = wadahKategori.offsetHeight, lKartu = letak(kLama), lPanel = letak(pLama), keluar = "translateX(" + -4 * arah + "rem)";
      wadahKategori.setAttribute("data-bergerak", "");
      beres.push(function () { wadahKategori.removeAttribute("data-bergerak"); });
      pasang(id);
      var tinggiBaru = wadahKategori.offsetHeight;
      kLama.setAttribute("data-aktif", "");          // tetap berbentuk kartu besar selama memudar
      pudarkan(kLama, lKartu, keluar, function () { kLama.removeAttribute("data-aktif"); });
      pudarkan(pLama, lPanel, keluar);
      animasikan(wadahKategori, [{ height: tinggi + "px" }, { height: tinggiBaru + "px" }]);
      var masuk = [{ opacity: 0, transform: "translateX(" + 4 * arah + "rem)" }, { opacity: 1, transform: "none" }];
      var akhir = animasikan(kBaru, masuk, { duration: 380, delay: 60 });
      Array.prototype.forEach.call(document.getElementById(id).querySelectorAll("li"), function (li, i) {
        akhir = animasikan(li, masuk, { duration: 380, delay: 110 + Math.min(i, 6) * 45 });
      });
      akhir.onfinish = hentikan;
    }
    function ubah(id, denganAnimasi, arah) {
      if (id === aktif) return;
      var lama = aktif;
      hentikan();
      if (!denganAnimasi || !wadahKategori.animate || matchMedia("(prefers-reduced-motion: reduce)").matches) { pasang(id); return; }
      if (id && lama) { geser(lama, id, arah || (kartu.indexOf(kartuDari(id)) > kartu.indexOf(kartuDari(lama)) ? 1 : -1)); return; }
      var tokoh = kartuDari(id || lama), tinggi = wadahKategori.offsetHeight, asal = letak(tokoh), tepi = getComputedStyle(tokoh).padding, isiLama = ukuranIsi(tokoh), hilang = [];
      if (id) kartu.forEach(function (k) { if (k !== tokoh) hilang.push([k, letak(k)]); });
      else panel.forEach(function (p) { if (p.id === lama) hilang.push([p, letak(p), "translateX(3rem)"]); });

      wadahKategori.setAttribute("data-bergerak", "");
      beres.push(function () { wadahKategori.removeAttribute("data-bergerak"); });
      pasang(id);
      var tuju = letak(tokoh), tinggiBaru = wadahKategori.offsetHeight;
      hilang.forEach(function (h) { pudarkan(h[0], h[1], h[2]); });
      tokoh.style.zIndex = "1";
      beres.push(function () { tokoh.style.zIndex = ""; });
      animasikan(wadahKategori, [{ height: tinggi + "px" }, { height: tinggiBaru + "px" }]);
      var utama = animasikan(tokoh, [
        { padding: tepi, width: asal.w + "px", height: asal.h + "px", minHeight: 0, maxWidth: "none", flex: "none",
          transform: "translate(" + (asal.x - tuju.x) + "px," + (asal.y - tuju.y) + "px)" },
        { padding: getComputedStyle(tokoh).padding, width: tuju.w + "px", height: tuju.h + "px", minHeight: 0, maxWidth: "none", flex: "none", transform: "none" }
      ]);
      ukuranIsi(tokoh).forEach(function (baru, i) { animasikan(baru[0], [isiLama[i][1], baru[1]]); });
      var akhir = utama;
      if (id) {
        animasikan(tokoh.querySelector(".kat-tutup"), [{ opacity: 0 }, { opacity: 1 }], { duration: 260, delay: 260 });
        Array.prototype.forEach.call(document.getElementById(id).querySelectorAll("li"), function (li, i) {
          akhir = animasikan(li, [{ opacity: 0, transform: "translateX(4rem)" }, { opacity: 1, transform: "none" }],
                             { duration: 380, delay: 170 + Math.min(i, 6) * 55 });
        });
      } else {
        kartu.forEach(function (k) {
          if (k !== tokoh) animasikan(k, [{ opacity: 0 }, { opacity: 1 }], { duration: 260, delay: 200, easing: "ease-out" });
        });
      }
      akhir.onfinish = hentikan;
    }
    function dariAlamat() {
      var id = decodeURIComponent(location.hash.slice(1));
      return kartuDari(id) ? id : null;
    }
    function tutup() {
      // Dibuka dari halaman ini: mundur satu langkah riwayat. Dibuka lewat tautan /alat#...: cukup hapus jangkarnya
      if (history.state && history.state.kategoriAlat) { history.back(); return; }
      history.replaceState(null, "", location.pathname + location.search);
      ubah(null, true);
    }
    kartu.forEach(function (k) {
      k.addEventListener("click", function (e) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        if (k.hasAttribute("data-aktif")) { tutup(); return; }
        history.pushState({ kategoriAlat: true }, "", "#" + k.dataset.kartuKategori);
        ubah(k.dataset.kartuKategori, true);
      });
    });
    window.addEventListener("popstate", function () { ubah(dariAlamat(), true); });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape" || !aktif || e.defaultPrevented || adaModal() || /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) return;
      kartuDari(aktif).focus({ preventScroll: true });
      tutup();
    });
    // Panah kiri/kanan: kategori terbuka -> pindah ke kategori sebelum/sesudahnya (memutar di ujung);
    // belum ada yang terbuka -> fokus berpindah antarkartu, Enter membukanya.
    document.addEventListener("keydown", function (e) {
      var arah = { ArrowRight: 1, ArrowLeft: -1 }[e.key], f = document.activeElement;
      if (!arah || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || adaModal() ||
          /^(INPUT|TEXTAREA|SELECT)$/.test(f.tagName) || f.isContentEditable) return;
      if (wadahKategori.getBoundingClientRect().bottom <= 0) return;       // sudah digulir lewat: jangan berubah diam-diam
      var kini = aktif ? kartu.indexOf(kartuDari(aktif)) : kartu.indexOf(f);
      var tuju = kartu[kini < 0 ? (arah > 0 ? 0 : kartu.length - 1) : (kini + arah + kartu.length) % kartu.length];
      e.preventDefault();
      if (!aktif) { tuju.focus(); return; }
      if (e.repeat || kartu.length < 2) return;
      var bawaFokus = wadahKategori.contains(f), id = tuju.dataset.kartuKategori;
      // Alamat diganti, bukan ditambah: Kembali tetap sekali langkah ke semua kategori
      history.replaceState(history.state, "", "#" + id);
      ubah(id, true, arah);
      if (bawaFokus) tuju.focus({ preventScroll: true });
    });
    pasang(dariAlamat());
  })();

  // ---- Akses cepat: Terakhir dipakai | Favorit; mengetik di "Cari alat" mencari di SEMUA alat ----
  var aksesCepat = document.querySelector("[data-akses-cepat]");
  if (aksesCepat) (function () {
    var daftar = aksesCepat.querySelector("[data-daftar-alat]"), kosong = aksesCepat.querySelector("[data-kosong-alat]");
    var cari = aksesCepat.querySelector("[data-cari-alat]");
    var tab = Array.prototype.slice.call(aksesCepat.querySelectorAll("[data-tab-alat]"));
    var item = Array.prototype.slice.call(daftar.children);          // urutan server: terakhir dipakai dulu
    var KUNCI = "alat-tab", pilih = "terakhir";
    try { if (localStorage.getItem(KUNCI) === "favorit") pilih = "favorit"; } catch (e) {}

    function tampilkan() {
      var kata = cari.value.trim().toLowerCase().split(/\s+/).filter(Boolean), n = 0, urut = item.slice();
      if (!kata.length && pilih === "favorit") urut.sort(function (a, b) { return (a.dataset.favorit || 0) - (b.dataset.favorit || 0); });
      urut.forEach(function (li) {
        var teks = li.dataset.alat.toLowerCase();
        var ya = kata.length ? kata.every(function (k) { return teks.indexOf(k) !== -1; }) : pilih in li.dataset;
        li.hidden = !ya;
        n += ya ? 1 : 0;
        daftar.appendChild(li);
      });
      tab.forEach(function (t) { t.setAttribute("aria-pressed", !kata.length && t.dataset.tabAlat === pilih); });
      kosong.textContent = n ? "" : kosong.dataset[kata.length ? "cari" : pilih];
    }
    tab.forEach(function (t) {
      t.addEventListener("click", function () {
        pilih = t.dataset.tabAlat;
        cari.value = "";
        try { localStorage.setItem(KUNCI, pilih); } catch (e) {}
        tampilkan();
      });
    });
    cari.addEventListener("input", tampilkan);
    tampilkan();
  })();

  /* ---------- 47. Gulir halus roda mouse: Lenis (js/lenis.min.js) ----------
     Hanya untuk gulir HALAMAN dengan roda mouse/touchpad. Area yang punya gulir sendiri (tabel lebar, Direktori, editor,
     daftar saran) dan dialog modal memakai gulir bawaan browser; begitu juga layar sentuh dan keyboard.
     "Kurangi animasi" di perangkat = otomatis mati. Saat diam tidak ada animasi yang berjalan. */
  (function () {
    if (typeof window.Lenis !== "function") return;
    var gulir = new window.Lenis({
      autoRaf: true,
      lerp: 0.14,                 // makin besar makin cepat menyusul roda (bawaan 0.1 terasa tertinggal di formulir panjang)
      allowNestedScroll: true,
      prevent: function (el) { return el.tagName === "DIALOG" && el.matches(":modal"); }
    });
    // Klik/tombol saat halaman masih meluncur: hentikan dulu, supaya lompatan ke isian, jangkar, atau PageDown tidak ditarik balik
    var hentikan = function () { if (gulir.isScrolling === "smooth") gulir.reset(); };
    document.addEventListener("pointerdown", hentikan, true);
    document.addEventListener("keydown", hentikan, true);
  })();
  /* ---------- 48. Halaman yang diambil browser lebih dulu (inti/dulu.go) ----------
     Pengambilannya tidak dicatat server. Begitu halamannya benar-benar dibuka, beri tahu server supaya "Terakhir dipakai" dan
     tab Pengaturan terakhir tetap benar. Jawaban selain 204 (halamannya terlalu lama, atau sesi sudah berakhir) = muat ulang. */
  (function () {
    var masuk = performance.getEntriesByType("navigation")[0], form = document.getElementById("form-kunjungan");
    if (!form || !masuk || masuk.deliveryType !== "navigational-prefetch") return;
    var data = new URLSearchParams(new FormData(form));
    data.set("alamat", location.pathname + location.search);
    (masuk.serverTiming || []).forEach(function (t) { if (t.name === "dulu") data.set("waktu", Math.round(t.duration)); });
    fetch(form.action, { method: "POST", body: data, keepalive: true }).then(function (j) {
      if (j.status !== 204) location.reload();
    }, function () {});
  })();

})();
