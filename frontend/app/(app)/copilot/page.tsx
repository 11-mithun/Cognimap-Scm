"use client";
import { SaveWork } from "@/components/Work";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { offlineAnswer, type OfflineAction } from "@/lib/offlineCopilot";
import { label } from "@/lib/labels";
import { api, demoMode } from "@/lib/api";
import { Badge, Card } from "@/components/ui";

type Msg = { role: "user" | "bot"; text: string; cites?: any[]; data?: any; mode?: string; action?: OfflineAction };
const KEY="cm-copilot-demo-history";
const HINTS = ["What are my top risks?", "Alternatives for casting", "What if steel rises 15% and Mundra closes?", "Carbon of an 800 km rail lot", "Show compliance status", "Any phantom inventory cases?", "Show open purchase orders and network exposure"];
export default function Copilot() {
  const [msgs, setMsgs] = useState<Msg[]>([{ role: "bot", text: "Ask about risks, alternates, scenarios, compliance or carbon. Answers come from tool calls over live data and cite them." }]);
  const [historyReady,setHistoryReady]=useState(false);
  useEffect(()=>{if(demoMode.on){try{const raw=sessionStorage.getItem(KEY);if(raw){const value=JSON.parse(raw);if(Array.isArray(value))setMsgs(value.slice(-40));}}catch{}}setHistoryReady(true);},[]);
  useEffect(()=>{if(historyReady&&demoMode.on){try{sessionStorage.setItem(KEY,JSON.stringify(msgs.slice(-40)));}catch{}}},[msgs,historyReady]);
  const [q, setQ] = useState(""); const [busy, setBusy] = useState(false); const end = useRef<HTMLDivElement>(null);
  const ask = async (text: string) => {
    if (!text.trim() || busy) return; setBusy(true); setQ(""); setMsgs((m) => [...m, { role: "user", text }]);
    try { const r = demoMode.on ? await offlineAnswer(text) : await api("/copilot/chat", { method: "POST", json: { message: text } }); setMsgs((m) => [...m, { role: "bot", text: r.answer, cites: r.citations, data: r.data, mode: r.mode, action: r.action ?? (r.data?.workspace==="/simulation"?{path:"/simulation",label:"Open Simulation Studio"}:undefined) }]); }
    catch (e) { setMsgs((m) => [...m, { role: "bot", text: `Error: ${(e as Error).message}` }]); } finally { setBusy(false); setTimeout(() => end.current?.scrollIntoView({ behavior: "smooth" }), 50); }
  };
  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col gap-3">
      <Card className="flex-1 overflow-y-auto" title="Planning assistant" right={<button className="btn" disabled={busy} onClick={()=>setMsgs([{role:"bot",text:"History cleared. Ask about risk, carbon, sourcing or inventory."}])}>Clear history</button>}><div className="space-y-3" aria-live="polite">{msgs.map((m, i) => (
        <div key={i} className={m.role === "user" ? "text-right" : ""}><div className={`inline-block max-w-[90%] rounded-xl px-3 py-2 text-left text-sm ${m.role === "user" ? "bg-accent-dim/40" : "bg-ink-700"}`}>{m.text}
          {m.cites?.map((c, j) => <div key={j} className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400"><Badge tone="accent">source: {label(String(c.tool))}</Badge><span>{c.ms} ms</span>{m.mode && <Badge>{m.mode === "llm" ? "LLM" : m.mode === "snapshot" ? "Offline snapshot" : "Structured answer"}</Badge>}</div>)}
          {m.action&&<Link className="btn mt-2" href={m.action.path}>{m.action.label} ↗</Link>}{m.role!=="user"&&i>0&&<div className="mt-2"><div className="flex flex-wrap gap-2"><SaveWork title="Copilot follow-up" kind="note" payload={{answer:m.text.slice(0,3000)}}>Save follow-up</SaveWork><SaveWork title="Copilot action request" kind="task" payload={{answer:m.text.slice(0,3000)}}>Create task</SaveWork><SaveWork title="Copilot helpful feedback" kind="note" payload={{helpful:true,answer:m.text.slice(0,1000)}}>Helpful</SaveWork><SaveWork title="Copilot improvement feedback" kind="note" payload={{helpful:false,answer:m.text.slice(0,1000)}}>Needs improvement</SaveWork></div></div>}{m.data && <details className="mt-1 text-xs text-slate-400"><summary className="cursor-pointer">tool output</summary><pre className="max-h-48 overflow-auto">{JSON.stringify(m.data, null, 1)}</pre></details>}</div></div>))}<div ref={end} /></div></Card>
      <p className="text-xs text-slate-400">{demoMode.on?"Demo history stays in this browser session. Action requests are saved for review, not executed.":"Live chat history stays on this page. Action requests require human review."}</p><div className="flex flex-wrap gap-1">{HINTS.map((h) => <button key={h} className="btn" onClick={() => ask(h)} disabled={busy}>{h}</button>)}</div>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(q); }}><input className="input flex-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask a question…" maxLength={1500} aria-label="copilot question" /><button className="btn btn-primary" disabled={busy}>{busy ? "…" : "Ask"}</button></form>
    </div>
  );
}
