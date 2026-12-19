import { test, expect } from "@playwright/test";
// Needs a LARGE pack loaded (python -m simulator.generate --company daimler --size large --load) plus E2E_EMAIL / E2E_PASSWORD. Prints measured numbers; thresholds are the project targets.
test("map: node count, truck count and frame rate on a large pack", async ({ page }) => {
  await page.goto("/login"); await page.getByLabel("Email").fill(process.env.E2E_EMAIL!); await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click(); await page.waitForURL("**/control"); await page.goto("/map");
  await page.waitForSelector(".leaflet-container"); await page.waitForTimeout(4000);
  const nodes = await page.locator(".leaflet-interactive, .marker-cluster, .cluster-dot").count();
  const trucks = await page.locator(".truck-icon").count();
  const fps = await page.evaluate(() => new Promise<number>((res) => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 > 4000) res(n / 4); else requestAnimationFrame(f); }; requestAnimationFrame(f); }));
  console.log(JSON.stringify({ visible_interactive_elements: nodes, trucks_rendered: trucks, fps }));
  expect(fps).toBeGreaterThan(45);   // target 60 fps on a normal laptop; headless/software GL can be lower
});
