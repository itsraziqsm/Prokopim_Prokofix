  /* ---------- 9. Konfirmasi sebelum tindakan yang tidak bisa dibatalkan ----------
     <form data-konfirmasi="Hapus {n} riwayat?" data-konfirmasi-judul="Hapus riwayat" data-konfirmasi-tombol="Hapus">
     {n} diganti jumlah [data-pilih-item] yang dicentang di dalam form. Dialog memakai <dialog> bawaan browser:
     fokus terkunci di dalam dialog, Esc = batal. */
  var dialog = document.getElementById("dialog-konfirmasi");
  var formMenunggu = null, tombolPengirim = null, lanjutMenunggu = null, fokusSemula = null;
  function bukaKonfirmasi(judul, pesan, tombol) {
    document.getElementById("dk-judul").textContent = judul || "Konfirmasi";
    document.getElementById("dk-pesan").textContent = pesan;
    document.getElementById("dk-ya").textContent = tombol || "Ya";
    dialog.returnValue = "";
    dialog.showModal();
  }
  // Dari JS: window.konfirmasi("Pesan", { judul: "...", tombol: "Hapus" }, function () { ...bila Ya... })
  window.konfirmasi = function (pesan, opsi, lanjut) {
    if (!dialog || !dialog.showModal) { lanjut(); return; }
    opsi = opsi || {};
    lanjutMenunggu = lanjut;
    fokusSemula = document.activeElement;
    bukaKonfirmasi(opsi.judul, pesan, opsi.tombol);
  };
  if (dialog && dialog.showModal) {
    document.addEventListener("submit", function (e) {
      var form = e.target;
      // Atribut boleh di tombol pengirim (mis. tombol Hapus di dalam form besar) atau di form
      var sumber = e.submitter && e.submitter.dataset.konfirmasi ? e.submitter : form;
      if (!sumber.dataset || !sumber.dataset.konfirmasi) return;
      if (form.dataset.dikonfirmasi === "1") { delete form.dataset.dikonfirmasi; return; }
      e.preventDefault();
      var n = form.querySelectorAll("[data-pilih-item]:checked").length;
      formMenunggu = form;
      tombolPengirim = e.submitter || null;
      bukaKonfirmasi(sumber.dataset.konfirmasiJudul, sumber.dataset.konfirmasi.replace("{n}", n), sumber.dataset.konfirmasiTombol);
    }, true);   // fase capture: berjalan sebelum handler lain
    dialog.addEventListener("close", function () {
      var ya = dialog.returnValue === "ya";
      if (ya && formMenunggu) {
        formMenunggu.dataset.dikonfirmasi = "1";
        if (formMenunggu.requestSubmit) formMenunggu.requestSubmit(tombolPengirim || undefined);
        else formMenunggu.submit();
      } else if (ya && lanjutMenunggu) {
        lanjutMenunggu();
      } else if (tombolPengirim || fokusSemula) {
        (tombolPengirim || fokusSemula).focus();
      }
      formMenunggu = null;
      tombolPengirim = null;
      lanjutMenunggu = null;
      fokusSemula = null;
    });
  }

