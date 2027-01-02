  /* ---------- 26. Protokol > Penggantian Boarding Pass: tabel penerbangan ----------
     [data-editor-penerbangan]: tombol "Tambah baris" (baris baru dari <template id="cetakan-penerbangan">) dan Hapus
     per baris, nomor urut otomatis. Tanpa JS: baris yang ada tetap bisa diisi (tombol tersembunyi). Baris terakhir tidak
     dihapus, melainkan dikosongkan. Perubahan memicu "ubah-daftar" untuk penjaga data-jaga-perubahan. */
  var editorTerbang = document.querySelector("[data-editor-penerbangan]");
  if (editorTerbang) {
    var badanTerbang = editorTerbang.querySelector("[data-daftar-penerbangan]");
    var cetakanTerbang = document.getElementById("cetakan-penerbangan");
    var umumTerbang = editorTerbang.querySelector("[data-pengumuman-penerbangan]");
    var formTerbang = editorTerbang.closest("form");
    var nomoriTerbang = function () {
      Array.prototype.forEach.call(badanTerbang.querySelectorAll("[data-baris-penerbangan]"), function (tr, i) {
        var no = i + 1;
        tr.querySelector("[data-nomor-baris]").textContent = no;
        Array.prototype.forEach.call(tr.querySelectorAll("[aria-label]"), function (el) {
          el.setAttribute("aria-label", el.getAttribute("aria-label").replace(/\d+$/, no));
        });
      });
    };
    var pasangBaris = function (tr) {
      var tombol = tr.querySelector("[data-hapus-penerbangan]");
      tombol.hidden = false;
      tombol.addEventListener("click", function () {
        var semua = badanTerbang.querySelectorAll("[data-baris-penerbangan]");
        if (semua.length > 1) {
          var ganti = tr.nextElementSibling || tr.previousElementSibling;
          tr.remove();
          nomoriTerbang();
          (ganti.querySelector("[data-hapus-penerbangan]") || ganti.querySelector("input")).focus();
          umumTerbang.textContent = "Baris dihapus.";
        } else {
          Array.prototype.forEach.call(tr.querySelectorAll("input"), function (el) { el.value = ""; });
          tr.querySelector("input").focus();
          umumTerbang.textContent = "Baris dikosongkan.";
        }
        if (formTerbang) formTerbang.dispatchEvent(new Event("ubah-daftar"));
      });
    };
    Array.prototype.forEach.call(badanTerbang.querySelectorAll("[data-baris-penerbangan]"), pasangBaris);
    editorTerbang.querySelector("[data-tambah-wadah]").hidden = false;
    editorTerbang.querySelector("[data-tambah-penerbangan]").addEventListener("click", function () {
      var tr = cetakanTerbang.content.firstElementChild.cloneNode(true);
      badanTerbang.appendChild(tr);
      pasangBaris(tr);
      nomoriTerbang();
      tr.querySelector("input").focus();
      umumTerbang.textContent = "Baris baru ditambahkan.";
      if (formTerbang) formTerbang.dispatchEvent(new Event("ubah-daftar"));
    });
  }
