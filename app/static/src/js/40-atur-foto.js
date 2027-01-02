  /* ---------- 40. Atur letak foto di kartu profil (/akun): <div class="kp-foto" data-atur-foto="URL simpan"> ----------
     Tombol [data-geser-foto]: diseret = foto ikut bergeser; diklik = mode atur (seret fotonya langsung + bilah Perbesar),
     klik lagi = selesai; tombol panah = geser halus. Letak disimpan sendiri setiap kali dilepas.
     Nilainya CSS variable --fx, --fy (persen) & --fz (pembesaran) pada .kp-foto. */
  (function () {
    var wadah = document.querySelector("[data-atur-foto]");
    var img = wadah && wadah.querySelector("img"), tombol = wadah && wadah.querySelector("[data-geser-foto]");
    if (!img || !tombol || !window.PointerEvent) return;
    var kotakZoom = wadah.querySelector("[data-zoom-foto]"), zoom = kotakZoom.querySelector("input");
    var token = document.querySelector("input[name=csrf_token]").value;
    var gaya = getComputedStyle(img);
    var letak = { x: +gaya.getPropertyValue("--x"), y: +gaya.getPropertyValue("--y"), z: +gaya.getPropertyValue("--z") };
    var mode = false, seret = null, baruDiseret = false, jeda = null, antre = Promise.resolve();

    var jepit = function (n) { return Math.max(0, Math.min(100, n)); };
    var terapkan = function () {
      wadah.style.setProperty("--fx", letak.x);
      wadah.style.setProperty("--fy", letak.y);
      wadah.style.setProperty("--fz", letak.z);
    };
    // Geser sejauh dx, dy piksel. Bagian foto yang tersembunyi (lebih) = 100%, jadi foto tepat mengikuti kursor.
    var geser = function (dari, dx, dy) {
      if (!img.naturalWidth) return;
      var L = wadah.clientWidth, T = wadah.clientHeight;
      var skala = Math.max(L / img.naturalWidth, T / img.naturalHeight) * letak.z;
      var lebihX = img.naturalWidth * skala - L, lebihY = img.naturalHeight * skala - T;
      if (lebihX > 1) letak.x = jepit(dari.x - dx / lebihX * 100);
      if (lebihY > 1) letak.y = jepit(dari.y - dy / lebihY * 100);
      terapkan();
    };
    // Simpan berurutan (yang terakhir selalu menang); ditunda sebentar agar tombol panah tidak mengirim berkali-kali
    var simpan = function (tunda) {
      clearTimeout(jeda);
      jeda = setTimeout(function () {
        var data = new FormData();
        data.append("csrf_token", token);
        data.append("x", letak.x); data.append("y", letak.y); data.append("zoom", letak.z);
        antre = antre.then(function () {
          return fetch(wadah.getAttribute("data-atur-foto"), { method: "POST", body: data, credentials: "same-origin", keepalive: true });
        }).then(function (r) { return r.json(); }).then(function (j) { if (!j.ok) throw new Error(); })
          .catch(function () { window.notifikasi("Posisi foto gagal disimpan. Muat ulang halaman lalu coba lagi.", "galat"); });
      }, tunda || 0);
    };
    var aturMode = function (nyala) {
      mode = nyala;
      wadah.classList.toggle("kp-atur", mode);
      tombol.setAttribute("aria-pressed", mode ? "true" : "false");
      tombol.title = mode ? "Selesai" : "Atur posisi foto";
      tombol.querySelector("[data-ikon-geser]").hidden = mode;
      tombol.querySelector("[data-ikon-selesai]").hidden = !mode;
      kotakZoom.hidden = !mode;
    };

    wadah.addEventListener("pointerdown", function (e) {
      var diTombol = tombol.contains(e.target);
      baruDiseret = false;
      if (e.button || seret || kotakZoom.contains(e.target) || !(diTombol || mode)) return;
      seret = { id: e.pointerId, px: e.clientX, py: e.clientY, x: letak.x, y: letak.y, jalan: false };
      (diTombol ? tombol : wadah).setPointerCapture(e.pointerId);
    });
    wadah.addEventListener("pointermove", function (e) {
      if (!seret || e.pointerId !== seret.id) return;
      var dx = e.clientX - seret.px, dy = e.clientY - seret.py;
      if (!seret.jalan && Math.abs(dx) + Math.abs(dy) < 4) return;    // getaran kecil tetap dianggap klik
      seret.jalan = true;
      wadah.classList.add("kp-seret");
      geser(seret, dx, dy);
    });
    var lepas = function (e) {
      if (!seret || e.pointerId !== seret.id) return;
      baruDiseret = seret.jalan;
      seret = null;
      wadah.classList.remove("kp-seret");
      if (baruDiseret) simpan();
    };
    wadah.addEventListener("pointerup", lepas);
    wadah.addEventListener("pointercancel", lepas);
    tombol.addEventListener("click", function (e) {
      if (baruDiseret && e.detail) { baruDiseret = false; return; }   // klik bawaan browser setelah menyeret
      aturMode(!mode);
    });
    tombol.addEventListener("keydown", function (e) {
      var arah = { ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10] }[e.key];
      if (arah) { e.preventDefault(); geser({ x: letak.x, y: letak.y }, arah[0], arah[1]); simpan(400); }
      else if (e.key === "Escape" && mode) aturMode(false);
    });
    zoom.addEventListener("input", function () { letak.z = +zoom.value; terapkan(); simpan(400); });
    tombol.hidden = false;
  })();

