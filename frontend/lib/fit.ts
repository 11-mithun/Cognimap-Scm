import { Matrix4, Vector3 } from "three";
import type { InstancedMesh, Mesh, Object3D } from "three";

/**
 * Camera framing for the landing-page 3D viewers.
 *
 * The viewers turn a model about the vertical axis through its bounding-box centre, so the smallest region the model can ever occupy is the
 * cylinder of radius `radius` (largest horizontal distance of any vertex from that axis) and height `2 * halfHeight`. The camera distance is
 * solved so that this cylinder stays inside the frame for every azimuth and every elevation the orbit controls allow, with `margin` to spare.
 * drei's `Bounds` sizes the model by its largest dimension against the *vertical* field of view, which wastes most of a wide frame.
 */
export interface Envelope { cx: number; cy: number; cz: number; radius: number; halfHeight: number }

export interface FitOptions {
  /** vertical field of view in degrees (the three.js / R3F convention) */
  fov: number;
  /** canvas width / height */
  aspect: number;
  /** >= 1; 1.1 keeps the worst case 10 % inside the frame edge */
  margin: number;
  /** camera elevations in degrees above the horizon that the orbit controls can reach (the envelope is symmetric about Y, so the azimuth does not matter) */
  elevations: readonly number[];
}

const RING_SAMPLES = 96; // 3.75 degrees: includes the 0/90/180/270 degree points, where the extremes of a cylinder envelope sit

/** Visit every vertex of every visible mesh, point cloud and line under `root` in the space of root's parent (matrixWorld). */
function eachVertex(root: Object3D, visit: (x: number, y: number, z: number) => void) {
  root.updateWorldMatrix(true, true);
  const v = new Vector3(); const inst = new Matrix4(); const m = new Matrix4();
  root.traverseVisible((o) => {
    const pos = (o as Mesh).geometry?.getAttribute("position"); // undefined for groups, lights and cameras
    if (!pos) return;
    const im = (o as InstancedMesh).isInstancedMesh ? (o as InstancedMesh) : null;
    const copies = im ? im.count : 1;
    for (let j = 0; j < copies; j++) {
      if (im) { im.getMatrixAt(j, inst); m.multiplyMatrices(o.matrixWorld, inst); } else m.copy(o.matrixWorld);
      for (let i = 0; i < pos.count; i++) { v.set(pos.getX(i), pos.getY(i), pos.getZ(i)).applyMatrix4(m); visit(v.x, v.y, v.z); }
    }
  });
}

/** Measure the rotation envelope of `root`; null when it has no vertices. Two passes over the vertices (box, then radius about the box axis). */
export function measureEnvelope(root: Object3D): Envelope | null {
  let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, z1 = -Infinity;
  eachVertex(root, (x, y, z) => {
    if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; if (z < z0) z0 = z; if (z > z1) z1 = z;
  });
  if (!Number.isFinite(x0 + x1 + y0 + y1 + z0 + z1)) return null;
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, cz = (z0 + z1) / 2;
  let r2 = 0;
  eachVertex(root, (x, _y, z) => { const d = (x - cx) * (x - cx) + (z - cz) * (z - cz); if (d > r2) r2 = d; });
  return { cx, cy, cz, radius: Math.sqrt(r2), halfHeight: (y1 - y0) / 2 };
}

/**
 * Smallest camera distance (from the envelope centre) at which every point of the envelope projects inside |ndc| <= 1 / margin.
 * For a camera at elevation e looking at the centre, a ring point P = (r cos t, +-h, r sin t) has screen coordinates
 * x = r cos t and y = +-h cos e - r sin t sin e, and lies `along = +-h sin e + r sin t cos e` in front of the centre, so it needs a distance of
 * along + margin * max(|x| / (tan(fov / 2) * aspect), |y| / tan(fov / 2)); the answer is the maximum over both rings, all t and all elevations.
 */
export function fitDistance(env: Pick<Envelope, "radius" | "halfHeight">, o: FitOptions): number {
  const t = Math.tan((o.fov * Math.PI) / 360), aspect = Math.max(o.aspect, 0.2), r = env.radius, h = env.halfHeight;
  let d = 0;
  for (const deg of o.elevations) {
    const e = (deg * Math.PI) / 180, se = Math.sin(e), ce = Math.cos(e);
    for (let k = 0; k < RING_SAMPLES; k++) {
      const a = (2 * Math.PI * k) / RING_SAMPLES, x = r * Math.cos(a), s = r * Math.sin(a);
      for (const side of [-1, 1]) {
        const y = side * h * ce - s * se, along = side * h * se + s * ce;
        d = Math.max(d, along + o.margin * Math.max(Math.abs(x) / (t * aspect), Math.abs(y) / t));
      }
    }
  }
  return d;
}

/** Near and far planes that just enclose the envelope's bounding sphere (better depth precision than the 0.1 / 1000 defaults). */
export function clipPlanes(env: Pick<Envelope, "radius" | "halfHeight">, distance: number): { near: number; far: number } {
  const sphere = Math.hypot(env.radius, env.halfHeight) * 1.1;
  return { near: Math.max(distance - sphere, distance * 0.05), far: distance + sphere };
}
