  /* ---------- 46. Halaman Alat: kartu kategori + akses cepat ----------
     Kategori terbuka = jangkar alamat (#protokol), sehingga tautan /alat#protokol dan tombol Kembali browser berlaku.
     Animasi: kartu yang diklik digeser & diubah ukurannya dari letak lama ke letak baru (width/height/translate, tanpa
     scale agar tulisan tidak gepeng), kartu lain memudar di tempat, kartu alat masuk bergiliran dari kanan. */
  var wadahKategori = document.querySelector("[data-kategori-alat]");
  if (wadahKategori) (function () {
    var kartu = Array.prototype.slice.call(wadahKategori.querySelectorAll("[data-kartu-kategori]"));
    var panel = Array.prototype.slice.call(wadahKategori.querySelectorAll("[data-panel-kategori]"));
    var aktif = null, berjalan = [], beres = [];
    var KURVA = "cubic-bezier(.22, .8, .24, 1)", LAMA = 460;

    function hentikan() {
      berjalan.splice(0).forEach(function (a) { a.cancel(); });
      beres.splice(0).forEach(function (f) { f(); });
    }
    function animasikan(el, bingkai, opsi) {
      var a = el.animate(bingkai, Object.assign({ duration: LAMA, easing: KURVA, fill: "backwards" }, opsi));
      berjalan.push(a);
      return a;
    }
    function letak(el) {
      var w = wadahKategori.getBoundingClientRect(), r = el.getBoundingClientRect();
      return { x: r.left - w.left, y: r.top - w.top, w: r.width, h: r.height };
    }
    // Ukuran ikon & nama kategori ikut berubah perlahan, bukan melompat
    function ukuranIsi(k) {
      var i = k.querySelector(".ikon"), n = k.querySelector(".kat-nama"), gaya = getComputedStyle(n);
      return [[i, { width: i.getBoundingClientRect().width + "px", height: i.getBoundingClientRect().height + "px" }],
              [n, { fontSize: gaya.fontSize, marginTop: gaya.marginTop }]];
    }
    function kartuDari(id) { return kartu.filter(function (k) { return k.dataset.kartuKategori === id; })[0]; }
    function pasang(id) {
      aktif = id;
      wadahKategori.toggleAttribute("data-terbuka", !!id);
      kartu.forEach(function (k) {
        var ini = k.dataset.kartuKategori === id;
        k.toggleAttribute("data-aktif", ini);
        k.setAttribute("aria-expanded", ini);
      });
      panel.forEach(function (p) { p.toggleAttribute("data-aktif", p.id === id); });
    }
    // Elemen yang sudah "hilang" ditahan di letak lamanya selama memudar
    function pudarkan(el, l, geser, selesai) {
      el.style.cssText = "display:flex!important;position:absolute;margin:0;max-width:none;min-height:0;pointer-events:none;left:" +
        l.x + "px;top:" + l.y + "px;width:" + l.w + "px;height:" + l.h + "px";
      if (el.matches("[data-panel-kategori]")) el.style.setProperty("display", "block", "important");
      beres.push(function () { el.style.cssText = ""; });
      var a = animasikan(el, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: geser || "none" }],
                         { duration: 200, easing: "ease-out", fill: "both" });
      if (selesai) beres.push(selesai);
      a.onfinish = function () { el.style.cssText = ""; if (selesai) selesai(); };
    }
    // Pindah dari kategori terbuka ke kategori lain, searah urutan kartunya: ke berikutnya (arah 1) = yang lama keluar
    // ke kiri & yang baru masuk dari kanan; ke sebelumnya (arah -1) = kebalikannya.
    function geser(lama, id, arah) {
      var kLama = kartuDari(lama), pLama = document.getElementById(lama), kBaru = kartuDari(id);
      var tinggi = wadahKategori.offsetHeight, lKartu = letak(kLama), lPanel = letak(pLama), keluar = "translateX(" + -4 * arah + "rem)";
      wadahKategori.setAttribute("data-bergerak", "");
      beres.push(function () { wadahKategori.removeAttribute("data-bergerak"); });
      pasang(id);
      var tinggiBaru = wadahKategori.offsetHeight;
      kLama.setAttribute("data-aktif", "");          // tetap berbentuk kartu besar selama memudar
      pudarkan(kLama, lKartu, keluar, function () { kLama.removeAttribute("data-aktif"); });
      pudarkan(pLama, lPanel, keluar);
      animasikan(wadahKategori, [{ height: tinggi + "px" }, { height: tinggiBaru + "px" }]);
      var masuk = [{ opacity: 0, transform: "translateX(" + 4 * arah + "rem)" }, { opacity: 1, transform: "none" }];
      var akhir = animasikan(kBaru, masuk, { duration: 380, delay: 60 });
      Array.prototype.forEach.call(document.getElementById(id).querySelectorAll("li"), function (li, i) {
        akhir = animasikan(li, masuk, { duration: 380, delay: 110 + Math.min(i, 6) * 45 });
      });
      akhir.onfinish = hentikan;
    }
    function ubah(id, denganAnimasi, arah) {
      if (id === aktif) return;
      var lama = aktif;
      hentikan();
      if (!denganAnimasi || !wadahKategori.animate || matchMedia("(prefers-reduced-motion: reduce)").matches) { pasang(id); return; }
      if (id && lama) { geser(lama, id, arah || (kartu.indexOf(kartuDari(id)) > kartu.indexOf(kartuDari(lama)) ? 1 : -1)); return; }
      var tokoh = kartuDari(id || lama), tinggi = wadahKategori.offsetHeight, asal = letak(tokoh), tepi = getComputedStyle(tokoh).padding, isiLama = ukuranIsi(tokoh), hilang = [];
      if (id) kartu.forEach(function (k) { if (k !== tokoh) hilang.push([k, letak(k)]); });
      else panel.forEach(function (p) { if (p.id === lama) hilang.push([p, letak(p), "translateX(3rem)"]); });

      wadahKategori.setAttribute("data-bergerak", "");
      beres.push(function () { wadahKategori.removeAttribute("data-bergerak"); });
      pasang(id);
      var tuju = letak(tokoh), tinggiBaru = wadahKategori.offsetHeight;
      hilang.forEach(function (h) { pudarkan(h[0], h[1], h[2]); });
      tokoh.style.zIndex = "1";
      beres.push(function () { tokoh.style.zIndex = ""; });
      animasikan(wadahKategori, [{ height: tinggi + "px" }, { height: tinggiBaru + "px" }]);
      var utama = animasikan(tokoh, [
        { padding: tepi, width: asal.w + "px", height: asal.h + "px", minHeight: 0, maxWidth: "none", flex: "none",
          transform: "translate(" + (asal.x - tuju.x) + "px," + (asal.y - tuju.y) + "px)" },
        { padding: getComputedStyle(tokoh).padding, width: tuju.w + "px", height: tuju.h + "px", minHeight: 0, maxWidth: "none", flex: "none", transform: "none" }
      ]);
      ukuranIsi(tokoh).forEach(function (baru, i) { animasikan(baru[0], [isiLama[i][1], baru[1]]); });
      var akhir = utama;
      if (id) {
        animasikan(tokoh.querySelector(".kat-tutup"), [{ opacity: 0 }, { opacity: 1 }], { duration: 260, delay: 260 });
        Array.prototype.forEach.call(document.getElementById(id).querySelectorAll("li"), function (li, i) {
          akhir = animasikan(li, [{ opacity: 0, transform: "translateX(4rem)" }, { opacity: 1, transform: "none" }],
                             { duration: 380, delay: 170 + Math.min(i, 6) * 55 });
        });
      } else {
        kartu.forEach(function (k) {
          if (k !== tokoh) animasikan(k, [{ opacity: 0 }, { opacity: 1 }], { duration: 260, delay: 200, easing: "ease-out" });
        });
      }
      akhir.onfinish = hentikan;
    }
    function dariAlamat() {
      var id = decodeURIComponent(location.hash.slice(1));
      return kartuDari(id) ? id : null;
    }
    function tutup() {
      // Dibuka dari halaman ini: mundur satu langkah riwayat. Dibuka lewat tautan /alat#...: cukup hapus jangkarnya
      if (history.state && history.state.kategoriAlat) { history.back(); return; }
      history.replaceState(null, "", location.pathname + location.search);
      ubah(null, true);
    }
    kartu.forEach(function (k) {
      k.addEventListener("click", function (e) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        if (k.hasAttribute("data-aktif")) { tutup(); return; }
        history.pushState({ kategoriAlat: true }, "", "#" + k.dataset.kartuKategori);
        ubah(k.dataset.kartuKategori, true);
      });
    });
    window.addEventListener("popstate", function () { ubah(dariAlamat(), true); });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape" || !aktif || e.defaultPrevented || adaModal() || /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) return;
      kartuDari(aktif).focus({ preventScroll: true });
      tutup();
    });
    // Panah kiri/kanan: kategori terbuka -> pindah ke kategori sebelum/sesudahnya (memutar di ujung);
    // belum ada yang terbuka -> fokus berpindah antarkartu, Enter membukanya.
    document.addEventListener("keydown", function (e) {
      var arah = { ArrowRight: 1, ArrowLeft: -1 }[e.key], f = document.activeElement;
      if (!arah || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || adaModal() ||
          /^(INPUT|TEXTAREA|SELECT)$/.test(f.tagName) || f.isContentEditable) return;
      if (wadahKategori.getBoundingClientRect().bottom <= 0) return;       // sudah digulir lewat: jangan berubah diam-diam
      var kini = aktif ? kartu.indexOf(kartuDari(aktif)) : kartu.indexOf(f);
      var tuju = kartu[kini < 0 ? (arah > 0 ? 0 : kartu.length - 1) : (kini + arah + kartu.length) % kartu.length];
      e.preventDefault();
      if (!aktif) { tuju.focus(); return; }
      if (e.repeat || kartu.length < 2) return;
      var bawaFokus = wadahKategori.contains(f), id = tuju.dataset.kartuKategori;
      // Alamat diganti, bukan ditambah: Kembali tetap sekali langkah ke semua kategori
      history.replaceState(history.state, "", "#" + id);
      ubah(id, true, arah);
      if (bawaFokus) tuju.focus({ preventScroll: true });
    });
    pasang(dariAlamat());
  })();

  // ---- Akses cepat: Terakhir dipakai | Favorit; mengetik di "Cari alat" mencari di SEMUA alat ----
  var aksesCepat = document.querySelector("[data-akses-cepat]");
  if (aksesCepat) (function () {
    var daftar = aksesCepat.querySelector("[data-daftar-alat]"), kosong = aksesCepat.querySelector("[data-kosong-alat]");
    var cari = aksesCepat.querySelector("[data-cari-alat]");
    var tab = Array.prototype.slice.call(aksesCepat.querySelectorAll("[data-tab-alat]"));
    var item = Array.prototype.slice.call(daftar.children);          // urutan server: terakhir dipakai dulu
    var KUNCI = "alat-tab", pilih = "terakhir";
    try { if (localStorage.getItem(KUNCI) === "favorit") pilih = "favorit"; } catch (e) {}

    function tampilkan() {
      var kata = cari.value.trim().toLowerCase().split(/\s+/).filter(Boolean), n = 0, urut = item.slice();
      if (!kata.length && pilih === "favorit") urut.sort(function (a, b) { return (a.dataset.favorit || 0) - (b.dataset.favorit || 0); });
      urut.forEach(function (li) {
        var teks = li.dataset.alat.toLowerCase();
        var ya = kata.length ? kata.every(function (k) { return teks.indexOf(k) !== -1; }) : pilih in li.dataset;
        li.hidden = !ya;
        n += ya ? 1 : 0;
        daftar.appendChild(li);
      });
      tab.forEach(function (t) { t.setAttribute("aria-pressed", !kata.length && t.dataset.tabAlat === pilih); });
      kosong.textContent = n ? "" : kosong.dataset[kata.length ? "cari" : pilih];
    }
    tab.forEach(function (t) {
      t.addEventListener("click", function () {
        pilih = t.dataset.tabAlat;
        cari.value = "";
        try { localStorage.setItem(KUNCI, pilih); } catch (e) {}
        tampilkan();
      });
    });
    cari.addEventListener("input", tampilkan);
    tampilkan();
  })();

