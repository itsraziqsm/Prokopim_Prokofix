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

