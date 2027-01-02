  /* ---------- 28. Buat baru: Alt+Shift+N ----------
     (Ctrl+N tidak bisa dipakai: Chrome/Edge selalu membuka jendela baru.) Di halaman alat yang punya url_baru
     (registry) langsung ke halaman "baru" alat itu; di halaman lain membuka #dialog-buat-baru untuk memilih jenis.
     Pakai e.code agar tetap jalan di macOS (Option+Shift+N menghasilkan karakter lain). Panah atas/bawah memindah
     fokus di dialog; Enter mengikuti tautan; Esc menutup. Tidak aktif bila dialog modal lain sedang terbuka. */
  var dialogBaru = document.getElementById("dialog-buat-baru");
  if (dialogBaru) {
    document.addEventListener("keydown", function (e) {
      if (!e.altKey || !e.shiftKey || e.ctrlKey || e.metaKey || e.code !== "KeyN" || e.isComposing || e.repeat) return;
      if (dialogBaru.open || adaModal(dialogBaru)) return;
      e.preventDefault();
      var tujuan = dialogBaru.dataset.urlKonteks;
      if (tujuan) { location.assign(tujuan); return; }
      dialogBaru.showModal();
      var pertama = dialogBaru.querySelector("[data-pilihan-baru] a");
      if (pertama) pertama.focus();
    });
    dialogBaru.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      var tautan = Array.prototype.slice.call(dialogBaru.querySelectorAll("[data-pilihan-baru] a"));
      if (!tautan.length) return;
      e.preventDefault();
      var i = tautan.indexOf(document.activeElement);
      i = e.key === "ArrowDown" ? (i + 1) % tautan.length : (i <= 0 ? tautan.length - 1 : i - 1);
      tautan[i].focus();
    });
  }

