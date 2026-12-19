// Landing-page 3D probe, one viewer mounted at a time (software GL cannot render ten canvases at once):
// reload "/", scroll the i-th viewer placeholder to the centre, wait, check canvas + WebGL context + rendered colours; collect console warn/error.
import { chromium } from 'playwright-core';
import { PNG } from 'pngjs';
const base = 'http://localhost:3000', SEL = 'div.h-80.rounded-xl.bg-ink-800';
const browser = await chromium.launch({ executablePath: process.env.CH, headless: true, args: ['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'] });
const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
const logs = []; page.on('console', m => { if (['error','warning'].includes(m.type())) logs.push(m.type() + ': ' + m.text().slice(0, 220)); });
page.on('pageerror', e => logs.push('pageerror: ' + String(e).slice(0, 220)));
await page.goto(base + '/', { waitUntil: 'networkidle' });
const total = await page.locator(SEL).count(); const rows = [];
for (let i = 0; i < total; i++) {
  try {
    await page.goto(base + '/', { waitUntil: 'networkidle' });
    await page.locator(SEL).nth(i).evaluate(e => e.scrollIntoView({ block: 'center' }));
    await page.waitForTimeout(7000);
    const info = await page.evaluate(() => {
      const els = [...document.querySelectorAll('[role="img"][aria-label^="3D "]')]; const cy = innerHeight / 2;
      els.sort((a, b) => Math.abs(a.getBoundingClientRect().top + a.getBoundingClientRect().height / 2 - cy) - Math.abs(b.getBoundingClientRect().top + b.getBoundingClientRect().height / 2 - cy));
      const el = els[0]; if (!el) return null; const r = el.getBoundingClientRect(); const c = el.querySelector('canvas'); let gl = false, lost = null;
      if (c) { const g = c.getContext('webgl2') || c.getContext('webgl'); gl = !!g; lost = g ? g.isContextLost() : null; }
      return { label: el.getAttribute('aria-label'), canvas: !!c, gl, lost, x: Math.max(0, r.x), y: Math.max(0, r.y), w: Math.min(r.width, 700), h: Math.min(r.height, 400) };
    });
    if (!info) { rows.push({ i, mounted: false }); continue; }
    let colors = 0;
    if (info.canvas) { const png = PNG.sync.read(await page.screenshot({ clip: { x: info.x, y: info.y, width: info.w, height: info.h }, timeout: 60000 })); if (process.env.SAVE_DIR) (await import('node:fs')).writeFileSync(process.env.SAVE_DIR + '/viewer_' + i + '.png', PNG.sync.write(png)); const set = new Set(); for (let p = 0; p < png.data.length; p += 4 * 61) set.add((png.data[p] >> 3) + ',' + (png.data[p+1] >> 3) + ',' + (png.data[p+2] >> 3)); colors = set.size; }
    rows.push({ i, label: info.label, canvas: info.canvas, gl: info.gl, contextLost: info.lost, sampledColors: colors });
  } catch (e) { rows.push({ i, error: String(e).slice(0, 120) }); }
}
console.log('VIEWER_SLOTS', total, 'mounted+canvas', rows.filter(r => r.canvas).length, 'rendering(>8 colours)', rows.filter(r => r.sampledColors > 8).length);
rows.forEach(r => console.log(JSON.stringify(r)));
console.log('CONSOLE_WARN_ERR', logs.length); [...new Set(logs)].slice(0, 12).forEach(l => console.log('  ' + l));
await browser.close();
