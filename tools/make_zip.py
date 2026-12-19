"""Create a < 25 MB handoff zip. Usage: python tools/make_zip.py [--with-assets] [--out PATH]"""
import sys, zipfile, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
LIMIT = 25 * 1024 * 1024
SKIP_DIRS = {".git", "node_modules", ".next", "__pycache__", ".venv", ".pytest_cache", ".ruff_cache", "artifacts", "artifacts_verify", "playwright-report", "packs", "benchmarks", "cache", "infra", "test-results", "dataset-backups", "maps", "tiles", ".vector-runtime", "vendor-map"}
SKIP_SUFFIX = {".tsbuildinfo", ".db", ".db-wal", ".db-shm", ".db-journal", ".sqlite", ".sqlite3", ".zip", ".pyc", ".onnx", ".pkl", ".joblib", ".pt", ".safetensors", ".parquet", ".mbtiles", ".pmtiles"}
ASSET_DIRS = ("frontend/public/models", "frontend/public/img", "frontend/public/video", "frontend/assets-src")

def main() -> int:
    with_assets = "--with-assets" in sys.argv
    out = pathlib.Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else ROOT.parent / ("cognimap-scm" + ("-full" if with_assets else "-code") + ".zip")
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(ROOT.rglob("*")):
            if not p.is_file(): continue
            rel = p.relative_to(ROOT).as_posix()
            if any(part in SKIP_DIRS or (part.startswith("artifacts") or part.endswith(".versions")) for part in p.relative_to(ROOT).parts[:-1]) and not rel.startswith("packs/.gitkeep"):
                if rel != "packs/.gitkeep": continue
            if p.suffix in SKIP_SUFFIX or (p.name.startswith(".env") and p.name != ".env.example") or p.name in ("verify_report.txt", "vector-style.json"): continue
            if rel.startswith(ASSET_DIRS) and not with_assets: continue
            z.write(p, "cognimap-scm/" + rel); n += 1
    size = out.stat().st_size
    print(f"{out} files={n} size={size/1e6:.2f} MB")
    if size >= LIMIT:
        print("ERROR: zip >= 25 MB"); return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
