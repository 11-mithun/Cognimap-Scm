// usage: node shots.mjs <outDir> <baseUrl>   (env: PW_CHROMIUM_PATH, PW_CHROMIUM_ARGS, E2E_EMAIL, E2E_PASSWORD)
import { chromium } from "/home/claude/work/cognimap-scm/frontend/node_modules/playwright-core/index.mjs";
import fs from "node:fs";
const [outDir, base = "http://localhost:3000"] = process.argv.slice(2);
fs.mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM_PATH, args: (process.env.PW_CHROMIUM_ARGS || "").split(" ").filter(Boolean) });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, reducedMotion: "reduce", colorScheme: "dark", locale: "en-IN", timezoneId: "Asia/Kolkata" });
let page = await ctx.newPage();
page.setDefaultNavigationTimeout(60000);
ctx.setDefaultTimeout(60000);
const FREEZE = "canvas{visibility:hidden!important}*,*::before,*::after{caret-color:transparent!important;scroll-behavior:auto!important}";
const done = [];
async function shot(name, settle = 500) {
  await page.addStyleTag({ content: FREEZE });
  await page.waitForTimeout(settle);
  await page.screenshot({ path: `${outDir}/${name}.png` });
  done.push(name);
}
await page.goto(base + "/", { waitUntil: "load" });
await page.waitForTimeout(2500);
const h = await page.evaluate(() => document.documentElement.scrollHeight);
const n = Math.min(Math.ceil(h / 900), 14);
for (let i = 0; i < n; i++) {
  await page.evaluate((y) => window.scrollTo(0, y), i * 900);
  await shot(`landing-${String(i).padStart(2, "0")}`, 600);
}
await page.close(); // frees the landing page's software-GL canvases before the next navigation
page = await ctx.newPage();
page.setDefaultNavigationTimeout(60000);
await page.goto(base + "/login", { waitUntil: "load" });
await page.waitForTimeout(1200);
await shot("login");
await page.getByLabel("Email").focus();
await shot("login-focus", 300);
await page.getByLabel("Email").fill(process.env.E2E_EMAIL);
await page.getByLabel("Password").fill(process.env.E2E_PASSWORD);
await page.getByRole("button", { name: "Sign in" }).click();
await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 30000 });
for (const route of ["control", "risk", "compliance", "inventory"]) {
  await page.goto(`${base}/${route}`, { waitUntil: "load" });
  await page.locator("main").first().waitFor({ state: "visible", timeout: 30000 });
  await page.waitForTimeout(3500);
  await shot(`app-${route}`, 300);
}
await browser.close();
console.log("SHOTS_OK", done.length, done.join(","));
