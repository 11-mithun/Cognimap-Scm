import { describe, expect, it } from "vitest";
import { tileConfig } from "@/lib/tiles";
describe("tileConfig", () => {
  it("uses a bundled local outline without any key", () => { const c = tileConfig("", ""); expect(c.provider).toBe("local"); expect(c.url).toMatch(/^\/geo\//); expect(c.attribution).toContain("Natural Earth"); });
  it("only requests OSM with explicit opt-in", () => { const c = tileConfig("osm", ""); expect(c.provider).toBe("osm"); expect(c.darken).toBe(true); });
  it("supports a custom URL", () => { expect(tileConfig("local", "https://example.org/{z}/{x}/{y}.png").provider).toBe("custom"); });
});
