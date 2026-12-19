// A/B look probe: A = main tree (three 0.182), B = scratch copy (three 0.165). Same static frame (reduced motion), one viewer at a time.
import { chromium } from 'playwright-core';
import { PNG } from 'pngjs';
import fs from 'fs';
const [A, B, out] = process.argv.slice(2); fs.mkdirSync(out, { recursive: true });
const SEL = 'div.h-80.rounded-xl.bg-ink-800';
const browser = await chromium.launch({ executablePath: process.env.CH, headless: true, args: ['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'] });
const lum = (r, g, b) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
function stats(buf) {
  const p = PNG.sync.read(buf), { width: w, height: h, data: d } = p;
  const px = (x, y) => { const i = (y * w + x) * 4; return [d[i], d[i + 1], d[i + 2]]; };
  const cs = [px(2, 2), px(w - 3, 2), px(2, h - 3), px(w - 3, h - 3)]; const bg = [0, 1, 2].map(k => Math.round(cs.reduce((s, c) => s + c[k], 0) / 4));
  const L = [], seen = new Set();
  for (let i = 0; i < w * h; i++) { const r = d[i * 4], g = d[i * 4 + 1], b = d[i * 4 + 2]; seen.add((r >> 3) << 10 | (g >> 3) << 5 | (b >> 3)); if (Math.max(Math.abs(r - bg[0]), Math.abs(g - bg[1]), Math.abs(b - bg[2])) > 12) L.push(lum(r, g, b)); }
  L.sort((x, y) => x - y); const n = L.length;
  return { w, h, colors: seen.size, coverage: +(n / (w * h)).toFixed(3), meanLum: n ? +(L.reduce((s, x) => s + x, 0) / n).toFixed(1) : 0, p95Lum: n ? +L[Math.floor(n * 0.95)].toFixed(1) : 0, bg };
}
function mad(b1, b2) { const p = PNG.sync.read(b1), q = PNG.sync.read(b2); if (p.width !== q.width || p.height !== q.height) return -1; let s = 0; for (let i = 0; i < p.data.length; i += 4) s += (Math.abs(p.data[i] - q.data[i]) + Math.abs(p.data[i + 1] - q.data[i + 1]) + Math.abs(p.data[i + 2] - q.data[i + 2])) / 3; return +(s / (p.width * p.height)).toFixed(2); }
async function shot(base, i) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' }); const page = await ctx.newPage(); const logs = [];
  page.on('console', m => { if (['error', 'warning'].includes(m.type())) logs.push(m.type() + ': ' + m.text().slice(0, 160)); });
  try {
    await page.goto(base + '/', { waitUntil: 'networkidle', timeout: 90000 });
    await page.locator(SEL).nth(i).evaluate(e => e.scrollIntoView({ block: 'center' })); await page.waitForTimeout(8000);
    const info = await page.evaluate(() => { const els = [...document.querySelectorAll('[role="img"][aria-label^="3D "]')]; const cy = innerHeight / 2; els.sort((a, b) => Math.abs(a.getBoundingClientRect().top + a.getBoundingClientRect().height / 2 - cy) - Math.abs(b.getBoundingClientRect().top + b.getBoundingClientRect().height / 2 - cy)); const el = els[0]; if (!el) return null; const r = el.getBoundingClientRect(); return { label: el.getAttribute('aria-label'), canvas: !!el.querySelector('canvas'), x: Math.max(0, r.x), y: Math.max(0, r.y), w: Math.min(r.width, 700), h: Math.min(r.height, 400) }; });
    if (!info || !info.canvas) return { info, buf: null, logs };
    const buf = await page.screenshot({ clip: { x: info.x, y: info.y, width: info.w, height: info.h }, timeout: 90000 });
    return { info, buf, logs };
  } catch (e) { return { info: null, buf: null, logs: [String(e).slice(0, 140)] }; } finally { await ctx.close(); }
}
const total = await (async () => { const c = await browser.newContext({ viewport: { width: 1280, height: 800 } }); const p = await c.newPage(); await p.goto(A + '/', { waitUntil: 'networkidle', timeout: 90000 }); const n = await p.locator(SEL).count(); await c.close(); return n; })();
console.log('VIEWER_SLOTS', total);
for (let i = 0; i < total; i++) {
  const a = await shot(A, i), b = await shot(B, i); const label = (a.info?.label || b.info?.label || 'viewer' + i).replace(/[^a-z0-9]+/gi, '_');
  if (a.buf) fs.writeFileSync(`${out}/A182_${i}_${label}.png`, a.buf); if (b.buf) fs.writeFileSync(`${out}/B165_${i}_${label}.png`, b.buf);
  const sa = a.buf ? stats(a.buf) : null, sb = b.buf ? stats(b.buf) : null;
  console.log(JSON.stringify({ i, label, A182: sa, B165: sb, lumRatio_A_over_B: sa && sb && sb.meanLum ? +(sa.meanLum / sb.meanLum).toFixed(3) : null, meanAbsDiff: a.buf && b.buf ? mad(a.buf, b.buf) : null, consoleA: a.logs.length, consoleB: b.logs.length }));
  if (a.logs.length || b.logs.length) console.log('  console:', JSON.stringify([...new Set([...a.logs, ...b.logs])].slice(0, 4)));
}
await browser.close();
