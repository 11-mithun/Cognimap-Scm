"use client";
import DecisionLab from "@/components/DecisionLab";
import { ActionQueue } from "@/components/Work";
import Link from "next/link";
import { useGet, useSend } from "@/hooks/useApi";
import { useUI } from "@/store/ui";
import { can, fmtINR, pct, riskColor } from "@/lib/api";
import { Badge, Card, Chart, ErrorBox, Spinner, Stat, Table, axisBase } from "@/components/ui";

export default function Control() {
  const { user } = useUI();
  const s = useGet<any>(["summary"], "/risk/summary", { refetchInterval: 30000 });
  const alerts = useGet<any[]>(["alerts"], "/alerts?status=open");
  const meta = useGet<any>(["meta"], "/meta");
  const patch = useSend<any, { id: number; status: string }>("PATCH", (b) => `/alerts/${b.id}`, ["alerts", "summary"]);
  if (s.isLoading) return <Spinner />;
  if (s.error) return <ErrorBox error={s.error} />;
  const d = s.data; const crit = d.alerts.find((a: any) => a.severity === "critical")?.n ?? 0;
  const trend = { legend: { data: ["Avg delay (d)", "OTIF"], textStyle: { color: "#94a3b8" } }, xAxis: { type: "category", data: d.trend.map((t: any) => t.m), ...axisBase },
    yAxis: [{ type: "value", name: "days", ...axisBase }, { type: "value", name: "OTIF", min: 0, max: 1, ...axisBase, splitLine: { show: false } }],
    series: [{ name: "Avg delay (d)", type: "line", smooth: true, data: d.trend.map((t: any) => +Number(t.delay??0).toFixed(2)), color: "#f59e0b" }, { name: "OTIF", type: "line", smooth: true, yAxisIndex: 1, data: d.trend.map((t: any) => +Number(t.otif??0).toFixed(3)), color: "#2dd4bf" }] };
  return (
    <div className="space-y-5"><DecisionLab/><ActionQueue/>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Expected loss (90d)" value={fmtINR(d.expected_loss_inr)} sub={`${d.suppliers_scored} suppliers scored`} tone={crit ? "danger" : "warn"} />
        <Stat label="OTIF (last 90d)" value={pct(d.otif_90d, 1)} tone={d.otif_90d > 0.85 ? "ok" : "warn"} />
        <Stat label="Avg delay (90d)" value={`${Number(d.avg_delay_90d??0).toFixed(1)} d`} />
        <Stat label="Open alerts" value={d.alerts.reduce((a: number, b: any) => a + b.n, 0)} sub={`${crit} critical`} tone={crit ? "danger" : undefined} />
        <Stat label="Open anomaly cases" value={d.cases.reduce((a: number, b: any) => a + b.n, 0)} sub={d.cases.map((c: any) => `${c.kind}: ${c.n}`).join(" · ")} />
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Delay and OTIF trend" className="xl:col-span-2"><Chart option={trend} /></Card>
        <Card title="Shipments in the network">
          <div className="space-y-2">{d.shipments.map((x: any) => (<div key={x.status} className="flex items-center justify-between text-sm"><Badge tone={x.status === "in_transit" ? "accent" : "slate"}>{x.status}</Badge><span>{x.n} <span className="text-slate-400">· model-predicted delay {x.d == null ? "–" : `${x.d.toFixed(1)} d`}</span></span></div>))}</div>
          <Link href="/map" className="btn btn-primary mt-4">Open command map</Link>
        </Card>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Top risks by modelled expected loss"><Table rows={d.top_risks} cols={[{ k: "name", h: "Supplier" }, { k: "el", h: "Expected loss", f: (r) => fmtINR(r.el) }, { k: "score", h: "Risk pct.", f: (r) => <span style={{ color: riskColor(r.score) }}>{pct(r.score)}</span> }, { k: "confidence", h: "Confidence", f: (r) => pct(r.confidence) }]} /></Card>
        <Card title="Alerts" right={<Badge>{alerts.data?.length ?? 0}</Badge>}>
          <div className="max-h-72 space-y-2 overflow-y-auto">{(alerts.data ?? []).slice(0, 12).map((a) => (
            <div key={a.id} className="rounded-lg border border-ink-700 p-2 text-sm"><div className="flex items-center justify-between gap-2"><Badge tone={a.severity === "critical" ? "danger" : "warn"}>{a.severity}</Badge><span className="text-xs text-slate-400">{fmtINR(a.impact_inr)}</span></div>
              <div className="mt-1">{a.title}</div><div className="text-xs text-slate-400">{a.body}</div><div className="text-xs text-accent">{a.suggested_action}</div>
              {can(user?.role, "planner") && <button className="btn mt-2" onClick={() => patch.mutate({ id: a.id, status: "ack" })}>Acknowledge</button>}</div>))}</div>
        </Card>
      </div>
      <Card title="Data feeds"><div className="flex flex-wrap gap-2">{(meta.data?.feeds ?? []).length ? meta.data.feeds.map((f: any) => <Badge key={f.feed} tone={f.ok ? "ok" : "danger"}>{f.feed}: {f.ok ? "ok" : "offline"}</Badge>) : <span className="text-sm text-slate-400">No live feeds fetched yet (simulated data in use). Feeds run on a schedule when the backend has internet access.</span>}</div></Card>
    </div>
  );
}
