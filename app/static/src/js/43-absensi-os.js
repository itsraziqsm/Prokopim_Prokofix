  /* ---------- 43. Absensi OS: form[data-absensi-os] ----------
     Hari kerja (kalender libur) & kolom Hadir dihitung langsung; server tetap menghitung ulang saat disimpan. */
  document.querySelectorAll("form[data-absensi-os]").forEach(function (form) {
    var hari = form.querySelector("[data-hari-kerja]"), libur = form.querySelectorAll("[data-libur]");
    function hitung() {
      var kerja = Array.prototype.filter.call(libur, function (k) { return !k.checked; }).length;
      hari.textContent = kerja;
      form.querySelectorAll("[data-baris-pegawai]").forEach(function (baris) {
        var absen = 0, sel = baris.querySelector("[data-hadir]"), ikut = baris.querySelector("[data-ikut]").checked;
        baris.querySelectorAll("[data-absen]").forEach(function (i) { absen += parseInt(i.value, 10) || 0; });
        sel.textContent = ikut ? kerja - absen : "–";
        sel.classList.toggle("text-bahaya-teks", ikut && absen > kerja);
      });
    }
    form.addEventListener("input", hitung);
    form.addEventListener("change", hitung);
    hitung();
  });

