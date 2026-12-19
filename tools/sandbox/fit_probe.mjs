// fit probe (pass 9): one landing viewer at a time, reduced motion (static frames, no auto-rotation), the camera is orbited in STEPS azimuth steps by
// dragging the canvas (OrbitControls: a drag of clientHeight/STEPS px turns the camera by 360/STEPS degrees; damping makes the angle approximate).
// Per step: clip screenshot of the viewer, plus a background shot of the same clip with every canvas hidden, so the mask is exactly the model pixels
// (no corner-colour guess, page gradients cancel out). Reports fill (model pixels / frame), the model bounding box, the smallest clearance to a frame edge
// and the number of model pixels inside a 2 px edge band (clipping). Usage: CH=/tmp/chromium node fit_probe.mjs BASE OUT [PREFIX]; ONLY=0,3 limits viewers.
import { chromium } from 'playwright-core'; import { PNG } from 'pngjs'; import fs from 'fs';
const [base, out, prefix = 'FIT'] = process.argv.slice(2); fs.mkdirSync(out, { recursive: true });
const SEL = 'div.h-80.rounded-xl.bg-ink-800', STEPS = +(process.env.STEPS || 12), THR = +(process.env.THR || 10);
const browser = await chromium.launch({ executablePath: process.env.CH, headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const ONLY = process.env.ONLY ? process.env.ONLY.split(',').map(Number) : null;

function analyse(shot, bg) {
  const a = PNG.sync.read(shot), b = PNG.sync.read(bg); const { width: w, height: h } = a; if (b.width !== w || b.height !== h) return null;
  let n = 0, x0 = w, y0 = h, x1 = -1, y1 = -1, edge2 = 0;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = (y * w + x) * 4;
    if (Math.max(Math.abs(a.data[i] - b.data[i]), Math.abs(a.data[i + 1] - b.data[i + 1]), Math.abs(a.data[i + 2] - b.data[i + 2])) > THR) {
      n++; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; if (x < 2 || y < 2 || x >= w - 2 || y >= h - 2) edge2++;
    }
  }
  if (!n) return { w, h, fill: 0, bboxW: 0, bboxH: 0, clearance: Math.min(w, h), edge2: 0 };
  return { w, h, fill: n / (w * h), bboxW: (x1 - x0 + 1) / w, bboxH: (y1 - y0 + 1) / h, clearance: Math.min(x0, y0, w - 1 - x1, h - 1 - y1), edge2 };
}
async function run(i) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' }); const page = await ctx.newPage(); const logs = [];
  page.on('console', m => { if (['error', 'warning'].includes(m.type())) logs.push(m.type() + ': ' + m.text().slice(0, 160)); }); page.on('pageerror', e => logs.push('pageerror: ' + String(e).slice(0, 160)));
  try {
    await page.goto(base + '/', { waitUntil: 'networkidle', timeout: 90000 });
    await page.locator(SEL).nth(i).evaluate(e => e.scrollIntoView({ block: 'center' })); await page.waitForTimeout(8000);
    const info = await page.evaluate(() => {
      const els = [...document.querySelectorAll('[role="img"][aria-label^="3D "]')]; const cy = innerHeight / 2;
      els.sort((a, b) => Math.abs(a.getBoundingClientRect().top + a.getBoundingClientRect().height / 2 - cy) - Math.abs(b.getBoundingClientRect().top + b.getBoundingClientRect().height / 2 - cy));
      const el = els[0]; if (!el) return null; const r = el.getBoundingClientRect();
      return { label: el.getAttribute('aria-label'), canvas: !!el.querySelector('canvas'), x: r.x, y: r.y, w: r.width, h: r.height };
    });
    if (!info || !info.canvas) return { info, steps: [], logs };
    const clip = { x: Math.max(0, info.x), y: Math.max(0, info.y), width: Math.min(info.w, 700), height: Math.min(info.h, 400) };
    const cx = info.x + info.w / 2, cy = info.y + info.h / 2, dx = info.h / STEPS; const steps = []; const label = info.label.replace(/[^a-z0-9]+/gi, '_');
    // background: same clip with canvases hidden (the model is the only difference)
    const st = await page.addStyleTag({ content: 'canvas{visibility:hidden !important}' }); await page.waitForTimeout(300);
    const bg = await page.screenshot({ clip, timeout: 90000 }); await st.evaluate(e => e.remove()); await page.waitForTimeout(300);
    for (let k = 0; k < STEPS; k++) {
      if (k > 0) { await page.mouse.move(cx, cy); await page.mouse.down(); await page.mouse.move(cx + dx, cy, { steps: 8 }); await page.mouse.up(); await page.waitForTimeout(2200); }
      const shot = await page.screenshot({ clip, timeout: 90000 }); fs.writeFileSync(`${out}/${prefix}_${i}_${label}_${String(k).padStart(2, '0')}.png`, shot);
      steps.push(analyse(shot, bg));
    }
    return { info, label, steps, logs };
  } catch (e) { return { info: null, steps: [], logs: [String(e).slice(0, 160)] }; } finally { await ctx.close(); }
}
const total = await (async () => { const c = await browser.newContext({ viewport: { width: 1280, height: 800 } }); const p = await c.newPage(); await p.goto(base + '/', { waitUntil: 'networkidle', timeout: 90000 }); const n = await p.locator(SEL).count(); await c.close(); return n; })();
const all = [];
for (let i = 0; i < total; i++) {
  if (ONLY && !ONLY.includes(i)) continue; const r = await run(i); const s = r.steps.filter(Boolean);
  if (!s.length) { console.log(JSON.stringify({ i, label: r.label || null, error: true, console: r.logs.slice(0, 2) })); continue; }
  const f = s.map(x => x.fill); const q = n => +n.toFixed(3);
  const sum = { i, label: r.label, frame: `${Math.round(s[0].w)}x${Math.round(s[0].h)}`, steps: s.length, fillMean: q(f.reduce((a, b) => a + b, 0) / f.length), fillMin: q(Math.min(...f)), fillMax: q(Math.max(...f)),
    bboxWMax: q(Math.max(...s.map(x => x.bboxW))), bboxHMax: q(Math.max(...s.map(x => x.bboxH))), clearanceMinPx: Math.min(...s.map(x => x.clearance)), edge2Total: s.reduce((a, x) => a + x.edge2, 0), console: r.logs.length };
  console.log(JSON.stringify(sum)); all.push({ ...sum, steps: s });
}
fs.writeFileSync(`${out}/${prefix}_summary.json`, JSON.stringify(all, null, 1)); await browser.close();
