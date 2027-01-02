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

