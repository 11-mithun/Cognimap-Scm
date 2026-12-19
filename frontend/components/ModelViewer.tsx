"use client";
import { Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Environment, Lightformer, OrbitControls, useGLTF } from "@react-three/drei";
import { Vector3 } from "three";
import type { Group, Object3D, PerspectiveCamera } from "three";
import { clipPlanes, fitDistance, measureEnvelope } from "@/lib/fit";
import { NEUTRAL_LOOK, lightLevels, lookFrom, type Look } from "@/lib/look";

// Framing (see lib/fit.ts): the camera distance is solved from the model's own rotation envelope and the canvas aspect, so a model fills the
// frame at every azimuth. The orbit is limited to the elevation band the fit is solved for (a product-shot view; no top-down or from-below views).
const VIEW_DIR = new Vector3(3, 2, 5).normalize(); // direction from the model centre to the camera (the same view as before)
const FOV = 40;
const FIT_MARGIN = 1.1; // the worst case (any azimuth, any allowed elevation) keeps 10 % clearance to the frame edge
const MIN_ELEV = 6, MAX_ELEV = 26; // degrees above the horizon, around the 19 degree default view; a higher cap would shrink long models (end-on views grow with sin(elevation))
const ELEVATIONS = [...Array.from({ length: 8 }, (_, i) => MIN_ELEV + ((MAX_ELEV - MIN_ELEV) * i) / 7), (Math.asin(VIEW_DIR.y) * 180) / Math.PI];
const POLAR = { min: ((90 - MAX_ELEV) * Math.PI) / 180, max: ((90 - MIN_ELEV) * Math.PI) / 180 };

function Stage({ url, speed }: { url: string; speed: number }) {
  const { scene } = useGLTF(url); const g = useRef<Group>(null);
  const obj = useMemo(() => scene.clone(true), [scene]);
  const env = useMemo(() => measureEnvelope(obj), [obj]);
  const get = useThree((s) => s.get);
  const width = useThree((s) => s.size.width); const height = useThree((s) => s.size.height);
  const invalidate = useThree((s) => s.invalidate);
  useLayoutEffect(() => {
    if (!env) return;
    const camera = get().camera as PerspectiveCamera; // read from the store inside the effect: a three.js object this component drives, not a React value
    const aspect = width / Math.max(height, 1);
    const d = fitDistance(env, { fov: camera.fov, aspect, margin: FIT_MARGIN, elevations: ELEVATIONS });
    if (!(d > 0)) return;
    const { near, far } = clipPlanes(env, d);
    camera.aspect = aspect; camera.near = near; camera.far = far;
    camera.position.copy(VIEW_DIR).multiplyScalar(d); camera.lookAt(0, 0, 0); camera.updateProjectionMatrix();
    invalidate(); // frameloop="demand" (reduced motion) renders only on request
  }, [env, get, width, height, invalidate]);
  useFrame((_, dt) => { if (g.current) g.current.rotation.y += dt * speed; });
  return <group ref={g}><group position={env ? [-env.cx, -env.cy, -env.cz] : [0, 0, 0]}><primitive object={obj} /></group></group>;
}
const webglAvailable = () => {
  if (typeof document === "undefined") return true;
  const c = document.createElement("canvas"); const gl = (c.getContext("webgl2") || c.getContext("webgl")) as WebGLRenderingContext | null;
  gl?.getExtension("WEBGL_lose_context")?.loseContext(); // free the probe context: browsers cap live WebGL contexts (~16)
  return !!gl;
};
// Optional per-asset look from assets.manifest.json (envIntensity: procedural studio environment for metals; lightScale: dimmer ambient and key light): see lib/look.ts.
// An asset without those fields renders with the lights at full strength and no environment.
const aim = (o: Object3D) => o.lookAt(0, 0, 0);
const prefersReducedMotion = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
/** Lazy GLB viewer; falls back to an SVG glyph when WebGL/asset fails or the user prefers reduced motion. */
export default function ModelViewer({ id, height = 320 }: { id: string; height?: number }) {
  const [ok] = useState(webglAvailable); const [url, setUrl] = useState<string | null>(null); const [reduce] = useState(prefersReducedMotion); const [look, setLook] = useState<Look>(NEUTRAL_LOOK);
  useEffect(() => {
    fetch("/models/assets.manifest.json").then((r) => r.json()).then((m) => { const a = m.assets.find((x: any) => x.id === id); setUrl(a?.path ?? `/models/${id}.glb`); setLook(lookFrom(a)); }).catch(() => setUrl(`/models/${id}.glb`));
  }, [id]);
  if (!ok || !url) return <Fallback h={height} id={id} />;
  const { ambient, key } = lightLevels(look);
  return (
    <div style={{ height }} className="relative" role="img" aria-label={`3D ${id} model`}>
      <ErrorCatch fallback={<Fallback h={height} id={id} />}>
        <Canvas dpr={[1, 1.5]} camera={{ position: [3, 2, 5], fov: FOV }} frameloop={reduce ? "demand" : "always"}>
          <ambientLight intensity={ambient} /><directionalLight position={[5, 8, 5]} intensity={key} />
          {look.env > 0 && (
            <Environment frames={1} resolution={128} environmentIntensity={look.env}>
              <Lightformer form="rect" intensity={2.5} position={[0, 6, -4]} scale={[14, 5, 1]} onUpdate={aim} />
              <Lightformer form="rect" intensity={1.4} position={[-6, 2, 4]} scale={[6, 5, 1]} onUpdate={aim} />
              <Lightformer form="rect" intensity={1} position={[6, 1, 3]} scale={[5, 4, 1]} onUpdate={aim} />
            </Environment>
          )}
          <Suspense fallback={null}><Stage url={url} speed={reduce ? 0 : 0.35} /></Suspense>
          <OrbitControls enablePan={false} enableZoom={false} minPolarAngle={POLAR.min} maxPolarAngle={POLAR.max} />
        </Canvas>
      </ErrorCatch>
    </div>
  );
}
import { Component, ReactNode } from "react";
class ErrorCatch extends Component<{ children: ReactNode; fallback: ReactNode }, { e: boolean }> { state = { e: false }; static getDerivedStateFromError() { return { e: true }; } render() { return this.state.e ? this.props.fallback : this.props.children; } }
const Fallback = ({ h, id }: { h: number; id: string }) => (<div style={{ height: h }} className="flex items-center justify-center rounded-xl border border-ink-600 bg-ink-800 text-slate-400"><svg width="96" height="64" viewBox="0 0 96 64" fill="none" stroke="#2dd4bf" strokeWidth="2"><rect x="4" y="16" width="52" height="30" rx="3" /><path d="M56 26h22l12 12v8H56z" /><circle cx="24" cy="50" r="7" fill="#0b111b" /><circle cx="74" cy="50" r="7" fill="#0b111b" /></svg><span className="ml-3 text-xs">{id} (3D unavailable)</span></div>);
