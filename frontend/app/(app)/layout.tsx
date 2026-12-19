"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ReactNode, useEffect, useState, useRef } from "react";
import clsx from "clsx";
import { Activity, BarChart3, Boxes, Factory, Gauge, Leaf, Map as MapIcon, MessageSquare, Settings, ShieldCheck, Wrench, Radar } from "lucide-react";
import { api, can, demoMode, setDemo, setDatasetRevision } from "@/lib/api";
import { useQueryClient } from "@tanstack/react-query";
import { DatasetSwitcher, DatasetProgress, type DatasetState } from "@/components/DatasetSwitcher";
import { useGet } from "@/hooks/useApi";
import { useSSE } from "@/hooks/useSSE";
import { useUI } from "@/store/ui";
import WorkspaceGuide from "@/components/WorkspaceGuide";
import { MyWork } from "@/components/Work";
import Notice from "@/components/Notice";
import { Badge, Spinner } from "@/components/ui";

const NAV = [
  { href: "/control", label: "Control tower", icon: Gauge, min: "viewer" }, { href: "/map", label: "Command map", icon: MapIcon, min: "viewer" }, { href: "/simulation", label: "Simulation Studio", icon: Radar, min: "viewer" }, { href: "/risk", label: "Risk centre", icon: Radar, min: "viewer" }, { href: "/shipments", label: "Shipment tracker", icon: Activity, min: "viewer" },
  { href: "/sourcing", label: "Sourcing studio", icon: Boxes, min: "viewer" }, { href: "/inventory", label: "Inventory health", icon: Factory, min: "viewer" }, { href: "/mro", label: "MRO", icon: Wrench, min: "viewer" },
  { href: "/compliance", label: "Compliance", icon: ShieldCheck, min: "viewer" }, { href: "/carbon", label: "Carbon", icon: Leaf, min: "viewer" }, { href: "/analytics", label: "Analytics studio", icon: BarChart3, min: "analyst" },
  { href: "/models", label: "Model Center", icon: Activity, min: "analyst" }, { href: "/copilot", label: "Copilot", icon: MessageSquare, min: "analyst" }, { href: "/admin", label: "Admin", icon: Settings, min: "admin" },
] as const;

