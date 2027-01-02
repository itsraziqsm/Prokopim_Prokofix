  /* ---------- 20. Zona seret-lepas berkas umum: <div data-seret-berkas> berisi <input type=file> ----------
     Berkas yang dilepas digabung dengan pilihan sebelumnya lalu dipasang ke input (event "change" agar nama
     berkas & tombol [data-butuh-berkas] ikut diperbarui). Hanya berkas yang cocok dengan atribut accept
     yang diambil. Berbeda dari [data-zona-unggah] yang khusus foto Arsip Lembur. */
  if (window.DataTransfer) {
    Array.prototype.forEach.call(document.querySelectorAll("[data-seret-berkas]"), function (zonaBerkas) {
      var input = zonaBerkas.querySelector("input[type=file]");
      if (!input) return;
      var akhiranBoleh = (input.accept || "").split(",").map(function (a) { return a.trim().toLowerCase(); })
        .filter(function (a) { return a.charAt(0) === "."; });
      var cocok = function (f) {
        if (!akhiranBoleh.length) return true;
        var nama = f.name.toLowerCase();
        return akhiranBoleh.some(function (a) { return nama.slice(-a.length) === a; });
      };
      ["dragenter", "dragover"].forEach(function (jenis) {
        zonaBerkas.addEventListener(jenis, function (e) { e.preventDefault(); zonaBerkas.dataset.seret = ""; });
      });
      ["dragleave", "drop"].forEach(function (jenis) {
        zonaBerkas.addEventListener(jenis, function () { delete zonaBerkas.dataset.seret; });
      });
      zonaBerkas.addEventListener("drop", function (e) {
        e.preventDefault();
        if (!e.dataTransfer || !e.dataTransfer.files.length) return;
        var kumpulan = new DataTransfer();
        Array.prototype.forEach.call(input.files, function (f) { kumpulan.items.add(f); });
        var ditolak = [];
        Array.prototype.forEach.call(e.dataTransfer.files, function (f) {
          if (cocok(f)) kumpulan.items.add(f); else ditolak.push(f.name);
        });
        if (ditolak.length) window.notifikasi(ditolak.join(", ") + ": bukan berkas " + akhiranBoleh.join("/").toUpperCase().replace(/\./g, "") + ".", "galat");
        input.files = kumpulan.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });
    });
  }

