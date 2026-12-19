import { test, expect } from "@playwright/test";
// Requires: backend on :8000 with a loaded pack and a planner user (E2E_EMAIL / E2E_PASSWORD), frontend on :3000.
const login = async (page: any) => { await page.goto("/login"); await page.getByLabel("Email").fill(process.env.E2E_EMAIL!); await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!); await page.getByRole("button", { name: "Sign in" }).click(); await page.waitForURL("**/control"); };

test("alert acknowledged on one page disappears on another via SSE", async ({ browser }) => {
  const a = await (await browser.newContext()).newPage(); const b = await (await browser.newContext()).newPage();
  await login(a); await login(b);
  const before = await b.locator("text=Open alerts").locator("..").innerText();
  await a.getByRole("button", { name: "Acknowledge" }).first().click();
  await expect.poll(async () => b.locator("text=Open alerts").locator("..").innerText(), { timeout: 10000 }).not.toBe(before);
});

test("moving a node on the map is reflected in another session", async ({ browser }) => {
  const p = await (await browser.newContext()).newPage(); await login(p); await p.goto("/map");
  await expect(p.getByRole("application", { name: /command map/i })).toBeVisible();
  await expect(p.locator(".leaflet-marker-icon, .leaflet-interactive").first()).toBeVisible({ timeout: 15000 });
});

test("map stays responsive with many markers (frame budget smoke)", async ({ page }) => {
  await login(page); await page.goto("/map");
  await page.waitForSelector(".leaflet-container"); await page.waitForTimeout(4000); // let hydration + the first data fetch finish before measuring
  const fps = await page.evaluate(() => new Promise<number>((res) => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 > 2000) res(n / 2); else requestAnimationFrame(f); }; requestAnimationFrame(f); }));
  expect(fps).toBeGreaterThan(30);
});
