"use client";
import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { API } from "@/lib/api";

function Track() {
  const sp = useSearchParams(); const vehicle = sp.get("vehicle"); const [token, setToken] = useState(sp.get("t") ?? "");
  const [status, setStatus] = useState("idle"); const [last, setLast] = useState<GeolocationPosition | null>(null); const watch = useRef<number | null>(null);
  useEffect(()=>()=>{if(watch.current!==null)navigator.geolocation.clearWatch(watch.current);},[]);
  const start = () => {
    if(watch.current!==null)navigator.geolocation.clearWatch(watch.current);
    if (!navigator.geolocation) { setStatus("geolocation not supported"); return; }
    setStatus("tracking");
    watch.current = navigator.geolocation.watchPosition(async (p) => {
      setLast(p);
      try { const r = await fetch(`${API}/api/network/vehicles/${vehicle}/position`, { method: "POST", headers: { "Content-Type": "application/json", "X-Device-Token": token }, body: JSON.stringify({ lat: p.coords.latitude, lon: p.coords.longitude, speed: (p.coords.speed ?? 0) * 3.6, heading: p.coords.heading ?? undefined }) }); if (!r.ok) setStatus(`server rejected position (${r.status})`);else setStatus("tracking"); } catch { setStatus("network error, retrying"); }
    }, (e) => setStatus(`location error: ${e.message}`), { enableHighAccuracy: true, maximumAge: 2000, timeout: 15000 });
  };
  const stop = () => { if (watch.current != null) navigator.geolocation.clearWatch(watch.current); watch.current=null; setStatus("stopped"); };
  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center gap-4 p-6">
      <h1 className="text-xl font-semibold">Share vehicle location</h1>
      <p className="text-sm text-slate-300">Vehicle <b>{vehicle ?? "?"}</b>. Your phone sends its position to the command map only while this page is open and tracking is on. Stop any time.</p>
      <input className="input" placeholder="device token" value={token} onChange={(e) => setToken(e.target.value)} aria-label="device token" />
      <div className="flex gap-2"><button className="btn btn-primary flex-1 justify-center" onClick={start} disabled={!token || !vehicle || status === "tracking"}>Start</button><button className="btn flex-1 justify-center" onClick={stop}>Stop</button></div>
      <div className="text-sm" role="status">Status: {status}{last && <div className="text-slate-400">{last.coords.latitude.toFixed(5)}, {last.coords.longitude.toFixed(5)} ±{Math.round(last.coords.accuracy)} m</div>}</div>
    </main>
  );
}
export default function Page() { return <Suspense><Track /></Suspense>; }
