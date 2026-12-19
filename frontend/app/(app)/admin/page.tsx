"use client";
import ImportWizard from "@/components/ImportWizard";
import { useGet, useSend } from "@/hooks/useApi";
import { useUI } from "@/store/ui";
import { Badge, Card, Table } from "@/components/ui";
import { useState } from "react";

export default function Admin() {
  const jobs = useGet<any[]>(["admin-jobs"], "/admin/jobs", { refetchInterval: 4000 });
  const audit = useGet<any[]>(["audit"], "/admin/audit?limit=40"); const doc = useGet<any>(["doctor"], "/doctor"); const meta = useGet<any>(["meta"], "/meta"); const users = useGet<any[]>(["users"], "/admin/users");
  const mk = useSend<any, any>("POST", "/admin/users", ["users"]);
  const live = useUI((s) => s.jobs); const [u, setU] = useState({ email: "", password: "", role: "viewer" });
  return (
    <div className="space-y-4"><ImportWizard/>
      <Card title="Company datasets"><p className="text-sm text-slate-300">Use the global dataset switcher in the header to generate and activate a new company pack or retrain the current one. All workspace pages synchronize after the job finishes.</p></Card>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Jobs"><Table rows={jobs.data ?? []} cols={[{ k: "id", h: "#" }, { k: "kind", h: "Kind" }, { k: "status", h: "Status", f: (j) => <Badge tone={j.status === "done" ? "ok" : j.status === "failed" ? "danger" : "accent"}>{j.status}</Badge> }, { k: "p", h: "Progress", f: (j) => { const l = live[j.id]; const p = l ? l.progress : j.progress; return `${Math.round(p * 100)}% ${l?.message ?? j.message ?? ""}${j.error ? ` — ${j.error}` : ""}`; } }]} /></Card>
        <Card title="Doctor"><pre className="text-xs">{JSON.stringify(doc.data, null, 1)}</pre><div className="mt-2 text-xs text-slate-400">Benchmarks: {Object.entries(meta.data?.benchmarks ?? {}).map(([k, v]: any) => `${k}: ${v.available ? "available" : "not downloaded"}`).join(" · ")}</div></Card>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Users"><Table rows={users.data ?? []} cols={[{ k: "email", h: "Email" }, { k: "role", h: "Role" }]} />
          <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); mk.mutate(u); }}><input className="input" placeholder="email" value={u.email} onChange={(e) => setU({ ...u, email: e.target.value })} /><input className="input" type="password" placeholder="password (10+)" value={u.password} onChange={(e) => setU({ ...u, password: e.target.value })} />
            <select aria-label="User role" className="input" value={u.role} onChange={(e) => setU({ ...u, role: e.target.value })}>{["admin", "planner", "analyst", "viewer", "auditor"].map((r) => <option key={r}>{r}</option>)}</select><button className="btn">Add</button></form></Card>
        <Card title="Audit log"><div tabIndex={0} role="region" aria-label="Audit log table" className="max-h-80 overflow-y-auto"><Table rows={audit.data ?? []} cols={[{ k: "ts", h: "Time", f: (a) => String(a.ts).slice(0, 19) }, { k: "action", h: "Action" }, { k: "target", h: "Target" }, { k: "ip", h: "IP" }]} /></div></Card>
      </div>
    </div>
  );
}
