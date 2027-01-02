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

