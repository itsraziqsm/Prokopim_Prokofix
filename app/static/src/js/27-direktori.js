  /* ---------- 27. Direktori di sidebar (pohon berkas gaya VS Code) ----------
     Folder = <details data-simpul data-url>. Isinya dimuat SEKALI saat pertama dibuka (GET /arsip/pohon, fragmen HTML
     dari server yang sama). Folder yang terbuka diingat di localStorage["direktori-terbuka"] agar tetap terbuka
     setelah pindah halaman; folder bulan yang sedang dibuka ditandai aria-current.
     Isi folder juga disimpan di sessionStorage (per pengguna, per tab) dan langsung ditampilkan saat pindah halaman,
     lalu diperbarui diam-diam dari server. Tanpa ini setiap halaman menunggu "Memuat…" (bolak-balik lewat tunnel,
     berurutan untuk folder bertingkat). Cache dihapus saat Keluar. */
  var AWALAN_CACHE_POHON = "pohon:";
  function hapusCachePohon() {
    try {
      for (var k = sessionStorage.length - 1; k >= 0; k--) {
        var kunci = sessionStorage.key(k);
        if (kunci && kunci.indexOf(AWALAN_CACHE_POHON) === 0) sessionStorage.removeItem(kunci);
      }
    } catch (e) {}
  }
  document.addEventListener("submit", function (e) {
    var f = e.target;
    if (f instanceof HTMLFormElement && /\/keluar$/.test(new URL(f.action, location.href).pathname)) hapusCachePohon();
  }, true);
  var wadahDirektori = document.querySelector("[data-direktori]");
  if (!wadahDirektori && document.querySelector("form[action$='/masuk']")) hapusCachePohon();   // sesi berakhir
  if (wadahDirektori) {
    var KUNCI_TERBUKA = "direktori-terbuka";
    var terbuka = [];
    try { terbuka = JSON.parse(localStorage.getItem(KUNCI_TERBUKA) || "[]"); } catch (e) { terbuka = []; }
    if (!Array.isArray(terbuka)) terbuka = [];
    function simpanTerbuka() {
      try { localStorage.setItem(KUNCI_TERBUKA, JSON.stringify(terbuka.slice(-50))); } catch (e) {}
    }
    function tandaiAktif(lingkup) {
      lingkup.querySelectorAll("a.pohon-daun").forEach(function (a) {
        // Folder bulan = halaman + ?query bulan itu; aktif hanya bila alamatnya sama persis
        if (a.origin + a.pathname + a.search === location.origin + location.pathname + location.search) {
          a.setAttribute("aria-current", "page");
        }
      });
    }
    function bukaTersimpan(lingkup) {
      lingkup.querySelectorAll("details[data-simpul]").forEach(function (d) {
        if (terbuka.indexOf(d.dataset.simpul) !== -1) d.open = true;   // memicu "toggle" -> muat
      });
    }
    var kunciPengguna = AWALAN_CACHE_POHON + (wadahDirektori.dataset.pengguna || "") + ":";
    function bacaCache(url) {
      try { return sessionStorage.getItem(kunciPengguna + url); } catch (e) { return null; }
    }
    function tulisCache(url, html) {
      try { sessionStorage.setItem(kunciPengguna + url, html); } catch (e) {}
    }
    function pasangIsi(anak, html) {
      // Fragmen berasal dari server aplikasi ini (templat Jinja, teks sudah di-escape)
      anak.innerHTML = html;
      tandaiAktif(anak);
      bukaTersimpan(anak);
    }
    function muat(d) {
      var anak = d.querySelector("[data-anak]");
      if (!anak || d.dataset.dimuat) return;
      d.dataset.dimuat = "1";
      var url = d.dataset.url;
      var tersimpan = bacaCache(url);
      if (tersimpan !== null) pasangIsi(anak, tersimpan);   // tampil seketika, diperbarui di bawah
      else anak.innerHTML = '<p class="py-1 pl-6 text-xs text-redup">Memuat…</p>';
      fetch(url, { headers: { "Accept": "text/html" }, credentials: "same-origin" })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (html) {
          tulisCache(url, html);
          if (html !== tersimpan) pasangIsi(anak, html);   // hanya bila berubah (anak terbuka dimuat dari cache)
        })
        .catch(function () {
          if (tersimpan !== null) return;   // tetap tampilkan isi tersimpan
          delete d.dataset.dimuat;
          anak.innerHTML = '<p class="py-1 pl-6 text-xs text-bahaya-teks">Gagal memuat.</p>';
        });
    }
    // "toggle" tidak menggelembung: tangkap di fase capture
    wadahDirektori.addEventListener("toggle", function (e) {
      var d = e.target;
      if (!(d instanceof HTMLDetailsElement) || !d.dataset.simpul) return;
      var i = terbuka.indexOf(d.dataset.simpul);
      if (d.open) {
        if (i === -1) { terbuka.push(d.dataset.simpul); simpanTerbuka(); }
        muat(d);
      } else if (i !== -1) {
        terbuka.splice(i, 1);
        simpanTerbuka();
      }
    }, true);
    bukaTersimpan(wadahDirektori);
  }

