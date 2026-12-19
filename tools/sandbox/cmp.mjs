// cmp.mjs REF.png CAND.png -> full / centre-crop mean abs diff, luminance mean+std, and high-pass (7x7 box) text-visibility energy + correlation vs the reference
import fs from 'fs'; import { PNG } from 'pngjs';
const [a, b] = process.argv.slice(2).map(f => PNG.sync.read(fs.readFileSync(f)));
if (a.width !== b.width || a.height !== b.height) { console.log(JSON.stringify({ error: 'size mismatch' })); process.exit(1); }
const W = a.width, H = a.height;
const lumArr = p => { const o = new Float64Array(W * H); for (let i = 0; i < W * H; i++) o[i] = 0.2126 * p.data[i * 4] + 0.7152 * p.data[i * 4 + 1] + 0.0722 * p.data[i * 4 + 2]; return o; };
function box(l, r) { const S = new Float64Array((W + 1) * (H + 1)); for (let y = 0; y < H; y++) { let row = 0; for (let x = 0; x < W; x++) { row += l[y * W + x]; S[(y + 1) * (W + 1) + x + 1] = S[y * (W + 1) + x + 1] + row; } }
  const o = new Float64Array(W * H); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const x0 = Math.max(0, x - r), x1 = Math.min(W, x + r + 1), y0 = Math.max(0, y - r), y1 = Math.min(H, y + r + 1); o[y * W + x] = (S[y1 * (W + 1) + x1] - S[y0 * (W + 1) + x1] - S[y1 * (W + 1) + x0] + S[y0 * (W + 1) + x0]) / ((x1 - x0) * (y1 - y0)); } return o; }
const la = lumArr(a), lb = lumArr(b), ba = box(la, 3), bb = box(lb, 3);
function region(x0, y0, x1, y1) { let sad = 0, n = 0, sa = 0, sb = 0, qa = 0, qb = 0, ea = 0, eb = 0, sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0;
  for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) { const k = y * W + x, i = k * 4;
    sad += (Math.abs(a.data[i] - b.data[i]) + Math.abs(a.data[i + 1] - b.data[i + 1]) + Math.abs(a.data[i + 2] - b.data[i + 2])) / 3;
    sa += la[k]; sb += lb[k]; qa += la[k] * la[k]; qb += lb[k] * lb[k]; const ha = la[k] - ba[k], hb = lb[k] - bb[k]; ea += Math.abs(ha); eb += Math.abs(hb); sx += ha; sy += hb; sxx += ha * ha; syy += hb * hb; sxy += ha * hb; n++; }
  const ma = sa / n, mb = sb / n, cov = sxy / n - (sx / n) * (sy / n), va = sxx / n - (sx / n) ** 2, vb = syy / n - (sy / n) ** 2;
  return { mad: +(sad / n).toFixed(2), meanRef: +ma.toFixed(1), meanCand: +mb.toFixed(1), sdRef: +Math.sqrt(qa / n - ma * ma).toFixed(1), sdCand: +Math.sqrt(qb / n - mb * mb).toFixed(1), hpRef: +(ea / n).toFixed(2), hpCand: +(eb / n).toFixed(2), hpRatio: +(eb / ea).toFixed(2), hpCorr: +(cov / Math.sqrt(va * vb)).toFixed(3) }; }
console.log(JSON.stringify({ full: region(0, 0, W, H), centre: region(W >> 2, H >> 2, (W * 3) >> 2, (H * 3) >> 2), plaque: region(180, 115, 300, 170) }));
