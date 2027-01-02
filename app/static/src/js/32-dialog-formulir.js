  /* ---------- 32. Dialog formulir: [data-buka-dialog="#id"] membuka <dialog> sebagai modal ----------
     Tanpa JS tautannya memuat halaman yang merender dialog terbuka. <dialog open data-dialog-awal> (dibuka server:
     ?tambah=1, ?ubah=<id>, ?impor=1, atau isian ditolak) diubah jadi modal; ditutup -> ?tambah/?ubah dibuang dari alamat. */
  Array.prototype.forEach.call(document.querySelectorAll("[data-buka-dialog]"), function (pemicu) {
    var dialog = document.querySelector(pemicu.dataset.bukaDialog);
    if (!dialog || !dialog.showModal) return;
    pemicu.addEventListener("click", function (e) {
      e.preventDefault();
      if (!dialog.open) dialog.showModal();
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll("dialog[data-dialog-awal]"), function (dialog) {
    if (!dialog.showModal) return;
    dialog.close();
    dialog.showModal();
    var galat = dialog.querySelector("[aria-invalid=true]");
    if (galat) galat.focus();
    dialog.addEventListener("close", function () {
      try {
        var u = new URL(location.href);
        u.searchParams.delete("tambah");
        u.searchParams.delete("ubah");
        u.searchParams.delete("impor");
        history.replaceState(null, "", u.pathname + u.search + u.hash);
      } catch (e) {}
    }, { once: true });
  });

