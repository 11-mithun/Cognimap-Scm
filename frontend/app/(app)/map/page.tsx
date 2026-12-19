"use client";
import RouteIntelligence from "@/components/RouteIntelligence";
import DisruptionPanel, {type Disruption} from "@/components/DisruptionPanel";
import { demoRoute } from "@/lib/demo";
import { tileConfig, type TileProvider } from "@/lib/tiles";
import { validPoint } from "@/lib/mapData";
import { label } from "@/lib/labels";
import { SaveWork } from "@/components/Work";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import { useGet, useSend } from "@/hooks/useApi";
import { useUI } from "@/store/ui";
import { api, can, demoMode, fmtINR, pct, riskColor } from "@/lib/api";
import { Badge, Card, Spinner } from "@/components/ui";

const VectorMap = dynamic(() => import("@/components/VectorMap"), {ssr:false});
const MapView = dynamic(() => import("@/components/MapView"), { ssr: false, loading: () => <div className="flex h-full items-center justify-center"><Spinner /></div> });
const EMPTY:any[]=[];
const LAYERS: [string, string][] = [["plant", "Plants"], ["supplier_site", "Suppliers"], ["warehouse", "Warehouses"], ["dark_wh", "Dark WH"], ["mro_depot", "MRO depots"], ["port", "Ports"], ["origin", "Origins"], ["airport", "Airports"], ["rail_node", "Rail nodes"], ["lanes", "Lanes"], ["vehicles", "Vehicles"], ["events", "Events"], ["boundaries", "Boundaries"], ["roads", "Roads"], ["rail", "Rail"]];

