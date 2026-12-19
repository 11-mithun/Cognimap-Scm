# Appendix F: FRONTEND_SPEC
Next.js App Router + TS + Tailwind + shadcn/ui (+21st.dev-style hero/sections) + GSAP/Lenis (landing, lazy island) + Zustand + TanStack Query + Leaflet, imperative (see MAP_SPEC.md) + ECharts/d3 + R3F (GLB only, lazy).

## Route map
`/` landing (public) | `/credits` (public, generated from assets.credits.json) | `/login` | `/app` control tower | `/app/network` | `/app/risk` | `/app/sourcing` | `/app/inventory` | `/app/mro` | `/app/compliance` | `/app/carbon` | `/app/analytics` | `/app/copilot` | `/app/alerts` | `/app/admin` (admin only). Route guards by role (server + client).

## Design system
Dark-first, restrained RGB accents: cyan (info), violet (model/AI), green (ok), amber (warn), red (critical). Tokens as CSS variables; one status palette reused on map, charts, badges. Glass surfaces only for floating panels. Fonts: display (e.g. Space Grotesk/Sora), body (Inter), numbers tabular (JetBrains Mono / tabular-nums). Motion: transform/opacity only, 150-300 ms, `prefers-reduced-motion` respected. Skeletons, no blocking spinners; streaming text for copilot.
Every metric: tooltip with plain-language meaning, "Why?" drill-down, freshness timestamp, confidence. Empty/loading/error state on every view.

## Map
All map behaviour (Leaflet, layers, editing, truck tracking, routing, infra data, performance, tests) is specified in `Appendix E (MAP_SPEC)`. Side panel tabs: Overview, Risk drivers, Inventory, Orders, Alternates, Carbon, Traceability, Shipment (for vehicles).

## Pages (what each must show)
- Control tower: KPIs (expected loss INR, at-risk parts, late shipments, open alerts, phantom flags, localisation %), map, live feed, top risks.
- Risk: ranking table (virtual), driver chart (SHAP), scenario sliders (labelled override), what-if.
- Sourcing: part picker -> alternates, lot comparison (waterfall of cost delta), split optimiser result with constraints status, vendor scorecards, spend treemap, price band chart.
- Inventory: case queue with evidence, ledger-vs-count drift charts, phantom demand view.
- MRO: asset RUL, stock vs target per depot, transfer-vs-buy suggestion.
- Compliance: PLI/indigenous matrix heatmap, gap-to-threshold, traceability graph (force/tiered), counterfeit path highlight.
- Carbon: per lane/supplier/lot, mode split, carbon-vs-cost frontier.
- Analytics: drag/resize widget dashboards, chart types (Sankey, network, calendar heatmap, waterfall, radar, cumulative savings, small multiples), save/share per user, "how it improved" baseline vs platform.
- Copilot: chat with tool-call trace and source chips.
- Admin: pack generate/load/swap with live progress, model registry and retrain, users/roles, audit, system health (Doctor).

## Landing page (build in phase 8; scenes 1-12)
Scroll-driven (Lenis + GSAP ScrollTrigger), each scene reveals in sequence. 1 Opening shot uses the interim relief image (/img/india-relief-interim.webp, 148 KB; the 2.4 MB source PNG is in frontend/assets-src/) with animated route lines drawn over it; title | 2 The Blind Spot (shipment halts, red node) | 3 Before (spreadsheets montage, hours-lost counter) | 4 Awakening (tiers light up) | 5 Sense (weather/news/ports stream) | 6 Predict (risk glows + confidence) | 7 Decide (split allocation, lot delta) | 8 Trust (phantom stock fades, counterfeit path) | 9 Timeline: Before / Today / With CogniMap | 10 Pack swap demo (Daimler -> Hitachi) | 11 Proof + security + model cards | 12 CTA. Assets from `assets.manifest.json` with fallbacks. Performance: LCP < 2.5 s, lazy R3F canvas (IntersectionObserver), posters for video, no layout shift.
**Landing architecture (2026-11-15):** `app/page.tsx` is a Server Component (static HTML, hero entrance in pure CSS, hero image preloaded with `priority`). Two small client islands: `SceneModel` mounts a WebGL viewer only ~80 px before it scrolls into view (three.js chunks and the WebGL context are not loaded at page load), and `LandingMotion` loads Lenis + GSAP ScrollTrigger after `load` + idle (hero parallax, scene reveals on opacity/transform only so content stays in the accessibility tree and find-in-page; skipped for `prefers-reduced-motion` and Save-Data). The page is complete without JS. Fonts: Inter is self-hosted via `@fontsource-variable/inter` (no Google Fonts request).

## Performance rules
Route code splitting, dynamic import for map/charts/R3F, virtualised tables, debounced SSE updates, Web Workers for heavy transforms, image/video lazy loading, bundle budget per route (< 250 KB gz excluding map/3D chunks).

## Portfolio-mode requirements (link shared privately with companies)
- Global footer + landing + pack banner: "Independent personal project. Not affiliated with or endorsed by Daimler, Bosch, Hitachi, Zoho or any company named. All company data is synthetic, modelled on public information."
- `noindex` meta, `X-Robots-Tag: noindex, nofollow`, `robots.txt` Disallow: /. No analytics trackers; no third-party cookies.
- Demo access: landing is open to anyone with the link; the app requires a viewer account. Seed a read-only `viewer` demo user with a short access code shown on the resume/message, rotated on request. Write actions disabled for viewers.
- `/credits` page lists every asset's author, licence, source and changes (assets.credits.json).
