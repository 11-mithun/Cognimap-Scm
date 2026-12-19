import { defineConfig } from "@playwright/test";

// PW_CHROMIUM_PATH lets you point Playwright at an existing Chromium/Chrome binary (useful where the Playwright browser CDN is unreachable).
// PW_CHROMIUM_ARGS adds launch flags, e.g. "--no-sandbox --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader".
const exe = process.env.PW_CHROMIUM_PATH;
const args = (process.env.PW_CHROMIUM_ARGS || "").split(" ").filter(Boolean);

export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL: process.env.E2E_URL || "http://localhost:3000",
    launchOptions: exe ? { executablePath: exe, args } : {},
  },
  timeout: 60000,
});