export default function MapPage() {
  const layers=useUI(s=>s.layers),toggleLayer=useUI(s=>s.toggleLayer),selectedNode=useUI(s=>s.selectedNode),selectNode=useUI(s=>s.selectNode),patchVehicles=useUI(s=>s.patchVehicles),user=useUI(s=>s.user); const planner = can(user?.role, "planner");
  const nodes = useGet<any[]>(["nodes"], "/network/nodes"); const lanes = useGet<any[]>(["lanes"], "/network/lanes"); const events = useGet<any[]>(["news-map"], "/news?limit=60");
  const veh = useGet<any[]>(["vehicles"], "/network/vehicles"); const ships = useGet<any[]>(["shipments"], "/network/shipments");
  const panel = useGet<any>(["node", String(selectedNode)], `/network/nodes/${selectedNode}`, { enabled: selectedNode != null });
  const [disruption,setDisruption]=useState<Disruption|null>(null);const [picking,setPicking]=useState(false);
  const [addAt, setAddAt] = useState<{ lat: number; lon: number } | null>(null); const [measure, setMeasure] = useState<number | null>(null); const [selVeh, setSelVeh] = useState<number | null>(null);
  const [routeError,setRouteError]=useState(""); const [route, setRoute] = useState<any>(null); const [rp, setRp] = useState<{ o: string; d: string; mode: string }>({ o: "", d: "", mode: "road" }); const [vform, setVform] = useState<any>(null);
  useEffect(() => { if (veh.data) patchVehicles(veh.data.map((v: any) => ({ id: v.id, lat: v.lat, lon: v.lon, heading: v.heading, speed: v.speed, status: v.status, source: v.position_source }))); }, [veh.data]);
  const vehicles = veh.data ?? EMPTY;
  const evs = useMemo(()=>(events.data??EMPTY).filter(e=>validPoint(e.lat,e.lon)),[events.data]);
  const [gpu,setGpu]=useState(false);
  const Renderer=gpu?VectorMap:MapView;
  const [basemap,setBasemap]=useState<TileProvider>(()=>tileConfig().provider);
  const [darkMap,setDarkMap]=useState(true),[mapStatus,setMapStatus]=useState(""),[baseAttempt,setBaseAttempt]=useState(0),[layerOpen,setLayerOpen]=useState(false),[search,setSearch]=useState(""),[riskFilter,setRiskFilter]=useState(false),[laneMode,setLaneMode]=useState("all"),[focusNode,setFocusNode]=useState<number|null>(null),[focusVersion,setFocusVersion]=useState(0),[fitVersion,setFitVersion]=useState(0);
  useEffect(()=>{try{const stored=localStorage.getItem("cm-basemap");if(stored&&(["local","osm","local-detail"].includes(stored)||(stored==="custom"&&tileConfig().provider==="custom")))setBasemap(stored as TileProvider);}catch{}},[]);
  const chooseBase=(v:TileProvider)=>{setBasemap(v);try{localStorage.setItem("cm-basemap",v);}catch{}};
  const visibleNodes=useMemo(()=>(nodes.data??EMPTY).filter(n=>!riskFilter||n.risk>=.6||n.id===selectedNode),[nodes.data,riskFilter,selectedNode]);
  const visibleLanes=useMemo(()=>(lanes.data??EMPTY).filter(l=>(laneMode==="all"||l.mode===laneMode)&&(!riskFilter||l.delay_risk>=.6)),[lanes.data,laneMode,riskFilter]);
  const results=useMemo(()=>(nodes.data??EMPTY).filter(n=>[n.name,n.city,n.state,n.code].some(v=>String(v??"").toLowerCase().includes(search.trim().toLowerCase()))).slice(0,12),[nodes.data,search]);
  const focus=(id:number)=>{selectNode(id);setFocusNode(id);setFocusVersion(v=>v+1);setSearch("");};
  const [routeBusy,setRouteBusy]=useState(false),[actionError,setActionError]=useState("");
  const plants = useMemo(() => (nodes.data ?? []).filter((n: any) => ["plant", "port", "warehouse", "supplier_site", "office", "data_centre"].includes(n.type)), [nodes.data]);
  const addLoc = useSend<any, any>("POST", "/network/locations", ["nodes"]); const addVeh = useSend<any, any>("POST", "/network/vehicles", ["vehicles", "shipments"]); const delVeh = useSend<any, number>("DELETE", (id) => `/network/vehicles/${id}`, ["vehicles", "shipments"]);
  const [name, setName] = useState(""); const [ltype, setLtype] = useState("warehouse"); const [tok, setTok] = useState<any>(null);
  const ship = (ships.data ?? []).find((s: any) => s.vehicle_id === selVeh); const sv = vehicles.find((v: any) => v.id === selVeh);
  const planRoute = async () => {
    const o = (nodes.data??EMPTY).find((n: any) => String(n.id) === rp.o), d = (nodes.data??EMPTY).find((n: any) => String(n.id) === rp.d); if (!o || !d || o.id===d.id) {setRouteError("Select two different network nodes.");return;}
    setRouteBusy(true);setRouteError(""); const legs=[{mode:rp.mode,o:[o.lat,o.lon],d:[d.lat,d.lon]}]; try { const r = demoMode.on ? demoRoute(legs) : await api("/routes/multimodal", { method: "POST", json: legs });
    setRoute({ type: "FeatureCollection", features: r.legs.map((l: any) => ({ type: "Feature", properties: { mode: l.mode }, geometry: l.geometry })), summary: r }); } catch(e) { setRouteError((e as Error).message); } finally{setRouteBusy(false);}
  };
  return (
    <div className="grid min-h-full grid-cols-1 gap-4 xl:h-full xl:grid-cols-[minmax(0,1fr)_340px]">
      <section className="command-map-shell" aria-label="Network operations map">
        <div className="map-toolbar">
          <div><p className="text-[10px] uppercase tracking-widest text-accent">Network intelligence</p><h1 className="font-semibold text-lg">Command map</h1></div>
          <div className="flex flex-wrap items-center gap-2"><button className="btn" onClick={()=>chooseBase(basemap==="osm"?"local":"osm")}>{basemap==="osm"?"Offline outline":"Street map"}</button><select className="input text-xs" aria-label="Basemap" value={basemap} onChange={e=>chooseBase(e.target.value as TileProvider)}><option value="local">Offline outline</option><option value="osm">OSM streets · online</option><option value="local-detail">Local detailed tiles</option>{(gpu||tileConfig().provider==="custom")&&<option value="custom">{gpu?"Local vector style":"Custom map"}</option>}</select>{basemap!=="local"&&<><button className="btn" onClick={()=>setDarkMap(v=>!v)}>{darkMap?"Light":"Dark"}</button><button className="btn" onClick={()=>setBaseAttempt(v=>v+1)}>Retry tiles</button></>}<button className="btn" aria-pressed={gpu} onClick={()=>{if(gpu&&basemap==="custom")chooseBase("local");setGpu(v=>!v);}}>{gpu?"Classic map":"GPU map"}</button>{gpu&&<button className="btn" onClick={()=>setBasemap("custom")}>Local vector style</button>}<button className="btn" onClick={()=>setFitVersion(v=>v+1)}>Fit network</button><button className="btn" aria-expanded={layerOpen} onClick={()=>setLayerOpen(v=>!v)}>Layers</button></div>
        </div>
        <div className="map-filterbar"><div className="relative grow min-w-36"><input className="input w-full" aria-label="Find network location" placeholder="Search node, city, state or code…" value={search} onChange={e=>setSearch(e.target.value)}/>{search.trim()&&<div className="map-search-results">{results.length?results.map(n=><button className="block w-full text-left p-2 hover:bg-ink-700" key={n.id} onClick={()=>focus(n.id)}><b>{n.name}</b><span className="block text-xs text-slate-400">{n.city} · {label(n.type)}</span></button>):<p className="p-3 text-xs">No matching network locations.</p>}</div>}</div><select className="input" aria-label="Lane mode" value={laneMode} onChange={e=>setLaneMode(e.target.value)}>{["all","road","rail","sea","air"].map(m=><option value={m} key={m}>{m==="all"?"All transport modes":label(m)}</option>)}</select><label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={riskFilter} onChange={e=>setRiskFilter(e.target.checked)}/> High risk only</label></div>
        <div className="relative flex-1 min-h-[480px]">
          <Renderer fallback={()=>{setGpu(false);if(basemap==="custom")chooseBase("local");}} basemap={basemap} darkMap={darkMap} baseAttempt={baseAttempt} onMapStatus={setMapStatus} focusNode={focusNode} focusVersion={focusVersion} fitVersion={fitVersion} nodes={visibleNodes} lanes={visibleLanes} events={evs} vehicles={vehicles} onAdd={(lat, lon) => setAddAt({ lat, lon })} onMeasure={setMeasure} onSelectVehicle={id=>{setSelVeh(id);setTok(null);}} routeGeo={route} selectedVehicle={selVeh} disruption={disruption} pickingDisruption={picking} onDisruption={(lat,lon)=>{setDisruption({lat,lon,radius:disruption?.radius??100});setPicking(false);}} />
          {layerOpen&&<div className="absolute right-3 top-3 z-1000 max-h-[75%] w-48 overflow-y-auto rounded-lg border border-ink-600 bg-ink-900/95 p-3 text-xs"><div className="flex items-center justify-between mb-2"><b>Network layers</b><button className="underline" onClick={()=>setLayerOpen(false)}>Close</button></div><select className="input mb-2 w-full" aria-label="Layer preset" defaultValue="" onChange={e=>{const presets:Record<string,string[]>={operations:["plant","warehouse","lanes","vehicles","port"],risk:["supplier_site","plant","events","port"],all:LAYERS.map(([k])=>k)};const keys=presets[e.target.value];if(keys)LAYERS.forEach(([k])=>{if(!!layers[k]!==keys.includes(k))toggleLayer(k);});}}><option value="">Preset</option><option value="operations">Operations</option><option value="risk">Risk exposure</option><option value="all">All layers</option></select>{LAYERS.map(([k,l])=><label key={k} className="flex items-center gap-2 py-1"><input type="checkbox" checked={!!layers[k]} onChange={()=>toggleLayer(k)}/>{l}</label>)}</div>}
          {measure!=null&&<div className="absolute bottom-12 left-3 z-1000 rounded-lg bg-ink-900/90 px-3 py-2 text-sm">Measured: {measure.toFixed(1)} km straight segments</div>}
          <div className="map-legend"><span><i style={{background:"#22c55e"}}/>Low</span><span><i style={{background:"#eab308"}}/>Moderate</span><span><i style={{background:"#f59e0b"}}/>High</span><span><i style={{background:"#f43f5e"}}/>Critical</span><span>– – Approximate lane</span></div>
        </div>
        <footer className="map-footer"><span role="status">{mapStatus}</span><span>{visibleNodes.length} nodes · {visibleLanes.length} lanes · {vehicles.length} vehicles · Synthetic</span></footer>
        {basemap==="local"&&<div className="map-hint">Need roads, towns, boundaries and buildings? Select <button className="underline text-accent" onClick={()=>chooseBase("osm")}>OSM streets</button> (free, internet required). Offline outline remains available.</div>}
        {nodes.isError&&<p role="alert" className="map-hint">Network data unavailable: {nodes.error.message} <button className="underline" onClick={()=>nodes.refetch()}>Retry</button></p>}
      </section>
      <aside className="min-h-0 space-y-3 overflow-y-auto" aria-label="details">{actionError&&<p role="alert" className="card text-danger text-sm">{actionError}</p>}<DisruptionPanel nodes={nodes.data??[]} value={disruption} onChange={setDisruption} picking={picking} onPick={()=>setPicking(v=>!v)}/>
        {addAt && planner && (<Card title="Add location"><div className="space-y-2 text-sm"><div className="text-xs text-slate-400">{addAt.lat.toFixed(4)}, {addAt.lon.toFixed(4)}</div>
          <input className="input w-full" placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} /><select aria-label="Location type" className="input w-full" value={ltype} onChange={(e) => setLtype(e.target.value)}>{["warehouse", "dark_wh", "mro_depot", "supplier_site", "origin"].map((t) => <option key={t}>{t}</option>)}</select>
          <div className="flex gap-2"><button className="btn btn-primary" disabled={name.length < 2||addLoc.isPending} onClick={async () => { try{await addLoc.mutateAsync({ type: ltype, name, lat: addAt.lat, lon: addAt.lon }); setAddAt(null); setName("");setActionError("");}catch(e){setActionError((e as Error).message);} }}>Save</button><button className="btn" onClick={() => setAddAt(null)}>Cancel</button></div></div></Card>)}
        {selVeh && sv && (<Card title={`Vehicle ${sv.reg_no}`} right={<button className="text-xs underline" onClick={() => setSelVeh(null)}>close</button>}><div className="space-y-1 text-sm">
          <div><Badge tone="accent">{sv.status}</Badge> <Badge>{sv.position_source}</Badge>{sv.illustrative && <Badge tone="warn">illustrative</Badge>}</div>
          {ship && <><div>Cargo: {ship.cargo} × {ship.quantity}</div><div>Progress {pct(ship.progress)} · {ship.distance_remaining_km?.toFixed(0)} km left</div><div>ETA {String(ship.eta).slice(0, 16)}</div><div>Model-predicted extra delay: {ship.predicted_delay_days == null ? "–" : `${ship.predicted_delay_days.toFixed(1)} d`}</div><div>Next: {ship.next_checkpoint}</div></>}
          {planner && <div className="flex flex-wrap gap-2 pt-2"><button className="btn" onClick={async () => {try{setTok(await api(`/network/vehicles/${sv.id}/device-token`, { method: "POST" }));setActionError("");}catch(e){setActionError((e as Error).message);}}}>Phone tracking link</button><button className="btn" onClick={async () => {try{await delVeh.mutateAsync(sv.id);setSelVeh(null);setActionError("");}catch(e){setActionError((e as Error).message);}}}>Remove</button></div>}
          {tok && <div className="break-all rounded-sm bg-ink-900 p-2 text-xs">Open on the phone: <b>{typeof window !== "undefined" ? window.location.origin : ""}/track?vehicle={sv.id}&amp;t={tok.token}</b></div>}</div></Card>)}
        {selectedNode != null && (<Card title={panel.data?.location?.name ?? "Node"} right={<button className="text-xs underline" onClick={() => selectNode(null)}>close</button>}>
          {panel.isLoading ? <Spinner /> : panel.data && (<div className="space-y-2 text-sm">
            <div className="flex flex-wrap gap-1"><Badge tone="accent">{panel.data.location.type}</Badge>{panel.data.supplier && <Badge>tier {panel.data.supplier.tier}</Badge>}{panel.data.location.needs_review && <Badge tone="warn">location needs review</Badge>}<Badge>{panel.data.location.precision}</Badge></div>
            <div className="text-xs text-slate-400">{panel.data.location.city}, {panel.data.location.state} · {panel.data.location.lat.toFixed(4)}, {panel.data.location.lon.toFixed(4)}</div>
            {(panel.data.risk??[]).filter((r: any) => r.risk_type === "composite").map((r: any) => (<div key={r.risk_type}><div style={{ color: riskColor(r.score) }} className="font-medium">Risk {pct(r.score)} · expected loss {fmtINR(r.expected_loss_inr)} <span className="text-xs text-slate-400">(confidence {pct(r.confidence)})</span></div>
              {r.drivers?.slice(0, 4).map((d: any) => <div key={d.feature} className="flex justify-between text-xs"><span>{label(d.feature)}</span><span className={d.contribution >= 0 ? "text-danger" : "text-ok"}>{d.contribution >= 0 ? "+" : ""}{d.contribution.toFixed(3)}</span></div>)}</div>))}
            {panel.data.supplier && <div className="grid grid-cols-2 gap-1 text-xs"><div>OTIF {pct(panel.data.supplier.performance.otif, 1)}</div><div>Avg delay {panel.data.supplier.performance.avg_delay?.toFixed(1)} d</div><div>Reject {panel.data.supplier.performance.reject?.toFixed(2)}%</div><div>Spend {fmtINR(panel.data.supplier.performance.spend)}</div></div>}
            {panel.data.alternates?.length > 0 && <div><div className="mb-1 text-xs font-medium text-slate-300">Top alternates for its first part</div>{panel.data.alternates.map((a: any) => <div key={a.supplier_id} className="text-xs">{a.name} · suitability {a.suitability?.toFixed(2)}</div>)}</div>}
            {Object.keys(panel.data.orders??{}).length > 0 && <div className="text-xs text-slate-400">Orders: {Object.entries(panel.data.orders??{}).map(([k, v]) => `${k} ${v}`).join(" · ")}</div>}
          </div>)}</Card>)}
        <Card title="Find a node (keyboard-friendly alternative to the map)"><select className="input w-full" aria-label="select a node" value={selectedNode ?? ""} onChange={(e) => e.target.value?focus(+e.target.value):selectNode(null)}><option value="">Choose a plant, port, warehouse or supplier…</option>{(nodes.data ?? []).map((n: any) => <option key={n.id} value={n.id}>{n.name} ({n.type})</option>)}</select></Card>
        <RouteIntelligence nodes={nodes.data??EMPTY} disruption={disruption} onRoute={setRoute}/>
        <Card title="Multimodal route planner"><div className="space-y-2 text-sm">
          <select aria-label="Route origin" className="input w-full" value={rp.o} onChange={(e) => setRp({ ...rp, o: e.target.value })}><option value="">From…</option>{plants.map((n: any) => <option key={n.id} value={n.id}>{n.name}</option>)}</select>
          <select aria-label="Route destination" className="input w-full" value={rp.d} onChange={(e) => setRp({ ...rp, d: e.target.value })}><option value="">To…</option>{plants.map((n: any) => <option key={n.id} value={n.id}>{n.name}</option>)}</select>
          <div className="flex gap-2"><select aria-label="Route mode" className="input" value={rp.mode} onChange={(e) => setRp({ ...rp, mode: e.target.value })}>{["road", "rail", "sea", "air"].map((m) => <option key={m}>{m}</option>)}</select><button className="btn btn-primary" onClick={planRoute} disabled={!rp.o || !rp.d || rp.o===rp.d || routeBusy}>{routeBusy?"Planning…":"Plan"}</button>{route && <button className="btn" onClick={() => setRoute(null)}>Clear</button>}</div>
          {routeError&&<p role="alert">{routeError}</p>}{demoMode.on&&<p className="text-xs text-slate-400">Offline estimates use straight-line distance, not road navigation.</p>}{route?.summary && <SaveWork key={JSON.stringify(rp)} kind="scenario" title="Route plan" payload={{...rp,summary:route.summary}}>Save route scenario</SaveWork>}{route?.summary && <div className="text-xs text-slate-300">{route.summary.distance_km.toFixed(0)} km · {(route.summary.duration_s / 3600).toFixed(1)} h · {route.summary.co2e_kg_per_tonne.toFixed(0)} kgCO₂e/t {route.summary.legs.some((l: any) => l.approximate) && <Badge tone="warn">approximate path</Badge>}</div>}</div></Card>
        {planner && (<Card title="Vehicles" right={<button className="btn" onClick={() => setVform(vform ? null : { reg_no: "", cargo: "", quantity: 100, origin_loc_id: "", dest_loc_id: "" })}>{vform ? "Cancel" : "Add vehicle"}</button>}>
          {vform && (<div className="space-y-2 text-sm"><input className="input w-full" placeholder="Registration e.g. TN01AB1234" value={vform.reg_no} onChange={(e) => setVform({ ...vform, reg_no: e.target.value })} /><input className="input w-full" placeholder="Cargo" value={vform.cargo} onChange={(e) => setVform({ ...vform, cargo: e.target.value })} />
            <select aria-label="Vehicle origin" className="input w-full" value={vform.origin_loc_id} onChange={(e) => setVform({ ...vform, origin_loc_id: e.target.value })}><option value="">Origin…</option>{plants.map((n: any) => <option key={n.id} value={n.id}>{n.name}</option>)}</select>
            <select aria-label="Vehicle destination" className="input w-full" value={vform.dest_loc_id} onChange={(e) => setVform({ ...vform, dest_loc_id: e.target.value })}><option value="">Destination…</option>{plants.map((n: any) => <option key={n.id} value={n.id}>{n.name}</option>)}</select>
            <button className="btn btn-primary" disabled={!vform.reg_no || !vform.origin_loc_id || !vform.dest_loc_id||vform.origin_loc_id===vform.dest_loc_id||addVeh.isPending} onClick={async () => { const o = (nodes.data??EMPTY).find((n: any) => String(n.id) === vform.origin_loc_id); if(!o)return;try{await addVeh.mutateAsync({ reg_no: vform.reg_no, cargo: vform.cargo, quantity: +vform.quantity, lat: o.lat, lon: o.lon, origin_loc_id: +vform.origin_loc_id, dest_loc_id: +vform.dest_loc_id }); setVform(null);setActionError("");}catch(e){setActionError((e as Error).message);} }}>Create shipment</button></div>)}
          <p className="mt-2 text-xs text-slate-400">Planner tools on the map: drag mode (toolbar) to move nodes; marker tool to add a location; line tool to measure.</p></Card>)}
      </aside>
    </div>
  );
}
