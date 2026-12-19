export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export class ApiError extends Error { constructor(public status: number, msg: string) { super(msg); } }

let datasetRevision: string | null = null;
export function setDatasetRevision(revision: string | null) { datasetRevision = revision; }
let demoSnapshot: Record<string, unknown> | null = null;
export const demoMode = { on: typeof window !== "undefined" && (()=>{try{return sessionStorage.getItem("cm-demo")==="1";}catch{return false;}})(), listeners: new Set<() => void>() };
export function setDemo(on: boolean) { demoMode.on = on; datasetRevision = null; if(typeof window !== "undefined") { try { sessionStorage.setItem("cm-demo",on?"1":"0"); }catch{} } demoMode.listeners.forEach((f) => f()); }

function csrf(): string {
  if (typeof document === "undefined") return "";
  return document.cookie.split("; ").find((c) => c.startsWith("csrf_token="))?.split("=")[1] ?? "";
}

async function snapshot(path: string) {
  if (!demoSnapshot) { const response=await fetch("/demo-snapshot.json"); if(!response.ok) throw new ApiError(response.status,"Offline snapshot unavailable"); demoSnapshot=await response.json(); }
  const data=demoSnapshot??{};
  const key = path.split("?")[0];
  const v = (path === "/alerts?status=all" ? data["/alerts?status=open"] : undefined) ?? data[path] ?? data[key] ?? (key === "/parts" ? data["/parts?q="] : undefined);
  if (v === undefined) throw new ApiError(404, "not available in demo mode");
  return v;
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}, retry = true): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  if (demoMode.on) { if (method === "GET") return (await snapshot(path)) as T; throw new ApiError(403, "read-only in demo mode"); }
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  if (datasetRevision && !path.startsWith("/auth/") && path !== "/datasets/status") headers["X-Pack-Revision"] = datasetRevision;
  if (init.json !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRF-Token"] = csrf();
  let res: Response;
  try {
    res = await fetch(`${API}/api${path}`, { ...init, method, headers, credentials: "include", body: init.json !== undefined ? JSON.stringify(init.json) : init.body });
  } catch (e) {
    if(init.signal?.aborted)throw e;
    // Never silently substitute a different company snapshot for a live dataset.
    throw new ApiError(0, "Backend unreachable. Reconnect or choose the offline snapshot from login.");
  }
  if (res.status === 401 && retry && !path.startsWith("/auth/")) {
    const r = await fetch(`${API}/api/auth/refresh`, { method: "POST", credentials: "include", headers: { "X-CSRF-Token": csrf() } });
    if (r.ok) return api<T>(path, init, false);
  }
  if (!res.ok) { let msg = res.statusText; try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { /* ignore */ } const rid=res.headers.get("X-Request-ID"); throw new ApiError(res.status, res.status>=500&&rid?`${msg} (request ${rid})`:msg); }
  return (await res.json()) as T;
}

export const fmtINR = (v: number | null | undefined) => v == null ? "–" : v >= 1e7 ? `₹${(v / 1e7).toFixed(2)} Cr` : v >= 1e5 ? `₹${(v / 1e5).toFixed(1)} L` : `₹${Math.round(v).toLocaleString("en-IN")}`;
export const pct = (v: number | null | undefined, d = 0) => v == null ? "–" : `${(v * 100).toFixed(d)}%`;
export const riskColor = (s: number | null | undefined) => s == null ? "#64748b" : s > 0.85 ? "#f43f5e" : s > 0.6 ? "#f59e0b" : s > 0.35 ? "#eab308" : "#22c55e";
export const ROLE_RANK: Record<string, number> = { viewer: 1, auditor: 1, analyst: 2, planner: 3, admin: 4 };
export const can = (role: string | undefined, min: keyof typeof ROLE_RANK) => (ROLE_RANK[role ?? ""] ?? 0) >= ROLE_RANK[min];
