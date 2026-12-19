import { test, expect, type Page } from "@playwright/test";
// Stress case from docs/MAP_SPEC.md: 1500 nodes + 200 trucks. A large pack has ~509 locations and ~157 vehicles, so this spec pads the two list endpoints inside the
// browser (deterministic clones with jittered coordinates); the backend and database are untouched. Needs a LARGE pack and E2E_EMAIL / E2E_PASSWORD (planner).
// Numbers measured with software rendering (PW_CHROMIUM_PATH set) are sandbox-only. Set E2E_STRICT=1 on a laptop to enforce the 45 fps interaction target.
const NODES = Number(process.env.E2E_NODES ?? 1500); const TRUCKS = Number(process.env.E2E_TRUCKS ?? 200);
const rng = (seed: number) => () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
type Row = { id: number; lat: number; lon: number } & Record<string, unknown>;
function pad(base: Row[], n: number, idBase: number, tag: (i: number) => Record<string, unknown>): Row[] {
  if (!base.length) return base;
  const r = rng(42); const out = base.slice();
  for (let i = 0; out.length < n; i++) { const b = base[i % base.length]; out.push({ ...b, ...tag(i), id: idBase + i, lat: clamp(b.lat + (r() - 0.5) * 3, 8.5, 34), lon: clamp(b.lon + (r() - 0.5) * 3, 69, 96) }); }
  return out;
}
async function padEndpoint(page: Page, glob: string, n: number, idBase: number, tag: (i: number) => Record<string, unknown>, keep?: (rows: Row[]) => void) {
  await page.route(glob, async (route) => {
    const res = await route.fetch(); const headers = { ...res.headers() }; delete headers["content-length"]; delete headers["content-encoding"];
    const rows = pad((await res.json()) as Row[], n, idBase, tag); keep?.(rows); await route.fulfill({ status: res.status(), headers, json: rows });
  });
}

