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

