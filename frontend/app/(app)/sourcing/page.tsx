"use client";
import QuotePlanner from "@/components/QuotePlanner";
import { QuoteTask } from "@/components/WorkflowPanels";
import { useState } from "react";
import { useGet, useSend } from "@/hooks/useApi";
import { useUI } from "@/store/ui";
import { demoMode, can, fmtINR, pct, riskColor } from "@/lib/api";
import { Badge, Card, Chart, Empty, ErrorBox, Spinner, Table, Tabs, axisBase } from "@/components/ui";

export default function Sourcing() {
  const { user } = useUI(); const [tab, setTab] = useState("alt"); const [q, setQ] = useState(""); const [part, setPart] = useState<any>(null);
  const parts = useGet<any[]>(["parts", q], `/parts?q=${encodeURIComponent(q)}`);
  const alts = useGet<any[]>(["alternates", String(part?.id)], `/sourcing/alternates?part_id=${part?.id}`, { enabled: !!part });
  const vendors = useGet<any[]>(["vendors"], "/sourcing/vendors");
  const meta = useGet<any>(["meta"], "/meta");
  return (
    <div className="space-y-4"><QuoteTask/>{demoMode.on&&<Card title="Offline sourcing"><p className="text-sm text-slate-400">The bundled snapshot does not contain part-level supplier quotes. Use the quote planning lab for a verified allocation over your entered assumptions.</p><button className="btn btn-primary mt-2" onClick={()=>setTab("lab")}>Open quote planning lab</button></Card>}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "alt", label: "Alternates & lot compare" }, { id: "opt", label: "Split optimiser" }, { id: "lab", label: "Quote planning lab" }, { id: "scn", label: "Scenarios" }, { id: "price", label: "Price forecast" }, { id: "vend", label: "Vendor scorecards" }, { id: "spend", label: "Spend" }]} />
      {["alt", "opt", "price"].includes(tab) && (
        <Card title="Part"><div className="flex gap-2"><input className="input w-64" placeholder="Search part name or SKU" value={q} onChange={(e) => setQ(e.target.value)} aria-label="search parts" />
          <div className="flex max-w-3xl flex-wrap gap-1 overflow-hidden">{(parts.data ?? []).slice(0, 8).map((p) => <button key={p.id} className={`btn ${part?.id === p.id ? "btn-primary" : ""}`} onClick={() => setPart(p)}>{p.sku}</button>)}</div></div>
          {part && <div className="mt-2 text-sm text-slate-300">{part.name} · {part.category} · criticality {part.criticality} {part.has_price_history ? <Badge tone="ok">price history</Badge> : null}</div>}</Card>)}
      {tab === "alt" && <AltTab part={part} alts={alts} />}
      {tab === "lab" && <QuotePlanner />}
      {tab === "opt" && <OptTab part={part} canRun={!demoMode.on&&can(user?.role, "planner")} schemes={meta.data?.config?.policy_refs ?? []} />}
      {tab === "scn" && <ScenarioTab />}
      {tab === "price" && <PriceTab part={part} />}
      {tab === "vend" && <Card title="Tier-1 vendor scorecards">{vendors.isLoading ? <Spinner /> : <Table max={80} rows={vendors.data ?? []} cols={[{ k: "name", h: "Vendor" }, { k: "category", h: "Category" }, { k: "otif", h: "OTIF", f: (r) => pct(r.otif, 1) }, { k: "avg_delay", h: "Avg delay", f: (r) => r.avg_delay?.toFixed(1) }, { k: "reject_pct", h: "Reject %", f: (r) => r.reject_pct?.toFixed(2) }, { k: "spend", h: "Spend", f: (r) => fmtINR(r.spend) }, { k: "composite", h: "Risk pct.", f: (r) => <span style={{ color: riskColor(r.composite) }}>{pct(r.composite)}</span> }]} />}</Card>}
      {tab === "spend" && <SpendTab />}
    </div>
  );
}

