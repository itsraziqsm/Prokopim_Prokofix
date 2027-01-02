  /* ---------- 48. Halaman yang diambil browser lebih dulu (inti/dulu.go) ----------
     Pengambilannya tidak dicatat server. Begitu halamannya benar-benar dibuka, beri tahu server supaya "Terakhir dipakai" dan
     tab Pengaturan terakhir tetap benar. Jawaban selain 204 (halamannya terlalu lama, atau sesi sudah berakhir) = muat ulang. */
  (function () {
    var masuk = performance.getEntriesByType("navigation")[0], form = document.getElementById("form-kunjungan");
    if (!form || !masuk || masuk.deliveryType !== "navigational-prefetch") return;
    var data = new URLSearchParams(new FormData(form));
    data.set("alamat", location.pathname + location.search);
    (masuk.serverTiming || []).forEach(function (t) { if (t.name === "dulu") data.set("waktu", Math.round(t.duration)); });
    fetch(form.action, { method: "POST", body: data, keepalive: true }).then(function (j) {
      if (j.status !== 204) location.reload();
    }, function () {});
  })();

