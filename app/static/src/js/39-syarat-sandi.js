  /* ---------- 39. Checklist anjuran kata sandi: <ul class="syarat-sandi" data-syarat-sandi="#input"> ----------
     Menilai langsung saat mengetik (titik abu-abu -> hijau). ANJURAN saja: tidak menonaktifkan tombol. */
  document.querySelectorAll("ul.syarat-sandi[data-syarat-sandi]").forEach(function (ul) {
    var input = document.querySelector(ul.getAttribute("data-syarat-sandi"));
    if (!input) return;
    var uji = {
      min: function (v) { return v.length >= 12; },
      besar: function (v) { return /[A-Z]/.test(v); },
      kecil: function (v) { return /[a-z]/.test(v); },
      angka: function (v) { return /[0-9]/.test(v); },
      simbol: function (v) { return /[^A-Za-z0-9]/.test(v); },
    };
    var nilai = function () {
      var v = input.value;
      ul.querySelectorAll("li[data-syarat]").forEach(function (li) {
        var f = uji[li.getAttribute("data-syarat")];
        li.setAttribute("data-ok", f && f(v) ? "1" : "0");
      });
    };
    input.addEventListener("input", nilai);
    nilai();
  });

