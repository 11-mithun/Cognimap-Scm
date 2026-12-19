"""One-off / scheduled ingest CLI (needs internet).  python -m ingest.run <task> [args]
  refine                       geocode seed rows via cached Nominatim (1 req/s), flag >5 km disagreements
  airports                     OurAirports CSV -> infra_features
  overpass road|rail S,W,N,E   OSM motorways/trunk or rail for a bbox (state/corridor sized)
  boundaries <geojson-url>     official state boundaries (e.g. a DataMeet GeoJSON URL)
  feeds                        Open-Meteo, GDELT, World Bank Pink Sheet, Comtrade preview"""
import json, sys
from services.packs import active_pack_id


def run(task: str, *args) -> dict:
    pid = active_pack_id()
    if task == "refine":
        from ingest.infra import refine_locations; return refine_locations(pid)
    if task == "airports":
        from ingest.infra import ingest_airports; return {"airports": ingest_airports()}
    if task == "overpass":
        from ingest.infra import ingest_overpass; return {args[0]: ingest_overpass(args[0], tuple(map(float, args[1].split(","))))}
    if task == "boundaries":
        from ingest.infra import ingest_boundaries; return {"boundaries": ingest_boundaries(args[0])}
    if task == "feeds":
        from ingest.feeds import run_all; return run_all(pid)
    raise SystemExit(__doc__)


if __name__ == "__main__":
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    import database; database.create_all()
    print(json.dumps(run(*sys.argv[1:])))
