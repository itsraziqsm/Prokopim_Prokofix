  /* ---------- 35. Penandatangan dari daftar petugas: select[data-isi-dari-petugas="<akhiran>"] ----------
     Memilih petugas langsung mengisi Nama, NIP, Pangkat, dan Jabatan formulir yang sama (kolom bernama
     <kolom><akhiran>; isian yang sudah diketik ditimpa karena pengguna memilih dengan sengaja). Name select dilepas
     agar server tidak mengisi ulang kolom yang sengaja dikosongkan setelahnya (tanpa JS server yang mengisi). */
  Array.prototype.forEach.call(document.querySelectorAll("select[data-isi-dari-petugas]"), function (pilih) {
    var akhiran = pilih.dataset.isiDariPetugas;
    var form = pilih.form;
    if (!form) return;
    pilih.removeAttribute("name");
    pilih.addEventListener("change", function () {
      var opsi = pilih.options[pilih.selectedIndex];
      if (!opsi || !opsi.value) return;
      ["nama", "nip", "pangkat", "jabatan"].forEach(function (kolom) {
        var isian = form.elements[kolom + akhiran];
        if (!isian) return;
        isian.value = opsi.getAttribute("data-" + kolom) || "";
        isian.dispatchEvent(new Event("input", { bubbles: true }));
      });
    });
  });

