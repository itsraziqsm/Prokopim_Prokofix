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

