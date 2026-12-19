"use client";
import AlertTriage from "@/components/AlertTriage";
import StressEstimate from "@/components/StressEstimate";
import { RiskScenario } from "@/components/WorkflowPanels";
import { label, driversOf } from "@/lib/labels";
import { useState } from "react";
import { useGet } from "@/hooks/useApi";
import { fmtINR, pct, riskColor } from "@/lib/api";
import { Badge, Card, Chart, Empty, ErrorBox, Spinner, Table, Tabs, axisBase } from "@/components/ui";

const TYPES = [{ id: "composite", label: "Composite" }, { id: "failure", label: "Supplier failure" }, { id: "delay", label: "Delay" }, { id: "counterfeit", label: "Counterfeit" }, { id: "price", label: "Price volatility" }];
export default function Risk() {
  const [rt, setRt] = useState("composite"); const [sel, setSel] = useState<any>(null);
  const scores = useGet<any[]>(["risk", rt], `/risk/scores?entity_type=supplier&risk_type=${rt}&top=60`);
  const vendors = useGet<any[]>(["vendors"], "/sourcing/vendors");
  const news = useGet<any[]>(["news"], "/news?limit=15");
  const models = useGet<any[]>(["models"], "/models");
  const names = Object.fromEntries((vendors.data ?? []).map((v) => [v.supplier_id, v.name]));
  const drivers = driversOf(sel?.drivers);
  return (
    <div className="space-y-4"><StressEstimate/><RiskScenario/><AlertTriage/>
      <Tabs tabs={TYPES} value={rt} onChange={(t) => { setRt(t); setSel(null); }} />
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Suppliers ranked by model output" className="xl:col-span-2">
          {scores.isLoading ? <Spinner /> : scores.error ? <ErrorBox error={scores.error} /> : <Table max={60} rows={scores.data ?? []} onRow={setSel} selected={(r) => r.entity_id === sel?.entity_id}
            cols={[{ k: "n", h: "Supplier", f: (r) => names[r.entity_id] ?? `#${r.entity_id}` }, { k: "score", h: rt === "composite" ? "Risk percentile" : "Score", f: (r) => <span style={{ color: riskColor(r.score) }}>{pct(r.score, 1)}</span> }, { k: "el", h: "Expected loss", f: (r) => fmtINR(r.expected_loss_inr) }, { k: "c", h: "Confidence", f: (r) => pct(r.confidence) }, { k: "v", h: "Model", f: (r) => <span className="text-xs text-slate-400">{r.model_version}</span> }]} />}
        </Card>
        <Card title={sel ? `Why: ${names[sel.entity_id] ?? sel.entity_id}` : "Explanation (SHAP)"}>
          {!sel ? <Empty>Select a supplier to see the model’s top drivers.</Empty> : !drivers.length ? <Empty>No driver breakdown stored for this score type.</Empty> :
            <Chart height={260} option={{ tooltip: { trigger: "item" }, grid: { left: 130, right: 16, top: 8, bottom: 24 }, xAxis: { type: "value", ...axisBase }, yAxis: { type: "category", inverse: true, data: drivers.map((d) => label(d.feature)), ...axisBase },
              series: [{ type: "bar", data: drivers.map((d) => ({ value: +d.contribution.toFixed(4), itemStyle: { color: d.contribution >= 0 ? "#f43f5e" : "#22c55e" } })) }] }} />}
          {sel && <ul className="mt-3 space-y-1 text-sm">{drivers.slice(0,3).map(d => <li key={d.feature}>{label(d.feature)} {d.contribution >= 0 ? "raises" : "lowers"} the model score.</li>)}</ul>}
          {sel && <p className="mt-2 text-xs text-slate-400">Red bars push risk up, green push it down. Values are SHAP contributions from the stored model version.</p>}
        </Card>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Signals: news, weather and port events"><div tabIndex={0} role="region" aria-label="Signals list" className="max-h-80 space-y-2 overflow-y-auto">{(news.data ?? []).map((n) => (<div key={n.id} className="flex items-start gap-2 text-sm"><Badge tone={n.kind === "news" ? "slate" : "warn"}>{n.kind}</Badge><span className="flex-1">{n.text}</span><span className="text-xs text-slate-400">{n.tone != null ? `tone ${n.tone}` : ""}</span></div>))}</div></Card>
        <Card title="Model registry (honest metrics)"><div tabIndex={0} role="region" aria-label="Model registry table" className="max-h-80 overflow-y-auto"><Table rows={models.data ?? []} cols={[{ k: "name", h: "Model", f: (m) => label(m.name) }, { k: "g", h: "Gate", f: (m) => m.metrics?.skipped ? <Badge>skipped</Badge> : m.metrics?.error ? <Badge tone="danger">error</Badge> : <Badge tone={m.metrics?.gate?.passed ? "ok" : "danger"}>{m.metrics?.gate?.passed ? "beats baseline" : "below baseline"}</Badge> }, { k: "rule", h: "Rule", f: (m) => <span className="text-xs text-slate-400">{String(m.metrics?.gate?.rule ?? m.metrics?.skipped ?? "").replaceAll("_"," ")}</span> }]} /></div>
          <p className="mt-2 text-xs text-slate-400">Trained on synthetic data with injected labelled events: results show the pipeline works, not real-world accuracy.</p></Card>
      </div>
    </div>
  );
}
