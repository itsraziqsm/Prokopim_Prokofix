  /* ---------- 7. Nama berkas terpilih (input file bergaya tombol) ----------
     Satu berkas: namanya; beberapa (input multiple): "3 berkas: a.pdf, b.pdf, c.pdf".
     Tombol [data-butuh-berkas="<id input>"] aktif hanya bila input itu berisi berkas. */
  Array.prototype.forEach.call(document.querySelectorAll("[data-pilih-berkas]"), function (input) {
    var nama = input.parentNode.querySelector("[data-nama-berkas]");
    var awal = nama ? nama.textContent : "";
    var tombolButuh = input.id ? document.querySelectorAll('[data-butuh-berkas="' + input.id + '"]') : [];
    var perbarui = function () {
      var berkas = Array.prototype.map.call(input.files, function (f) { return f.name; });
      if (nama) nama.textContent = !berkas.length ? awal
        : berkas.length === 1 ? berkas[0] : berkas.length + " berkas: " + berkas.join(", ");
      Array.prototype.forEach.call(tombolButuh, function (t) { t.disabled = !berkas.length; });
    };
    input.addEventListener("change", perbarui);
    perbarui();
  });

