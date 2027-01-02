  /* ---------- 42. Editor & pratinjau Kata Sambutan ----------
     form[data-editor-naskah]: editor contenteditable -> JSON paragraf di isian tersembunyi [data-isi-naskah] (bentuknya di
     app/modul/protokol/kata_sambutan/naskah.py). Pratinjau dibangun dari JSON yang SAMA lewat textContent (tanpa innerHTML)
     di atas gambar kertas berkop. Pembagian halaman meniru Word: baris sama tinggi, paragraf yang tidak muat pindah utuh. */

  /* <naskah-murni> Fungsi murni tanpa DOM; diuji tests/test_kata_sambutan.py lewat node. */
  // jumlahBaris[p] = baris paragraf p. Hasil: halaman -> [{p, awal, n}] (n baris mulai baris ke-awal).
  function bagiHalaman(jumlahBaris, muatPertama, muatLain) {
    var halaman = [[]], sisa = muatPertama;
    function baru() { halaman.push([]); sisa = muatLain; }
    jumlahBaris.forEach(function (total, p) {
      if (total > sisa && halaman[halaman.length - 1].length) baru();
      for (var awal = 0; awal < total;) {
        if (!sisa) baru();
        var n = Math.min(sisa, total - awal);
        halaman[halaman.length - 1].push({ p: p, awal: awal, n: n });
        awal += n;
        sisa -= n;
      }
    });
    return halaman;
  }
  // Buang paragraf kosong di awal & akhir (sama dengan naskah.urai di server)
  function pangkasNaskah(isi) {
    var a = 0, b = isi.length;
    function kosong(p) { return !p.potongan.some(function (x) { return x.t.trim(); }); }
    while (a < b && kosong(isi[a])) a++;
    while (b > a && kosong(isi[b - 1])) b--;
    return isi.slice(a, b);
  }
  /* </naskah-murni> */

  (function () {
    var form = document.querySelector("form[data-editor-naskah]");
    if (!form) return;
    var editor = form.querySelector("[data-isi-editor]"), simpanan = form.querySelector("[data-isi-naskah]");
    var panel = document.querySelector("[data-pratinjau-naskah]"), wadah = panel.querySelector("[data-daftar-halaman]");
    var info = panel.querySelector("[data-jumlah-halaman]"), panjang = panel.querySelector("[data-paragraf-panjang]");
    var cetakan = document.getElementById("cetakan-halaman");
    var RATA_CSS = { kiri: "left", tengah: "center", kanan: "right", penuh: "justify" };
    var RATA_DARI = { left: "kiri", start: "kiri", center: "tengah", right: "kanan", end: "kanan", justify: "penuh" };
    var BLOK = /^(P|DIV|H[1-6]|LI|UL|OL|BLOCKQUOTE|PRE|TABLE|THEAD|TBODY|TR|TD|TH|SECTION|ARTICLE|HEADER|FOOTER|DL|DT|DD)$/;
    var PX_PER_CM = 96 / 2.54;

    // DOM (editor atau tempelan) -> daftar paragraf. tempel = HTML dari luar: spasi & baris barunya tidak berarti.
    function baca(akar, tempel) {
      var hasil = [], kini = null, putus = 0;
      function mulai(rata) { kini = { rata: rata, potongan: [] }; hasil.push(kini); }
      function tulis(t, gaya, rata) {
        if (!t) return;
        if (!kini) mulai(rata);
        for (; putus; putus--) mulai(kini.rata);
        var akhir = kini.potongan[kini.potongan.length - 1];
        if (akhir && !akhir.b === !gaya.b && !akhir.i === !gaya.i && !akhir.u === !gaya.u) { akhir.t += t; return; }
        var x = { t: t };
        ["b", "i", "u"].forEach(function (k) { if (gaya[k]) x[k] = 1; });
        kini.potongan.push(x);
      }
      function jalan(node, gaya, rata) {
        if (node.nodeType === 3) {
          var t = node.data.replace(/\u00a0/g, " ").replace(/\u200b/g, "");
          if (tempel) {
            t = t.replace(/\s+/g, " ");
            if (t === " " && (!kini || !kini.potongan.length)) return;
            tulis(t, gaya, rata);
          } else t.split("\n").forEach(function (baris, i) { if (i) { if (!kini) mulai(rata); putus++; } tulis(baris, gaya, rata); });
          return;
        }
        if (node.nodeType !== 1 && node.nodeType !== 11) return;
        var nama = node.nodeName.toUpperCase();
        if (/^(STYLE|SCRIPT|HEAD|TITLE|META|LINK|TEMPLATE|IMG|SVG)$/.test(nama)) return;
        if (nama === "BR") { if (!kini) mulai(rata); putus++; return; }
        var s = node.style || {};
        if (/^(B|STRONG|H[1-6]|TH)$/.test(nama)) gaya = { b: 1, i: gaya.i, u: gaya.u };
        if (/^(I|EM)$/.test(nama)) gaya = { b: gaya.b, i: 1, u: gaya.u };
        if (/^(U|INS)$/.test(nama)) gaya = { b: gaya.b, i: gaya.i, u: 1 };
        if (s.fontWeight || s.fontStyle || s.textDecoration || s.textDecorationLine) {
          var garis = s.textDecorationLine || s.textDecoration;
          gaya = { b: s.fontWeight ? (s.fontWeight === "bold" || +s.fontWeight >= 600) : gaya.b,
                   i: s.fontStyle ? s.fontStyle !== "normal" : gaya.i,
                   u: garis ? (gaya.u || /underline/.test(garis)) : gaya.u };
        }
        if (tempel && /mso-tab-count/.test(node.getAttribute && node.getAttribute("style") || "")) { tulis("\t", gaya, rata); return; }
        if (!BLOK.test(nama)) { Array.prototype.forEach.call(node.childNodes, function (a) { jalan(a, gaya, rata); }); return; }
        rata = RATA_DARI[(s.textAlign || node.getAttribute("align") || "").toLowerCase()] || rata;
        kini = null;
        putus = 0;
        if (!Array.prototype.some.call(node.children, function (a) { return BLOK.test(a.nodeName); }) &&
            (!tempel || node.childNodes.length)) mulai(rata);
        if (nama === "LI" && kini) {
          var nomor = node.parentNode && node.parentNode.nodeName === "OL" ? Array.prototype.indexOf.call(node.parentNode.children, node) + 1 + "." : "•";
          tulis(nomor + "\t", {}, rata);
        }
        Array.prototype.forEach.call(node.childNodes, function (a) { jalan(a, gaya, rata); });
        kini = null;
        putus = 0;
      }
      Array.prototype.forEach.call(akar.childNodes, function (a) { jalan(a, {}, "penuh"); });
      return hasil;
    }

    function isiPotongan(induk, potongan) {
      potongan.forEach(function (x) {
        var el = document.createTextNode(x.t);
        ["u", "i", "b"].forEach(function (k) { if (x[k]) { var b = document.createElement(k); b.appendChild(el); el = b; } });
        induk.appendChild(el);
      });
    }
    function bangun(p) {
      var el = document.createElement("p");
      el.style.textAlign = RATA_CSS[p.rata] || "justify";
      isiPotongan(el, p.potongan);
      if (!p.potongan.length) el.appendChild(document.createElement("br"));
      return el;
    }

    // ----- Pratinjau -----
    var ukur = document.createElement("div");       // tempat menghitung baris: lebar & huruf sama dengan kertas, tidak terlihat
    ukur.className = "kertas-ukur";
    ukur.setAttribute("aria-hidden", "true");
    function cm(nama) { return parseFloat(wadah.style.getPropertyValue(nama)); }

    function gambar(isi, sorot) {
      var ukuran = +form.elements.ukuran.value, spasi = +form.elements.spasi.value, berkop = form.elements.lanjutan.value === "berkop";
      var tinggiBaris = Math.round(ukuran * 23 * spasi) / 15;               // twip -> px; sama dengan naskah.tinggi_baris()
      wadah.style.setProperty("--baris", tinggiBaris + "px");
      wadah.style.setProperty("--huruf", '"' + form.elements.huruf.value + '", ' + (form.elements.huruf.value === "Arial" ? '"Liberation Sans", sans-serif' : '"Liberation Serif", Tinos, serif'));
      wadah.style.setProperty("--ukuran", ukuran + "pt");
      function muat(atas) { return Math.floor((cm("--tinggi") - cm(atas) - cm("--bawah")) * PX_PER_CM / tinggiBaris + 0.001); }

      wadah.replaceChildren(ukur);
      ukur.replaceChildren.apply(ukur, isi.map(bangun));
      var baris = Array.prototype.map.call(ukur.children, function (el) {
        return Math.max(1, Math.round(el.getBoundingClientRect().height / tinggiBaris));
      });
      var muatPertama = muat("--atas-berkop"), muatLain = muat(berkop ? "--atas-berkop" : "--atas-polos");
      var halaman = bagiHalaman(baris, muatPertama, muatLain), tuju = null;
      halaman.forEach(function (isiHalaman, h) {
        var f = cetakan.content.firstElementChild.cloneNode(true), polos = h > 0 && !berkop;
        if (polos) f.querySelector(".kertas-kop").remove();
        var area = f.querySelector(".kertas-teks");
        area.style.top = "var(" + (polos ? "--atas-polos" : "--atas-berkop") + ")";
        isiHalaman.forEach(function (b) {
          var jendela = document.createElement("div");                     // jendela setinggi n baris; sisa paragraf di halaman lain
          jendela.style.height = b.n * tinggiBaris + "px";
          var el = bangun(isi[b.p]);
          el.style.marginTop = -b.awal * tinggiBaris + "px";
          jendela.appendChild(el);
          area.appendChild(jendela);
          if (b.p === sorot) tuju = f;
        });
        f.querySelector("figcaption").textContent = "Halaman " + (h + 1);
        wadah.appendChild(f);
      });
      ukur.remove();
      info.textContent = halaman.length + " halaman";
      var lebih = baris.map(function (n, p) { return n > Math.min(muatPertama, muatLain) ? p : -1; }).filter(function (p) {
        return p >= 0 && halaman.filter(function (h) { return h.some(function (b) { return b.p === p; }); }).length > 1;
      });
      panjang.hidden = !lebih.length;
      panjang.replaceChildren.apply(panjang, lebih.map(function (p) {
        var el = document.createElement("p"), awal = isi[p].potongan.map(function (x) { return x.t; }).join("").trim();
        el.textContent = "Paragraf “" + awal.split(/\s+/).slice(0, 5).join(" ") + "…” lebih panjang dari satu halaman, jadi terbagi.";
        return el;
      }));
      skala();
      if (tuju && (tuju.offsetTop + tuju.offsetHeight < wadah.scrollTop + 80 || tuju.offsetTop > wadah.scrollTop + wadah.clientHeight - 80)) wadah.scrollTop = tuju.offsetTop - 16;
    }
    function skala() {
      var gaya = getComputedStyle(wadah), lebar = wadah.clientWidth - parseFloat(gaya.paddingLeft) - parseFloat(gaya.paddingRight);
      if (lebar > 0) wadah.style.setProperty("--skala", Math.min(1.25, lebar / (cm("--lebar") * PX_PER_CM)));
    }

    // ----- Editor -----
    var jeda = null;
    function sinkron() {
      var isi = baca(editor, false);
      simpanan.value = JSON.stringify(isi);
      editor.toggleAttribute("data-kosong", !pangkasNaskah(isi).length && isi.length < 2);
      return isi;
    }
    function letakKursor() {                        // urutan paragraf tempat kursor berada (setelah paragraf kosong di awal dibuang)
      var pilih = getSelection();
      if (!pilih.rangeCount || !editor.contains(pilih.anchorNode)) return -1;
      var r = document.createRange();
      r.setStart(editor, 0);
      r.setEnd(pilih.anchorNode, pilih.anchorOffset);
      var sebelum = baca(r.cloneContents(), false), awal = 0;
      while (awal < sebelum.length && !sebelum[awal].potongan.length) awal++;
      return sebelum.length - 1 - awal;
    }
    function segarkan() { gambar(pangkasNaskah(JSON.parse(simpanan.value || "[]")), letakKursor()); }
    function berubah() { sinkron(); clearTimeout(jeda); jeda = setTimeout(segarkan, 150); }
    function blokKursor() {
      var n = getSelection().anchorNode;
      if (!n || !editor.contains(n)) return null;
      n = n.nodeType === 1 ? n : n.parentElement;
      return n === editor ? n.firstElementChild || n : n;
    }
    function tombolAktif() {
      var blok = blokKursor();
      if (!blok) return;
      var rata = RATA_DARI[getComputedStyle(blok).textAlign] || "penuh";
      Array.prototype.forEach.call(form.querySelectorAll("[data-perintah]"), function (t) {
        t.setAttribute("aria-pressed", String(t.dataset.rata ? t.dataset.rata === rata : document.queryCommandState(t.dataset.perintah)));
      });
    }

    var awal = [];
    try { awal = JSON.parse(simpanan.value || "[]"); } catch (e) { /* isian ditolak server: mulai kosong */ }
    editor.replaceChildren.apply(editor, (awal.length ? awal : [{ rata: "penuh", potongan: [] }]).map(bangun));
    form.querySelector("[data-wadah-editor]").hidden = false;
    panel.hidden = false;
    try {
      document.execCommand("defaultParagraphSeparator", false, "p");
      document.execCommand("styleWithCSS", false, false);
    } catch (e) { /* abaikan */ }

    // Chrome menghidupkan lagi tebal/miring yang baru dimatikan setelah Enter: samakan dengan keadaan sebelum Enter
    var GAYA = ["bold", "italic", "underline"], sebelumEnter = null;
    function gayaKini() { return GAYA.map(function (k) { return document.queryCommandState(k); }); }
    function pulihkanGaya(gaya) {
      if (gaya) GAYA.forEach(function (k, i) { if (document.queryCommandState(k) !== gaya[i]) document.execCommand(k); });
    }
    editor.addEventListener("beforeinput", function (e) {
      sebelumEnter = e.inputType === "insertParagraph" ? gayaKini() : null;
    });
    editor.addEventListener("input", function () {
      pulihkanGaya(sebelumEnter);
      sebelumEnter = null;
      if (!editor.firstElementChild) {              // semua dihapus: selalu sisakan satu paragraf agar Enter membuat <p>
        var teks = editor.textContent, p = bangun({ rata: "penuh", potongan: teks ? [{ t: teks }] : [] });
        editor.replaceChildren(p);
        getSelection().collapse(p, teks ? 1 : 0);
      }
      berubah();
      tombolAktif();
    });
    editor.addEventListener("keydown", function (e) {
      if (e.key === "Tab" && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey) {
        e.preventDefault();
        document.execCommand("insertText", false, "\t");
      } else if (e.key === "Enter" && e.shiftKey && !e.isComposing) {       // satu jenis Enter saja: paragraf baru
        e.preventDefault();
        document.execCommand("insertParagraph");
      }
    });
    editor.addEventListener("drop", function (e) { if (!e.dataTransfer.types.includes("text/html")) return; e.preventDefault(); });
    editor.addEventListener("paste", function (e) {                         // dari Word/web: hanya teks, tebal/miring/garis bawah, dan rata
      var html = e.clipboardData.getData("text/html"), polos = e.clipboardData.getData("text/plain"), isi;
      if (!html && !polos) return;
      e.preventDefault();
      if (html) {
        isi = baca(new DOMParser().parseFromString(html, "text/html").body, true);
        isi.forEach(function (p) {
          var a = p.potongan[0], z = p.potongan[p.potongan.length - 1];
          if (a) { a.t = a.t.replace(/^ +/, ""); z.t = z.t.replace(/ +$/, ""); }
          p.potongan = p.potongan.filter(function (x) { return x.t; });
        });
      }
      if (!isi || !isi.length) isi = polos.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n").map(function (t) { return { rata: "penuh", potongan: t ? [{ t: t }] : [] }; });
      var kotak = document.createElement("div");
      if (isi.length === 1) isiPotongan(kotak, isi[0].potongan);
      else isi.forEach(function (p) { kotak.appendChild(bangun(p)); });
      document.execCommand("insertHTML", false, kotak.innerHTML);           // dibangun sendiri dari teks (sudah di-escape); Ctrl+Z tetap jalan
    });
    form.querySelector("[role=toolbar]").addEventListener("mousedown", function (e) { e.preventDefault(); });   // pilihan teks tidak hilang
    form.querySelector("[role=toolbar]").addEventListener("click", function (e) {
      var t = e.target.closest("[data-perintah]");
      if (!t) return;
      if (!editor.contains(getSelection().anchorNode)) editor.focus();
      var gaya = t.dataset.rata && getSelection().isCollapsed ? gayaKini() : null;       // mengubah rata tidak mengubah tebal/miring
      document.execCommand(t.dataset.perintah);
      pulihkanGaya(gaya);
      berubah();
      form.dispatchEvent(new Event("ubah-daftar"));
      tombolAktif();
    });
    document.addEventListener("selectionchange", function () { if (document.activeElement === editor) tombolAktif(); });
    ["huruf", "ukuran", "spasi", "lanjutan"].forEach(function (k) { form.elements[k].addEventListener("change", function () { hurufEditor(); segarkan(); }); });
    function hurufEditor() {
      editor.style.fontFamily = form.elements.huruf.value === "Arial" ? 'Arial, "Liberation Sans", sans-serif' : '"Times New Roman", "Liberation Serif", serif';
    }

    hurufEditor();
    sinkron();
    segarkan();
    if (window.ResizeObserver) new ResizeObserver(skala).observe(wadah);
    else window.addEventListener("resize", skala);
  })();

