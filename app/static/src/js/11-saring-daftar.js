  /* ---------- 11. Saring daftar: <input data-saring="#wadah">, item [data-saring-teks] ----------
     Boleh digabung dengan <select data-saring-pilih="#wadah" data-saring-kunci="status">: item cocok bila
     data-saring-<kunci> (kata dipisah spasi) memuat nilai pilihan, atau sama persis (mis. jabatan). Nilai kosong =
     semua. data-saring-hitung="#id" pada isian/select = "Menampilkan N dari M". */
  var wadahSaring = [];
  Array.prototype.forEach.call(document.querySelectorAll("[data-saring], [data-saring-pilih]"), function (el) {
    var sel = el.dataset.saring || el.dataset.saringPilih;
    if (wadahSaring.indexOf(sel) === -1) wadahSaring.push(sel);
  });
  wadahSaring.forEach(function (sel) {
    var wadah = document.querySelector(sel);
    if (!wadah) return;
    var kosong = wadah.querySelector("[data-saring-kosong]");
    var isian = Array.prototype.slice.call(document.querySelectorAll('[data-saring="' + sel + '"]'));
    var pilih = Array.prototype.slice.call(document.querySelectorAll('[data-saring-pilih="' + sel + '"]'));
    var hitung = null;
    isian.concat(pilih).forEach(function (el) {
      if (!hitung && el.dataset.saringHitung) hitung = document.querySelector(el.dataset.saringHitung);
    });
    var terapkan = function () {
      var kata = isian.map(function (el) { return el.value.trim().toLowerCase(); }).join(" ").trim();
      var syarat = pilih.filter(function (el) { return el.value; });
      var tampil = 0;
      Array.prototype.forEach.call(wadah.querySelectorAll("[data-saring-teks]"), function (el) {
        var cocok = !kata || el.dataset.saringTeks.toLowerCase().indexOf(kata) !== -1;
        syarat.forEach(function (p) {
          var nilai = el.getAttribute("data-saring-" + p.dataset.saringKunci) || "";
          if (nilai !== p.value && nilai.split(" ").indexOf(p.value) === -1) cocok = false;
        });
        el.hidden = !cocok;
        el.toggleAttribute("data-tersaring", !cocok);   // dibaca pembagi halaman (bagian 34)
        tampil += cocok ? 1 : 0;
      });
      if (kosong) kosong.classList.toggle("hidden", tampil > 0 || (!kata && !syarat.length));
      if (hitung) hitung.textContent = tampil;
      wadah.dispatchEvent(new CustomEvent("tersaring", { bubbles: true }));
      document.dispatchEvent(new CustomEvent("tampilan-baris"));
    };
    isian.forEach(function (el) { el.addEventListener("input", terapkan); });
    pilih.forEach(function (el) { el.addEventListener("change", terapkan); });
    if (pilih.some(function (el) { return el.value; })) terapkan();   // pilihan bawaan dari server langsung berlaku
  });

