  /* ---------- 19. Tampilkan/sembunyikan kata sandi: <button data-tampil-sandi="<id input>"> ----------
     Tombol dibuat makro field (ui.html) dalam keadaan hidden; baru ditampilkan di sini agar tanpa JS tidak ada
     tombol yang tidak berfungsi. Saat formulir dikirim, isian dikembalikan ke type="password". */
  document.querySelectorAll("[data-tampil-sandi]").forEach(function (tombol) {
    var isian = document.getElementById(tombol.dataset.tampilSandi);
    if (!isian) return;
    var ikonTampil = tombol.querySelector("[data-ikon-tampil]");
    var ikonSembunyi = tombol.querySelector("[data-ikon-sembunyi]");
    var labelAsli = tombol.getAttribute("aria-label");
    function atur(terlihat) {
      isian.type = terlihat ? "text" : "password";
      tombol.setAttribute("aria-pressed", terlihat ? "true" : "false");
      tombol.setAttribute("aria-label", terlihat ? labelAsli.replace(/^Tampilkan/, "Sembunyikan") : labelAsli);
      tombol.title = terlihat ? "Sembunyikan kata sandi" : "Tampilkan kata sandi";
      ikonTampil.hidden = terlihat;
      ikonSembunyi.hidden = !terlihat;
    }
    tombol.hidden = false;
    tombol.addEventListener("click", function () {
      var posisi = isian.selectionStart;
      atur(isian.type === "password");
      isian.focus();
      try { isian.setSelectionRange(posisi, posisi); } catch (e) { /* abaikan */ }
    });
    if (isian.form) isian.form.addEventListener("submit", function () { atur(false); });
  });

