/** Optional per-asset look in public/models/assets.manifest.json. Every field is optional; an asset without any renders as before
 *  (lights at full strength, no environment).
 *  - envIntensity > 0 adds a procedural studio environment (no network, rendered once) so metal materials (glTF default metallicFactor 1)
 *    have something to reflect; capped at 3.
 *  - lightScale scales the ambient and the key light together (0.2 - 2). Below 1 it brings a white or glossy surface out of over-exposure so
 *    its shading shows; it does not touch the environment (envIntensity does that). Anything that is not a positive number means 1. */
export type Look = { env: number; light: number };
export const NEUTRAL_LOOK: Look = { env: 0, light: 1 };
export const AMBIENT_BASE = 0.9;
export const KEY_BASE = 1.6;
export const ENV_MAX = 3, LIGHT_MIN = 0.2, LIGHT_MAX = 2;

const positive = (v: unknown): number => {
  const n = typeof v === "number" ? v : typeof v === "string" && v.trim() !== "" ? Number(v) : NaN;
  return Number.isFinite(n) && n > 0 ? n : 0;
};

/** Reads the look of one manifest entry (parsed JSON, so every field is untrusted). */
export function lookFrom(asset: Record<string, unknown> | null | undefined): Look {
  const env = positive(asset?.envIntensity), light = positive(asset?.lightScale);
  return { env: Math.min(env, ENV_MAX), light: light > 0 ? Math.min(Math.max(light, LIGHT_MIN), LIGHT_MAX) : 1 };
}

/** Intensities of the two direct lights for a look. */
export const lightLevels = (look: Look) => ({ ambient: AMBIENT_BASE * look.light, key: KEY_BASE * look.light });
