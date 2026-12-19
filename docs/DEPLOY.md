# Deploy guide (free tier)

**Frontend → Vercel (free).** Import `frontend/` as a Next.js project. Env: `NEXT_PUBLIC_API_URL=https://<your-tunnel>.trycloudflare.com`. By default (no key, no paid service), the map uses the **darkened OpenStreetMap layer** (`© OpenStreetMap contributors`). Optional overrides: `NEXT_PUBLIC_CARTO_KEY` (free CARTO basemaps key from https://carto.com/basemaps/apikey) and `NEXT_PUBLIC_TILE_URL` (tile template override, `{key}` replaced by the key; keeps `"OpenStreetMap contributors, CARTO"` attribution). `NEXT_PUBLIC_*` values are compiled in, so redeploy after changing them; any client tile key is visible in the browser by design. The app is `noindex` and shows the synthetic/not-affiliated notice everywhere.

**Backend → your laptop + Cloudflare Quick Tunnel (free).**
```bash
cd backend && pip install -r requirements.txt
cp ../.env.example ../.env     # set JWT_SECRET (openssl rand -hex 32), CORS_ORIGINS=https://<app>.vercel.app, APP_ENV=production
python cli.py bootstrap-admin --email you@example.com      # prompts for password
DEMO_CODE=choose-a-code python cli.py seed-demo            # read-only viewer; put DEMO_CODE in .env
python -m simulator.generate --company daimler --seed 42 --size medium --load
python -m ml.train --pack daimler && python -c "from ml.scoring import score_pack; score_pack(1)"
python -m export.snapshot                                   # refresh frontend/public/demo-snapshot.json, commit it
uvicorn asgi:app --host 0.0.0.0 --port 8000
cloudflared tunnel --url http://localhost:8000              # prints the https URL for NEXT_PUBLIC_API_URL
```
Cookies use `SameSite=None; Secure` in production so the Vercel origin can call the tunnel. Quick Tunnel URLs change on restart: update the Vercel env var, redeploy. When the backend is offline the UI falls back to **Demo Mode** (the committed snapshot, read-only).

**Optional:** `ollama pull qwen2.5:1.5b` for the copilot LLM (structured answers work without it). Set `LOW_POWER_MODE=true` to slow the live tick and disable scheduled feeds. Bounded workers: `MAX_WORKERS=2`.
**Optional benchmarks:** download AI4I 2020 / DataCo / USAID / C-MAPSS / M5 into `data/benchmarks/` (never committed); the Admin page shows which are detected.

- Security: with `APP_ENV=production` the backend refuses to start unless `JWT_SECRET` is at least 32 characters and not a placeholder (generate one with `openssl rand -hex 32`), so a forgotten secret cannot go live.
