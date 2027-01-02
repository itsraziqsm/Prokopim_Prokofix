  /* ---------- 31. Urutkan tabel di browser: <select data-urut-pilih="#tabel"> ----------
     Nilai "" = urutan semula (dari server), "naik" = A–Z, "turun" = Z–A menurut tr[data-urut-nilai] (abjad, bahasa
     Indonesia, angka alami). Hanya tampilan; urutan tersimpan tetap diatur tombol Naik/Turun. */
  Array.prototype.forEach.call(document.querySelectorAll("select[data-urut-pilih]"), function (pilih) {
    var tabel = document.querySelector(pilih.dataset.urutPilih);
    var badan = tabel && tabel.tBodies[0];
    if (!badan) return;
    var semula = Array.prototype.slice.call(badan.rows);
    pilih.addEventListener("change", function () {
      var arah = pilih.value, baris = semula.slice();
      if (arah) baris.sort(function (a, b) {
        var hasil = (a.dataset.urutNilai || "").localeCompare(b.dataset.urutNilai || "", "id", { numeric: true, sensitivity: "base" });
        return arah === "turun" ? -hasil : hasil;
      });
      baris.forEach(function (b) { badan.appendChild(b); });
      tabel.dispatchEvent(new CustomEvent("terurut", { bubbles: true }));
    });
  });

