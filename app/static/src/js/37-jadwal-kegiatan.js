  /* ---------- 37. Protokol > Jadwal Kegiatan: tanggal berisi beberapa kegiatan ----------
     form[data-editor-jadwal]: [data-hari] (satu tanggal) > [data-kegiatan]. Tambah dari <template>, naik/turun, hapus
     (bertanya dulu bila sudah ada isinya; yang terakhir dikosongkan, bukan dihapus). nomori() memperbarui nomor (mulai
     dari 1 di tiap tanggal) dan isian tersembunyi jk_hari = urutan tanggal pemilik kegiatan, yang dibaca server.
     Tahun di ujung judul mengikuti tanggal selama belum diganti pengguna. Tanpa JS: isian yang ada tetap bisa dipakai. */
  var jadwal = document.querySelector("form[data-editor-jadwal]");
  if (jadwal) {
    var wadahHari = jadwal.querySelector("[data-daftar-hari]");
    var umumJadwal = jadwal.querySelector("[data-pengumuman-jadwal]");
    var judulJadwal = jadwal.querySelector("[data-judul-jadwal]");
    var tambahHari = jadwal.querySelector("[data-tambah-hari]");
    var semuaEl = function (akar, pemilih) { return Array.prototype.slice.call(akar.querySelectorAll(pemilih)); };
    var isianTerlihat = function (akar) { return semuaEl(akar, "input:not([type=hidden]), textarea"); };
    var berisi = function (akar) { return isianTerlihat(akar).some(function (el) { return el.value.trim(); }); };
    var kabari = function (teks) {
      umumJadwal.textContent = teks;
      jadwal.dispatchEvent(new Event("ubah-daftar"));
    };
    var nomoriJadwal = function () {
      var hari = semuaEl(wadahHari, "[data-hari]");
      hari.forEach(function (h, i) {
        h.setAttribute("aria-label", "Tanggal " + (i + 1));
        h.querySelector("[data-hapus-hari]").hidden = false;
        h.querySelector("[data-wadah-tambah-kegiatan]").hidden = false;
        var daftar = semuaEl(h, "[data-kegiatan]");
        daftar.forEach(function (k, j) {
          k.querySelector("[name=jk_hari]").value = i;
          k.querySelector("[data-nomor-kegiatan]").textContent = j + 1;
          k.querySelector("[data-aksi-kegiatan]").hidden = false;
          k.querySelector("[data-naik-kegiatan]").disabled = j === 0;
          k.querySelector("[data-turun-kegiatan]").disabled = j === daftar.length - 1;
          semuaEl(k, "button[aria-label]").forEach(function (b) {
            b.setAttribute("aria-label", b.getAttribute("aria-label").replace(/\d+$/, j + 1));
          });
        });
      });
      var penuh = semuaEl(wadahHari, "[data-kegiatan]").length >= +jadwal.dataset.maksKegiatan;
      semuaEl(wadahHari, "[data-tambah-kegiatan]").forEach(function (b) { b.disabled = penuh; });
      tambahHari.disabled = penuh || hari.length >= +jadwal.dataset.maksHari;
    };
    // Judul "KEGIATAN WALIKOTA 2026": tahun di ujung ikut tanggal selama masih sama dengan yang terakhir dipasang
    var tahunJadwal = function () {
      var tahun = semuaEl(wadahHari, "[name=jk_tanggal]").map(function (el) { return el.value.slice(0, 4); })
        .filter(function (t) { return /^[12]\d{3}$/.test(t); }).sort();
      if (!tahun.length) return "";
      return tahun[0] === tahun[tahun.length - 1] ? tahun[0] : tahun[0] + "-" + tahun[tahun.length - 1];
    };
    var tahunJudul = (judulJadwal.value.match(/(\d{4}(-\d{4})?)$/) || [""])[0];
    var samakanTahun = function () {
      var baru = tahunJadwal();
      if (!baru || !tahunJudul || baru === tahunJudul || !judulJadwal.value.endsWith(tahunJudul)) return;
      judulJadwal.value = judulJadwal.value.slice(0, -tahunJudul.length) + baru;
      tahunJudul = baru;
    };
    var esok = function (iso) {
      var d = new Date(iso + "T00:00:00Z");
      if (isNaN(d)) return "";
      d.setUTCDate(d.getUTCDate() + 1);
      return d.toISOString().slice(0, 10);
    };
    // Hapus satu tanggal/kegiatan; satu-satunya yang tersisa dikosongkan
    var buangJadwal = function (el, saudara, apa) {
      var lakukan = function () {
        var lain = el.nextElementSibling || el.previousElementSibling;
        if (saudara.length > 1) {
          el.remove();
        } else {
          semuaEl(el, "[data-kegiatan]").slice(1).forEach(function (k) { k.remove(); });
          isianTerlihat(el).forEach(function (i) { i.value = ""; });
          lain = el;
        }
        nomoriJadwal();
        samakanTahun();
        isianTerlihat(lain)[0].focus();
        kabari(apa + (saudara.length > 1 ? " dihapus." : " dikosongkan."));
      };
      var kegiatan = el.matches("[data-kegiatan]") ? [el] : semuaEl(el, "[data-kegiatan]");
      if (!kegiatan.some(berisi)) { lakukan(); return; }
      window.konfirmasi(apa + " ini sudah berisi. Hapus isinya?", { judul: "Hapus " + apa.toLowerCase(), tombol: "Hapus" }, lakukan);
    };
    jadwal.addEventListener("click", function (e) {
      var tombol = e.target.closest("button[type=button]");
      if (!tombol) return;
      var h = tombol.closest("[data-hari]"), k = tombol.closest("[data-kegiatan]"), baru;
      if (tombol === tambahHari) {
        var terakhir = semuaEl(wadahHari, "[name=jk_tanggal]").map(function (i) { return i.value; }).sort().pop();
        baru = document.getElementById("cetakan-hari").content.firstElementChild.cloneNode(true);
        wadahHari.appendChild(baru);
        baru.querySelector("[name=jk_tanggal]").value = terakhir ? esok(terakhir) : "";
        nomoriJadwal();
        samakanTahun();
        baru.querySelector("[name=jk_tanggal]").focus();
        kabari("Tanggal baru ditambahkan.");
      } else if (tombol.matches("[data-tambah-kegiatan]")) {
        baru = document.getElementById("cetakan-kegiatan").content.firstElementChild.cloneNode(true);
        h.querySelector("[data-daftar-kegiatan]").appendChild(baru);
        nomoriJadwal();
        baru.querySelector("[name=jk_waktu]").focus();
        kabari("Kegiatan baru ditambahkan.");
      } else if (tombol.matches("[data-hapus-kegiatan]")) {
        buangJadwal(k, semuaEl(h, "[data-kegiatan]"), "Kegiatan");
      } else if (tombol.matches("[data-hapus-hari]")) {
        buangJadwal(h, semuaEl(wadahHari, "[data-hari]"), "Tanggal");
      } else if (tombol.matches("[data-naik-kegiatan], [data-turun-kegiatan]")) {
        if (tombol.matches("[data-naik-kegiatan]")) k.parentNode.insertBefore(k, k.previousElementSibling);
        else k.parentNode.insertBefore(k.nextElementSibling, k);
        nomoriJadwal();
        // Tombol yang jadi nonaktif di ujung daftar kehilangan fokus: pindah ke pasangannya
        (tombol.disabled ? k.querySelector("[data-aksi-kegiatan] button:not(:disabled)") : tombol).focus();
        k.scrollIntoView({ block: "nearest" });
        kabari("Kegiatan dipindahkan ke nomor " + k.querySelector("[data-nomor-kegiatan]").textContent + ".");
      }
    });
    jadwal.addEventListener("change", function (e) { if (e.target.name === "jk_tanggal") samakanTahun(); });
    jadwal.querySelector("[data-wadah-tambah-hari]").hidden = false;
    nomoriJadwal();
  }

