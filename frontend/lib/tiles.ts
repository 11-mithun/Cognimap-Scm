// Local outline is the privacy-preserving default; streets are a deliberate opt-in.
export type TileProvider = "local" | "osm" | "local-detail" | "custom";
export type TileConfig = { provider: TileProvider; url: string; attribution: string; subdomains: string; maxZoom: number; darken: boolean };
const OSM = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
export function tileConfig(provider = process.env.NEXT_PUBLIC_TILE_PROVIDER, custom = process.env.NEXT_PUBLIC_TILE_URL): TileConfig {
  if (provider === "custom" || (!provider && custom?.trim()) || (provider === "local" && custom?.trim())) { if(custom?.trim()) return { provider: "custom", url: custom.trim(), attribution: process.env.NEXT_PUBLIC_TILE_ATTRIBUTION || "Custom basemap", subdomains: "abc", maxZoom: 19, darken: false }; }
  if (provider === "osm") return { provider: "osm", url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", attribution: OSM, subdomains: "", maxZoom: 19, darken: true };
  if (provider === "local-detail") return {provider, url: process.env.NEXT_PUBLIC_LOCAL_TILE_URL || `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/maps/tiles/{z}/{x}/{y}.png`, attribution: OSM + " · locally supplied raster tiles", subdomains:"", maxZoom:19, darken:false};
  return { provider: "local", url: "/geo/south-asia.geojson", attribution: "Natural Earth · public domain · indicative borders", subdomains: "", maxZoom: 18, darken: false };
}