test("map stress: 1500 nodes + 200 trucks, build time, idle fps, pan/zoom fps", async ({ page }) => {
  test.setTimeout(120_000);
  await padEndpoint(page, "**/network/nodes", NODES, 900_000, (i) => ({ name: `Synthetic node ${i}`, editable: false }));
  let vehicles: Row[] = [];
  await padEndpoint(page, "**/network/vehicles", TRUCKS, 800_000, (i) => ({ reg_no: `SYN-${i}`, illustrative: true }), (rows) => { vehicles = rows; });
  await page.goto("/login", { waitUntil: "networkidle" });
  // A click that lands before hydration is lost (fresh server, slow CPU), so fill + submit are retried until the redirect happens.
  await expect(async () => {
    await page.getByLabel("Email").fill(process.env.E2E_EMAIL!); await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
    await page.getByRole("button", { name: "Sign in" }).click(); await page.waitForURL("**/control", { timeout: 8000 });
  }).toPass({ timeout: 45_000 });
  await page.goto("/map");
  await page.waitForSelector(".leaflet-container");
  await page.waitForFunction((n) => performance.getEntriesByName("cm-nodes-ready").some((e) => ((e as PerformanceMark).detail?.nodes ?? 0) >= n), NODES, { timeout: 60_000 });
  await page.waitForTimeout(3000);
  if (process.env.E2E_DIAG_JS) await page.evaluate(process.env.E2E_DIAG_JS); // diagnostic hook: run a JS snippet before measuring (e.g. disable a style) to separate cost sources
  const out = await page.evaluate(async () => {
    const m = (window as unknown as { __cmap: { setView: (c: [number, number], z: number, o: object) => void; panBy: (p: [number, number], o: object) => void } }).__cmap;
    const mean = (a: number[]) => a.reduce((s, x) => s + x, 0) / Math.max(1, a.length);
    const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
    const measure = async (label: string, body: () => Promise<void>) => {
      const frames: number[] = []; const long: number[] = []; let last = performance.now(); let run = true;
      const tick = (t: number) => { frames.push(t - last); last = t; if (run) requestAnimationFrame(tick); }; requestAnimationFrame(tick);
      const po = new PerformanceObserver((l) => l.getEntries().forEach((e) => long.push(e.duration))); try { po.observe({ entryTypes: ["longtask"] }); } catch { /* longtask unsupported */ }
      await body(); run = false; po.disconnect(); frames.shift();
      const s = [...frames].sort((a, b) => a - b);
      return { label, fps: +(1000 / mean(frames)).toFixed(1), p95_frame_ms: +s[Math.floor(s.length * 0.95)].toFixed(1), max_frame_ms: +s[s.length - 1].toFixed(1), long_task_ms: +long.reduce((a, b) => a + b, 0).toFixed(0) };
    };
    const idle = await measure("idle", () => wait(4000));
    const steps = [
      await measure("zoom_7_mumbai_pune", async () => { m.setView([19.0, 73.0], 7, { animate: true }); await wait(1500); }),
      await measure("zoom_9_chennai_unclustered", async () => { m.setView([13.0, 80.2], 9, { animate: true }); await wait(1500); }),
      await measure("zoom_5_overview", async () => { m.setView([22.5, 79], 5, { animate: true }); await wait(1500); }),
      await measure("pan_loop", async () => { for (const d of [[200, 0], [0, 150], [-200, 0], [0, -150], [200, 0], [0, 150], [-200, 0], [0, -150]] as [number, number][]) { m.panBy(d, { animate: true }); await wait(450); } }), // in-bounds loop: a one-way pan leaves maxBounds and adds bounce-back animations
    ];
    const start = performance.getEntriesByName("cm-nodes-start").pop(); const ready = performance.getEntriesByName("cm-nodes-ready").pop();
    return { idle, steps, visible_markers: (ready as PerformanceMark | undefined)?.detail?.n ?? null, build_ms: start && ready ? +(ready.startTime - start.startTime).toFixed(0) : null,
      dom_nodes: document.querySelectorAll(".marker-cluster, .cluster-dot").length, trucks: document.querySelectorAll(".truck-icon").length, canvas_paths: document.querySelectorAll("canvas").length };
  });
  // Trucks use a 2D-translate marker subclass (see MapView): every static (synthetic) truck in view must still sit on its projected coordinates.
  // Real vehicles are excluded on purpose: the backend simulator keeps moving them, so they drift from the initial API response.
  const anchor = await page.evaluate(async (veh) => {
    const m = (window as unknown as { __cmap: { setView: (c: [number, number], z: number, o: object) => void; getContainer: () => HTMLElement; latLngToContainerPoint: (c: [number, number]) => { x: number; y: number } } }).__cmap;
    const fixed = veh.filter((v) => String(v.reg_no).startsWith("SYN-")); const byReg = new Map(fixed.map((v) => [String(v.reg_no), v])); const first = fixed[0];
    if (!first) return { checked: -1, max_px: 0 }; // no synthetic trucks (E2E_TRUCKS <= pack size)
    m.setView([first.lat, first.lon], 9, { animate: false }); await new Promise((r) => setTimeout(r, 800));
    const box = m.getContainer().getBoundingClientRect(); const errs: number[] = [];
    document.querySelectorAll<HTMLElement>(".leaflet-marker-icon[title]").forEach((el) => {
      const v = byReg.get(el.title); if (!v) return; const r = el.getBoundingClientRect();
      const cx = r.left + r.width / 2 - box.left, cy = r.top + r.height / 2 - box.top; if (cx < 0 || cy < 0 || cx > box.width || cy > box.height) return;
      const p = m.latLngToContainerPoint([v.lat as number, v.lon as number]); errs.push(Math.hypot(cx - p.x, cy - p.y));
    });
    return { checked: errs.length, max_px: +Math.max(0, ...errs).toFixed(2) };
  }, vehicles);
  console.log("TRUCK_ANCHOR " + JSON.stringify(anchor));
  if (anchor.checked >= 0) { expect(anchor.checked).toBeGreaterThan(0); expect(anchor.max_px).toBeLessThan(6); }
  const worst = out.steps.reduce((x, y) => (y.fps < x.fps ? y : x));
  console.log("STRESS_RESULT " + JSON.stringify({ nodes: NODES, trucks_target: TRUCKS, env: process.env.PW_CHROMIUM_PATH ? "sandbox-software-render" : "local", ...out, worst_step: worst.label, worst_fps: worst.fps }));
  expect(out.trucks).toBeGreaterThan(0); expect(out.build_ms).not.toBeNull();
  expect(out.build_ms as number).toBeLessThan(5000); expect(out.idle.fps).toBeGreaterThan(30);
  if (process.env.E2E_STRICT) expect(worst.fps).toBeGreaterThan(45);
});
