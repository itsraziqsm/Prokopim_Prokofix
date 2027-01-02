  /* ---------- 33. Daftar tugas petugas: [data-daftar-tugas-petugas] ----------
     Satu isian per tugas. "Tambah tugas" menyalin <template data-cetakan-tugas> lalu memfokuskan isian baru (maks.
     data-maks); tombol hapus per baris (baris satu-satunya dikosongkan, bukan dihapus). Nomor & aria-label diperbarui. */
  Array.prototype.forEach.call(document.querySelectorAll("[data-daftar-tugas-petugas]"), function (kotak) {
    var wadah = kotak.querySelector("[data-wadah-tugas]");
    var cetakan = kotak.querySelector("template[data-cetakan-tugas]");
    var tambah = kotak.querySelector("[data-tambah-tugas]");
    var maks = parseInt(kotak.dataset.maks, 10) || 10;
    if (!wadah || !cetakan || !tambah) return;
    var baris = function () { return Array.prototype.slice.call(wadah.querySelectorAll("[data-baris-tugas]")); };
    var perbarui = function () {
      baris().forEach(function (li, i) {
        li.querySelector("[data-nomor-tugas]").textContent = (i + 1) + ".";
        li.querySelector("[data-isian-tugas]").setAttribute("aria-label", "Tugas " + (i + 1));
        var hapus = li.querySelector("[data-hapus-tugas]");
        hapus.hidden = false;
        hapus.setAttribute("aria-label", "Hapus tugas " + (i + 1));
      });
      tambah.disabled = baris().length >= maks;
    };
    var pasang = function (li) {
      li.querySelector("[data-hapus-tugas]").addEventListener("click", function () {
        var semua = baris(), i = semua.indexOf(li);
        if (semua.length === 1) {
          var isian = li.querySelector("[data-isian-tugas]");
          isian.value = "";
          isian.focus();
        } else {
          li.remove();
          var sisa = baris();
          sisa[Math.min(i, sisa.length - 1)].querySelector("[data-isian-tugas]").focus();
        }
        perbarui();
      });
    };
    baris().forEach(pasang);
    tambah.hidden = false;
    tambah.addEventListener("click", function () {
      if (baris().length >= maks) return;
      var li = cetakan.content.firstElementChild.cloneNode(true);
      li.querySelector("[data-isian-tugas]").removeAttribute("placeholder");
      wadah.appendChild(li);
      pasang(li);
      perbarui();
      li.querySelector("[data-isian-tugas]").focus();
    });
    // Enter di isian tugas = tambah tugas berikutnya (bukan mengirim formulir)
    wadah.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" || e.isComposing || !e.target.matches("[data-isian-tugas]")) return;
      e.preventDefault();
      var semua = baris();
      if (semua[semua.length - 1].contains(e.target) && e.target.value.trim() && !tambah.disabled) tambah.click();
      else {
        var i = semua.findIndex(function (li) { return li.contains(e.target); });
        if (semua[i + 1]) semua[i + 1].querySelector("[data-isian-tugas]").focus();
      }
    });
    perbarui();
  });

