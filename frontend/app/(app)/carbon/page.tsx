"use client";
import { CarbonCompare } from "@/components/WorkflowPanels";
import { useState } from "react";
import { useGet, useSend } from "@/hooks/useApi";
import { Card, Chart, Spinner, Stat, Table, axisBase } from "@/components/ui";

export default function Carbon() {
  const c = useGet<any>(["carbon"], "/carbon/summary"); const [f, setF] = useState({ distance_km: 800, mode: "road", qty: 1000 });
  const lot = useSend<any, typeof f>("POST", "/carbon/lot");
  if (c.isLoading) return <Spinner />;
  const d = c.data;
  return (
    <div className="space-y-4"><CarbonCompare/>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4"><Stat label="Inbound freight CO₂e (12m)" value={`${(d.total_co2e_t ?? 0).toFixed(0)} t`} />{d.by_mode.map((m: any) => <Stat key={m.mode} label={`${m.mode} lanes`} value={`${(m.co2e_kg / 1000).toFixed(1)} t`} sub={`${m.lanes} lanes`} />)}</div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Emissions by mode"><Chart option={{ tooltip: { trigger: "item" }, series: [{ type: "pie", radius: ["45%", "70%"], data: d.by_mode.map((m: any) => ({ name: m.mode, value: +(m.co2e_kg / 1000).toFixed(2) })) }] }} /></Card>
        <Card title="Highest-emitting lanes"><Table rows={d.top_lanes} cols={[{ k: "o", h: "From" }, { k: "d", h: "To" }, { k: "mode", h: "Mode" }, { k: "distance_km", h: "km", f: (r) => r.distance_km.toFixed(0) }, { k: "co2e_kg", h: "kgCO₂e", f: (r) => r.co2e_kg.toFixed(0) }]} /></Card>
      </div>
      <Card title="Lot carbon calculator">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm">Distance km<input className="input ml-2 w-28" type="number" value={f.distance_km} onChange={(e) => setF({ ...f, distance_km: +e.target.value })} /></label>
          <label className="text-sm">Mode<select className="input ml-2" value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}>{["road", "rail", "sea", "air"].map((m) => <option key={m}>{m}</option>)}</select></label>
          <label className="text-sm">Units<input className="input ml-2 w-28" type="number" value={f.qty} onChange={(e) => setF({ ...f, qty: +e.target.value })} /></label>
          <button className="btn btn-primary" onClick={() => lot.mutate(f)}>Calculate</button></div>
        {lot.data && <p className="mt-3 text-sm">{lot.data.co2e_kg.toFixed(0)} kgCO₂e · {lot.data.weight_t.toFixed(1)} t · factor {lot.data.factor_kg_per_tkm} kg/tkm · carbon cost ₹{lot.data.cost_inr.toFixed(0)}<br /><span className="text-xs text-slate-400">Source: {lot.data.source}</span></p>}
      </Card>
    </div>
  );
}
