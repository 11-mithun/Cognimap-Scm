import { describe, expect, it } from "vitest";
import { BoxGeometry, Group, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, PerspectiveCamera, Vector3 } from "three";
import { clipPlanes, fitDistance, measureEnvelope } from "@/lib/fit";

const mat = new MeshBasicMaterial();
const box = (w: number, h: number, d: number) => new Mesh(new BoxGeometry(w, h, d), mat);

describe("measureEnvelope", () => {
  it("finds the centre, half height and horizontal radius of an offset box", () => {
    const m = box(2, 1, 4); m.position.set(10, 5, -3); const root = new Group(); root.add(m);
    const e = measureEnvelope(root)!;
    expect([e.cx, e.cy, e.cz].map((v) => +v.toFixed(5))).toEqual([10, 5, -3]);
    expect(e.halfHeight).toBeCloseTo(0.5, 5); expect(e.radius).toBeCloseTo(Math.hypot(1, 2), 5);
  });
  it("uses world-space vertices (a 90 degree turn keeps the radius and swaps nothing else)", () => {
    const m = box(2, 1, 4); m.rotation.y = Math.PI / 2; m.scale.set(1, 3, 1); const root = new Group(); root.add(m);
    const e = measureEnvelope(root)!;
    expect(e.radius).toBeCloseTo(Math.hypot(1, 2), 5); expect(e.halfHeight).toBeCloseTo(1.5, 5);
  });
  it("ignores invisible objects", () => {
    const root = new Group(); root.add(box(1, 1, 1)); const far = box(1, 1, 1); far.position.set(100, 0, 0); far.visible = false; root.add(far);
    const e = measureEnvelope(root)!;
    expect(e.cx).toBeCloseTo(0, 5); expect(e.radius).toBeCloseTo(Math.hypot(0.5, 0.5), 5);
  });
  it("applies every instance matrix", () => {
    const im = new InstancedMesh(new BoxGeometry(1, 1, 1), mat, 2);
    im.setMatrixAt(0, new Matrix4().makeTranslation(-5, 0, 0)); im.setMatrixAt(1, new Matrix4().makeTranslation(5, 0, 0));
    const root = new Group(); root.add(im);
    const e = measureEnvelope(root)!;
    expect(e.cx).toBeCloseTo(0, 5); expect(e.radius).toBeCloseTo(Math.hypot(5.5, 0.5), 5);
  });
  it("returns null when there is no geometry", () => { expect(measureEnvelope(new Group())).toBeNull(); });
});

describe("fitDistance", () => {
  const base = { fov: 40, aspect: 532 / 320, margin: 1, elevations: [0] };
  it("matches the closed form for a level camera (the nearest ring point bounds the frame vertically)", () => {
    expect(fitDistance({ radius: 1, halfHeight: 0.5 }, base)).toBeCloseTo(1 + 0.5 / Math.tan(Math.PI / 9), 6);
  });
  it("needs more distance in a narrow frame and never less in a wider one", () => {
    const env = { radius: 1, halfHeight: 0.5 };
    const narrow = fitDistance(env, { ...base, aspect: 0.6 }), mid = fitDistance(env, base), wide = fitDistance(env, { ...base, aspect: 3 });
    expect(narrow).toBeGreaterThan(mid); expect(mid).toBeGreaterThanOrEqual(wide);
  });
  it("grows with the margin and with the elevation range", () => {
    const env = { radius: 2, halfHeight: 0.4 };
    expect(fitDistance(env, { ...base, margin: 1.2 })).toBeGreaterThan(fitDistance(env, base));
    expect(fitDistance(env, { ...base, elevations: [0, 40] })).toBeGreaterThanOrEqual(fitDistance(env, base));
  });
  it("scales linearly with the model size", () => {
    const a = fitDistance({ radius: 1, halfHeight: 0.7 }, { ...base, elevations: [4, 19, 40], margin: 1.1 });
    const b = fitDistance({ radius: 3, halfHeight: 2.1 }, { ...base, elevations: [4, 19, 40], margin: 1.1 });
    expect(b / a).toBeCloseTo(3, 6);
  });
  it("keeps every point of the envelope inside 1 / margin of the frame in three's own projection, and is tight", () => {
    let seed = 12345; const rnd = () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    for (let n = 0; n < 40; n++) {
      const env = { radius: 0.2 + rnd() * 9, halfHeight: 0.1 + rnd() * 5 };
      const o = { fov: 25 + rnd() * 40, aspect: 0.5 + rnd() * 2.2, margin: 1 + rnd() * 0.4, elevations: [4 + rnd() * 10, 15 + rnd() * 10, 30 + rnd() * 15] };
      const d = fitDistance(env, o); const cam = new PerspectiveCamera(o.fov, o.aspect, 0.01, 10000); let worst = 0;
      for (const deg of o.elevations) {
        const e = (deg * Math.PI) / 180, az = rnd() * Math.PI * 2;
        cam.position.set(d * Math.cos(e) * Math.sin(az), d * Math.sin(e), d * Math.cos(e) * Math.cos(az)); cam.lookAt(0, 0, 0); cam.updateMatrixWorld(); cam.updateProjectionMatrix();
        for (let k = 0; k < 360; k++) for (const side of [-1, 1]) {
          const a = (k / 360) * Math.PI * 2; const p = new Vector3(env.radius * Math.cos(a), side * env.halfHeight, env.radius * Math.sin(a)).project(cam);
          worst = Math.max(worst, Math.abs(p.x), Math.abs(p.y));
        }
      }
      expect(worst).toBeLessThanOrEqual(1 / o.margin + 2e-3); expect(worst).toBeGreaterThan(1 / o.margin - 2e-2);
    }
  });
});

describe("clipPlanes", () => {
  it("encloses the bounding sphere of the envelope and keeps a useful depth range", () => {
    const env = { radius: 1, halfHeight: 0.5 }; const d = 2.4; const { near, far } = clipPlanes(env, d);
    expect(near).toBeGreaterThan(0); expect(near).toBeLessThanOrEqual(d - Math.hypot(1, 0.5)); expect(far).toBeGreaterThanOrEqual(d + Math.hypot(1, 0.5)); expect(far / near).toBeLessThan(10);
  });
  it("never lets near collapse to zero", () => { expect(clipPlanes({ radius: 5, halfHeight: 5 }, 3).near).toBeCloseTo(0.15, 6); });
});
