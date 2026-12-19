"use client";
import { useEffect, useState } from "react";
import { useGet, useSend } from "@/hooks/useApi";
import { api } from "@/lib/api";
import { Card, Chart, Empty, Spinner, axisBase } from "@/components/ui";

type Tile = { dataset: string; dim: string; metric: string; agg: string; chart: string };
function TileView({ t, onRemove }: { t: Tile; onRemove?: () => void }) {
  const [rows, setRows] = useState<any[] | null>(null);
  useEffect(() => { api("/analytics/query", { method: "POST", json: { dataset: t.dataset, dim: t.dim, metric: t.metric, agg: t.agg, limit: 40 } }).then((r) => setRows(r.rows)).catch(() => setRows([])); }, [t.dataset, t.dim, t.metric, t.agg]);
  if (!rows) return <Spinner />;
  const x = rows.map((r) => String(r[t.dim])), y = rows.map((r) => +(+r.value).toFixed(2));
  const opt = t.chart === "pie" ? { tooltip: { trigger: "item" }, series: [{ type: "pie", radius: "65%", data: rows.map((r) => ({ name: String(r[t.dim]), value: +(+r.value).toFixed(2) })) }] }
    : { xAxis: { type: "category", data: x, axisLabel: { color: "#94a3b8", rotate: 30 } }, yAxis: { type: "value", ...axisBase }, series: [{ type: t.chart, data: y, color: "#2dd4bf", smooth: true }] };
  return <Card title={`${t.agg}(${t.metric}) by ${t.dim}`} right={onRemove && <button className="text-xs text-slate-400 underline" onClick={onRemove}>remove</button>}><Chart option={opt} height={240} /></Card>;
}
export default function Analytics() {
  const ds = useGet<Record<string, { dims: string[]; metrics: string[] }>>(["analytics-ds"], "/analytics/datasets");
  const dashes = useGet<any[]>(["dashboards"], "/dashboards");
  const save = useSend<any, any>("POST", "/dashboards", ["dashboards"]); const upd = useSend<any, any>("PUT", (b: any) => `/dashboards/${b.id}`, ["dashboards"]);
  const [t, setT] = useState<Tile>({ dataset: "orders", dim: "month", metric: "spend", agg: "sum", chart: "bar" }); const [tiles, setTiles] = useState<Tile[]>([]); const [cur, setCur] = useState<number | null>(null); const [name, setName] = useState("My dashboard");
  if (ds.isLoading) return <Spinner />;
  const d = ds.data?.[t.dataset];
  return (
    <div className="space-y-4">
      <Card title="Chart builder (whitelisted datasets, no raw SQL)">
        <div className="flex flex-wrap items-end gap-3 text-sm">
          <label>Dataset<select className="input ml-2" value={t.dataset} onChange={(e) => { const k = e.target.value; const x = ds.data![k]; setT({ ...t, dataset: k, dim: x.dims[0], metric: x.metrics[0] }); }}>{Object.keys(ds.data ?? {}).map((k) => <option key={k}>{k}</option>)}</select></label>
          <label>Group by<select className="input ml-2" value={t.dim} onChange={(e) => setT({ ...t, dim: e.target.value })}>{d?.dims.map((k) => <option key={k}>{k}</option>)}</select></label>
          <label>Metric<select className="input ml-2" value={t.metric} onChange={(e) => setT({ ...t, metric: e.target.value })}>{d?.metrics.map((k) => <option key={k}>{k}</option>)}</select></label>
          <label>Aggregate<select className="input ml-2" value={t.agg} onChange={(e) => setT({ ...t, agg: e.target.value })}>{["sum", "mean", "count", "max", "min"].map((k) => <option key={k}>{k}</option>)}</select></label>
          <label>Chart<select className="input ml-2" value={t.chart} onChange={(e) => setT({ ...t, chart: e.target.value })}>{["bar", "line", "pie"].map((k) => <option key={k}>{k}</option>)}</select></label>
          <button className="btn btn-primary" onClick={() => setTiles([...tiles, t])}>Add to dashboard</button></div>
      </Card>
      <Card title="Dashboard" right={<div className="flex gap-2"><input className="input" value={name} onChange={(e) => setName(e.target.value)} aria-label="dashboard name" />
        <button className="btn" onClick={() => (cur ? upd.mutate({ id: cur, name, layout: tiles }) : save.mutate({ name, layout: tiles }))}>Save</button></div>}>
        <div className="mb-3 flex flex-wrap gap-2">{(dashes.data ?? []).map((x) => <button key={x.id} className={`btn ${cur === x.id ? "btn-primary" : ""}`} onClick={() => { setCur(x.id); setName(x.name); setTiles(x.layout || []); }}>{x.name}</button>)}</div>
        {tiles.length === 0 ? <Empty>Add charts, then save the layout to your account.</Empty> : <div className="grid gap-4 xl:grid-cols-2">{tiles.map((x, i) => <TileView key={i + JSON.stringify(x)} t={x} onRemove={() => setTiles(tiles.filter((_, j) => j !== i))} />)}</div>}
      </Card>
    </div>
  );
}
