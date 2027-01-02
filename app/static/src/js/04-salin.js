  /* ---------- 4. Tombol salin: <button data-salin="teks yang disalin" [data-salin-pesan="Alamat disalin."]> ---------- */
  function salinCadangan(teks, wadah) {
    // Cara lama (execCommand) — dipakai bila Clipboard API tidak tersedia / ditolak. `wadah`: induk textarea
    // sementara (bawaan body; di dalam dialog modal body bersifat inert sehingga harus di dalam dialog itu).
    var area = document.createElement("textarea");
    area.value = teks; area.setAttribute("readonly", ""); area.style.position = "fixed"; area.style.opacity = "0";
    (wadah || document.body).appendChild(area); area.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    area.parentNode.removeChild(area);
    return ok;
  }
  // Salin teks ke clipboard -> Promise<boolean>. Clipboard API hanya di konteks aman (https/localhost).
  function salinTeks(teks, wadah) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(teks).then(function () { return true; },
                                                      function () { return salinCadangan(teks, wadah); });
    }
    return Promise.resolve(salinCadangan(teks, wadah));
  }
  function salin(teks, pesan) {
    salinTeks(teks).then(function (ok) {
      window.notifikasi(ok ? (pesan || "Lokasi disalin ke clipboard.") : "Gagal menyalin.", ok ? "sukses" : "galat");
    });
  }
  document.addEventListener("click", function (e) {
    var tombol = e.target.closest("[data-salin]");
    if (tombol) salin(tombol.getAttribute("data-salin"), tombol.getAttribute("data-salin-pesan"));
  });

