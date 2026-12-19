import Notice from "@/components/Notice";
import { tileConfig } from "@/lib/tiles";
import creditsFile from "@/public/assets.credits.json";
type Credit = { id: string; title?: string; author?: string; licence?: string; licenceUrl?: string; source?: string; changes?: string };
export default function Credits() {
  const items = (creditsFile as { credits: Credit[] }).credits;
  const tileCredit = tileConfig().provider === "osm" ? "Map tiles © OpenStreetMap contributors (OpenStreetMap standard tile layer, used under the OSMF tile usage policy)." : "Map tiles © OpenStreetMap contributors, © CARTO (CARTO Basemaps, free API key, non-commercial use).";
  return (
    <main className="mx-auto max-w-3xl p-6">
      <h1 className="mb-2 text-2xl font-semibold">Credits &amp; licences</h1><Notice />
      <h2 className="mb-2 mt-6 text-lg font-medium">3D models and images</h2>
      <ul className="space-y-2">{items.map((c) => (<li key={c.id} className="card text-sm"><b>{c.title || c.id}</b>{c.author && <> by {c.author}</>}{c.licence && <> — {c.licenceUrl ? <a className="text-accent underline" href={c.licenceUrl} rel="noreferrer noopener" target="_blank">{c.licence}</a> : <span className="text-accent">{c.licence}</span>}</>}{c.source && <> · <a className="underline" href={c.source} rel="noreferrer noopener" target="_blank">source</a></>}{c.changes && <div className="text-slate-400">Changes: {c.changes}</div>}</li>))}</ul>
      <h2 className="mb-2 mt-6 text-lg font-medium">Data and open-source components</h2>
      <p className="text-sm text-slate-300">{tileCredit} Map, routing and geocoding data © OpenStreetMap contributors (ODbL); routes computed by the OSRM public demo server (reasonable non-commercial use, at most 1 request per second, cached) and places by Nominatim (1 request per second, cached, no autocomplete). Weather data by <a className="underline" href="https://open-meteo.com/">Open-Meteo.com</a> (CC BY 4.0, non-commercial use). News signal: GDELT. Commodity series: World Bank Pink Sheet. Airports: OurAirports (public domain). Boundaries: India boundaries by DataMeet India community (CC BY 4.0). Emission factors: GLEC Framework v3.2 (air), Smart Freight Centre India Default GHG Emission Values v1.2 (road, rail), CEA CO2 Baseline Database v22.0 (grid) in a versioned table. Open-source: Next.js, React, Leaflet, Leaflet-Geoman, ECharts, Zustand, TanStack Query, GSAP (GreenSock no-charge licence), Lenis, react-three-fiber, three.js, FastAPI, SQLAlchemy, LightGBM, scikit-learn, SHAP, ONNX Runtime, SciPy/HiGHS.</p>
      <p className="mt-2 text-sm text-slate-300">Typeface: Inter (SIL Open Font License 1.1), self-hosted via Fontsource.</p>
      <p className="mt-4 text-sm text-slate-400">All company data is synthetic and labelled “modelled on public information”. Location seeds are public facility coordinates, approximate, and not surveyed.</p>
    </main>
  );
}
