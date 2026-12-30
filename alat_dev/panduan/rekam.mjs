// Perekam video Panduan (alat PENGEMBANGAN). Menjalankan aplikasi demo lalu menggerakkan kursor
// tiruan yang halus (gaya video demo GitHub) dan menyimpan .webm per topik. Jalankan lewat rekam.sh.
import { createRequire } from "module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const PORT = process.argv[2] || "5099";
const DASAR = `http://127.0.0.1:${PORT}`;
const KELUAR = process.argv[3] || "keluar";
const AKUN = { pengguna: "dinda", sandi: "panduan-prokopim-9" };
const UK = { width: 1280, height: 800 };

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

async function gerak(page, x, y, durasi = 650) {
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
  await tidur(140);
  await page.mouse.down(); await tidur(90); await page.mouse.up();
  await tidur(180);
}
async function ketik(page, sel, teks) {
  await klik(page, sel);
  await page.locator(sel).first().fill("");
  await page.keyboard.type(teks, { delay: 85 });
  await tidur(250);
}

async function konteks(browser, state) {
  return browser.newContext({
    viewport: UK, deviceScaleFactor: 1, colorScheme: "light", reducedMotion: "no-preference",
    storageState: state, recordVideo: { dir: KELUAR, size: UK },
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

// ---------- Topik: Ganti kata sandi ----------
async function tGantiSandi(browser, state) {
  const ctx = await konteks(browser, state);
  const page = await ctx.newPage();
  await pergi(page, `${DASAR}/akun`); await tidur(900);
  await ketik(page, 'input[name=sandi_lama]', AKUN.sandi);
  await ketik(page, 'input[name=sandi_baru]', "prokopim-baru-27");
  await ketik(page, 'input[name=konfirmasi]', "prokopim-baru-27");
  await Promise.all([page.waitForNavigation().catch(() => {}),
                     klik(page, 'button:has-text("Simpan kata sandi")', 700)]);
  await suntik(page); await tidur(1600);  // tampilkan notifikasi sukses
  await simpan(ctx, page, "ganti-sandi");
}

async function main() {
  const browser = await chromium.launch();
  // Login sekali -> storageState (login tidak ikut terekam)
  const masuk = await browser.newContext({ viewport: UK });
  const p = await masuk.newPage();
  await p.goto(`${DASAR}/masuk`);
  await p.fill("input[name=nama_pengguna]", AKUN.pengguna);
  await p.fill("input[name=sandi]", AKUN.sandi);
  await Promise.all([p.waitForNavigation(), p.click('button[type=submit]')]);
  const state = await masuk.storageState();
  await masuk.close();

  await tGantiSandi(browser, state);
  await browser.close();
}
main().catch((e) => { console.error(e); process.exit(1); });
