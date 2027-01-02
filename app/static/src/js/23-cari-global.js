  /* ---------- 23. Cari global (panel gaya Spotlight) + sorotan ?cari= di halaman tujuan ----------
     Pemicu: Ctrl+F / Cmd+F (bisa dimatikan di Pengaturan: localStorage["cari-ctrl-f"] = "mati"), Ctrl+K / Cmd+K, dan
     "/" bila fokus tidak di kolom isian. TIDAK diambil alih (pencarian bawaan browser tetap jalan) bila panel sudah
     terbuka, dialog modal lain terbuka, atau fokus di dalam [data-tanpa-cari-global]. Teks terseleksi satu baris
     (<= 100 karakter) dijadikan isi kolom cari. Hasil dari GET /cari/saran?q= (JSON bersegmen, tanpa HTML) dibangun
     dengan textContent/<mark>; debounce 200 ms, permintaan lama dibatalkan (AbortController) dan respons usang
     diabaikan. Pola ARIA combobox + listbox (opsi dikelompokkan role="group"), aria-activedescendant.
     Halaman tujuan: kata dari ?cari= disorot di dalam [data-sorot-cari] (lewati script/style/textarea/input/...),
     digulir ke yang pertama; Esc menghapus sorotan. Isian textarea/input yang memuat kata (atau yang dituju #jangkar)
     difokuskan dan kemunculan pertamanya diblok. Mode baca Materi Podcast memakai pencarian bawaannya (bagian 18). */

  /* <cari-global-murni> Fungsi murni tanpa DOM; diuji tests/test_cari.py (UjiJsCari, lewat node). */
  var BULAN_CARI = ["januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus", "september", "oktober",
    "november", "desember"];
  var SINGKAT_CARI = { jan: 1, feb: 2, peb: 2, mar: 3, apr: 4, mei: 5, jun: 6, jul: 7, agu: 8, agt: 8, ags: 8, agus: 8,
    sep: 9, sept: 9, okt: 10, nov: 11, nop: 11, des: 12 };
  var SINGKAT_DATA_CARI = { 1: ["jan"], 2: ["feb"], 3: ["mar"], 4: ["apr"], 5: ["mei"], 6: ["jun"], 7: ["jul"],
    8: ["agu", "agt", "ags"], 9: ["sep", "sept"], 10: ["okt"], 11: ["nov"], 12: ["des"] };
  function rendahCari(t) {
    // huruf kecil dengan panjang tetap agar posisi karakter tidak bergeser
    return String(t || "").split("").map(function (c) { var r = c.toLowerCase(); return r.length === 1 ? r : c; }).join("");
  }
  function nomorBulanCari(nama) {
    var i = BULAN_CARI.indexOf(nama);
    return i >= 0 ? i + 1 : SINGKAT_CARI[nama];
  }
  function tanggalSahCari(h, b, t) {
    var d = new Date(Date.UTC(t, b - 1, h));
    return b >= 1 && b <= 12 && d.getUTCDate() === h && d.getUTCMonth() === b - 1;
  }
  function varianTanggalCari(h, b, t) {
    // sama dengan kueri.varian_tanggal() di server
    var dua = function (n) { return (n < 10 ? "0" : "") + n; };
    var hasil = [], pasangan = [[dua(h), dua(b)]];
    if (h < 10 || b < 10) pasangan.push([String(h), String(b)]);
    pasangan.forEach(function (p) { "/-.".split("").forEach(function (s) { hasil.push(p[0] + s + p[1] + s + t); }); });
    (h < 10 ? [String(h), dua(h)] : [String(h)]).forEach(function (hh) {
      hasil.push(hh + " " + BULAN_CARI[b - 1] + " " + t);
      SINGKAT_DATA_CARI[b].forEach(function (s) { hasil.push(hh + " " + s + " " + t, hh + " " + s + ". " + t); });
    });
    return hasil;
  }
  function istilahSorot(q) {
    // Kata & varian tanggal yang disorot di halaman tujuan; yang panjang dulu
    var teks = rendahCari(q).replace(/\s+/g, " ").trim().slice(0, 100), hasil = [];
    var nama = BULAN_CARI.concat(Object.keys(SINGKAT_CARI)).sort(function (a, b) { return b.length - a.length; }).join("|");
    teks = teks.replace(/(\d{1,2})([\/.-])(\d{1,2})\2(\d{4})/g, function (m, h, s, b, t) {
      if (!tanggalSahCari(+h, +b, +t)) return m;
      hasil = hasil.concat(varianTanggalCari(+h, +b, +t));
      return " ";
    });
    teks = teks.replace(new RegExp("(\\d{1,2})\\s+(" + nama + ")\\.?\\s+(\\d{4})", "g"), function (m, h, n, t) {
      var b = nomorBulanCari(n);
      if (!tanggalSahCari(+h, b, +t)) return m;
      hasil = hasil.concat(varianTanggalCari(+h, b, +t));
      return " ";
    });
    (teks.match(/[\p{L}\p{N}%_]+/gu) || []).forEach(function (k) { if (k.length >= 2) hasil.push(k); });
    return hasil.filter(function (x, i) { return hasil.indexOf(x) === i; })
      .sort(function (a, b) { return b.length - a.length; });
  }
  function rentangSorot(teks, istilah) {
    // [[awal, akhir], ...] kemunculan istilah (tanpa membedakan huruf besar/kecil), digabung bila bertumpuk
    var rendah = rendahCari(teks), r = [];
    istilah.forEach(function (k) {
      if (!k) return;
      for (var i = rendah.indexOf(k); i >= 0; i = rendah.indexOf(k, i + 1)) r.push([i, i + k.length]);
    });
    r.sort(function (a, b) { return a[0] - b[0] || b[1] - a[1]; });
    var gabung = [];
    r.forEach(function (x) {
      var akhir = gabung[gabung.length - 1];
      if (akhir && x[0] <= akhir[1]) akhir[1] = Math.max(akhir[1], x[1]);
      else gabung.push([x[0], x[1]]);
    });
    return gabung;
  }
  function pemicuCari(k) {
    // k: {key, ctrl, meta, alt, shift, komposisi, diIsian, panelTerbuka, modalLain, tanpaCari, ctrlFAktif}
    // -> "buka" | "fokus" (panel sudah terbuka, Ctrl+K) | null (biarkan browser)
    if (k.komposisi) return null;
    var mod = k.ctrl || k.meta, kunci = String(k.key || "").toLowerCase(), jenis = null;
    if (mod && !k.alt && !k.shift && kunci === "f") jenis = "f";
    else if (mod && !k.alt && !k.shift && kunci === "k") jenis = "k";
    else if (k.key === "/" && !mod && !k.alt && !k.diIsian) jenis = "/";
    if (!jenis) return null;
    if (k.panelTerbuka) return jenis === "k" ? "fokus" : null;
    if (k.modalLain || k.tanpaCari) return null;
    if (jenis === "f" && !k.ctrlFAktif) return null;
    return "buka";
  }
  function teksSeleksiCari(t) {
    // Seleksi satu baris (<= 100 karakter) dijadikan isi kolom cari; selain itu ""
    t = String(t || "");
    if (/[\r\n]/.test(t.replace(/^\s+|\s+$/g, ""))) return "";
    t = t.replace(/\s+/g, " ").trim();
    return t.length <= 100 ? t : "";
  }
  /* </cari-global-murni> */

  // Dialog MODAL yang terbuka (selain `kecuali`). <dialog open> non-modal (mis. kartu Isi berita Arsip Lembur)
  // tidak dihitung: ia hanya kartu biasa di halaman.
  var adaModal = function (kecuali) {
    return Array.prototype.some.call(document.querySelectorAll("dialog[open]"), function (d) {
      if (d === kecuali) return false;
      try { return d.matches(":modal"); } catch (e) { return d.getAttribute("role") !== "group"; }
    });
  };
  var KUNCI_CTRL_F = "cari-ctrl-f";
  var ctrlFAktif = function () {
    try { return localStorage.getItem(KUNCI_CTRL_F) !== "mati"; } catch (e) { return true; }
  };
  // Saklar di Pengaturan: <input type="checkbox" data-saklar-ctrl-f>
  Array.prototype.forEach.call(document.querySelectorAll("[data-saklar-ctrl-f]"), function (saklar) {
    saklar.checked = ctrlFAktif();
    saklar.addEventListener("change", function () {
      try { localStorage.setItem(KUNCI_CTRL_F, saklar.checked ? "aktif" : "mati"); } catch (e) { /* abaikan */ }
      window.notifikasi(saklar.checked ? "Ctrl+F membuka Cari." : "Ctrl+F kembali ke pencarian bawaan browser.", "info");
    });
  });
  var kurangGerak = function () { return window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches; };

  var dialogCari = document.getElementById("dialog-cari");
  if (dialogCari && dialogCari.showModal) {
    var masukanCari = document.getElementById("cari-global");
    var wadahHasilCari = dialogCari.querySelector("[data-cari-hasil]");
    var daftarCari = document.getElementById("cari-daftar");
    var kosongCari = dialogCari.querySelector("[data-cari-kosong]");
    var muatCari = dialogCari.querySelector("[data-cari-muat]");
    var statusCari = dialogCari.querySelector("[data-cari-status]");
    var urlSaran = dialogCari.dataset.urlSaran, urlSemua = dialogCari.dataset.urlSemua;
    var opsiCari = [], aktifCari = -1, fokusSebelumCari = null, pengaturCari = null, nomorCari = 0, penundaCari2 = null;

    var ikonCari = function (nama) {
      var t = dialogCari.querySelector('template[data-ikon-cari="' + nama + '"]') ||
        dialogCari.querySelector('template[data-ikon-cari="cari"]');
      return t.content.cloneNode(true);
    };
    var tulisSegmen = function (el, segmen) {
      (segmen || []).forEach(function (s) {
        if (s.m) { var m = document.createElement("mark"); m.textContent = s.t; el.appendChild(m); }
        else el.appendChild(document.createTextNode(s.t));
      });
    };
    var aturAktif = function (i, gulir) {
      if (!opsiCari.length) { aktifCari = -1; masukanCari.removeAttribute("aria-activedescendant"); return; }
      aktifCari = Math.max(0, Math.min(i, opsiCari.length - 1));
      opsiCari.forEach(function (o, n) {
        var ya = n === aktifCari;
        o.setAttribute("aria-selected", ya ? "true" : "false");
        o.classList.toggle("bg-aksen-lembut", ya);
      });
      masukanCari.setAttribute("aria-activedescendant", opsiCari[aktifCari].id);
      if (gulir) opsiCari[aktifCari].scrollIntoView({ block: "nearest" });
    };
    var buatOpsi = function (url, isi) {
      var o = document.createElement("div");
      o.id = "cari-opsi-" + opsiCari.length;
      o.setAttribute("role", "option");
      o.setAttribute("aria-selected", "false");
      o.dataset.url = url;
      o.className = "flex cursor-pointer gap-3 px-4 py-2.5";
      isi(o);
      var n = opsiCari.length;
      o.addEventListener("mousedown", function (e) { e.preventDefault(); });   // fokus tetap di kolom cari
      o.addEventListener("mousemove", function () { if (aktifCari !== n) aturAktif(n, false); });
      o.addEventListener("click", function () { pergiCari(url); });
      opsiCari.push(o);
      return o;
    };
    var opsiHasil = function (h, k) {
      return buatOpsi(h.url, function (o) {
        var ik = document.createElement("span");
        ik.className = "mt-0.5 shrink-0 text-redup";
        ik.appendChild(ikonCari(h.ikon || k.ikon));
        var teks = document.createElement("div");
        teks.className = "min-w-0 flex-1";
        var judul = document.createElement("div");
        judul.className = "truncate font-semibold";
        tulisSegmen(judul, h.judul_segmen || [{ t: h.judul, m: false }]);
        teks.appendChild(judul);
        if (h.meta) {
          var meta = document.createElement("div");
          meta.className = "truncate text-sm text-redup";
          meta.textContent = h.meta;
          teks.appendChild(meta);
        }
        if (h.segmen && h.segmen.length) {
          var cup = document.createElement("div");
          cup.className = "truncate text-sm";
          if (h.ditemukan_di) {
            var lbl = document.createElement("span");
            lbl.className = "text-redup";
            lbl.textContent = h.ditemukan_di + ": ";
            cup.appendChild(lbl);
          }
          tulisSegmen(cup, h.segmen);
          teks.appendChild(cup);
        }
        o.appendChild(ik);
        o.appendChild(teks);
      });
    };
    var opsiTautan = function (label, url) {
      return buatOpsi(url, function (o) {
        o.className += " text-sm font-medium text-aksen";
        o.textContent = label;
      });
    };
    var kosongkanCari = function () {
      daftarCari.textContent = "";
      opsiCari = [];
      aktifCari = -1;
      wadahHasilCari.hidden = true;
      kosongCari.hidden = true;
      muatCari.hidden = true;
      statusCari.textContent = "";
      masukanCari.setAttribute("aria-expanded", "false");
      masukanCari.removeAttribute("aria-activedescendant");
    };
    var tampilkanCari = function (data) {
      kosongkanCari();
      var total = 0;
      (data.kelompok || []).forEach(function (k, i) {
        total += k.total;
        var grup = document.createElement("div");
        grup.setAttribute("role", "group");
        grup.setAttribute("aria-labelledby", "cari-kelompok-" + k.id);
        grup.className = "py-1" + (i ? " border-t border-garis" : "");
        var label = document.createElement("div");
        label.id = "cari-kelompok-" + k.id;
        label.setAttribute("role", "presentation");
        label.className = "flex items-baseline justify-between gap-3 px-4 pb-1 pt-2 text-xs font-semibold text-redup";
        var nama = document.createElement("span");
        nama.textContent = k.label;
        var jml = document.createElement("span");
        jml.className = "font-normal";
        jml.textContent = k.total;
        label.appendChild(nama);
        label.appendChild(jml);
        grup.appendChild(label);
        k.hasil.forEach(function (h) { grup.appendChild(opsiHasil(h, k)); });
        if (k.total > k.hasil.length) grup.appendChild(opsiTautan("Lihat semua " + k.total + " hasil " + k.label, k.url_semua));
        daftarCari.appendChild(grup);
      });
      wadahHasilCari.hidden = false;
      if (!opsiCari.length) {
        kosongCari.textContent = "Tidak ada hasil untuk “" + data.q + "”";
        kosongCari.hidden = false;
        statusCari.textContent = "Tidak ada hasil.";
        return;
      }
      var akhir = document.createElement("div");
      akhir.setAttribute("role", "group");
      akhir.setAttribute("aria-label", "Semua hasil");
      akhir.className = "border-t border-garis py-1";
      akhir.appendChild(opsiTautan("Lihat semua hasil", data.url_semua));
      daftarCari.appendChild(akhir);
      masukanCari.setAttribute("aria-expanded", "true");
      statusCari.textContent = total + " hasil.";
      aturAktif(0, false);
      wadahHasilCari.scrollTop = 0;
    };
    var cariSekarang = function () {
      var q = masukanCari.value.trim();
      if (q.length < 2) { kosongkanCari(); return; }
      if (pengaturCari) pengaturCari.abort();
      pengaturCari = window.AbortController ? new AbortController() : null;
      var nomor = ++nomorCari;
      muatCari.hidden = false;
      fetch(urlSaran + "?q=" + encodeURIComponent(q), {
        credentials: "same-origin", headers: { Accept: "application/json" },
        signal: pengaturCari ? pengaturCari.signal : undefined
      }).then(function (r) {
        if (r.redirected || !r.ok) throw new Error("gagal");   // sesi habis -> dialihkan ke halaman masuk
        return r.json();
      }).then(function (data) {
        if (nomor !== nomorCari || !dialogCari.open) return;  // respons usang
        tampilkanCari(data);
      }).catch(function (e) {
        if (e.name === "AbortError" || nomor !== nomorCari) return;
        kosongkanCari();
        wadahHasilCari.hidden = false;
        kosongCari.textContent = "Pencarian gagal. Muat ulang halaman lalu coba lagi.";
        kosongCari.hidden = false;
      });
    };
    var jadwalkanCari = function () {
      clearTimeout(penundaCari2);
      if (masukanCari.value.trim().length < 2) {
        if (pengaturCari) pengaturCari.abort();
        nomorCari++;
        kosongkanCari();
        return;
      }
      penundaCari2 = setTimeout(cariSekarang, 200);
    };
    var bukaCari = function (isi) {
      if (!dialogCari.open) {
        fokusSebelumCari = document.activeElement;
        dialogCari.classList.remove("menutup");
        dialogCari.showModal();
      }
      masukanCari.value = isi || "";
      kosongkanCari();
      masukanCari.focus();
      masukanCari.select();
      if (masukanCari.value.trim().length >= 2) cariSekarang();
    };
    var tutupCari = function () {
      if (!dialogCari.open || dialogCari.classList.contains("menutup")) return;
      clearTimeout(penundaCari2);
      if (pengaturCari) pengaturCari.abort();
      nomorCari++;
      if (kurangGerak()) { dialogCari.close(); return; }
      dialogCari.classList.add("menutup");
      setTimeout(function () { dialogCari.classList.remove("menutup"); if (dialogCari.open) dialogCari.close(); }, 120);
    };
    var pergiCari = function (url) {
      if (!url) return;
      tutupCari();
      window.location.assign(url);
    };
    dialogCari.addEventListener("close", function () {
      kosongkanCari();
      if (fokusSebelumCari && document.contains(fokusSebelumCari) && fokusSebelumCari.focus) fokusSebelumCari.focus();
      fokusSebelumCari = null;
    });
    dialogCari.addEventListener("cancel", function (e) { e.preventDefault(); tutupCari(); });   // Esc
    dialogCari.addEventListener("click", function (e) { if (e.target === dialogCari) tutupCari(); });   // klik latar
    masukanCari.addEventListener("input", jadwalkanCari);
    masukanCari.addEventListener("keydown", function (e) {
      if (e.isComposing) return;
      var n = opsiCari.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!n) return;
        e.preventDefault();
        aturAktif(aktifCari + (e.key === "ArrowDown" ? 1 : -1), true);
      } else if ((e.key === "Home" || e.key === "End") && n) {
        e.preventDefault();
        aturAktif(e.key === "Home" ? 0 : n - 1, true);
      } else if (e.key === "Enter") {
        e.preventDefault();
        var q = masukanCari.value.trim();
        if (e.shiftKey) { if (q.length >= 2) pergiCari(urlSemua + "?q=" + encodeURIComponent(q)); }
        else if (aktifCari >= 0) pergiCari(opsiCari[aktifCari].dataset.url);
        else if (q.length >= 2) { clearTimeout(penundaCari2); cariSekarang(); }
      } else if (e.key === "Escape") {
        e.preventDefault();
        tutupCari();
      }
    });

    var diIsianCari = function (el) {
      if (!el || !el.tagName) return false;
      if (el.isContentEditable) return true;
      var tag = el.tagName.toLowerCase();
      if (tag === "textarea" || tag === "select") return true;
      return tag === "input" && !/^(checkbox|radio|button|submit|reset|file|range|color|image)$/i.test(el.type);
    };
    var seleksiSekarang = function () {
      var el = document.activeElement;
      if (el && (el.tagName === "TEXTAREA" || el.tagName === "INPUT") && typeof el.selectionStart === "number") {
        try { return el.value.slice(el.selectionStart, el.selectionEnd); } catch (e) { return ""; }
      }
      return window.getSelection ? String(window.getSelection()) : "";
    };
    document.addEventListener("keydown", function (e) {
      var hasil = pemicuCari({
        key: e.key, ctrl: e.ctrlKey, meta: e.metaKey, alt: e.altKey, shift: e.shiftKey, komposisi: e.isComposing,
        diIsian: diIsianCari(e.target), panelTerbuka: dialogCari.open,
        modalLain: adaModal(dialogCari),
        tanpaCari: !!(e.target && e.target.closest && e.target.closest("[data-tanpa-cari-global]")),
        ctrlFAktif: ctrlFAktif()
      });
      if (!hasil) return;
      e.preventDefault();
      if (hasil === "fokus") { masukanCari.focus(); masukanCari.select(); return; }
      bukaCari(teksSeleksiCari(seleksiSekarang()));
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-buka-cari]"), function (t) {
      t.addEventListener("click", function (e) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;   // buka di tab baru tetap bisa
        e.preventDefault();
        bukaCari("");
      });
    });
  }

  // ---- Sorotan di halaman tujuan: ?cari=<kueri> ----
  var kueriTujuan = new URLSearchParams(location.search).get("cari");
  if (kueriTujuan && !document.querySelector("[data-alat-baca]")) {
    var istilahTujuan = istilahSorot(kueriTujuan);
    var sorotanTujuan = [];
    var LEWATI = "script,style,textarea,input,select,option,noscript,template,dialog,mark,[data-tanpa-sorot]";
    Array.prototype.forEach.call(document.querySelectorAll("[data-sorot-cari]"), function (wadah) {
      if (!istilahTujuan.length) return;
      var simpul = [], t;
      var jalan = document.createTreeWalker(wadah, NodeFilter.SHOW_TEXT, {
        acceptNode: function (n) {
          return n.parentElement && !n.parentElement.closest(LEWATI) && n.nodeValue.trim()
            ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
        }
      });
      while ((t = jalan.nextNode())) simpul.push(t);
      simpul.forEach(function (s) {
        var r = rentangSorot(s.nodeValue, istilahTujuan);
        if (!r.length) return;
        var teks = s.nodeValue, potongan = document.createDocumentFragment(), posisi = 0;
        r.forEach(function (x) {
          potongan.appendChild(document.createTextNode(teks.slice(posisi, x[0])));
          var m = document.createElement("mark");
          m.setAttribute("data-sorot-global", "");
          m.textContent = teks.slice(x[0], x[1]);
          potongan.appendChild(m);
          sorotanTujuan.push(m);
          posisi = x[1];
        });
        potongan.appendChild(document.createTextNode(teks.slice(posisi)));
        s.parentNode.replaceChild(potongan, s);
      });
    });
    var pilihDiIsian = function (el) {
      var r = rentangSorot(el.value, istilahTujuan)[0];
      el.scrollIntoView({ block: "center", behavior: "auto" });
      el.focus({ preventScroll: true });
      if (!r) return;
      el.setSelectionRange(r[0], r[1]);
      if (el.tagName === "TEXTAREA") {   // gulir di dalam textarea ke baris kemunculan (perkiraan per baris)
        var tinggi = parseFloat(getComputedStyle(el).lineHeight) || 24;
        el.scrollTop = Math.max(0, (el.value.slice(0, r[0]).split("\n").length - 2) * tinggi);
      }
    };
    var gulirKe = function (el) { el.scrollIntoView({ block: "center", behavior: kurangGerak() ? "auto" : "smooth" }); };
    var mulaiSorot = function () {
      var tujuan = location.hash ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null;
      if (tujuan && /^(TEXTAREA|INPUT)$/.test(tujuan.tagName)) { pilihDiIsian(tujuan); return; }
      var dalam = tujuan ? sorotanTujuan.filter(function (m) { return tujuan.contains(m); })[0] : null;
      if (dalam || (!tujuan && sorotanTujuan[0])) { gulirKe(dalam || sorotanTujuan[0]); return; }
      if (tujuan) return;   // browser sudah menggulir ke #jangkar
      var isian = Array.prototype.filter.call(document.querySelectorAll("[data-sorot-cari] textarea, [data-sorot-cari] input[type=text]"),
        function (el) { return rentangSorot(el.value, istilahTujuan).length > 0; })[0];
      if (isian) pilihDiIsian(isian);
    };
    // Setelah load: agar tidak ditimpa guliran bawaan browser ke #jangkar
    if (document.readyState === "complete") mulaiSorot(); else window.addEventListener("load", mulaiSorot);
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape" || !sorotanTujuan.length || adaModal()) return;
      sorotanTujuan.forEach(function (m) {
        var induk = m.parentNode;
        if (!induk) return;
        induk.replaceChild(document.createTextNode(m.textContent), m);
        induk.normalize();
      });
      sorotanTujuan = [];
    });
  }

