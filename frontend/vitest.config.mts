import { defineConfig } from "vitest/config";
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

// ESM config (.mts): __dirname does not exist here, so derive the project root from import.meta.url.
const root = dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  test: { environment: "jsdom", include: ["tests/**/*.test.ts"] },
  resolve: { alias: { "@": root } },
});
