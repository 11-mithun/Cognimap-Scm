"use client";
import { BomReview } from "@/components/WorkflowPanels";
import { useState } from "react";
import { useGet } from "@/hooks/useApi";
import { fmtINR, pct } from "@/lib/api";
import { Badge, Card, Chart, Empty, Spinner, Table, axisBase } from "@/components/ui";

export default function Compliance() {
  const m = useGet<any>(["compliance"], "/compliance/matrix"); const [part, setPart] = useState<any>(null); const [scheme, setScheme] = useState<string>("");
  const trace = useGet<any>(["trace", String(part?.part_id)], `/traceability/${part?.part_id}`, { enabled: !!part });
  const closing = useGet<any>(["closing", String(part?.part_id), scheme], `/compliance/closing-moves?part_id=${part?.part_id}&scheme=${scheme}`, { enabled: !!part && !!scheme });
  if (m.isLoading) return <Spinner />;
  const nodes = trace.data?.nodes ?? []; const edges = trace.data?.edges ?? [];
  return (
    <div className="space-y-4"><BomReview/>
      <div className="grid gap-3 md:grid-cols-3">{m.data.summary.map((s: any) => (
        <Card key={s.scheme + s.clause} title={`${s.scheme}: ${s.clause}`} right={s.needs_review ? <Badge tone="warn">verify source</Badge> : null}>
          <div className="text-2xl font-semibold">{s.compliant_parts}/{s.parts} <span className="text-sm text-slate-400">parts ≥ {s.threshold}%</span></div>
          <div className="text-sm text-slate-300">Spend-weighted value addition {s.spend_weighted_dva.toFixed(1)}%</div><div className="mt-1 text-xs text-slate-400">{s.source_doc}</div></Card>))}</div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Part compliance matrix (largest gaps first)"><Table max={40} rows={m.data.rows} onRow={(r) => { setPart(r); setScheme(r.scheme); }} selected={(r) => r.part_id === part?.part_id}
          cols={[{ k: "sku", h: "SKU" }, { k: "category", h: "Category" }, { k: "scheme", h: "Scheme" }, { k: "dva", h: "Value add %", f: (r) => r.dva.toFixed(1) }, { k: "gap", h: "Gap", f: (r) => r.gap > 0 ? <Badge tone="danger">{r.gap.toFixed(1)} pts</Badge> : <Badge tone="ok">ok</Badge> }]} />
          <p className="mt-2 text-xs text-slate-400">Thresholds come from the editable policy table; every row is marked “verify source” until reviewed against the official text.</p></Card>
        <Card title={part ? `Cheapest way to close — ${part.sku}` : "Cheapest way to close the gap"}>{!part ? <Empty>Select a part.</Empty> : closing.isLoading ? <Spinner /> : closing.data?.error ? <Empty>{closing.data.error}</Empty> : (
          <div className="text-sm space-y-1"><div>Threshold {closing.data?.threshold}% · constrained status: <Badge tone={closing.data?.constrained?.status === "optimal" ? "ok" : "danger"}>{closing.data?.constrained?.status}</Badge></div>
            {closing.data?.cost_of_compliance != null && <div>Cost of compliance: <b>{fmtINR(closing.data.cost_of_compliance)}</b></div>}
            {closing.data?.constrained?.status !== "optimal" && <div className="text-warn">{closing.data?.constrained?.reason}</div>}
            {closing.data?.constrained?.allocation?.map((a: any) => <div key={a.supplier_id}>{a.name}: {pct(a.share)} at {a.localised_pct.toFixed(0)}% localised</div>)}</div>)}</Card>
      </div>
      <Card title={part ? `Multi-tier traceability — ${part.sku}` : "Multi-tier traceability"}>
        {!part ? <Empty>Select a part to see its supplier tree, brokers and counterfeit-risk nodes.</Empty> : trace.isLoading ? <Spinner /> :
          <Chart height={380} option={{ tooltip: { formatter: (p: any) => p.data?.name ? `${p.data.name}<br/>tier ${p.data.tier}${p.data.broker ? " · broker" : ""}<br/>counterfeit p=${p.data.cf}` : "" },
            series: [{ type: "graph", layout: "force", roam: true, force: { repulsion: 140, edgeLength: 60 }, label: { show: false }, edgeSymbol: ["none", "arrow"], lineStyle: { color: "#475569", opacity: .7 },
              data: nodes.map((n: any) => ({ id: String(n.id), name: n.name, tier: n.tier, broker: n.broker, cf: n.counterfeit_p.toFixed(2), symbolSize: n.direct ? 22 : 12 - n.tier, itemStyle: { color: n.counterfeit_p > .5 ? "#f43f5e" : n.broker ? "#f59e0b" : ["", "#2dd4bf", "#60a5fa", "#a78bfa"][n.tier] } })),
              links: edges.map((e: any) => ({ source: String(e.from), target: String(e.to) })) }] }} />}
        {part && <p className="text-xs text-slate-400">Teal = tier 1, blue = tier 2, violet = tier 3, amber = broker, red = model-flagged counterfeit risk. {trace.data?.broker_paths ?? 0} broker nodes upstream.</p>}</Card>
    </div>
  );
}
