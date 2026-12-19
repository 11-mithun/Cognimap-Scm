"use client";
import { InventoryPlan } from "@/components/WorkflowPanels";
import { useState } from "react";
import { useGet, useSend } from "@/hooks/useApi";
import { useUI } from "@/store/ui";
import { can } from "@/lib/api";
import { Badge, Card, Chart, Empty, Spinner, Table, Tabs, axisBase } from "@/components/ui";

export default function Inventory() {
  const { user } = useUI(); const [kind, setKind] = useState("phantom_inventory"); const [sel, setSel] = useState<any>(null);
  const h = useGet<any>(["inventory"], "/inventory/health");
  const part = useGet<any>(["inventory-part", String(sel?.part_id)], `/inventory/part/${sel?.part_id}`, { enabled: !!sel && sel.kind !== "counterfeit" });
  const upd = useSend<any, any>("PATCH", (b) => `/inventory/cases/${b.id}`, ["inventory", "summary"]);
  if (h.isLoading) return <Spinner />;
  const rows = (h.data?.cases ?? []).filter((c: any) => c.kind === kind);
  const L = part.data?.ledger ?? []; const S = part.data?.snapshots ?? [];
  const opt = { legend: { textStyle: { color: "#94a3b8" } }, xAxis: { type: "time", ...axisBase }, yAxis: { type: "value", ...axisBase },
    series: [{ name: "System balance", type: "line", showSymbol: false, data: L.map((r: any) => [r.ts, r.system_balance]), color: "#2dd4bf" }, { name: "Counted", type: "scatter", data: S.filter((s: any) => s.counted_qty != null).map((s: any) => [s.ts, s.counted_qty]), color: "#f43f5e", symbolSize: 9 }] };
  return (
    <div className="space-y-4"><InventoryPlan/>
      <Tabs tabs={[{ id: "phantom_inventory", label: `Phantom inventory (${h.data?.counts?.phantom_inventory ?? 0})` }, { id: "phantom_demand", label: `Phantom demand (${h.data?.counts?.phantom_demand ?? 0})` }, { id: "counterfeit", label: `Counterfeit risk (${h.data?.counts?.counterfeit ?? 0})` }]} value={kind} onChange={(k) => { setKind(k); setSel(null); }} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Case queue (unsupervised + supervised detectors)">
          {rows.length === 0 ? <Empty>No cases for this detector.</Empty> : <Table rows={rows} onRow={setSel} selected={(r) => r.id === sel?.id} cols={[{ k: "sku", h: "Item" }, { k: "name", h: "Name" }, { k: "score", h: "Score", f: (r) => r.score.toFixed(2) }, { k: "status", h: "Status", f: (r) => <Badge tone={r.status === "open" ? "warn" : "ok"}>{r.status}</Badge> }]} />}
        </Card>
        <Card title={sel ? `Evidence — ${sel.sku}` : "Evidence"}>
          {!sel ? <Empty>Select a case.</Empty> : (<div className="space-y-3">
            <div className="text-sm">{(sel.evidence?.top_features ?? []).map((f: any) => <div key={f.feature} className="flex justify-between border-b border-ink-700 py-1"><span>{f.feature}</span><span>{f.value.toFixed(2)} <span className="text-slate-400">vs median {f.population_median.toFixed(2)}</span></span></div>)}
              {sel.kind === "counterfeit" && <div>Counterfeit-risk probability: {(sel.evidence.probability * 100).toFixed(0)}%</div>}</div>
            {sel.kind !== "counterfeit" && <Chart option={opt} height={220} />}
            {can(user?.role, "planner") && <div className="flex gap-2">{["investigating", "resolved", "dismissed"].map((s) => <button key={s} className="btn" onClick={() => upd.mutate({ id: sel.id, status: s, assignee: user?.email })}>{s}</button>)}</div>}</div>)}
        </Card>
      </div>
    </div>
  );
}