function AltTab({ part, alts }: { part: any; alts: any }) {
  const [cmp, setCmp] = useState<any>(null); const [qty, setQty] = useState(500);
  const compare = useSend<any, any>("POST", "/sourcing/compare");
  const [cur, setCur] = useState<number | null>(null);
  if (!part) return <Empty>Pick a part to rank alternate suppliers.</Empty>;
  const rows = alts.data ?? [];
  const wf = compare.data?.waterfall ?? [];
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card title="Ranked alternates (LambdaRank model)">{alts.isLoading ? <Spinner /> : alts.error ? <ErrorBox error={alts.error} /> :
        <Table rows={rows} onRow={(r) => { setCmp(r); }} selected={(r) => r.supplier_id === cmp?.supplier_id} cols={[{ k: "name", h: "Supplier" }, { k: "suit", h: "Suitability", f: (r) => r.suitability?.toFixed(2) }, { k: "price", h: "Quote", f: (r) => r.has_quote ? `₹${r.price.toFixed(0)}` : <Badge>no quote</Badge> }, { k: "lt", h: "Lead d", f: (r) => r.lead_time_days?.toFixed(0) ?? "–" }, { k: "loc", h: "Localised", f: (r) => r.localised_pct != null ? `${r.localised_pct.toFixed(0)}%` : "–" }, { k: "risk", h: "Risk", f: (r) => <span style={{ color: riskColor(r.risk_pct) }}>{pct(r.risk_pct)}</span> }]} />}
        <p className="mt-2 text-xs text-slate-400">Click an alternate to compare a lot against a current supplier.</p></Card>
      <Card title="Lot comparison — landed cost bridge">
        {!cmp ? <Empty>Select an alternate.</Empty> : (<div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-sm">Qty <input className="input w-24" type="number" value={qty} onChange={(e) => setQty(+e.target.value)} />
            Current supplier id <input className="input w-24" type="number" value={cur ?? ""} onChange={(e) => setCur(+e.target.value)} placeholder={String(rows.find((r: any) => r.has_quote && r.supplier_id !== cmp.supplier_id)?.supplier_id ?? "")} />
            <button className="btn btn-primary" disabled={!cmp.has_quote} onClick={() => compare.mutate({ part_id: part.id, qty, current_supplier: cur ?? rows.find((r: any) => r.has_quote && r.supplier_id !== cmp.supplier_id)?.supplier_id, alt_supplier: cmp.supplier_id })}>Compare</button></div>
          {!cmp.has_quote && <p className="text-xs text-warn">This supplier has no quote for the part, so a landed-cost comparison needs an RFQ first.</p>}
          {compare.error && <ErrorBox error={compare.error} />}
          {compare.data && !compare.data.error && (<><div className="text-sm">Alternate vs current: <b className={compare.data.delta_inr > 0 ? "text-danger" : "text-ok"}>{fmtINR(compare.data.delta_inr)} ({compare.data.delta_pct.toFixed(1)}%)</b> · predicted delay {compare.data.current.predicted_delay_days.toFixed(1)}d → {compare.data.alternate.predicted_delay_days.toFixed(1)}d · CO₂e {compare.data.current.co2e_kg.toFixed(0)} → {compare.data.alternate.co2e_kg.toFixed(0)} kg</div>
            <Chart height={240} option={{ xAxis: { type: "category", data: wf.map((w: any) => w.component), ...axisBase }, yAxis: { type: "value", ...axisBase }, series: [{ type: "bar", data: wf.map((w: any) => ({ value: Math.round(w.delta), itemStyle: { color: w.delta > 0 ? "#f43f5e" : "#22c55e" } })) }] }} /></>)}
          {compare.data?.error && <p className="text-sm text-warn">{compare.data.error}</p>}</div>)}
      </Card>
    </div>
  );
}

