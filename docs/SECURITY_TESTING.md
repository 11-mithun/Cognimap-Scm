# Appendix G: SECURITY and TESTING
## Security controls
Argon2id hashes; JWT access 15 min + rotating refresh (HttpOnly Secure SameSite cookies); RBAC enforced in dependencies on every route and SSE; SQLAlchemy ORM/bound params only; Pydantic validation + size limits; SlowAPI rate limits (stricter on auth/copilot/admin); CSRF token on cookie-auth mutations; strict CSP, HSTS, X-Content-Type-Options, frame-ancestors none, CORS allow-list (Vercel domain + localhost); upload limits + schema validation, never execute uploads, temp-dir isolation, path-traversal guard; secrets only in `.env`; append-only audit log (logins, pack swaps, role changes, resolutions); PII redaction before storing/vectorising copilot chats; prompt-injection defence for copilot (tools allow-listed, args validated, retrieved text treated as data); dependency audit (`pip-audit`, `npm audit`); account lockout/backoff; admin bootstrap via CLI only (no default password).
## Tests
| Layer | Tools | Must cover |
|---|---|---|
| Backend unit | pytest, Hypothesis | services, validators, optimiser constraints, carbon math |
| API | pytest + httpx | every route, role x endpoint matrix, error shapes |
| ML | pytest | schema, leakage, metric gates vs baseline, reproducibility (seeded) |
| Optimiser | pytest | known-answer cases; every solution re-checked against constraints |
| Security | pytest + scripts | SQLi/XSS/path traversal payloads, auth bypass, token replay, rate limits |
| Frontend | Vitest + Testing Library | components, stores, SSE handler |
| E2E | Playwright | login, map layers, live update across 2 pages, pack swap round-trip, role guards |
| Performance | Lighthouse CI, k6/Locust | LCP, API p95, SSE fan-out, SQLite query plans |
| A11y | axe | keyboard + contrast |
CI: lint (ruff, eslint, tsc), tests, audits, build. Pack-swap round-trip test (small size): daimler -> hitachi, assert nodes, graph, models, pages updated.

**Dependency audit (2026-11-18):** after the migration to Next 16.4.6 + React 19.3.1 + echarts 6.1.0 (react-leaflet removed, R3F 9, drei 10), `npm audit --omit=dev` reports **0 vulnerabilities** across 122 production dependencies (before: next critical, postcss high, echarts moderate; 15.5.x would not have cleared it because the advisory range for next runs to 16.3.0-preview). The image optimizer is still disabled (`images.unoptimized`); the app uses no Server Actions, middleware/proxy, rewrites, i18n, remote image patterns or custom server. The full audit (incl. dev dependencies) shows 21 high findings, 0 critical, 0 moderate: all in the picomatch family (picomatch, micromatch, fast-glob, tinyglobby, fdir, chokidar/anymatch, sucrase, tailwindcss 3, typescript-eslint, vite/vitest), build-time tooling only; npm lists no patched picomatch release (range `*`). Revisit when one exists (or on a Tailwind 4 / ESLint 10 migration). Candidate CI gate: `npm audit --omit=dev --audit-level=high`. Re-run on 2026-11-21 after the Tailwind 4.3.5 migration (+@tailwindcss/postcss, autoprefixer removed): `npm ci`, the full `npm audit` and `npm audit --omit=dev --audit-level=high` all report 0 vulnerabilities.
