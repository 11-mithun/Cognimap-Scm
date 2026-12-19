import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";

// Flat config (ESLint 9). `next lint` was removed in Next 16, so `npm run lint` calls ESLint directly.
// Scope is wider than the old `next lint` default (which skipped hooks/, store/, e2e/ and tests/).
export default defineConfig([
  ...nextVitals,
  globalIgnores([".next/**", "node_modules/**", "out/**", "public/**", "next-env.d.ts", "test-results/**", "playwright-report/**"]),
  {
    rules: {
      "react-hooks/exhaustive-deps": "off",
      "@next/next/no-img-element": "off",
    },
  },
]);
