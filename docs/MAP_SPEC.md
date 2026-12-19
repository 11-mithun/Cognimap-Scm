# Appendix E: MAP_SPEC: India Logistics Command Map (Leaflet)
Supersedes the MapLibre parts of FRONTEND_SPEC. Owner decision: Leaflet, dark India map, all locations markable/editable, rail/air/sea/road, placeable and trackable trucks.

## 1. Stack (all free, no API keys)
| Need | Choice | Notes |
|---|---|---|
| Framework | Next.js + TypeScript | Map component loaded with `dynamic(() => import(...), {ssr:false})` (Leaflet needs `window`) |
| Map | `leaflet` (imperative, no React wrapper) | MapView drives Leaflet directly (marker clusters, Geoman, rotated markers, per-frame truck updates need the imperative API); react-leaflet was removed 2026-11-18 |
| Dark basemap | CARTO Dark Matter raster tiles with a free API key (`NEXT_PUBLIC_CARTO_KEY`); without a key, OpenStreetMap standard tiles darkened by a CSS filter (frontend/lib/tiles.ts) | CARTO basemaps now REQUIRE a key (no account; free for non-commercial use up to 5M tile requests/month; attribution must stay visible; checked 2026-11-15 at docs.carto.com/faqs/carto-basemaps; request one at https://carto.com/basemaps/apikey). The OSM fallback is for light use only (OSMF tile usage policy); tile requests send an origin-only Referer because the site-wide `no-referrer` would be rejected. `NEXT_PUBLIC_TILE_URL` overrides the template (`{key}` is replaced by the key), e.g. if CARTO changes the style path. Always render attribution. |
| India boundaries | DataMeet maps GeoJSON (states, districts) | Draw the **official Indian boundary** overlay on top of the basemap (see section 9) |
| Edit/draw/drag | `@geoman-io/leaflet-geoman-free` | Replaces `leaflet-draw` (unmaintained) |
| Clustering | `leaflet.markercluster` | Needed for 1000+ nodes |
| Heatmap | `leaflet.heat` | Risk heat layer |
| Truck heading/animation | `leaflet-rotatedmarker` + own rAF interpolation | |
| Geometry maths | modular `@turf/*` (`along`, `length`, `nearest-point-on-line`, `bbox`, `great-circle`, `simplify`) | Do not import all of turf |
| Icons | `lucide-react` + custom SVG divIcons | |
| Search | Nominatim **proxied through our backend** | 1 req/s, User-Agent set, cache results in SQLite, no autocomplete-per-keystroke (debounce + min 3 chars) |
| Road routing | OSRM | Default: public demo server, throttled + cached. Upgrade: local OSRM (Docker) on a Geofabrik **regional** extract (southern + western zone) instead of all India |
| Rail routing | NetworkX graph built from OSM rail geometry | OSRM cannot route trains |
| Sea routing | `searoute` (pip, offline marine network) with great-circle fallback | |
| Air routing | Great circle (`@turf/great-circle`) | |
| Backend | FastAPI | |
| Live transport | **SSE** (server -> client). Socket.IO only if a true bidirectional need appears | Edits go via REST |
| Python geo | `shapely`, `pyproj`, `pyosmium` or Overpass; `searoute`; `networkx`; `geopandas` optional | Avoid loading the full India PBF into Pyrosm on a laptop (RAM); use regional extracts or Overpass by bbox |

Frontend install: `leaflet @geoman-io/leaflet-geoman-free leaflet.markercluster leaflet.heat leaflet-rotatedmarker @turf/along @turf/length @turf/nearest-point-on-line @turf/bbox @turf/great-circle @turf/simplify lucide-react` (+ `@types/leaflet`). Do NOT use `leaflet-routing-machine` (stale, we draw our own polylines from the backend route API) or `socket.io-client`.

## 2. Layers (each with a visibility switch, saved per user)
| Layer | Content | Source |
|---|---|---|
| Administrative | State, district boundaries | DataMeet GeoJSON |
| Locations | Plants, warehouses, dark warehouses, MRO depots, suppliers T1-T3, raw-material origins, cities | DB (editable) |
| Roads | National + state highways | OSM via Overpass/regional extract, simplified |
| Rail | Lines + stations | OSM (Overpass), simplified; station codes where available |
| Air | Airports, air-cargo hubs | OurAirports CSV (public domain) + OSM tags for cargo |
| Water | Seaports, inland ports | OSM + World Port Index (public domain) if available |
| Live operations | Trucks (and later trains/ships/flights simulated) | DB vehicles + SSE |
| Routing | Dispatch and delivery routes | OSRM / rail graph / searoute |
| Risk heat | Predicted risk | model outputs |
| Weather / disruptions / news | Open-Meteo points, event zones, news pins | live feeds |
Default load shows only what the zoom level needs; heavy layers (roads, rail) load by bbox and zoom threshold.

## 3. What clicking each object shows (right-side panel, not a basic popup)
| Object | Panel content |
|---|---|
| Truck | Vehicle and shipment details (section 4) |
| Railway station | Name, code, location, connected lines |
| Railway line | Route, connected stations |
| Airport | Name, IATA/ICAO, cargo facilities |
| Seaport | Name, cargo type, location, congestion/risk |
| Warehouse | Capacity, stock, available space, open orders |
| Delivery marker | Order ID, customer, destination |
| Route | Distance, ETA, assigned vehicle, mode, CO2e |
| Supplier / plant | Risk, performance, inventory, alternates (from main modules) |

## 4. Truck / vehicle tracking (core feature)
**Add vehicle flow**: `+ Add Vehicle` -> choose icon -> click the map (or type coordinates) -> fill vehicle number, order ID, cargo, weight, origin, destination, priority -> Save -> marker appears. Drag the marker to correct position (persisted). Click any time to inspect/edit.
**Panel fields**: vehicle no., status, driver, order/shipment ID, cargo, quantity/weight, origin, destination, dispatch time, ETA, distance remaining, priority, trip progress %, last known location (reverse-geocoded place name), next checkpoint, last position update (relative time), `position_source` badge, actions (View route, Edit shipment, Stop tracking).
**Position sources** (always labelled in UI): `simulated` (default demo), `manual` (user placed/dragged: "manually updated", never "live"), `device` (real GPS via API/phone page). Sample/seed data always shows "illustrative, not a real vehicle".
**Trip logic**: route polyline from the routing service; progress = distance along line (turf `nearest-point-on-line`); next checkpoint = next node on route; ETA = routing duration remaining + predicted delay from the delay model (not a constant); status transitions (planned, loading, in transit, delayed, at checkpoint, delivered).
**Real tracking option**: `/track` mobile page uses the browser Geolocation API and posts positions to `POST /api/vehicles/{id}/position` (needs HTTPS: the Cloudflare tunnel provides it). Lets you demo genuine live GPS with your own phone. Requires the driver/device token (role `device`), rate-limited.
**Sync**: every create/move/edit emits `vehicle.updated` over SSE; all pages (Control Tower, Sourcing, Alerts, Analytics) update.

## 5. Multimodal routing and ETA
| Mode | Route source | Duration |
|---|---|---|
| Road | OSRM (cached by origin/destination hash) | OSRM free-flow + predicted delay |
| Rail | NetworkX shortest path on OSM rail graph, station snapping | length / learned average speed per corridor from data (not a constant) |
| Sea | searoute (port to port) | length / vessel speed distribution from pack config |
| Air | great circle | distance / speed + handling time distribution |
Intermodal lane = chain of legs; carbon per leg uses the versioned factor table; cost/ETA per leg feed the optimiser. Fallbacks when a public service is down: last cached route, then straight-line with detour ratio learned from cached OSRM results; always flagged "approximate".

## 6. Infrastructure data (never in the zip)
`python -m ingest.infra --region south|west|all` downloads and builds `data/infra/*.geojson` and loads `infra_features` (+ SQLite R-Tree index for bbox queries). Steps: fetch (Overpass in tiles with backoff, or Geofabrik regional PBF via pyosmium) -> filter (highway=motorway/trunk/primary where `ref` NH/SH; railway=rail + station; aeroway=aerodrome; harbour/port) -> simplify (turf/shapely tolerance by zoom) -> store -> export zoom-level tiles to GeoJSON chunks. Airports from OurAirports CSV, ports from OSM (+ WPI optional). Idempotent, resumable, cached; respects Overpass/Nominatim policies. Generated files are gitignored.

## 7. API additions
`GET /api/infra?layer=&bbox=&zoom=` | `GET/POST/PUT/DELETE /api/locations` (planner+, audited) | `GET/POST/PUT/DELETE /api/vehicles` | `POST /api/vehicles/{id}/position` (planner or device token) | `GET /api/vehicles/{id}` (panel data) | `POST /api/routes` (origin, destination, mode) | `GET /api/geocode?q=` and `/api/reverse?lat=&lon=` (cached Nominatim proxy) | SSE events: `vehicle.updated`, `location.updated`, `route.updated`.

## 8. Data model additions
- `vehicles`(id, pack_id, reg_no, type, driver, device_id NULLABLE, status, icon, lat, lon, heading, speed, position_source[simulated|manual|device], last_position_at)
- `vehicle_positions`(id, vehicle_id, ts, lat, lon, speed, source) - pruned (keep recent days; aggregates kept)
- `shipments` add: vehicle_id, cargo, quantity, weight_t, priority, dispatch_at, eta, distance_remaining_km, next_checkpoint, route_id, origin_loc_id, dest_loc_id
- `routes`(id, pack_id, mode, origin, dest, geometry GeoJSON, distance_km, duration_s, source, cached_at, hash)
- `infra_features`(id, kind[highway|rail_line|rail_station|airport|seaport|inland_port|boundary], name, code, props JSON, geometry GeoJSON, minx,miny,maxx,maxy) + `infra_rtree` (SQLite R*Tree)
- `locations` add: editable, updated_by, updated_at (every edit audited)

## 9. Compliance and limits
- Always show basemap and data attributions (CARTO, OpenStreetMap contributors, OurAirports, DataMeet).
- Respect Nominatim (1 req/s, identify app, cache), Overpass (throttle), OSRM public server (best-effort, cache and throttle; never hammer).
- **India boundary**: global basemaps draw boundaries from their own sources, which may differ from India's official depiction (J&K, Ladakh, Arunachal). India has rules on how the country's map is depicted. For a demo shown to Indian companies, draw the official-depiction boundary GeoJSON as an overlay above the tiles and use only that for state/country outlines. Verify the dataset against Survey of India depiction and the current rules before sharing the link widely.
- GPS: no real GPS exists unless a device or the `/track` phone page posts positions. Everything else is simulated and labelled.

## 10. Performance
`preferCanvas: true`; markercluster for nodes; only vehicles in the viewport are animated; vehicle updates coalesced to <= 4 per second and applied in one rAF; heavy polylines simplified per zoom; infra loaded by bbox + zoom; tile cache headers; marker icons are SVG divIcons cached by type; layers mounted lazily; Web Worker for turf-heavy work. Budget: 60 fps with 1500 nodes + 200 moving trucks on the target laptop.

**Stress test (2026-11-15):** `e2e/perf-1500.spec.ts` pads the node and vehicle endpoints to 1500 / 200 in the browser and measures build time, idle fps and four pan/zoom steps, then checks that static trucks sit exactly on their coordinates. Software-render sandbox: build 26-49 ms, idle 60 fps, zoom 43-57 fps, pan loop 32-48 fps. Trucks are 2D-translate markers (Leaflet's translate3d promoted each marker to its own compositor layer). Run with `E2E_STRICT=1` on the target laptop to enforce the 45 fps interaction floor. See docs/VERIFICATION_LOG.md pass 4.

## 11. Tests
Playwright: add a vehicle by click, drag it, edit shipment, open the panel; assert the other page shows the update via SSE; layer toggles; viewport loading; route service fallback; role guard (viewer cannot add or drag); `/track` posting with a token; boundary overlay present. Unit: ETA calc, progress along route, simplification, bbox queries.
