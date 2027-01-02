// Menggabungkan sumber app/static/src/js/ menjadi app/static/js/app.js (npm run build:js, atau watch:js = ulangi setiap ada perubahan).
// Berkas disambung apa adanya menurut urutan.json: semuanya berada di SATU fungsi (_awal.js membuka, _akhir.js menutup), jadi
// variabel & fungsi tetap dipakai bersama dan urutannya penting. Tanpa dependensi.
import { readFileSync, watch, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { Script } from "node:vm";

const akar = fileURLToPath(new URL("..", import.meta.url));
const sumber = join(akar, "app/static/src/js");
const hasil = join(akar, "app/static/js/app.js");

function gabung() {
  const urutan = JSON.parse(readFileSync(join(sumber, "urutan.json"), "utf8"));
  // Akhir baris Windows disamakan supaya isi (dan tanda ?v=) tidak bergantung pada komputer pembuatnya
  const isi = urutan.map((nama) => readFileSync(join(sumber, nama), "utf8").replaceAll("\r\n", "\n")).join("");
  new Script(isi, { filename: "app.js" });            // salah ketik = berhenti di sini (beserta nomor barisnya), app.js lama tidak tertimpa
  writeFileSync(hasil, isi);
  console.log(`app.js: ${urutan.length} berkas, ${Buffer.byteLength(isi)} byte`);
}

gabung();
if (process.argv.includes("--pantau")) {
  let tunda;
  watch(sumber, () => {
    clearTimeout(tunda);
    tunda = setTimeout(() => {
      try { gabung(); } catch (galat) { console.error(galat.stack); }
    }, 100);
  });
  console.log("Memantau app/static/src/js ... (Ctrl+C untuk berhenti)");
}
