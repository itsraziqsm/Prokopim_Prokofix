  /* ---------- 12. Panel kelengkapan: perbarui centang/silang langsung dari isian formulir ----------
     <li data-kelengkapan data-cek="isi:ID_ELEMEN | pilih:NAMA_RADIO | nilai:NAMA_RADIO=NILAI">.
     Butir tanpa data-cek (foto, Word) hanya mengikuti data yang sudah tersimpan. */
  var butirCek = document.querySelectorAll("[data-kelengkapan][data-cek]");
  if (butirCek.length) {
    var hitungParagraf = function (teks) {
      return teks.replace(/[\u200b-\u200d\u2060\ufeff]/g, "").split(/\r?\n|\r/)
        .filter(function (b) { return b.replace(/\s/g, "") !== ""; }).length;
    };
    var nilaiRadio = function (nama) {
      var el = document.querySelector('input[name="' + nama + '"]:checked');
      return el ? el.value : "";
    };
    var periksaButir = function (li) {
      var aturan = li.dataset.cek, jenis = aturan.split(":")[0], isi = aturan.slice(jenis.length + 1);
      var lengkap = false, detail = null;
      if (jenis === "isi") {
        var el = document.getElementById(isi);
        if (!el) return;
        if (li.dataset.kelengkapan === "isi") {
          var n = hitungParagraf(el.value);
          lengkap = n > 0;
          detail = n ? n + " paragraf" : "";
        } else if (li.dataset.kelengkapan === "tautan") {
          // Sama dengan teks.rapikan_tautan di server: hanya http/https, tanpa duplikat, maks. 20
          var unik = {};
          el.value.split(/\r?\n|\r/).forEach(function (b) {
            b = b.trim();
            if (/^https?:\/\/[^\s\/?#]+\S*$/i.test(b)) unik[b] = true;
          });
          var jumlahTautan = Math.min(Object.keys(unik).length, 20);
          lengkap = jumlahTautan > 0;
          detail = jumlahTautan ? jumlahTautan + " tautan" : "";
        } else {
          lengkap = el.value.trim() !== "";
        }
      } else if (jenis === "pilih") {
        lengkap = nilaiRadio(isi) !== "";
      } else if (jenis === "nilai") {
        var bagian = isi.split("=");
        lengkap = nilaiRadio(bagian[0]) === bagian[1];
      }
      li.dataset.lengkap = lengkap ? "1" : "0";
      li.querySelector("[data-tanda-lengkap]").hidden = !lengkap;
      li.querySelector("[data-tanda-belum]").hidden = lengkap;
      li.querySelector("[data-teks-status]").textContent = lengkap ? ": lengkap"
        : (li.hasAttribute("data-wajib") ? ": belum" : ": belum diisi (opsional)");
      var elDetail = li.querySelector("[data-detail]");
      if (detail !== null && elDetail) { elDetail.textContent = detail; elDetail.hidden = !detail; }
    };
    var perbaruiPanel = function () {
      Array.prototype.forEach.call(butirCek, periksaButir);
      var penghitung = document.querySelector("[data-jumlah-wajib-lengkap]");
      var wajibLengkap = document.querySelectorAll('[data-kelengkapan][data-wajib][data-lengkap="1"]').length;
      var semuaWajib = document.querySelectorAll("[data-kelengkapan][data-wajib]").length;
      if (penghitung) penghitung.textContent = wajibLengkap;
      // Tombol "Buat Word" hanya aktif bila semua butir wajib lengkap (server tetap memeriksa ulang)
      var kurang = wajibLengkap < semuaWajib;
      Array.prototype.forEach.call(document.querySelectorAll("[data-butuh-wajib]"), function (t) { t.disabled = kurang; });
      var syarat = document.querySelector("[data-syarat-word]");
      if (syarat) syarat.hidden = !kurang;
    };
    document.addEventListener("input", perbaruiPanel);
    document.addEventListener("change", perbaruiPanel);
  }

