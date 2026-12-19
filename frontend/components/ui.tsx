"use client";
import clsx from "clsx";
import { ReactNode, useEffect, useRef, useState } from "react";

export const Card = ({ title, right, children, className }: { title?: string; right?: ReactNode; children: ReactNode; className?: string }) => (
  <section className={clsx("card", className)}>
    {(title || right) && <header className="mb-3 flex items-center justify-between"><h3 className="text-sm font-semibold text-slate-200">{title}</h3>{right}</header>}
    {children}
  </section>
);
export const Stat = ({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "ok" | "warn" | "danger" }) => (
  <div className="card"><div className="text-xs uppercase tracking-wide text-slate-400">{label}</div>
    <div className={clsx("mt-1 text-2xl font-semibold", tone === "danger" && "text-danger", tone === "warn" && "text-warn", tone === "ok" && "text-ok")}>{value}</div>{sub && <div className="mt-1 text-xs text-slate-400">{sub}</div>}</div>
);
export const Badge = ({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "ok" | "warn" | "danger" | "accent" }) => (
  <span className={clsx("rounded-full px-2 py-0.5 text-xs font-medium", { slate: "bg-ink-600 text-slate-300", ok: "bg-ok/20 text-ok", warn: "bg-warn/20 text-warn", danger: "bg-danger/20 text-rose-300", accent: "bg-accent/20 text-accent" }[tone])}>{children}</span>
);
export const Spinner = () => <div className="h-5 w-5 animate-spin rounded-full border-2 border-ink-600 border-t-accent" role="status" aria-label="loading" />;
export const Empty = ({ children }: { children: ReactNode }) => <div className="rounded-lg border border-dashed border-ink-600 p-6 text-center text-sm text-slate-400">{children}</div>;
export const ErrorBox = ({ error }: { error: unknown }) => <div className="rounded-lg border border-danger/40 bg-danger/10 p-3 text-sm text-danger">{(error as Error)?.message || "Something went wrong"}</div>;
export function Table<T extends Record<string, any>>({ rows, cols, onRow, selected, max = 200, searchable = false }: { rows: T[]; cols: { k: string; h: string; f?: (r: T) => ReactNode; cls?: string }[]; onRow?: (r: T) => void; selected?: (r: T) => boolean; max?: number; searchable?: boolean }) {
  const [filter,setFilter]=useState("");const [sort,setSort]=useState<{key:string;asc:boolean}|null>(null);const shown=searchable&&filter?rows.filter(r=>cols.some(c=>String(r[c.k]??"").toLowerCase().includes(filter.toLowerCase()))):rows;const ordered=sort?[...shown].sort((a,b)=>{const x=a[sort.key],y=b[sort.key];return (typeof x==="number"&&typeof y==="number"?x-y:String(x??"").localeCompare(String(y??"")))*(sort.asc?1:-1);}):shown;
  return (
    <div className="overflow-x-auto">{searchable&&<input className="input mb-2" aria-label="Filter table" placeholder="Filter table" value={filter} onChange={e=>setFilter(e.target.value)}/>}<table className="w-full"><thead><tr>{cols.map((c) => <th key={c.k} scope="col" className="th" aria-sort={searchable&&sort?.key===c.k?(sort.asc?"ascending":"descending"):undefined}>{searchable&&!c.f?<button onClick={()=>setSort({key:c.k,asc:sort?.key===c.k?!sort.asc:true})}>{c.h}{sort?.key===c.k?(sort.asc?" ↑":" ↓"):""}</button>:c.h}</th>)}</tr></thead>
      <tbody>{ordered.slice(0, max).map((r, i) => (
        <tr key={i} tabIndex={onRow?0:undefined} onKeyDown={onRow?e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();onRow(r);}}:undefined} onClick={() => onRow?.(r)} className={clsx(onRow && "cursor-pointer hover:bg-ink-700/60", selected?.(r) && "bg-accent/10")}>
          {cols.map((c) => <td key={c.k} className={clsx("td", c.cls)}>{c.f ? c.f(r) : (r[c.k] ?? "–")}</td>)}</tr>))}</tbody></table></div>
  );
}
export function Tabs({ tabs, value, onChange }: { tabs: { id: string; label: string }[]; value: string; onChange: (id: string) => void }) {
  return <div role="tablist" className="mb-4 flex flex-wrap gap-1 border-b border-ink-700">{tabs.map((t) => (
    <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)} className={clsx("px-3 py-2 text-sm", value === t.id ? "border-b-2 border-accent text-accent" : "text-slate-400 hover:text-slate-200")}>{t.label}</button>))}</div>;
}
// ECharts 6 changed the default theme; pin the v5 palette and a top legend so charts keep the look the UI was designed around.
const V5_PALETTE = ["#5470c6", "#91cc75", "#fac858", "#ee6666", "#73c0de", "#3ba272", "#fc8452", "#9a60b4", "#ea7ccc"];
export function Chart({ option, height = 280, label }: { option: Record<string, any>; height?: number; label?: string }) {
  const ref = useRef<HTMLDivElement>(null); const inst = useRef<any>(null);
  useEffect(() => {
    let dead = false;
    import("echarts").then((ec) => {
      if (dead || !ref.current) return;
      inst.current = inst.current || ec.init(ref.current, undefined, { renderer: "canvas" });
      inst.current.setOption({ backgroundColor: "transparent", color: V5_PALETTE, textStyle: { color: "#94a3b8" }, grid: { left: 48, right: 16, top: 32, bottom: 32 }, tooltip: { trigger: "axis", backgroundColor: "#111a28", borderColor: "#27364d", textStyle: { color: "#dbe4f0" } }, ...option, ...(option.legend ? { legend: { top: 0, ...option.legend } } : {}) }, true);
    });
    const onResize = () => inst.current?.resize(); window.addEventListener("resize", onResize);
    return () => { dead = true; window.removeEventListener("resize", onResize); };
  }, [option]);
  useEffect(() => () => inst.current?.dispose(), []);
  return <div ref={ref} style={{ height }} role="img" aria-label={label ?? (option.title?.text as string) ?? "chart: see the data table or figures on this page for the same information"} />;
}
export const axisBase = { axisLine: { lineStyle: { color: "#27364d" } }, splitLine: { lineStyle: { color: "#1a2638" } }, axisLabel: { color: "#94a3b8" } };
