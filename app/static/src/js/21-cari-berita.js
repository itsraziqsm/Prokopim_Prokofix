  /* ---------- 21. Cari berita (formulir kegiatan Arsip Lembur): beberapa tab pencarian sekali klik ----------
     <div data-cari-berita data-sumber="[{id, nama, templat, butuh_akun, bisa}]" data-bulan="[...]" data-akun-ig
     data-penanda data-maks-tab> berisi [data-kata-kunci], chip [data-pakai-tokoh] (+ [data-wadah-tokoh],
     [data-label-tokoh]), [data-pratinjau-cari] > [data-teks-pratinjau], checkbox [data-sumber-cari],
     [data-tombol-cari] > [data-label-cari], [data-syarat-cari], [data-hasil-cari] (aria-live), [data-panduan-popup].
     Kata kunci = tokoh + kegiatan (tanpa tanggal & judul), mengikuti isian sampai diketik sendiri; chip Tokoh
     mengeluarkan/memasukkan tokoh. Tanggal & kata penanda ditambahkan templat sumber ({tanggal_dmy}, {penanda}, ...).
     URL dibentuk di sini (tanpa akses jaringan dari server) secara SINKRON di dalam penangan klik, karena browser
     hanya mengizinkan pop-up langsung dari klik pengguna. URL kembar dibuka sekali; maks. data-maks-tab tab.
     Tab dibuka kosong dulu agar tab yang DIBLOKIR terdeteksi (window.open dengan "noopener" SELALU mengembalikan null
     walau berhasil), lalu opener diputus dan tab diarahkan ke URL; halaman ini dikirim dengan Referrer-Policy:
     same-origin sehingga alamatnya tidak terkirim ke situs tujuan (setara noopener + noreferrer).
     Chrome/Edge/Firefox biasanya hanya mengizinkan SATU pop-up per klik dan memblokir sisanya diam-diam. Halaman web
     tidak bisa memberi izin pop-up untuk dirinya sendiri, jadi bila ada yang diblokir tampil [data-panduan-popup]:
     tautan "Buka manual" per tab dan langkah mengizinkan pop-up SEKALI sesuai browser (chromium | firefox). */

  /* <cari-berita-murni> Fungsi murni tanpa DOM; diuji tests/test_cari_berita.py (UjiPembentukUrl, lewat node). */
  function rapiCari(t) { return String(t || "").replace(/\s+/g, " ").trim(); }
  function nilaiCari(data) {
    // data: {kataKunci, tokoh, kegiatan, judul, tanggalIso, bulan: [12 nama], penanda, akunIg}
    var cocok = /^(\d{4})-(\d{2})-(\d{2})$/.exec(data.tanggalIso || "");
    var tgl = cocok ? new Date(Date.UTC(+cocok[1], +cocok[2] - 1, +cocok[3])) : null;
    if (tgl && tgl.getUTCDate() !== +cocok[3]) tgl = null;   // tanggal tidak ada, mis. 2026-02-30
    return {
      kata_kunci: rapiCari(data.kataKunci), tokoh: rapiCari(data.tokoh), kegiatan: rapiCari(data.kegiatan),
      judul: rapiCari(data.judul),
      tanggal_dmy: tgl ? cocok[3] + "/" + cocok[2] + "/" + cocok[1] : "",
      tanggal: tgl ? tgl.getUTCDate() + " " + (data.bulan || [])[tgl.getUTCMonth()] + " " + tgl.getUTCFullYear() : "",
      tanggal_iso: tgl ? cocok[0] : "", penanda: rapiCari(data.penanda), akun_ig: rapiCari(data.akunIg)
    };
  }
  function bentukUrlCari(templat, nilai) {
    // Nilai di-URL-encode (spasi -> "+", seperti formulir pencarian); penanda tak dikenal dibiarkan
    var url = String(templat).replace(/\{([a-z_]+)\}/g, function (utuh, nama) {
      if (!Object.prototype.hasOwnProperty.call(nilai, nama)) return utuh;
      return encodeURIComponent(nilai[nama]).replace(/%20/g, "+");
    });
    // Nilai kosong: rapikan "+" berurutan / di tepi parameter, lalu "&&", "?&", dan "&"/"?" di akhir
    return url.replace(/\+{2,}/g, "+").replace(/([?&=])\+/g, "$1").replace(/\+(?=[&#]|$)/g, "")
      .replace(/&{2,}/g, "&").replace(/\?&/, "?").replace(/[?&]+$/, "");
  }
  function polaTokoh(tokoh) {
    var aman = rapiCari(tokoh).replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/ /g, "\\s+");
    return new RegExp("(^|\\s)" + aman + "(?=\\s|$)", "i");
  }
  function keluarkanTokoh(teks, tokoh) {
    // Hapus tokoh (sebagai kata utuh, huruf besar/kecil sama) dari kata kunci
    return rapiCari(tokoh) ? rapiCari(String(teks || "").replace(polaTokoh(tokoh), " ")) : rapiCari(teks);
  }
  function masukkanTokoh(teks, tokoh) {
    tokoh = rapiCari(tokoh);
    if (!tokoh || polaTokoh(tokoh).test(teks || "")) return rapiCari(teks);
    return rapiCari(tokoh + " " + (teks || ""));
  }
  function daftarTabCari(sumber, nilai) {
    // sumber: [{nama, templat}] urut -> [{nama, url}] tanpa URL kembar (yang pertama dipakai)
    var sudah = {};
    return sumber.map(function (s) { return { nama: s.nama, url: bentukUrlCari(s.templat, nilai) }; })
      .filter(function (t) { if (sudah[t.url]) return false; sudah[t.url] = true; return true; });
  }
  function kataPratinjau(tab) {
    // Kata kunci akhir = parameter q pada tab pertama yang memilikinya ("" bila tidak ada)
    for (var i = 0; i < tab.length; i++) {
      var q = "";
      try { q = new URL(tab[i].url).searchParams.get("q") || ""; } catch (e) { q = ""; }
      if (q) return q;
    }
    return "";
  }
  /* </cari-berita-murni> */

  Array.prototype.forEach.call(document.querySelectorAll("[data-cari-berita]"), function (panel) {
    var sumber, bulan;
    try {
      sumber = JSON.parse(panel.dataset.sumber || "[]");
      bulan = JSON.parse(panel.dataset.bulan || "[]");
    } catch (e) { return; }
    var petaSumber = {};
    sumber.forEach(function (s) { petaSumber[String(s.id)] = s; });
    var maks = parseInt(panel.dataset.maksTab, 10) || 6;
    var kunci = panel.querySelector("[data-kata-kunci]");
    var pakaiTokoh = panel.querySelector("[data-pakai-tokoh]");
    var wadahTokoh = panel.querySelector("[data-wadah-tokoh]");
    var labelTokoh = panel.querySelector("[data-label-tokoh]");
    var pratinjau = panel.querySelector("[data-pratinjau-cari]");
    var teksPratinjau = panel.querySelector("[data-teks-pratinjau]");
    var tombol = panel.querySelector("[data-tombol-cari]");
    var label = panel.querySelector("[data-label-cari]");
    var syarat = panel.querySelector("[data-syarat-cari]");
    var hasil = panel.querySelector("[data-hasil-cari]");
    var nilaiIsian = function (id) { var el = document.getElementById(id); return el ? el.value : ""; };
    var tokoh = function () { return rapiCari(nilaiIsian("f-tokoh")); };
    var kunciOtomatis = function () {
      return rapiCari((pakaiTokoh.checked ? tokoh() : "") + " " + nilaiIsian("f-kegiatan"));
    };
    var diubahManual = false;   // kata kunci ikut tokoh/kegiatan selama belum diketik sendiri
    var terpilih = function () {
      return Array.prototype.filter.call(panel.querySelectorAll("[data-sumber-cari]"),
        function (c) { return c.checked && !c.disabled && petaSumber[c.value]; })
        .map(function (c) { return petaSumber[c.value]; });
    };
    var tabSekarang = function () {
      var nilai = nilaiCari({
        kataKunci: kunci.value, tokoh: pakaiTokoh.checked ? tokoh() : "", kegiatan: nilaiIsian("f-kegiatan"),
        judul: nilaiIsian("f-judul"), tanggalIso: nilaiIsian("f-tanggal"), bulan: bulan,
        penanda: panel.dataset.penanda, akunIg: panel.dataset.akunIg
      });
      return daftarTabCari(terpilih(), nilai);
    };
    var perbarui = function () {
      var tab = tabSekarang(), n = tab.length, lebih = n > maks;
      label.textContent = n ? "Cari berita (" + n + " tab)" : "Cari berita";
      tombol.disabled = kunci.value.trim() === "" || n === 0 || lebih;
      syarat.textContent = lebih ? "Pilih maksimal " + maks + " tab sekali klik." : "";
      syarat.hidden = !lebih;
      var kata = kunci.value.trim() ? kataPratinjau(tab) : "";
      teksPratinjau.textContent = kata;
      pratinjau.hidden = !kata;
      pratinjau.title = kata;
      labelTokoh.textContent = tokoh();
      wadahTokoh.hidden = !tokoh();
    };

    // ---- Panduan izin pop-up + tautan "Buka manual" untuk tab yang diblokir ----
    var panduan = panel.querySelector("[data-panduan-popup]");
    var daftarManual = panel.querySelector("[data-daftar-manual]");
    var ua = navigator.userAgent;
    var jenisBrowser = /Firefox\//.test(ua) ? "firefox" : "chromium";
    var alamatPengaturan = jenisBrowser === "firefox" ? "about:preferences#privacy"
      : /Edg\//.test(ua) ? "edge://settings/content/popups" : "chrome://settings/content/popups";
    Array.prototype.forEach.call(panduan.querySelectorAll("[data-panduan-browser]"), function (ol) {
      ol.hidden = ol.dataset.panduanBrowser !== jenisBrowser;
    });
    Array.prototype.forEach.call(panduan.querySelectorAll("[data-alamat-situs]"), function (el) {
      el.textContent = location.origin;
    });
    var salinSitus = panduan.querySelector("[data-salin-situs]");
    var salinPengaturan = panduan.querySelector("[data-salin-pengaturan]");
    salinSitus.setAttribute("data-salin", location.origin);
    salinSitus.setAttribute("data-salin-pesan", "Alamat aplikasi disalin.");
    // Alamat chrome:// / edge:// / about: tidak bisa dibuka dari halaman web: salin lalu tempel di bilah alamat
    salinPengaturan.setAttribute("data-salin", alamatPengaturan);
    salinPengaturan.setAttribute("data-salin-pesan", "Disalin. Tempel di bilah alamat tab baru.");

    var bukaTab = function (url) {
      var tab = window.open("", "_blank");
      if (!tab) return false;
      try { tab.opener = null; } catch (e) { /* abaikan */ }
      tab.location.replace(url);
      return true;
    };
    var tulisHasil = function (teks, kelas) {
      hasil.textContent = "";
      var p = document.createElement("p");
      p.className = kelas;
      p.textContent = teks;
      hasil.appendChild(p);
    };
    var tampilkanHasil = function (dibuka, diblokir) {
      daftarManual.textContent = "";
      if (!diblokir.length) {
        tulisHasil(dibuka + " tab dibuka.", "text-redup");
        panduan.hidden = true;
        return;
      }
      tulisHasil("Browser memblokir " + diblokir.length + " dari " + (dibuka + diblokir.length) +
        " tab. Buka manual di bawah, atau izinkan pop-up agar semua tab terbuka sekaligus.",
        "font-medium text-bahaya-teks");
      diblokir.forEach(function (item) {
        var li = document.createElement("li");
        var a = document.createElement("a");
        a.href = item.url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.className = "font-semibold text-current underline underline-offset-4";
        a.textContent = "Buka manual: " + item.nama;
        // Tautan yang sudah diklik dihapus dari daftar (setelah browser memproses kliknya)
        a.addEventListener("click", function () {
          setTimeout(function () {
            li.remove();
            if (!daftarManual.children.length) { daftarManual.hidden = true; tulisHasil("Semua tab sudah dibuka.", "text-redup"); }
          }, 0);
        });
        li.appendChild(a);
        daftarManual.appendChild(li);
      });
      daftarManual.hidden = false;
      panduan.hidden = false;
    };

    kunci.addEventListener("input", function () { diubahManual = kunci.value.trim() !== ""; perbarui(); });
    ["f-tokoh", "f-kegiatan", "f-judul", "f-tanggal"].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      var ikuti = function () { if (!diubahManual) kunci.value = kunciOtomatis(); perbarui(); };
      el.addEventListener("input", ikuti);
      el.addEventListener("change", ikuti);
    });
    pakaiTokoh.addEventListener("change", function () {
      if (!diubahManual) kunci.value = kunciOtomatis();
      else kunci.value = pakaiTokoh.checked ? masukkanTokoh(kunci.value, tokoh()) : keluarkanTokoh(kunci.value, tokoh());
    });
    panel.addEventListener("change", perbarui);
    // Enter di kata kunci = cari, bukan mengirim formulir kegiatan
    panel.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" || !e.target.matches("input[type=search]")) return;
      e.preventDefault();
      if (!tombol.disabled) tombol.click();
    });
    tombol.addEventListener("click", function () {
      var tab = tabSekarang().slice(0, maks);
      var diblokir = tab.filter(function (item) { return !bukaTab(item.url); });
      tampilkanHasil(tab.length - diblokir.length, diblokir);
    });

    panel.hidden = false;
    if (kunci.value.trim() !== kunciOtomatis()) diubahManual = kunci.value.trim() !== "";
    perbarui();
  });

