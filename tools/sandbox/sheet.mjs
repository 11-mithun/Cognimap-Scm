// sheet.mjs OUT.png IN1.png IN2.png ... [zoom]  -> pictures side by side (zoom = centre crop at 2x)
import fs from 'fs'; import { PNG } from 'pngjs';
const args = process.argv.slice(2); const zoom = args[args.length - 1] === 'zoom'; const out = args[0]; const ins = args.slice(1, zoom ? -1 : undefined);
const tiles = ins.map(f => PNG.sync.read(fs.readFileSync(f))).map(p => { if (!zoom) return p; const q = new PNG({ width: p.width, height: p.height }), x0 = p.width >> 2, y0 = p.height >> 2;
  for (let y = 0; y < p.height; y++) for (let x = 0; x < p.width; x++) { const si = ((y0 + (y >> 1)) * p.width + (x0 + (x >> 1))) * 4, di = (y * p.width + x) * 4; for (let k = 0; k < 4; k++) q.data[di + k] = p.data[si + k]; } return q; });
const W = tiles.reduce((s, t) => s + t.width, 0) + (tiles.length - 1) * 4, H = Math.max(...tiles.map(t => t.height)); const o = new PNG({ width: W, height: H }); o.data.fill(255);
let ox = 0; for (const t of tiles) { PNG.bitblt(t, o, 0, 0, t.width, t.height, ox, 0); ox += t.width + 4; } fs.writeFileSync(out, PNG.sync.write(o)); console.log('wrote', out, W + 'x' + H);
