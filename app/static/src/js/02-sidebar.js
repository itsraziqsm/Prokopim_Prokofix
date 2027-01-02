  /* ---------- 2. Sidebar ringkas / lebar (md ke atas) ---------- */
  var tombolSidebar = document.getElementById("tombol-sidebar");
  function perbaruiTombolSidebar() {
    if (!tombolSidebar) return;
    var ringkas = akar.dataset.sidebar === "ringkas";
    var label = ringkas ? "Lebarkan menu" : "Ciutkan menu";
    tombolSidebar.setAttribute("aria-expanded", String(!ringkas));
    var teks = tombolSidebar.querySelector("[data-label-sidebar]");
    if (teks) teks.textContent = label;
    tombolSidebar.setAttribute("aria-label", label);
    tombolSidebar.title = label;
  }
  if (tombolSidebar) {
    tombolSidebar.addEventListener("click", function () {
      akar.dataset.sidebar = akar.dataset.sidebar === "ringkas" ? "lebar" : "ringkas";
      try { localStorage.setItem("sidebar", akar.dataset.sidebar); } catch (e) {}
      perbaruiTombolSidebar();
    });
    perbaruiTombolSidebar();
    // Ctrl+Q: ciutkan/lebarkan sidebar (sama dengan tombol). Hanya saat sidebar tampil (md ke atas).
    document.addEventListener("keydown", function (e) {
      if (!e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.isComposing || e.repeat) return;
      if (e.code !== "KeyQ" && String(e.key).toLowerCase() !== "q") return;
      if (tombolSidebar.offsetParent === null) return;
      e.preventDefault();
      tombolSidebar.click();
    });
  }

