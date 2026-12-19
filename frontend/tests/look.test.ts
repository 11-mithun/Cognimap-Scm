import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { AMBIENT_BASE, ENV_MAX, KEY_BASE, LIGHT_MAX, LIGHT_MIN, NEUTRAL_LOOK, lightLevels, lookFrom } from "@/lib/look";

describe("lookFrom", () => {
  it("is neutral without an asset or without the fields", () => {
    for (const a of [undefined, null, {}, { id: "truck", path: "/models/truck.glb" }]) expect(lookFrom(a)).toEqual(NEUTRAL_LOOK);
  });
  it("reads both fields independently", () => {
    expect(lookFrom({ envIntensity: 1.8 })).toEqual({ env: 1.8, light: 1 });
    expect(lookFrom({ lightScale: 0.6 })).toEqual({ env: 0, light: 0.6 });
    expect(lookFrom({ envIntensity: 1, lightScale: 0.75 })).toEqual({ env: 1, light: 0.75 });
  });
  it("accepts numeric strings", () => {
    expect(lookFrom({ envIntensity: "1.5", lightScale: " 0.7 " })).toEqual({ env: 1.5, light: 0.7 });
  });
  it("caps the environment and clamps the light scale", () => {
    expect(lookFrom({ envIntensity: 99 }).env).toBe(ENV_MAX);
    expect(lookFrom({ lightScale: 99 }).light).toBe(LIGHT_MAX);
    expect(lookFrom({ lightScale: 0.01 }).light).toBe(LIGHT_MIN);
  });
  it("treats anything that is not a positive number as unset (never black, never NaN)", () => {
    for (const v of [0, -1, NaN, Infinity, -Infinity, "", "  ", "abc", "0,6", null, true, [], {}, [0.5]]) {
      expect(lookFrom({ envIntensity: v, lightScale: v })).toEqual(NEUTRAL_LOOK);
    }
  });
});

describe("lightLevels", () => {
  it("returns the base levels for a neutral look", () => {
    expect(lightLevels(NEUTRAL_LOOK)).toEqual({ ambient: AMBIENT_BASE, key: KEY_BASE });
  });
  it("scales both lights together and keeps their ratio", () => {
    const l = lightLevels({ env: 0, light: 0.5 });
    expect(l.ambient).toBeCloseTo(AMBIENT_BASE * 0.5, 10); expect(l.key).toBeCloseTo(KEY_BASE * 0.5, 10);
    expect(l.key / l.ambient).toBeCloseTo(KEY_BASE / AMBIENT_BASE, 10);
  });
});

describe("assets.manifest.json", () => {
  const manifest = JSON.parse(readFileSync(resolve(process.cwd(), "public/models/assets.manifest.json"), "utf8"));
  const assets: Record<string, unknown>[] = manifest.assets;
  it("declares look fields only as numbers inside the accepted range (a typo must not be clamped or ignored silently)", () => {
    for (const a of assets) {
      if ("envIntensity" in a) { expect(typeof a.envIntensity, `${a.id} envIntensity`).toBe("number"); expect(a.envIntensity as number, `${a.id} envIntensity`).toBeGreaterThan(0); expect(a.envIntensity as number).toBeLessThanOrEqual(ENV_MAX); }
      if ("lightScale" in a) { expect(typeof a.lightScale, `${a.id} lightScale`).toBe("number"); expect(a.lightScale as number, `${a.id} lightScale`).toBeGreaterThanOrEqual(LIGHT_MIN); expect(a.lightScale as number).toBeLessThanOrEqual(LIGHT_MAX); }
    }
  });
  it("keeps the look of every declared value after lookFrom", () => {
    for (const a of assets) {
      const look = lookFrom(a);
      if (typeof a.envIntensity === "number") expect(look.env).toBe(a.envIntensity);
      if (typeof a.lightScale === "number") expect(look.light).toBe(a.lightScale);
    }
  });
});
