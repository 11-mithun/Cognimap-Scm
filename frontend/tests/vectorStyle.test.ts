import { afterEach, describe, expect, it, vi } from "vitest";
import { resolveCustomStyle } from "@/components/VectorMap";

const fallback = { version: 8, sources: { outline: { type: "geojson", data: "/geo/south-asia.geojson" } }, layers: [] };

describe("resolveCustomStyle", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("falls back to bundled offline outline when /geo/vector-style.json returns 404", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 404 })));
    const res = await resolveCustomStyle(fallback);
    expect(res.style).toBe(fallback);
    expect(res.statusNote).toContain("using bundled GPU offline outline");
  });

  it("falls back when custom style references a missing local PMTiles archive", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/geo/vector-style.json") {
        return new Response(JSON.stringify({
          version: 8,
          sources: { india: { type: "vector", url: "pmtiles:///tiles/india.pmtiles" } },
          layers: [],
        }), { status: 200 });
      }
      if (init?.method === "HEAD") return new Response(null, { status: 404 });
      return new Response(null, { status: 404 });
    }));
    const res = await resolveCustomStyle(fallback);
    expect(res.style).toBe(fallback);
    expect(res.statusNote).toContain("PMTiles archive not installed");
  });

  it("returns custom style when GeoJSON vector-style.json is present", async () => {
    const custom = { version: 8, sources: { "south-asia": { type: "geojson", data: "/geo/south-asia.geojson" } }, layers: [] };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(custom), { status: 200 })));
    const res = await resolveCustomStyle(fallback);
    expect(res.style).toEqual(custom);
    expect(res.statusNote).toBeUndefined();
  });
});