function OptTab({ part, canRun, schemes }: { part: any; canRun: boolean; schemes: string[] }) {
  const [f, setF] = useState<any>({ demand: 200, min_sources: 2, scheme: "", localisation_min_pct: "", max_lead_days: "", max_failure_pct: "", carbon_weight: 1 });
  const run = useSend<any, any>("POST", "/sourcing/optimise");
  if (!part) return <Empty>Pick a part.</Empty>;
  const r = run.data;
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card title="Constraints">
        <div className="grid grid-cols-2 gap-3 text-sm">
          <label>Demand (units)<input className="input mt-1 w-full" type="number" value={f.demand} onChange={(e) => setF({ ...f, demand: +e.target.value })} /></label>
          <label>Min sources<input className="input mt-1 w-full" type="number" min={1} max={5} value={f.min_sources} onChange={(e) => setF({ ...f, min_sources: +e.target.value })} /></label>
          <label>Policy scheme<select className="input mt-1 w-full" value={f.scheme} onChange={(e) => setF({ ...f, scheme: e.target.value })}><option value="">none</option>{schemes.map((s) => <option key={s}>{s}</option>)}</select></label>
          <label>Localisation min % (override)<input className="input mt-1 w-full" type="number" value={f.localisation_min_pct} onChange={(e) => setF({ ...f, localisation_min_pct: e.target.value })} /></label>
          <label>Max lead days<input className="input mt-1 w-full" type="number" value={f.max_lead_days} onChange={(e) => setF({ ...f, max_lead_days: e.target.value })} /></label><label>Max failure probability %<input className="input mt-1 w-full" type="number" min={0} max={100} value={f.max_failure_pct} onChange={e=>setF({...f,max_failure_pct:e.target.value})}/></label><label>Carbon cost weight ({f.carbon_weight}×)<input className="w-full" type="range" min={0} max={5} step={.25} value={f.carbon_weight} onChange={e=>setF({...f,carbon_weight:+e.target.value})}/></label></div>
        <button className="btn btn-primary mt-3" disabled={!canRun || run.isPending} onClick={() => run.mutate({ part_id: part.id, demand: f.demand, min_sources: f.min_sources, scheme: f.scheme || null, localisation_min_pct: f.localisation_min_pct === "" ? null : +f.localisation_min_pct, max_lead_days: f.max_lead_days === "" ? null : +f.max_lead_days, max_failure_pct: f.max_failure_pct === "" ? null : +f.max_failure_pct, carbon_weight: f.carbon_weight })}>{run.isPending ? "Solving…" : "Optimise"}</button>
        {!canRun && <p className="mt-2 text-xs text-slate-400">Planner role required for live optimisation. Use Quote planning lab for offline practice.</p>}{run.error && <ErrorBox error={run.error} />}
        <p className="mt-2 text-xs text-slate-400">Thresholds (single-source cap, PLI/indigenous content) are read from the policy tables, not hard-coded. Costs include freight, duty, model-predicted delay cost, failure risk and carbon.</p></Card>
      <Card title="Allocation">{!r ? <Empty>Run the optimiser.</Empty> : r.status !== "optimal" ? <p className="text-sm text-warn">Infeasible: {r.reason}</p> : (<div className="space-y-3">
        <div className="flex items-center gap-2"><Badge tone={r.violations.length ? "danger" : "ok"}>{r.violations.length ? "constraint violations" : "independently verified"}</Badge><span className="text-sm">Total {fmtINR(r.total_landed_cost)} · vs primary-only {r.delta_pct.toFixed(1)}%</span></div>
        <Chart height={220} option={{ tooltip: { trigger: "item" }, series: [{ type: "pie", radius: ["40%", "70%"], data: r.allocation.map((a: any) => ({ name: a.name, value: Math.round(a.qty) })) }] }} />
        <Table rows={r.allocation} cols={[{ k: "name", h: "Supplier" }, { k: "qty", h: "Qty", f: (a) => a.qty.toFixed(0) }, { k: "share", h: "Share", f: (a) => pct(a.share) }, { k: "unit_landed", h: "Landed/unit", f: (a) => `₹${a.unit_landed.toFixed(0)}` }, { k: "localised_pct", h: "Localised", f: (a) => `${a.localised_pct.toFixed(0)}%` }]} /></div>)}</Card>
    </div>
  );
}

