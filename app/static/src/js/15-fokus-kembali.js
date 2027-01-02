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

