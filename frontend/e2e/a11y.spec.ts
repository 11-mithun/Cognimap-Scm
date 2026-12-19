import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

// Needs backend on :8000 with a loaded pack and a planner user (E2E_EMAIL / E2E_PASSWORD), frontend on :3000.
// Fails on serious/critical axe findings (WCAG 2.0/2.1 A + AA). Prints every finding as JSON so it can be pasted into docs/VERIFICATION_LOG.md.
const PUBLIC = ["/", "/login", "/credits"];
const APP = ["/control", "/map", "/risk", "/sourcing", "/inventory", "/mro", "/compliance", "/carbon", "/analytics", "/copilot", "/models", "/shipments", "/admin"];
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

async function audit(page: any, path: string) {
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2500);
  const r = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  const found = r.violations.map((v: any) => ({ page: path, id: v.id, impact: v.impact, nodes: v.nodes.length, sample: v.nodes[0]?.target?.join(" ") }));
  console.log("AXE " + JSON.stringify({ page: path, violations: found }));
  return found.filter((f: any) => f.impact === "serious" || f.impact === "critical");
}

test("axe: public pages have no serious/critical violations", async ({ page }) => {
  const bad: any[] = [];
  for (const p of PUBLIC) bad.push(...(await audit(page, p)));
  expect(bad, JSON.stringify(bad, null, 1)).toEqual([]);
});

test("axe: signed-in pages have no serious/critical violations", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/control");
  const bad: any[] = [];
  for (const p of APP) bad.push(...(await audit(page, p)));
  expect(bad, JSON.stringify(bad, null, 1)).toEqual([]);
});