export default function Shell({ children }: { children: ReactNode }) {
  const [menu,setMenu]=useState(false);const [search,setSearch]=useState("");const [mobile,setMobile]=useState(false); const path = usePathname(); const router = useRouter(); const user=useUI(s=>s.user),setUser=useUI(s=>s.setUser),live=useUI(s=>s.live),lastEvent=useUI(s=>s.lastEvent);
  useEffect(() => {
    if (demoMode.on) { setUser({ email: "offline-snapshot", role: "viewer" }); return; }
    api("/auth/me").then((u) => setUser(u)).catch(() => router.push("/login"));
  }, []);
  useEffect(()=>{ const key=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();setMenu(v=>!v); }if(e.key==="Escape"){setMenu(false);setMobile(false);}};window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key);},[]);
  useSSE();
  const qc = useQueryClient();
  const status = useGet<DatasetState>(["dataset-status"], "/datasets/status", { enabled: !!user && !demoMode.on, refetchInterval: 3000 });
  const previous = useRef<{revision:string|null;busy:boolean;job:number|null;status:string|null}|null>(null);
  const [ready,setReady]=useState(false);
  const current=status.data;
  useEffect(()=>{
    if(demoMode.on){setReady(true);return;}
    if(!current)return;
    const next={revision:current.revision,busy:current.busy,job:current.job?.id??null,status:current.job?.status??null};
    const old=previous.current;previous.current=next;
    if(old && !next.busy && (old.revision!==next.revision || old.busy || (old.job!==next.job && next.status==="done"))){
      useUI.setState({selectedNode:null,vehicles:{},jobs:{}});
      setDatasetRevision(next.revision);
      qc.clear();
      window.location.reload();
      return;
    }
    setDatasetRevision(next.revision);setReady(true);
  },[current,qc]);
  const meta = useGet<any>(["meta"], "/meta", { enabled: !!user && ready && !current?.busy });
  if (!user) return <div className="flex h-screen items-center justify-center"><Spinner /></div>;
  return (
    <div className="flex h-screen overflow-hidden">
      <a href="#main" className="skip-link">Skip to content</a>
      <aside className={clsx("w-56 shrink-0 flex-col border-r border-ink-700 bg-ink-900 p-3 md:flex",mobile?"fixed inset-y-0 left-0 z-1100 flex":"hidden")} aria-label="primary">
        <button className="btn mb-2 md:hidden" onClick={()=>setMobile(false)}>Close menu</button><div className="mb-4 flex items-center gap-2 px-2 text-lg font-semibold"><Activity className="text-accent" size={20} />CogniMap<span className="text-accent">SCM</span></div>
        <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto">{NAV.filter((n) => can(user.role, n.min) || (demoMode.on && n.href !== "/admin")).map((n) => (
          <Link key={n.href} href={n.href} onClick={()=>setMobile(false)} aria-current={path.startsWith(n.href) ? "page" : undefined} className={clsx("flex items-center gap-2 rounded-lg px-3 py-2 text-sm", path.startsWith(n.href) ? "bg-accent/15 text-accent" : "text-slate-300 hover:bg-ink-700")}><n.icon size={16} />{n.label}</Link>))}</nav>
        <div className="mt-2 space-y-1 border-t border-ink-700 pt-2 text-xs text-slate-400">
          <div className="flex items-center gap-2"><span className={clsx("h-2 w-2 rounded-full", live ? "bg-ok" : demoMode.on ? "bg-warn" : "bg-danger")} />{live ? "live stream" : demoMode.on ? "demo snapshot" : "offline"}</div>
          <div className="truncate" title={lastEvent}>{lastEvent || "no events yet"}</div>
          <div className="flex items-center justify-between"><span className="truncate">{user.email}</span><Badge tone="accent">{user.role}</Badge></div>
          <button className="underline" onClick={async () => { try { await api("/auth/logout", { method: "POST" }); } catch {} setDemo(false); setUser(null); qc.clear(); router.push("/login"); }}>Sign out</button>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-ink-700 bg-ink-900/80 px-5 py-2">
          <button className="btn md:hidden" aria-expanded={mobile} onClick={()=>setMobile(v=>!v)}>Menu</button><div className="flex min-w-0 flex-wrap items-center gap-2"><DatasetSwitcher state={current} refresh={()=>status.refetch()}/><Badge tone="warn">synthetic · {current?.pack?.size??meta.data?.size??""}</Badge></div>
          <div className="flex gap-2"><button className="btn" onClick={()=>setMenu(!menu)} aria-expanded={menu}>Navigate</button><MyWork/></div><div className="hidden max-w-xl xl:block"><Notice compact /></div>
        </header>
        {menu&&<div className="work-drawer" aria-label="Command palette"><div className="flex justify-between"><h2>Go to a workspace</h2><button className="btn" onClick={()=>setMenu(false)}>Close</button></div><input className="input my-3 w-full" aria-label="Search workspaces" placeholder="Search workspaces" value={search} onChange={e=>setSearch(e.target.value)}/>{NAV.filter(n=>(can(user.role,n.min)||(demoMode.on&&n.href!=="/admin"))&&n.label.toLowerCase().includes(search.toLowerCase())).map(n=><Link className="block p-3 hover:bg-ink-700" key={n.href} href={n.href} onClick={()=>setMenu(false)}>{n.label}</Link>)}</div>}
        <main id="main" tabIndex={0} className="min-h-0 flex-1 overflow-y-auto p-3 md:p-5">{!demoMode.on && status.isError ? <div className="card max-w-xl mx-auto"><p role="alert">{status.error?.message||"Dataset status unavailable"}</p><button className="btn" onClick={()=>status.refetch()}>Reconnect</button><Link className="btn" href="/login">Offline login</Link></div> : !demoMode.on && !ready ? <Spinner/> : current?.busy ? <DatasetProgress state={current}/> : !demoMode.on && !current?.pack ? <div className="card">No dataset loaded. Use the dataset switcher as an administrator.</div> : <>{current?.job?.status==="failed"&&<div role="alert" className="card mb-3 border-danger/50 text-sm"><b>Last dataset/model job failed.</b> {current.job.error} Review the active dataset before using predictions. Retrain from the switcher.</div>}{current?.job?.status==="done"&&current.job.message?.includes("need review")&&<p className="mb-2 text-xs text-warn">{current.job.message}</p>}<WorkspaceGuide path={path}/>{children}</>}</main>
      </div>
    </div>
  );
}
