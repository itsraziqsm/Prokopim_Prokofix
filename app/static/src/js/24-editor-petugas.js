  /* ---------- 24. Buat SPT: editor tabel petugas + peringatan nomor kembar ----------
     <section data-editor-petugas data-petugas="[{id, nama, nip, jabatan, uraian, tugas}]"> (petugas AKTIF dari Pengaturan)
     berisi tbody[data-daftar-petugas] dengan baris tr[data-baris-petugas] dan <template id="cetakan-petugas">.
     Kolom Nama = combobox saran Tab yang sama dengan Tokoh (pasangSaranTab, bagian 22): memilih petugas mengisi
     Jabatan & Uraian (tetap bisa diubah untuk SPT ini saja) + id tersembunyi, NIP tampil di bawah nama. Uraian =
     tugas pertama; bila petugas punya beberapa tugas tersimpan, tombol panah di kolom Uraian membuka pilihannya. Nama yang
     tidak terdaftar = baris "Sekali pakai" (tanda redup); formulir TIDAK menambah/mengubah daftar petugas.
     Tab di sel terakhir baris terakhir = tambah baris. Tempel beberapa baris teks di kolom Nama = satu baris per nama
     (dicocokkan dengan bentuk normal yang sama, yang tidak cocok menjadi sekali pakai). Nomor urut otomatis.
     Server tetap mencocokkan ulang semua baris (routes._baris_petugas). */
  /* <petugas-murni> Fungsi murni tanpa DOM; diuji tests/test_buat_spt.py lewat node. */
  function pecahNamaTempel(teks) {
    // Teks tempel -> daftar nama (baris kosong dibuang, spasi dirapikan, penomoran "1." / "1)" / "-" di depan dibuang)
    return String(teks || "").split(/\r?\n/).map(function (b) {
      return b.replace(/\t.*$/, "").replace(/^\s*(?:\d+[.)]|[-•*])\s+/, "").replace(/\s+/g, " ").trim();
    }).filter(Boolean);
  }
  /* </petugas-murni> */

  Array.prototype.forEach.call(document.querySelectorAll("[data-editor-petugas]"), function (editorPt) {
    var terdaftar;
    try { terdaftar = JSON.parse(editorPt.dataset.petugas || "[]"); } catch (e) { return; }
    var tbody = editorPt.querySelector("[data-daftar-petugas]");
    var cetakan = document.getElementById("cetakan-petugas");
    var kosong = editorPt.querySelector("[data-petugas-kosong]");
    var pengumuman = editorPt.querySelector("[data-pengumuman-petugas]");
    var wadahTambah = editorPt.querySelector("[data-tombol-tambah-wadah]");
    if (!tbody || !cetakan) return;
    var penghitung = 0;
    var form = editorPt.closest("form");
    var tandaiUbah = function () { if (form) form.dispatchEvent(new Event("ubah-daftar")); };
    var umumkan = function (t) { if (pengumuman) { pengumuman.textContent = ""; pengumuman.textContent = t; } };
    var semua = function () { return Array.prototype.slice.call(tbody.querySelectorAll("[data-baris-petugas]")); };
    var cariId = function (id) {
      for (var i = 0; i < terdaftar.length; i++) if (String(terdaftar[i].id) === String(id)) return terdaftar[i];
      return null;
    };

    var nomori = function () {
      var baris = semua();
      baris.forEach(function (tr, i) {
        var no = i + 1;
        tr.querySelector("[data-nomor-baris]").textContent = no;
        [["[data-nama-petugas]", "Nama petugas "], ["[data-jabatan-petugas]", "Jabatan petugas "],
         ["[data-uraian-petugas]", "Uraian tugas petugas "], ["[data-naik-baris]", "Naikkan petugas "],
         ["[data-turun-baris]", "Turunkan petugas "], ["[data-hapus-baris]", "Hapus petugas "]].forEach(function (p) {
          var el = tr.querySelector(p[0]);
          if (el) el.setAttribute("aria-label", p[1] + no);
        });
        tr.querySelector("[data-naik-baris]").disabled = i === 0;
        tr.querySelector("[data-turun-baris]").disabled = i === baris.length - 1;
      });
      if (kosong) kosong.hidden = baris.length > 0;
    };

    // Status baris: terdaftar (id + NIP) atau sekali pakai
    var tandaiBaris = function (tr, petugas) {
      var id = tr.querySelector("[data-id-petugas]");
      var nip = tr.querySelector("[data-nip-petugas]");
      var sekali = tr.querySelector("[data-sekali-pakai]");
      var nama = tr.querySelector("[data-nama-petugas]").value.trim();
      id.value = petugas ? petugas.id : "";
      nip.hidden = !(petugas && petugas.nip);
      nip.textContent = petugas && petugas.nip ? "NIP " + petugas.nip : "";
      sekali.hidden = !!petugas || !nama;
      pasangMenuTugas(tr, petugas);
    };
    // Menu tugas tersimpan di kolom Uraian: tampil hanya bila petugas terdaftar punya > 1 tugas.
    // Tugas pertama tetap bawaan; isian bebas diketik (hanya untuk SPT ini).
    var pasangMenuTugas = function (tr, petugas) {
      var menu = tr.querySelector("[data-menu-tugas]");
      if (!menu) return;
      var ur = tr.querySelector("[data-uraian-petugas]");
      var daftar = petugas && petugas.tugas ? petugas.tugas : [];
      var wadah = menu.querySelector("[data-daftar-tugas]");
      wadah.textContent = "";
      daftar.forEach(function (t, i) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "px-3 py-2 text-left text-sm hover:bg-permukaan-2 focus-visible:bg-permukaan-2";
        b.textContent = t;
        b.title = "Tugas " + (i + 1);
        b.addEventListener("click", function () {
          ur.value = t;
          menu.open = false;
          ur.focus();
          ur.dispatchEvent(new Event("input", { bubbles: true }));
          tandaiUbah();
        });
        wadah.appendChild(b);
      });
      var ada = daftar.length > 1;
      menu.hidden = !ada;
      if (!ada) menu.open = false;
      ur.classList.toggle("rounded-r-none", ada);
    };
    var isiDari = function (tr, petugas, timpa) {
      var jab = tr.querySelector("[data-jabatan-petugas]"), ur = tr.querySelector("[data-uraian-petugas]");
      if (timpa || !jab.value.trim()) jab.value = petugas.jabatan || "";
      if (timpa || !ur.value.trim()) ur.value = petugas.uraian || "";
      tandaiBaris(tr, petugas);
    };
    var periksaBaris = function (tr) {
      // Setelah keluar kolom Nama: cocokkan ketikan dengan daftar (bentuk normal)
      var masukan = tr.querySelector("[data-nama-petugas]");
      var cocok = tokohTerdaftar(terdaftar, masukan.value);
      if (cocok) {
        if (masukan.value !== cocok.nama) masukan.value = cocok.nama;
        isiDari(tr, cocok, false);
      } else tandaiBaris(tr, null);
    };

    var pasangBaris = function (tr) {
      penghitung += 1;
      var masukan = tr.querySelector("[data-nama-petugas]");
      var listbox = tr.querySelector("[data-saran-petugas]");
      listbox.id = "saran-petugas-" + penghitung;
      tr.querySelector("[data-aksi-baris]").hidden = false;
      var kendali = pasangSaranTab({
        isian: masukan,
        bayang: tr.querySelector("[data-bayang-petugas]"),
        bayangKetik: tr.querySelector("[data-bayang-ketik]"),
        bayangSisa: tr.querySelector("[data-bayang-sisa]"),
        listbox: listbox,
        daftar: function () { return terdaftar; },
        keterangan: function (t) { return t.jabatan || ""; },
        saatTerima: function (t) { isiDari(tr, t, true); tandaiUbah(); },
        saatInput: function () {
          var idLama = cariId(tr.querySelector("[data-id-petugas]").value);
          if (idLama && normalTokoh(idLama.nama) !== normalTokoh(masukan.value)) tandaiBaris(tr, null);
        },
        saatBlur: function () { periksaBaris(tr); }
      });
      // Tempel beberapa nama sekaligus: satu baris per nama
      masukan.addEventListener("paste", function (e) {
        var teks = e.clipboardData ? e.clipboardData.getData("text") : "";
        var nama = pecahNamaTempel(teks);
        if (nama.length < 2) return;
        e.preventDefault();
        var sekarang = tr;
        nama.forEach(function (n, i) {
          var target = i === 0 ? tr : tambahBaris(sekarang);
          target.querySelector("[data-nama-petugas]").value = n;
          periksaBaris(target);
          sekarang = target;
        });
        kendali.tutup();
        nomori();
        tandaiUbah();
        umumkan(nama.length + " petugas ditempel.");
        sekarang.querySelector("[data-nama-petugas]").focus();
      });
      // Tab di sel terakhir baris terakhir = baris baru
      tr.querySelector("[data-uraian-petugas]").addEventListener("keydown", function (e) {
        if (e.key !== "Tab" || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey || e.isComposing) return;
        var baris = semua();
        if (baris[baris.length - 1] !== tr) return;
        e.preventDefault();
        var baru = tambahBaris(tr);
        nomori();
        tandaiUbah();
        baru.querySelector("[data-nama-petugas]").focus();
      });
      tr.querySelector("[data-hapus-baris]").addEventListener("click", function () {
        var baris = semua(), i = baris.indexOf(tr);
        tr.remove();
        nomori();
        tandaiUbah();
        umumkan("Petugas " + (i + 1) + " dihapus.");
        var sisa = semua();
        var fokus = sisa[Math.min(i, sisa.length - 1)];
        if (fokus) fokus.querySelector("[data-hapus-baris]").focus();
        else editorPt.querySelector("[data-tambah-petugas]").focus();
      });
      ["naik", "turun"].forEach(function (arah) {
        tr.querySelector("[data-" + arah + "-baris]").addEventListener("click", function (e) {
          var tetangga = arah === "naik" ? tr.previousElementSibling : tr.nextElementSibling;
          if (!tetangga) return;
          if (arah === "naik") tbody.insertBefore(tr, tetangga); else tbody.insertBefore(tetangga, tr);
          nomori();
          tandaiUbah();
          var tombol = e.currentTarget.disabled ? tr.querySelector("[data-" + (arah === "naik" ? "turun" : "naik") + "-baris]") : e.currentTarget;
          tombol.focus();
          umumkan("Petugas dipindah ke nomor " + (semua().indexOf(tr) + 1) + ".");
        });
      });
      // Baris dari server: id tersimpan dipercaya (petugas nonaktif tetap terdaftar); selain itu cocokkan nama
      var idAwal = tr.querySelector("[data-id-petugas]").value;
      if (!idAwal && masukan.value.trim()) periksaBaris(tr);
      else if (idAwal) pasangMenuTugas(tr, cariId(idAwal));
    };
    var tambahBaris = function (setelah) {
      var tr = cetakan.content.firstElementChild.cloneNode(true);
      if (setelah && setelah.nextSibling) tbody.insertBefore(tr, setelah.nextSibling);
      else tbody.appendChild(tr);
      pasangBaris(tr);
      return tr;
    };

    semua().forEach(pasangBaris);
    if (wadahTambah) wadahTambah.hidden = false;
    editorPt.querySelector("[data-tambah-petugas]").addEventListener("click", function () {
      var tr = tambahBaris(null);
      nomori();
      tandaiUbah();
      tr.querySelector("[data-nama-petugas]").focus();
    });
    nomori();
  });

  // Peringatan nomor surat kembar (nama berkas sama): GET [data-cek-nomor]?nomor=&kecuali=
  Array.prototype.forEach.call(document.querySelectorAll("[data-cek-nomor]"), function (wadah) {
    var isian = wadah.querySelector("input[name=nomor]");
    var pesan = wadah.querySelector("[data-peringatan-nomor]");
    if (!isian || !pesan || !window.fetch) return;
    var jeda = null, urut = 0;
    var periksa = function () {
      var nomor = isian.value.trim(), ke = ++urut;
      if (!nomor) { pesan.hidden = true; return; }
      var url = wadah.dataset.cekNomor + "?nomor=" + encodeURIComponent(nomor) +
        (wadah.dataset.kecuali ? "&kecuali=" + encodeURIComponent(wadah.dataset.kecuali) : "");
      fetch(url, { headers: { "Accept": "application/json" }, credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (ke !== urut || !data) return;
          pesan.hidden = !data.jumlah;
          pesan.textContent = data.jumlah ? "Nomor ini sudah dipakai " + data.jumlah + " SPT lain. Nama berkasnya akan sama." : "";
        })
        .catch(function () { /* diam: peringatan saja */ });
    };
    isian.addEventListener("input", function () { clearTimeout(jeda); jeda = setTimeout(periksa, 300); });
    if (isian.value.trim() && !wadah.dataset.kecuali) periksa();
  });
