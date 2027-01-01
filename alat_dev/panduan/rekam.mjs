// Perekam video Panduan (alat PENGEMBANGAN). Menjalankan aplikasi demo lalu menggerakkan kursor
// tiruan yang halus (gaya video demo GitHub) dan menyimpan .webm per topik. Jalankan lewat rekam.sh.
import { createRequire } from "module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const PORT = process.argv[2] || "5099";
const DASAR = `http://127.0.0.1:${PORT}`;
const KELUAR = process.argv[3] || "keluar";
const AKUN = { pengguna: "dinda", sandi: "panduan-prokopim-9" };
// Jendela sengaja kecil (960 x 600) agar tulisan di video besar const UK = { width: 1280, height: 800 }; terbaca; direkam 1,5x lebih rapat supaya tetap tajam.
const UK = { width: 960, height: 600 };
const RAPAT = 1.5;
const UK_VIDEO = { width: UK.width * RAPAT, height: UK.height * RAPAT };

const tidur = (ms) => new Promise((r) => setTimeout(r, ms));
const mulus = (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2); // easeInOutQuad

// Kursor tiruan + riak klik, disuntik ke setiap halaman (Playwright tidak merekam kursor asli).
const SKRIP_KURSOR = `
(() => {
  if (window.__kursor) return;
  const c = document.createElement('div');
  c.id = '__kursor';
  c.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;width:22px;height:22px;margin:-2px 0 0 -2px;pointer-events:none;transition:transform .05s linear;';
  c.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M2 2 L2 17 L6.5 13 L9.5 19 L12 18 L9 12 L15 12 Z" fill="#111827" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  document.documentElement.appendChild(c);
  window.__kursor = c;
  const taruh = (x, y) => { c.style.transform = 'translate(' + x + 'px,' + y + 'px)'; };
  taruh(window.innerWidth/2, window.innerHeight/2);
  addEventListener('mousemove', (e) => taruh(e.clientX, e.clientY), true);
  addEventListener('mousedown', (e) => {
    const r = document.createElement('div');
    r.style.cssText = 'position:fixed;z-index:2147483646;left:' + e.clientX + 'px;top:' + e.clientY + 'px;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;border:2px solid #2563eb;pointer-events:none;opacity:.9;transition:all .4s ease-out;';
    document.documentElement.appendChild(r);
    requestAnimationFrame(() => { r.style.transform = 'scale(2.6)'; r.style.opacity = '0'; });
    setTimeout(() => r.remove(), 450);
  }, true);
})();`;

let POS = { x: UK.width / 2, y: UK.height / 2 };

async function gerak(page, x, y, durasi = 470) {
  const n = Math.max(12, Math.round(durasi / 16));
  const x0 = POS.x, y0 = POS.y;
  for (let i = 1; i <= n; i++) {
    const t = mulus(i / n);
    await page.mouse.move(x0 + (x - x0) * t, y0 + (y - y0) * t);
    await tidur(16);
  }
  POS = { x, y };
}
async function keKe(page, sel, durasi) {
  const el = page.locator(sel).first();
  await el.scrollIntoViewIfNeeded();
  const b = await el.boundingBox();
  await gerak(page, b.x + b.width / 2, b.y + b.height / 2, durasi);
  return el;
}
async function klik(page, sel, durasi) {
  await keKe(page, sel, durasi);
  await tidur(90);
  await page.mouse.down(); await tidur(70); await page.mouse.up();
  await tidur(120);
}
async function ketik(page, sel, teks) {
  await klik(page, sel);
  await page.locator(sel).first().fill("");
  await page.keyboard.type(teks, { delay: 55 });
  await tidur(160);
}

async function konteks(browser, state) {
  return browser.newContext({
    viewport: null, colorScheme: "light", reducedMotion: "no-preference",
    storageState: state, recordVideo: { dir: KELUAR, size: UK_VIDEO },
  });
}
// Kursor tiruan disuntik ULANG setiap navigasi (DOM baru menghapusnya); guard mencegah ganda.
async function suntik(page) { await page.evaluate(SKRIP_KURSOR); POS = { x: UK.width / 2, y: UK.height / 2 }; }
async function pergi(page, url) { await page.goto(url); await suntik(page); }
async function simpan(ctx, page, nama) {
  const vid = page.video();
  await page.close(); await ctx.close();
  const p = await vid.path();
  const fs = require("fs");
  fs.renameSync(p, `${KELUAR}/${nama}.webm`);
  console.log("OK", nama);
}

// Pindahkan kursor tiruan ke dalam <dialog open> (top layer) agar tetap terlihat di atas panel modal.
async function keDialog(page) {
  await page.evaluate(() => {
    const k = document.getElementById("__kursor"), d = document.querySelector("dialog[open]");
    if (k && d) d.appendChild(k);
  });
}
async function klikNav(page, sel, durasi) {   // klik yang berpindah halaman
  await Promise.all([page.waitForNavigation().catch(() => {}), klik(page, sel, durasi)]);
  await suntik(page);
}

