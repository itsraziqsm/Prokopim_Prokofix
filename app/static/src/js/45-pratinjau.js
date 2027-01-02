  /* ---------- 45. Buka Pratinjau: [data-tombol-pratinjau="<url>"] + data-form-pratinjau="<id form>" ----------
     Isian formulir dikirim (POST + csrf); server menyusun dokumennya sebagai PDF sementara TANPA menyimpan, lalu dijawab
     {ok, dokumen: [{label, url}]} dan dibuka di <dialog id="dialog-pratinjau"> selayar penuh. Formulir tidak berubah, jadi
     penjaga "belum disimpan" tetap berlaku. Browser yang tidak bisa menampilkan PDF di dalam halaman (ponsel) mendapat
     tombol per dokumen yang membuka tab baru: tab yang dibuka otomatis setelah menunggu server akan diblokir. */
  var dialogPratinjau = document.getElementById("dialog-pratinjau");
  if (dialogPratinjau && dialogPratinjau.showModal) (function () {
    var bingkai = dialogPratinjau.querySelector("[data-bingkai-pratinjau]");
    var pilihan = dialogPratinjau.querySelector("[data-pilih-pratinjau]");
    var tabBaru = dialogPratinjau.querySelector("[data-pratinjau-tab]");
    // iOS mengaku bisa menampilkan PDF, tetapi di dalam halaman hanya halaman pertamanya yang tampil
    var iOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1);
    var bisaPdf = navigator.pdfViewerEnabled !== false && !iOS;

    function tampilkan(d) {
      // iframe BARU untuk tiap dokumen: mengganti src menambah riwayat, sehingga tombol Kembali tidak langsung keluar halaman
      var i = document.createElement("iframe");
      i.title = d.label;
      i.src = d.url;
      bingkai.replaceChildren(i);
      tabBaru.href = d.url;
      Array.prototype.forEach.call(pilihan.children, function (t) {
        var ini = t._dokumen === d;
        t.setAttribute("aria-pressed", ini);
        t.classList.toggle("bg-aksen-lembut", ini);
      });
    }
    function buka(dokumen) {
      pilihan.textContent = "";
      tabBaru.hidden = !bisaPdf;
      if (bisaPdf) {
        if (dokumen.length > 1) dokumen.forEach(function (d) {
          var t = document.createElement("button");
          t.type = "button";
          t.className = "tombol tombol-teks";
          t.textContent = d.label;
          t._dokumen = d;
          t.addEventListener("click", function () { tampilkan(d); });
          pilihan.appendChild(t);
        });
        tampilkan(dokumen[0]);
      } else {
        var daftar = document.createElement("div");
        daftar.className = "mx-auto grid max-w-md gap-3 p-6";
        dokumen.forEach(function (d) {
          var a = document.createElement("a");
          a.href = d.url;
          a.target = "_blank";
          a.rel = "noopener";
          a.className = "tombol tombol-primer w-full";
          a.textContent = "Buka " + d.label;
          daftar.appendChild(a);
        });
        bingkai.replaceChildren(daftar);
      }
      dialogPratinjau.showModal();
    }
    dialogPratinjau.addEventListener("close", function () { bingkai.textContent = ""; });

    Array.prototype.forEach.call(document.querySelectorAll("[data-tombol-pratinjau]"), function (tombol) {
      var form = document.getElementById(tombol.dataset.formPratinjau);
      if (!form) return;
      tombol.hidden = false;
      tombol.addEventListener("click", function () {
        var kode = progresTombol.token(), badan = new FormData(form);
        var bilah = progresTombol.mulai(tombol, "Menyusun…");
        tombol.disabled = true;
        bilah.pantau(kode);
        fetch(tombol.dataset.tombolPratinjau, { method: "POST", body: badan, credentials: "same-origin",
                                                headers: { "Accept": "application/json", "X-Progres": kode } })
          .then(function (r) { return r.json().catch(function () { return {}; }); })
          .then(function (j) {
            if (j.ok) { bilah.tuntas(function () {
              bilah.kembalikan();
              tombol.focus();                  // fokusnya hilang saat tombol dinonaktifkan; dialog mengembalikannya ke sini
              buka(j.dokumen);
            }); return; }
            bilah.kembalikan();
            window.notifikasi(j.pesan || "Pratinjau gagal dibuat. Muat ulang halaman lalu coba lagi.", "galat");
          })
          .catch(function () {
            bilah.kembalikan();
            window.notifikasi("Pratinjau gagal dibuat. Periksa apakah aplikasi masih berjalan.", "galat");
          });
      });
    });
  })();

