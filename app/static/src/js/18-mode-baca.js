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

