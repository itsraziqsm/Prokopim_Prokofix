  /* ---------- 30. Menu tarik-turun <details data-menu> ----------
     Tanpa JS tetap bisa dibuka/ditutup lewat <summary>. Dengan JS: tertutup saat klik di luar, Esc (fokus kembali
     ke summary). */
  // Didelegasikan ke document agar juga berlaku untuk menu di baris yang ditambah belakangan (mis. editor petugas)
  document.addEventListener("click", function (e) {
    Array.prototype.forEach.call(document.querySelectorAll("details[data-menu][open]"), function (m) {
      if (!m.contains(e.target)) m.open = false;
    });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var m = e.target.closest && e.target.closest("details[data-menu][open]");
    if (!m) return;
    e.preventDefault();
    m.open = false;
    m.querySelector("summary").focus();
  });

