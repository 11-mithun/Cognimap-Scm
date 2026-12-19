"use client";
import { Maintenance } from "@/components/WorkflowPanels";
import { useGet } from "@/hooks/useApi";
import { fmtINR, pct, riskColor } from "@/lib/api";
import { Badge, Card, Spinner, Stat, Table } from "@/components/ui";

export default function Mro() {
  const a = useGet<any[]>(["mro-assets"], "/mro/assets"); const b = useGet<any>(["mro-balance"], "/mro/balance");
  if (a.isLoading) return <Spinner />;
  return (
    <div className="space-y-4"><Maintenance/>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4"><Stat label="Assets tracked" value={a.data?.length ?? 0} /><Stat label="High failure risk (90d > 50%)" value={(a.data ?? []).filter((x) => (x.p_fail90 ?? 0) > 0.5).length} tone="warn" />
        <Stat label="Short spare lines" value={b.data?.summary?.short_lines ?? "–"} /><Stat label="Balancing action cost" value={fmtINR(b.data?.summary?.actions_cost)} sub="transfer vs buy, cheapest per line" /></div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Remaining useful life (model)"><Table max={40} rows={a.data ?? []} cols={[{ k: "name", h: "Asset" }, { k: "location", h: "Site" }, { k: "rul_days", h: "RUL (days)", f: (r) => r.rul_days?.toFixed(0) ?? "–" }, { k: "p", h: "P(fail ≤ 90d)", f: (r) => <span style={{ color: riskColor(r.p_fail90) }}>{pct(r.p_fail90)}</span> }]} /></Card>
        <Card title="Spares balancer: transfer or buy"><Table max={40} rows={b.data?.transfers ?? []} cols={[{ k: "part_id", h: "Part" }, { k: "to", h: "Depot" }, { k: "action", h: "Action", f: (r) => <Badge tone={r.action === "transfer" ? "ok" : "warn"}>{r.action}{r.from ? ` from ${r.from}` : ""}</Badge> }, { k: "qty", h: "Qty", f: (r) => r.qty.toFixed(0) }, { k: "cost", h: "Cost", f: (r) => fmtINR(r.cost) }, { k: "co2e_kg", h: "kgCO₂e", f: (r) => r.co2e_kg?.toFixed(1) }]} />
          <p className="mt-2 text-xs text-slate-400">Targets come from a Poisson newsvendor at a service level scaled by part criticality (policy parameters in data/policy/impact_params.csv).</p></Card>
      </div>
    </div>
  );
}