// ---------- 1. Membuka halaman / alat ----------
async function tBukaHalaman(browser, state) {
  const ctx = await konteks(browser, state);
  const page = await ctx.newPage();
  await pergi(page, `${DASAR}/`); await tidur(700);
  await keKe(page, 'nav[aria-label="Navigasi utama"] a[href="/"]', 400); await tidur(250);
  await keKe(page, 'nav[aria-label="Navigasi utama"] a[href="/arsip"]', 350); await tidur(250);
  await klikNav(page, 'nav[aria-label="Navigasi utama"] a[href="/alat"]', 400); await tidur(800);
  await klik(page, '[data-kartu-kategori="berita"]', 500); await tidur(1100);   // kartu membesar, alatnya masuk
  await klikNav(page, '#berita a[href="/buat-spt"]', 500); await tidur(1200);
  await simpan(ctx, page, "buka-halaman");
}

// ---------- 2. Mengubah dokumen yang sudah dibuat ----------
async function tUbahDokumen(browser, state) {
  const ctx = await konteks(browser, state);
  const page = await ctx.newPage();
  await pergi(page, `${DASAR}/arsip`); await tidur(750);
  await klikNav(page, 'table a[href^="/liputan/"]', 500); await tidur(800);
  const judul = await keKe(page, 'input[name=judul]', 500);
  await judul.click(); await page.keyboard.press("End");
  await page.keyboard.type(" (Revisi)", { delay: 55 }); await tidur(350);
  await Promise.all([page.waitForNavigation().catch(() => {}),
                     klik(page, 'button:has-text("Buat ulang Word")', 550)]);
  await suntik(page); await tidur(2600);   // proses + hasil
  await simpan(ctx, page, "ubah-dokumen");
}

// ---------- 3. Membuka panel pencarian ----------
async function tPencarian(browser, state) {
  const ctx = await konteks(browser, state);
  const page = await ctx.newPage();
  await pergi(page, `${DASAR}/`); await tidur(700);
  await klik(page, "[data-buka-cari]", 480);
  await page.waitForSelector("#dialog-cari[open]"); await tidur(250);
  await keDialog(page);
  await klik(page, "#cari-global", 300);
  await page.keyboard.type("rapat koordinasi", { delay: 70 });
  await page.waitForSelector("#cari-daftar a, #cari-daftar [role=option]", { timeout: 4000 }).catch(() => {});
  await tidur(900);
  await keKe(page, "#cari-daftar a, #cari-daftar [role=option]", 500); await tidur(1200);
  await simpan(ctx, page, "pencarian");
}

// ---------- 4. Melebarkan menu samping ----------
async function tSidebar(browser, state) {
  const ctx = await konteks(browser, state);
  const page = await ctx.newPage();
  await pergi(page, `${DASAR}/`); await tidur(900);
  await klik(page, "#tombol-sidebar", 500); await tidur(2000);   // sidebar melebar: label + direktori
  await simpan(ctx, page, "lebarkan-sidebar");
}

// ---------- 5. Ganti kata sandi (TERAKHIR: mengubah sandi memutar sesi -> cookie demo mati) ----------
async function tGantiSandi(browser, state) {
  const ctx = await konteks(browser, state);
  const page = await ctx.newPage();
  await pergi(page, `${DASAR}/akun`); await tidur(650);
  await ketik(page, 'input[name=sandi_lama]', AKUN.sandi);
  await ketik(page, 'input[name=sandi_baru]', "prokopim-baru-27");
  await ketik(page, 'input[name=konfirmasi]', "prokopim-baru-27");
  await Promise.all([page.waitForNavigation().catch(() => {}),
                     klik(page, 'button:has-text("Simpan kata sandi")', 520)]);
  await suntik(page); await tidur(1300);   // tampilkan notifikasi sukses
  await simpan(ctx, page, "ganti-sandi");
}

async function main() {
  // Kerapatan dipasang lewat argumen Chromium + viewport: null; deviceScaleFactor Playwright tidak ikut ke rekaman video
  const browser = await chromium.launch({
    args: [`--force-device-scale-factor=${RAPAT}`, `--window-size=${UK.width},${UK.height}`, "--hide-scrollbars"],
  });
  // Login sekali -> storageState (login tidak ikut terekam)
  const masuk = await browser.newContext({ viewport: UK });
  const p = await masuk.newPage();
  await p.goto(`${DASAR}/masuk`);
  await p.fill("input[name=nama_pengguna]", AKUN.pengguna);
  await p.fill("input[name=sandi]", AKUN.sandi);
  await Promise.all([p.waitForNavigation(), p.click('button[type=submit]')]);
  const state = await masuk.storageState();
  await masuk.close();

  const hanya = process.argv[4];   // opsional: rekam satu topik saja
  const topik = {
    "buka-halaman": tBukaHalaman, "ubah-dokumen": tUbahDokumen, "pencarian": tPencarian,
    "lebarkan-sidebar": tSidebar, "ganti-sandi": tGantiSandi,
  };
  for (const [nama, fn] of Object.entries(topik)) {
    if (hanya && hanya !== nama) continue;
    await fn(browser, state);
  }
  await browser.close();
}
main().catch((e) => { console.error(e); process.exit(1); });
