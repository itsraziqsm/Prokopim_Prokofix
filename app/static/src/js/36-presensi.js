  /* ---------- 36. Presensi mandiri: form[data-presensi] ----------
     Tanggal tiap foto dipilih di #dialog-pasangan, dibuka tombol [data-pilih-pasangan]; nilainya di isian tersembunyi
     [data-pasangan-foto]. Modal HANYA memuat presensi yang dicentang di kalender (input[data-hari], tanpa menyimpan dulu)
     dan belum dipakai foto mana pun. Tanggal yang dilepas dari kalender -> fotonya kembali "Pilih tanggal". */
  var presensi = document.querySelector("form[data-presensi]");
  if (presensi) {
    var hariSemua = Array.prototype.slice.call(presensi.querySelectorAll("input[data-hari]"));
    var fotoSemua = Array.prototype.slice.call(presensi.querySelectorAll("input[data-pasangan-foto]"));
    var jumlahHari = presensi.querySelector("[data-jumlah-hari]");
    var tanpaFoto = presensi.querySelector("[data-tanpa-foto]");
    var kotakSelisih = presensi.querySelector("[data-selisih-foto]");
    var isianFotoBaru = presensi.querySelector("input[type=file][name=foto]");
    var hariDicentang = function () { return hariSemua.filter(function (el) { return el.checked; }); };
    var hariTanpaFoto = function () {
      var berfoto = fotoSemua.map(function (f) { return f.value; });
      return hariDicentang().filter(function (el) { return berfoto.indexOf(el.value) === -1; });
    };
    var perbaruiPresensi = function () {
      var aktif = hariDicentang();
      fotoSemua.forEach(function (isian) {
        var hari = aktif.filter(function (el) { return el.value === isian.value; })[0];
        if (!hari) isian.value = "";
        var tombol = isian.parentNode.querySelector("[data-pilih-pasangan]");
        tombol.textContent = hari ? hari.dataset.label : "Pilih tanggal";
        tombol.setAttribute("aria-label", tombol.dataset.awalanLabel + (hari ? hari.dataset.label : "belum dipilih"));
      });
      var sisa = hariTanpaFoto();
      // Jumlah foto harus sama dengan jumlah presensi (peringatan saja; kalimat = layanan.teks_selisih)
      var banyakFoto = fotoSemua.length + (isianFotoBaru ? isianFotoBaru.files.length : 0), selisih = banyakFoto - aktif.length;
      if (jumlahHari) {
        jumlahHari.textContent = (aktif.length ? aktif.length + " presensi" : "Belum ada tanggal dicentang") + " · " + banyakFoto + " foto";
      }
      if (kotakSelisih) {
        kotakSelisih.hidden = !selisih;
        if (selisih) {
          kotakSelisih.querySelector("[data-teks-selisih]").textContent = banyakFoto + " foto untuk " + aktif.length + " presensi, " +
            (selisih > 0 ? "lebih " : "kurang ") + Math.abs(selisih);
        }
      }
      if (tanpaFoto) {
        tanpaFoto.hidden = !sisa.length;
        tanpaFoto.textContent = "Tanpa foto: " + sisa.map(function (el) { return el.dataset.label; }).join(", ");
      }
    };
    presensi.addEventListener("change", function (e) {
      if (e.target.matches("[data-hari], [data-pasangan-foto]")) perbaruiPresensi();
    });
    presensi.addEventListener("berkas-berubah", perbaruiPresensi);
    perbaruiPresensi();

    var dialogPasangan = document.getElementById("dialog-pasangan");
    if (dialogPasangan && dialogPasangan.showModal) {
      var isianPasangan = null;      // isian tersembunyi milik foto yang sedang diatur
      var daftarPasangan = dialogPasangan.querySelector("[data-daftar-pasangan]");
      var cetakanPasangan = dialogPasangan.querySelector("[data-cetakan-pasangan]");
      var kosongPasangan = dialogPasangan.querySelector("[data-pasangan-kosong]");
      var pasangTanggal = function (nilai) {
        isianPasangan.value = nilai;
        isianPasangan.dispatchEvent(new Event("change", { bubbles: true }));   // juga menandai "belum disimpan"
        dialogPasangan.close();
      };
      var isiDialogPasangan = function () {
        var sisa = hariTanpaFoto(), baris = {};
        daftarPasangan.textContent = "";
        sisa.forEach(function (el) {                                            // satu baris per tanggal: Masuk dan/atau Pulang
          var kunci = el.dataset.tanggal, tombol;
          if (!baris[kunci]) {
            var li = cetakanPasangan.content.firstElementChild.cloneNode(true);
            li.querySelector("[data-nama-tanggal]").textContent = kunci;
            baris[kunci] = li.querySelector("[data-wadah-sesi]");
            tombol = baris[kunci].firstElementChild;
            daftarPasangan.appendChild(li);
          } else {
            tombol = baris[kunci].appendChild(baris[kunci].firstElementChild.cloneNode(true));
          }
          tombol.textContent = el.dataset.sesi;
          tombol.setAttribute("aria-label", kunci + ", " + el.dataset.sesi);
          tombol.dataset.nilai = el.value;
        });
        kosongPasangan.hidden = !!sisa.length;
        kosongPasangan.textContent = hariDicentang().length
          ? "Semua tanggal yang dicentang sudah punya foto." : "Centang dulu tanggalnya di kalender.";
        dialogPasangan.querySelector("[data-lepas-pasangan]").hidden = !isianPasangan.value;
      };
      presensi.addEventListener("click", function (e) {
        var pemicu = e.target.closest("[data-pilih-pasangan]");
        if (!pemicu) return;
        isianPasangan = pemicu.parentNode.querySelector("[data-pasangan-foto]");
        var foto = pemicu.closest("li").querySelector("img"), pratinjau = dialogPasangan.querySelector("[data-pratinjau-pasangan]");
        pratinjau.src = foto.src;
        pratinjau.alt = foto.alt;
        isiDialogPasangan();
        dialogPasangan.showModal();
        daftarPasangan.parentNode.scrollTop = 0;
      });
      dialogPasangan.addEventListener("click", function (e) {
        var pilihan = e.target.closest("[data-nilai]");
        if (pilihan) pasangTanggal(pilihan.dataset.nilai);
        else if (e.target.closest("[data-lepas-pasangan]")) pasangTanggal("");
        else if (e.target === dialogPasangan || e.target.closest("[data-tutup-pasangan]")) dialogPasangan.close();
      });
    }
  }

