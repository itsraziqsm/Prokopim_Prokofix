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

