"use client";
import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet.markercluster";
import "@geoman-io/leaflet-geoman-free";
import { api, can, riskColor } from "@/lib/api";
import { useUI } from "@/store/ui";
import { LOCAL_STATES } from "@/lib/localStates";
import { validPoint, lanePath, mapLabelCandidates } from "@/lib/mapData";
import { tileConfig, type TileProvider } from "@/lib/tiles";

const TYPE_STYLE: Record<string, { r: number; c: string }> = {
  plant: { r: 9, c: "#2dd4bf" }, office: { r: 6, c: "#38bdf8" }, rnd: { r: 6, c: "#38bdf8" }, data_centre: { r: 7, c: "#38bdf8" }, warehouse: { r: 6, c: "#a78bfa" }, dark_wh: { r: 6, c: "#c084fc" }, mro_depot: { r: 6, c: "#f472b6" },
  port: { r: 8, c: "#60a5fa" }, supplier_site: { r: 5, c: "#94a3b8" }, origin: { r: 5, c: "#fbbf24" }, airport: { r: 5, c: "#e2e8f0" }, rail_node: { r: 5, c: "#fb923c" },
};
const MODE_STYLE: Record<string, { w: number; dash?: string }> = { road: { w: 1.4 }, rail: { w: 2, dash: "6 4" }, sea: { w: 2, dash: "2 6" }, air: { w: 1.2, dash: "1 8" } };
const truckIcon = (h: number, selected: boolean, src?: string) => L.divIcon({ className: "", iconSize: [22, 22], iconAnchor: [11, 11],
  html: `<div class="truck-icon" style="transform:rotate(${h || 0}deg)"><svg width="22" height="22" viewBox="0 0 24 24" fill="${src === "phone" ? "#22c55e" : selected ? "#f59e0b" : "#e2e8f0"}" stroke="#0b111b" stroke-width="1.2"><path d="M12 2 L19 20 L12 16 L5 20 Z"/></svg></div>` });

// Leaflet positions markers with translate3d, which promotes every marker to its own compositor layer. With 150-200 trucks that dominated pan cost
// (software compositor, 1500-node stress case: ~50 fps with trucks hidden vs ~33 fps shown), so trucks use a plain 2D translate and share the marker pane's layer.
type PosMarker = { _icon?: HTMLElement & { _leaflet_pos?: L.Point }; _zIndex: number; options: { zIndexOffset?: number }; _resetZIndex: () => void };
const TruckMarker = L.Marker.extend({
  _setPos(this: PosMarker, pos: L.Point) {
    if (this._icon) { this._icon._leaflet_pos = pos; this._icon.style.transform = `translate(${pos.x}px, ${pos.y}px)`; }
    this._zIndex = pos.y + (this.options.zIndexOffset ?? 0); this._resetZIndex();
  },
}) as unknown as typeof L.Marker;

import type {Disruption} from "@/components/DisruptionPanel";

export type MapProps = { basemap?:TileProvider; baseAttempt?:number; darkMap?:boolean; onMapStatus?:(message:string)=>void; focusNode?:number|null; focusVersion?:number; fitVersion?:number; disruption?:Disruption|null; pickingDisruption?:boolean; onDisruption?:(lat:number,lon:number)=>void; nodes: any[]; lanes: any[]; events: any[]; vehicles: any[]; onAdd: (lat: number, lon: number) => void; onMeasure: (km: number) => void; onSelectVehicle: (id: number) => void; routeGeo: any; selectedVehicle: number | null };

