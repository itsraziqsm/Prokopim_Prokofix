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
