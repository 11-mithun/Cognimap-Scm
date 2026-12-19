# Appendix D: API_SPEC (all under /api, JSON, Pydantic-validated, versioned via header `X-API-Version: 1`)
Auth: cookie (HttpOnly, Secure, SameSite=Lax) access+refresh. Roles: admin > planner > analyst > viewer; auditor = read-only incl. audit log.
Pagination: `?limit=&cursor=`. Errors: `{error:{code,message,request_id}}`. Rate limits: auth 5/min/IP, copilot 20/min/user, default 120/min/user.

| Area | Endpoints (role min) |
|---|---|
| Auth | POST /auth/login, /auth/refresh, /auth/logout, GET /auth/me |
| Health | GET /health, /health/feeds, /health/models |
| Stream | GET /stream (SSE; role-filtered events) |
| Network | GET /network/nodes?type=&tier=&bbox=, /network/nodes/{id}, /network/lanes, /network/shipments, POST /shipments/events (planner) |
| Risk | GET /risk/summary, /risk/ranking?type=&limit=, /risk/{entity}/{id}, /risk/{entity}/{id}/explain, POST /risk/scenario (planner) |
| Sourcing | GET /sourcing/alternates/{part_id}, POST /sourcing/lot-compare, POST /sourcing/optimise (planner), GET /sourcing/vendors, /sourcing/vendors/{id}/scorecard, GET /sourcing/spend, /sourcing/price-forecast/{part_id} |
| Inventory | GET /inventory/cases?kind=&status=, POST /inventory/cases/{id}/resolve (planner), GET /inventory/health, /inventory/phantom-demand |
| MRO | GET /mro/assets, /mro/stock, POST /mro/balance (planner), GET /mro/rul/{asset_id} |
| Compliance | GET /compliance/matrix?scheme=, /compliance/gaps, GET /traceability/{part_id}, /traceability/counterfeit |
| Carbon | GET /carbon/lanes, /carbon/suppliers, POST /carbon/lot |
| Analytics | GET/POST/PUT/DELETE /dashboards, GET /analytics/series?metric=, /analytics/improvement |
| Alerts | GET /alerts, POST /alerts/{id}/ack, GET /notifications, POST /notifications/read |
| Copilot | POST /copilot/chat (SSE streamed tokens + tool-call events), GET /copilot/history |
| Admin | GET/POST /admin/packs, POST /admin/packs/{name}/generate, /admin/packs/{name}/load, /admin/packs/swap, GET /admin/jobs, /admin/models, POST /admin/models/retrain, GET /admin/audit, /admin/users, POST /admin/users |
| Export | GET /export/snapshot (admin) |
Map, vehicle, routing, geocode and infra endpoints: see Appendix E (MAP_SPEC) section 7.
OpenAPI docs at /docs (disabled in production mode unless admin).