export default function MapView({ nodes, lanes, events, vehicles, onAdd, onMeasure, onSelectVehicle, routeGeo, selectedVehicle, disruption, pickingDisruption, onDisruption, basemap, baseAttempt, darkMap=true, onMapStatus, focusNode, focusVersion, fitVersion }: MapProps) {
  const [outlineFallback,setOutlineFallback]=useState(false);
  const el = useRef<HTMLDivElement>(null); const map = useRef<L.Map | null>(null); const nodeCount = useRef(0);
  const groups = useRef<{ renderer?: L.Canvas; nodes?: L.MarkerClusterGroup; lanes?: L.LayerGroup; events?: L.LayerGroup; veh?: L.LayerGroup; infra: Record<string, L.GeoJSON>; route?: L.GeoJSON }>({ infra: {} });
  const vm = useRef<Record<number, { m: L.Marker; from: L.LatLng; to: L.LatLng; t0: number }>>({});
  const layers=useUI(s=>s.layers); const selectNode=useUI(s=>s.selectNode); const user=useUI(s=>s.user); const editable = can(user?.role, "planner");
  const cb = useRef({ onAdd, onMeasure, onSelectVehicle, onMapStatus });
  useEffect(() => { cb.current = { onAdd, onMeasure, onSelectVehicle, onMapStatus }; });

  useEffect(() => {
    if (!el.current || map.current) return;
    const renderer = L.canvas({ padding: 0.5 }); groups.current.renderer = renderer;
    const m = L.map(el.current, { center: [22.5, 79], zoom: 5, minZoom: 4, maxZoom: 18, preferCanvas: true, renderer, zoomControl: true, maxBounds: [[2, 60], [40, 102]] });
    // Basemap uses its own renderer/pane so a failed detailed tile never covers network overlays.
    m.createPane("offlineBase"); m.getPane("offlineBase")!.style.zIndex="180";
    const baseRenderer=L.canvas({pane:"offlineBase",padding:.1});
    m.attributionControl.addAttribution(tileConfig("local", "").attribution);
    const base=L.geoJSON(undefined,{renderer:baseRenderer,interactive:false,style:{color:"#526d7c",weight:1.15,fillColor:"#233c48",fillOpacity:1}}).addTo(m);
    const abort=new AbortController();
    fetch("/geo/south-asia.geojson",{signal:abort.signal}).then(r=>{if(!r.ok)throw Error("Outline unavailable");return r.json();}).then(geo=>{if(map.current===m)base.addData(geo);}).catch(()=>{});
    if(LOCAL_STATES){const states=L.geoJSON(undefined,{renderer:baseRenderer,interactive:false,style:{color:"#839aaa",weight:.8,fill:false}}).addTo(m);fetch("/geo/india-admin1.geojson",{signal:abort.signal}).then(r=>{if(!r.ok)throw Error();return r.json();}).then(geo=>{if(map.current===m){states.addData(geo);m.attributionControl.addAttribution("Natural Earth admin-1 · indicative");}}).catch(()=>{});}
    L.control.scale({imperial:false,position:"bottomleft"}).addTo(m);
    const resize=new ResizeObserver(()=>m.invalidateSize({pan:false,debounceMoveend:true})); resize.observe(el.current);
    groups.current.lanes = L.layerGroup().addTo(m); groups.current.events = L.layerGroup().addTo(m); groups.current.veh = L.layerGroup().addTo(m);
    groups.current.nodes = L.markerClusterGroup({ animate: false, chunkedLoading: false, chunkProgress: (done, total) => { if (done === total) performance.mark("cm-nodes-ready", { detail: { n: total, nodes: nodeCount.current } }); }, disableClusteringAtZoom: 9, maxClusterRadius: 45, showCoverageOnHover: false,
      iconCreateFunction: (c) => L.divIcon({ html: `<div class="cluster-dot" style="width:30px;height:30px">${c.getChildCount()}</div>`, className: "", iconSize: [30, 30] }) }).addTo(m);
    if (editable && (m as any).pm) {
      (m as any).pm.addControls({ position: "topleft", drawMarker: true, drawPolyline: true, drawCircleMarker: false, drawRectangle: false, drawPolygon: false, drawCircle: false, drawText: false, editMode: false, dragMode: true, cutPolygon: false, removalMode: false, rotateMode: false });
      // Leaflet-Geoman renders icon-only <a href="#"> buttons; name them from their container title (axe: link-name)
      const nameGeoman = () => document.querySelectorAll<HTMLElement>(".leaflet-pm-toolbar .button-container[title]").forEach((c) => c.querySelector("a")?.setAttribute("aria-label", c.getAttribute("title") || "map tool"));
      nameGeoman(); setTimeout(nameGeoman, 300);
      m.on("pm:create", (e: any) => {
        if (e.shape === "Marker") { const p = e.layer.getLatLng(); m.removeLayer(e.layer); cb.current.onAdd(p.lat, p.lng); }
        else if (e.shape === "Line") { const pts = e.layer.getLatLngs() as L.LatLng[]; let km = 0; for (let i = 1; i < pts.length; i++) km += pts[i - 1].distanceTo(pts[i]) / 1000; cb.current.onMeasure(km); setTimeout(() => m.removeLayer(e.layer), 6000); }
      });
    }
    map.current = m; (window as any).__cmap = m;
    return () => { abort.abort();resize.disconnect();m.remove(); map.current = null; vm.current = {};groups.current={infra:{}}; };
  }, []);

  // Standard Leaflet image tiles: no canvas/CORS workaround, no key, no prefetch.
  useEffect(()=>{
    const m=map.current;if(!m||!el.current)return;
    setOutlineFallback(false);
    const tc=tileConfig(basemap??tileConfig().provider, basemap==="custom"||!basemap?undefined:"");
    el.current.classList.toggle("map-tiles-dark",darkMap&&tc.provider!=="local");
    if(tc.provider==="local"){cb.current.onMapStatus?.("Offline outline · street detail available from Basemap");return;}
    let failures=0,loaded=0,stopped=false;
    const tile=L.tileLayer(tc.url,{attribution:tc.attribution,subdomains:tc.subdomains,maxZoom:tc.maxZoom,referrerPolicy:"strict-origin-when-cross-origin",keepBuffer:1,updateWhenIdle:true,updateWhenZooming:false,errorTileUrl:"data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="});
    const stop=()=>{if(stopped)return;stopped=true;tile.remove();setOutlineFallback(true);cb.current.onMapStatus?.("Detailed tiles unavailable · offline outline restored. Select another basemap or retry.");};
    const onError=()=>{failures++;if(failures>=4&&loaded===0)stop();else cb.current.onMapStatus?.("Some detailed tiles unavailable · outline visible underneath");};
    const onLoad=(e:L.TileEvent)=>{if((e.tile as HTMLImageElement).src?.startsWith("data:"))return;loaded++;if(!stopped&&failures===0)cb.current.onMapStatus?.(tc.provider==="osm"?"OpenStreetMap · online street detail":"Detailed basemap");};
    tile.on("tileerror",onError);
    tile.on("tileload",onLoad);
    cb.current.onMapStatus?.("Loading detailed basemap…");tile.addTo(m);
    return()=>{stopped=true;tile.off("tileerror",onError);tile.off("tileload",onLoad);tile.remove();};
  },[basemap,darkMap,baseAttempt]);
  useEffect(()=>{const m=map.current;if(!m||focusNode==null)return;const n=nodes.find(n=>n.id===focusNode);if(n&&validPoint(n.lat,n.lon))m.setView([n.lat,n.lon],Math.max(m.getZoom(),10),{animate:true});},[focusNode,focusVersion]);
  useEffect(()=>{const m=map.current;if(!m||!fitVersion)return;const points=nodes.filter(n=>validPoint(n.lat,n.lon)).map(n=>L.latLng(n.lat,n.lon));if(points.length)m.fitBounds(L.latLngBounds(points),{padding:[45,45],maxZoom:9});},[fitVersion]);
  useEffect(() => {const m=map.current;if(!m||!pickingDisruption||!onDisruption)return;const click=(e:L.LeafletMouseEvent)=>onDisruption(e.latlng.lat,e.latlng.lng);m.on("click",click);return()=>{m.off("click",click);};},[pickingDisruption,onDisruption]);
  useEffect(() => {const m=map.current;if(!m||!disruption||!validPoint(disruption.lat,disruption.lon)||!Number.isFinite(disruption.radius))return;const circle=L.circle([disruption.lat,disruption.lon],{radius:disruption.radius*1000,color:"#fb923c",fillOpacity:.17,interactive:false}).addTo(m);return()=>{circle.remove();};},[disruption]);

  // Labels are only shown in outline mode and greedily decluttered in screen space.
  useEffect(()=>{const m=map.current;if(!m)return;const labels=L.layerGroup().addTo(m);
    const show=()=>{labels.clearLayers();if(basemap&&basemap!=="local"&&!outlineFallback)return;const occupied:{x:number;y:number;w:number}[]=[];const bounds=m.getBounds();for(const n of mapLabelCandidates(nodes.filter(n=>layers[n.type]),m.getZoom())){if(!bounds.contains([n.lat,n.lon]))continue;const name=n.type==="port"?n.name:n.city;const p=m.latLngToContainerPoint([n.lat,n.lon]);const w=Math.min(160,Math.max(40,String(name).length*6));if(occupied.some(o=>Math.abs(o.x-p.x)<(o.w+w)/2+8&&Math.abs(o.y-p.y)<22))continue;occupied.push({x:p.x,y:p.y,w});const text=document.createElement("span");text.textContent=name;L.tooltip({permanent:true,direction:"bottom",offset:[0,8],className:"local-city-label",interactive:false}).setLatLng([n.lat,n.lon]).setContent(text).addTo(labels);}};
    m.on("moveend zoomend",show);show();return()=>{m.off("moveend zoomend",show);labels.remove();};},[nodes,layers,basemap,outlineFallback]);

  // nodes (cluster group) -- draggable via Geoman drag mode for planners
  useEffect(() => {
    const g = groups.current.nodes; if (!g) return; g.clearLayers();
    performance.clearMarks("cm-nodes-start"); performance.clearMarks("cm-nodes-ready"); nodeCount.current = nodes.length; performance.mark("cm-nodes-start"); // read by e2e/perf-1500.spec.ts
    const mk: L.Layer[] = [];
    for (const n of nodes) {
      if (!layers[n.type] || !validPoint(n.lat,n.lon)) continue; const st = TYPE_STYLE[n.type] ?? { r: 5, c: "#94a3b8" };
      const color = n.risk != null && n.type !== "plant" ? riskColor(n.risk) : st.c;
      // MarkerCluster expects actual Markers, not Path/CircleMarker objects.
      const diameter=Math.max(10,st.r*2);const dot=document.createElement("span");dot.className="network-node-dot";dot.style.backgroundColor=color;dot.style.width=`${diameter}px`;dot.style.height=`${diameter}px`;
      const c=L.marker([n.lat,n.lon],{icon:L.divIcon({className:"network-node-icon",html:dot.outerHTML,iconSize:[diameter,diameter],iconAnchor:[diameter/2,diameter/2]}),title:String(n.name??"Network node"),keyboard:true,pmIgnore:!editable||n.editable===false});
      const tooltip=document.createElement("span");tooltip.textContent=`${n.name}${n.risk != null ? ` · risk ${(n.risk * 100).toFixed(0)}%` : ""}`;c.bindTooltip(tooltip,{direction:"top"});
      c.on("click", () => selectNode(n.id));
      if (editable && n.editable !== false) c.on("pm:dragend", async (e: any) => { const p = e.layer.getLatLng(); try { await api(`/network/locations/${n.id}`, { method: "PATCH", json: { lat: p.lat, lon: p.lng } }); } catch (err) { alert((err as Error).message); } });
      mk.push(c);
    }
    g.addLayers(mk);
    performance.mark("cm-nodes-ready", {detail:{n:mk.length,nodes:nodeCount.current}});
  }, [nodes, layers, editable]);

  useEffect(() => {
    const g = groups.current.lanes; if (!g) return; g.clearLayers(); if (!layers.lanes) return;
    const r = groups.current.renderer ?? L.canvas({ padding: 0.5 });
    for (const l of lanes) { const s = MODE_STYLE[l.mode] ?? { w: 1.2 };const path=lanePath(l);if(path.length<2)continue;
      const tip=document.createElement("span");tip.textContent=`${l.mode} · ${Number.isFinite(l.distance_km)?l.distance_km.toFixed(0):"–"} km${l.delay_risk != null?` · late risk ${(l.delay_risk*100).toFixed(0)}%`:""}${l.route_source?.includes("approx")?" · approximate path":""}`;
      L.polyline(path,{renderer:r,color:l.delay_risk!=null?riskColor(l.delay_risk):"#64748b",weight:s.w,opacity:.38,dashArray:l.route_source?.includes("approx")?"4 7":s.dash,smoothFactor:1.5}).bindTooltip(tip).addTo(g);}
  }, [lanes, layers.lanes]);

  useEffect(() => {
    const g = groups.current.events; if (!g) return; g.clearLayers(); if (!layers.events) return;
    for (const e of events) if (validPoint(e.lat,e.lon)) L.circle([e.lat, e.lon], { radius: 60000 + (e.severity ?? 0.5) * 80000, color: e.kind === "port" ? "#60a5fa" : "#f59e0b", weight: 1, fillOpacity: 0.12 }).bindTooltip(()=>{const t=document.createElement("span");t.textContent=String(e.text??"Event");return t;}).addTo(g);
  }, [events, layers.events]);

  // Viewport-bounded infrastructure, abort stale requests on move/layer changes.
  useEffect(()=>{const m=map.current;if(!m)return;let controller:AbortController|null=null;let timer:ReturnType<typeof setTimeout>;
    const load=()=>{controller?.abort();controller=new AbortController();const signal=controller.signal;const b=m.getBounds();const bbox=[b.getWest(),b.getSouth(),b.getEast(),b.getNorth()].map(v=>v.toFixed(4)).join(",");
      for(const kind of ["boundary","airport","rail_node","road","rail"]){const key=kind==="boundary"?"boundaries":kind==="road"?"roads":kind;const old=groups.current.infra[kind];if(old){old.remove();delete groups.current.infra[kind];}if(!layers[key]||((kind==="road"||kind==="rail")&&m.getZoom()<7))continue;
        api(`/geo/infra?kind=${kind}&bbox=${bbox}&limit=1000`,{signal}).then(fc=>{if(signal.aborted||map.current!==m||!fc?.features)return;const gj=L.geoJSON(fc,{renderer:groups.current.renderer,style:{color:kind==="boundary"?"#8ca7b8":"#718096",weight:kind==="boundary"?1.1:.9,fill:false,opacity:.65},pointToLayer:(_f,ll)=>L.circleMarker(ll,{radius:3,color:"#94a3b8",weight:1}),onEachFeature:(f,l)=>{if(f.properties?.name){const t=document.createElement("span");t.textContent=String(f.properties.name);l.bindTooltip(t);}}}).addTo(m);groups.current.infra[kind]=gj;}).catch(()=>{});
      }};
    const schedule=()=>{clearTimeout(timer);timer=setTimeout(load,250);};m.on("moveend",schedule);load();return()=>{clearTimeout(timer);controller?.abort();m.off("moveend",schedule);};},[layers.boundaries,layers.airport,layers.rail_node,layers.roads,layers.rail]);

  // vehicles: create/remove markers from list; positions animate from the store without React re-render
  useEffect(() => {
    const g = groups.current.veh; if (!g) return; const ids = new Set(vehicles.map((v) => v.id));
    for (const id of Object.keys(vm.current).map(Number)) if (!ids.has(id) || !layers.vehicles) { g.removeLayer(vm.current[id].m); delete vm.current[id]; }
    if (!layers.vehicles) return;
    for (const v of vehicles) {
      if(!validPoint(v.lat,v.lon))continue;
      if (vm.current[v.id]) { vm.current[v.id].m.setIcon(truckIcon(v.heading, v.id === selectedVehicle, v.position_source)); continue; }
      const pos = L.latLng(v.lat, v.lon);
      const m = new TruckMarker(pos, { icon: truckIcon(v.heading, v.id === selectedVehicle, v.position_source), draggable: false, keyboard: true, title: v.reg_no });
      const tip=document.createElement("span");tip.textContent=`${v.reg_no}${v.illustrative ? " (illustrative)" : ""}`;m.bindTooltip(tip); m.on("click", () => cb.current.onSelectVehicle(v.id)); m.addTo(g);
      vm.current[v.id] = { m, from: pos, to: pos, t0: 0 };
    }
  }, [vehicles, layers.vehicles, selectedVehicle]);

  useEffect(() => {
    let raf = 0; let last = useUI.getState().vehicles; let lastStep = 0;
    const step = (t: number) => {
      raf = 0;
      if (t - lastStep < 50) { raf = requestAnimationFrame(step); return; }
      lastStep = t;
      let any = false;
      for (const e of Object.values(vm.current)) {
        if (e.from.equals(e.to, 1e-6)) continue;
        const k = Math.min(1, (t - e.t0) / 4500);
        if (k >= 1) {
          e.from = e.to;
          e.m.setLatLng(e.to);
        } else {
          any = true;
          const mapObj = (e.m as unknown as { _map?: L.Map })._map;
          if (!mapObj || mapObj.getBounds().pad(0.25).contains(e.to) || mapObj.getBounds().pad(0.25).contains(e.from)) {
            e.m.setLatLng([e.from.lat + (e.to.lat - e.from.lat) * k, e.from.lng + (e.to.lng - e.from.lng) * k]);
          }
        }
      }
      if (any) raf = requestAnimationFrame(step);
    };
    const kick = () => { if (!raf) raf = requestAnimationFrame(step); };
    const unsub = useUI.subscribe((s) => {
      if (s.vehicles === last) return; last = s.vehicles;
      let changed = false;
      for (const [id, p] of Object.entries(s.vehicles)) {
        const e = vm.current[+id]; if (!e||!validPoint(p.lat,p.lon)) continue;
        const cur = e.m.getLatLng(); const next = L.latLng(p.lat, p.lon);
        if (!cur.equals(next, 1e-6)) { e.from = cur; e.to = next; e.t0 = performance.now(); changed = true; }
        if (p.heading != null) e.m.setIcon(truckIcon(p.heading, +id === selectedVehicle, p.source));
      }
      if (changed) kick();
    });
    return () => { unsub(); if (raf) cancelAnimationFrame(raf); };
  }, [selectedVehicle]);

  useEffect(() => {
    const m = map.current; if (!m) return; if (groups.current.route) { m.removeLayer(groups.current.route); groups.current.route = undefined; }
    if (routeGeo) { groups.current.route = L.geoJSON(routeGeo, { style: (f) => ({ color: ({ road: "#2dd4bf", rail: "#fb923c", sea: "#60a5fa", air: "#e879f9" } as any)[f?.properties?.mode] ?? "#2dd4bf", weight: 4, opacity: 0.9 }) }).addTo(m); const bounds=groups.current.route.getBounds();if(bounds.isValid())m.fitBounds(bounds.pad(.2),{maxZoom:13}); }
  }, [routeGeo]);

  return <div ref={el} className="absolute inset-0 w-full rounded-xl" role="application" aria-label="Supply-chain command map" />;
}
