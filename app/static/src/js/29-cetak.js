  /* ---------- 29. Cetak langsung: Ctrl+P / Cmd+P ----------
     Halaman dokumen menandai formulirnya dengan data-cetak-url (kegiatan Lembur, SPT, Boarding Pass, hasil Gabungkan PDF).
     Ctrl+P mengirim isian formulir itu (POST + csrf) -> server menyimpan, MEMBUAT ULANG Word, lalu membuat PDF sementara
     (app/cetak.py) -> PDF dimuat di iframe tersembunyi dan print() dipanggil: pratinjau cetak browser berisi dokumen
     dengan tata letak Word. Gagal mencetak dari iframe -> PDF dibuka di tab baru. Halaman tanpa data-cetak-url, saklar
     mati (Pengaturan › Tampilan, localStorage["cetak-ctrl-p"] = "mati"), atau dialog modal terbuka = Ctrl+P bawaan. */
  var KUNCI_CTRL_P = "cetak-ctrl-p";
  var ctrlPAktif = function () {
    try { return localStorage.getItem(KUNCI_CTRL_P) !== "mati"; } catch (e) { return true; }
  };
  Array.prototype.forEach.call(document.querySelectorAll("[data-saklar-ctrl-p]"), function (saklar) {
    saklar.checked = ctrlPAktif();
    saklar.addEventListener("change", function () {
      try { localStorage.setItem(KUNCI_CTRL_P, saklar.checked ? "aktif" : "mati"); } catch (e) { /* abaikan */ }
      window.notifikasi(saklar.checked ? "Ctrl+P mencetak dokumen Word halaman itu." : "Ctrl+P kembali mencetak halaman web.", "info");
    });
  });
  var formCetak = document.querySelector("form[data-cetak-url]");
  if (formCetak) {
    var sedangCetak = false;
    var cetakDiIframe = function (url) {
      var lama = document.getElementById("bingkai-cetak");
      if (lama) lama.remove();
      var bingkai = document.createElement("iframe");
      bingkai.id = "bingkai-cetak";
      bingkai.title = "Dokumen untuk dicetak";
      bingkai.setAttribute("aria-hidden", "true");
      bingkai.tabIndex = -1;
      // Tetap "terlihat" bagi browser (bukan display:none) agar penampil PDF-nya dimuat
      bingkai.style.cssText = "position:fixed;right:0;bottom:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none";
      bingkai.addEventListener("load", function () {
        setTimeout(function () {
          try { bingkai.contentWindow.focus(); bingkai.contentWindow.print(); }
          catch (e) { window.open(url, "_blank"); }
        }, 400);
      });
      bingkai.src = url;
      document.body.appendChild(bingkai);
    };
    var mulaiCetak = function () {
      if (sedangCetak) return;
      sedangCetak = true;
      document.documentElement.style.cursor = "progress";
      var kode = progresTombol.token(), tombol = document.querySelector("[data-tombol-cetak]"), bilah = null;
      if (tombol && tombol.offsetWidth) {                // tombolnya sendiri menjadi bilah progres (bagian 5)
        tombol.disabled = true;
        bilah = progresTombol.mulai(tombol, "Menyiapkan cetak…");
        bilah.pantau(kode);
      } else window.notifikasi("Membuat ulang Word dan menyiapkan cetak…", "info");
      fetch(formCetak.dataset.cetakUrl, { method: "POST", body: new FormData(formCetak), credentials: "same-origin",
                                          headers: { "Accept": "application/json", "X-Progres": kode } })
        .then(function (r) { return r.json().catch(function () { return { ok: false, pesan: "Gagal menyiapkan cetak." }; }); })
        .then(function (j) {
          if (!j.ok) { window.notifikasi(j.pesan || "Gagal menyiapkan cetak.", "galat"); return; }
          if (bilah) { bilah.tuntas(bilah.kembalikan); bilah = null; }
          // Isian sudah tersimpan di server: penjaga "perubahan belum disimpan" (bagian 16) direset
          if (formCetak.hasAttribute("data-jaga-perubahan")) formCetak.dispatchEvent(new Event("tersimpan"));
          if (j.pesan) window.notifikasi(j.pesan, "sukses");
          cetakDiIframe(j.url);
        })
        .catch(function () { window.notifikasi("Gagal menyiapkan cetak. Periksa apakah aplikasi masih berjalan.", "galat"); })
        .then(function () {
          sedangCetak = false;
          document.documentElement.style.cursor = "";
          if (bilah) bilah.kembalikan();
        });
    };
    document.addEventListener("keydown", function (e) {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.code !== "KeyP" || e.isComposing) return;
      if (!ctrlPAktif() || adaModal()) return;
      e.preventDefault();
      mulaiCetak();
    });
    // Tombol "Cetak dokumen" (panel Hasil) = alur yang sama, tidak bergantung pada saklar Ctrl+P
    Array.prototype.forEach.call(document.querySelectorAll("[data-tombol-cetak]"), function (tombol) {
      tombol.hidden = false;
      tombol.addEventListener("click", mulaiCetak);
    });
  }