function ScenarioTab() {
  const [f, setF] = useState<any>({ steel_pct: 15, close_port: "", lose_supplier: "" });
  const ports = useGet<any[]>(["nodes", "port"], "/network/nodes?types=port");
  const run = useSend<any, any>("POST", "/sourcing/scenario");
  const r = run.data;
  return (
    <div className="grid gap-4 xl:grid-cols-3">
      <Card title="What-if shocks">
        <label className="block text-sm">Steel price shock %<input className="input mt-1 w-full" type="number" value={f.steel_pct} onChange={(e) => setF({ ...f, steel_pct: +e.target.value })} /></label>
        <label className="mt-3 block text-sm">Close port<select className="input mt-1 w-full" value={f.close_port} onChange={(e) => setF({ ...f, close_port: e.target.value })}><option value="">none</option>{(ports.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <label className="mt-3 block text-sm">Lose supplier id<input className="input mt-1 w-full" type="number" value={f.lose_supplier} onChange={(e) => setF({ ...f, lose_supplier: e.target.value })} /></label>
        <button className="btn btn-primary mt-3" disabled={run.isPending} onClick={() => run.mutate({ steel_pct: f.steel_pct / 100, close_port: f.close_port ? +f.close_port : null, lose_supplier: f.lose_supplier ? +f.lose_supplier : null, top_n: 12 })}>{run.isPending ? "Re-optimising…" : "Run scenario"}</button>
        {run.error && <ErrorBox error={run.error} />}</Card>
      <Card title="Impact on top-spend parts (re-optimised)" className="xl:col-span-2">{!r ? <Empty>Run a scenario.</Empty> : (<div className="space-y-3">
        <div className="text-sm">Portfolio landed cost: <b className={r.delta_total > 0 ? "text-danger" : "text-ok"}>{r.delta_total >= 0 ? "+" : ""}{fmtINR(r.delta_total)} ({r.delta_pct.toFixed(2)}%)</b> · infeasible parts: {r.infeasible_parts} · learned elasticities: {Object.entries(r.elasticities_learned).map(([k, v]: any) => `${k} ${v.toFixed(2)}`).join(", ") || "n/a"}</div>
        <Table rows={r.parts} cols={[{ k: "name", h: "Part" }, { k: "baseline", h: "Baseline", f: (p) => fmtINR(p.baseline) }, { k: "shocked", h: "After shock", f: (p) => fmtINR(p.shocked) }, { k: "delta", h: "Δ", f: (p) => p.delta == null ? <Badge tone="danger">{p.status}</Badge> : fmtINR(p.delta) }, { k: "re", h: "Re-allocated to", f: (p) => (p.reallocated_to || []).join(", ") }]} /></div>)}</Card>
    </div>
  );
}

function PriceTab({ part }: { part: any }) {
  const p = useGet<any>(["price", String(part?.id)], `/sourcing/price-forecast?part_id=${part?.id}`, { enabled: !!part });
  if (!part) return <Empty>Pick a part (prefer ones flagged “price history”).</Empty>;
  if (p.isLoading) return <Spinner />;
  if (p.data?.error) return <Empty>{p.data.error}</Empty>;
  const id = p.data.latest[0]?.supplier_part_id; const h = p.data.history.filter((x: any) => x.supplier_part_id === id);
  return (
    <Card title={`4-week price forecast band (P10–P90, conformalised) · empirical coverage ${pct(p.data.coverage_80_test)}`}>
      <Chart option={{ legend: { textStyle: { color: "#94a3b8" } }, xAxis: { type: "category", data: h.map((x: any) => x.date.slice(0, 10)), ...axisBase }, yAxis: { type: "value", scale: true, ...axisBase },
        series: [{ name: "Price", type: "line", showSymbol: false, data: h.map((x: any) => x.price), color: "#2dd4bf" }, { name: "P90 forecast", type: "line", showSymbol: false, data: h.map((x: any) => +(x.price * (1 + x.p90)).toFixed(2)), lineStyle: { type: "dashed" }, color: "#f43f5e" }, { name: "P10 forecast", type: "line", showSymbol: false, data: h.map((x: any) => +(x.price * (1 + x.p10)).toFixed(2)), lineStyle: { type: "dashed" }, color: "#22c55e" }] }} />
      <p className="text-xs text-slate-400">Each point’s band is the forecast issued at that date for 4 weeks ahead; compare with the realised price to see calibration.</p></Card>
  );
}

function SpendTab() {
  const [by, setBy] = useState("category"); const s = useGet<any[]>(["spend", by], `/sourcing/spend?by=${by}`);
  return (<Card title="Spend" right={<select aria-label="Spend grouping" className="input" value={by} onChange={(e) => setBy(e.target.value)}>{["category", "supplier", "month", "plant"].map((x) => <option key={x}>{x}</option>)}</select>}>
    {s.isLoading ? <Spinner /> : <Chart height={340} option={{ xAxis: { type: "category", data: (s.data ?? []).map((r) => r.k), axisLabel: { color: "#94a3b8", rotate: 30 } }, yAxis: { type: "value", ...axisBase }, series: [{ type: "bar", data: (s.data ?? []).map((r) => Math.round(r.spend)), color: "#2dd4bf" }] }} />}</Card>);
}
