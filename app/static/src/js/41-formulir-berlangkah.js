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

