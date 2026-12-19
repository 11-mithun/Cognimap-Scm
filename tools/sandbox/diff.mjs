// usage: node diff.mjs <dirA> <dirB> <diffOut>   -> per-image mismatched pixels (pixelmatch threshold 0.1, AA ignored)
import fs from "node:fs";
import pngjs from "pngjs";
import pixelmatch from "pixelmatch";
const { PNG } = pngjs;
const [a, b, out] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
let bad = 0;
for (const f of fs.readdirSync(a).filter((x) => x.endsWith(".png")).sort()) {
  if (!fs.existsSync(`${b}/${f}`)) { console.log(f.padEnd(26), "MISSING_IN_B"); bad++; continue; }
  const A = PNG.sync.read(fs.readFileSync(`${a}/${f}`)), B = PNG.sync.read(fs.readFileSync(`${b}/${f}`));
  if (A.width !== B.width || A.height !== B.height) { console.log(f.padEnd(26), `SIZE_DIFF ${A.width}x${A.height} vs ${B.width}x${B.height}`); bad++; continue; }
  const D = new PNG({ width: A.width, height: A.height });
  const n = pixelmatch(A.data, B.data, D.data, A.width, A.height, { threshold: 0.1, includeAA: false });
  console.log(f.padEnd(26), String(n).padStart(8), ((100 * n) / (A.width * A.height)).toFixed(3) + "%");
  if (n) { fs.writeFileSync(`${out}/${f}`, PNG.sync.write(D)); bad++; }
}
console.log("DIFF_IMAGES_WITH_DIFFERENCES", bad);
