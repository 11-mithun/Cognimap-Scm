"use client";
import { useState } from "react";
import { api, can, demoMode } from "@/lib/api";
import { useUI } from "@/store/ui";
export type DatasetState = { revision: string | null; pack: {name:string;display_name:string;size:string;seed:number}|null; available:{name:string;generated:boolean}[]; busy:boolean; saved_versions?:string[]; job:{id:number;kind:string;status:string;progress:number;message?:string;error?:string}|null };
export function DatasetSwitcher({state,refresh}:{state?:DatasetState;refresh:()=>Promise<unknown>}) {
  const role=useUI(s=>s.user?.role);
  const [open,setOpen]=useState(false), [name,setName]=useState(""), [size,setSize]=useState("small"), [seed,setSeed]=useState(42), [confirmed,setConfirmed]=useState(false), [warnings,setWarnings]=useState(false), [force,setForce]=useState(false), [pending,setPending]=useState(false), [error,setError]=useState("");
  const admin=can(role,"admin")&&!demoMode.on;
  async function submit(retrain=false) {
    setPending(true);setError("");
    try {
      await api(retrain?`/admin/models/train?allow_warnings=${warnings}`:"/admin/packs/swap",{method:"POST",json:retrain?undefined:{name,size,seed,retrain:true,force,allow_warnings:warnings}});
      await refresh();setOpen(false);setConfirmed(false);
    } catch(e){setError((e as Error).message);} finally{setPending(false);}
  }
  return <div className="dataset-switcher">
    <button className="btn dataset-button" onClick={()=>{setName(state?.pack?.name??state?.available[0]?.name??"");setSize(state?.pack?.size??"small");setSeed(state?.pack?.seed??42);setConfirmed(false);setOpen(v=>!v);}} aria-expanded={open} disabled={demoMode.on}>{demoMode.on?"Offline snapshot":state?.pack?.display_name||state?.pack?.name||"Dataset"} <span className="text-xs text-accent">{state?.busy?"Processing…":"▾"}</span></button>
    {open&&<section className="dataset-popover card" aria-label="Dataset switcher"><header className="flex justify-between items-center"><h2 className="font-semibold">Active dataset</h2><button className="btn" onClick={()=>setOpen(false)}>Close</button></header>
      <p className="text-xs text-slate-400">One synthetic dataset powers the entire workspace. Switching is shared by every connected user.</p>
      {!admin?<p>Only administrators can change datasets or train models. Current: {state?.pack?.name??"Unavailable"} · {state?.pack?.size}</p>:<>
        <label className="text-sm">Company pack<select className="input w-full mt-1" value={name} onChange={e=>{setName(e.target.value);setConfirmed(false);}}>{(state?.available??[]).map(p=><option value={p.name} key={p.name}>{({daimler:"Daimler",bosch:"Bosch",hitachi:"Hitachi",lnt:"L&T",flex:"Flex",valeo:"Valeo",zoho:"Zoho"} as Record<string,string>)[p.name]??p.name}</option>)}</select></label>
        <div className="grid grid-cols-2 gap-2"><label className="text-sm">Dataset size<select className="input w-full mt-1" value={size} onChange={e=>{setSize(e.target.value);setConfirmed(false);}}>{["small","medium","large"].map(v=><option key={v}>{v}</option>)}</select></label><label className="text-sm">Random seed<input type="number" className="input w-full mt-1" min={0} max={2147483647} value={seed} onChange={e=>{setSeed(+e.target.value);setConfirmed(false);}}/></label></div>
        <p className="text-xs text-warn">Saved datasets retain their own records, work and model registry in a private SQLite vault. A failed switch restores the previous workspace. Keep model artifacts on disk.</p>
        <label className="flex gap-2 items-start text-xs"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>I understand this changes the workspace for every connected user.</label>
        {state?.saved_versions?.length ? <p className="text-xs">Saved versions: {state.saved_versions.join(", ")}</p> : null}<label className="flex gap-2 text-xs"><input type="checkbox" checked={force} onChange={e=>setForce(e.target.checked)}/>Regenerate instead of restoring (replaces selected version)</label><label className="flex gap-2 text-xs"><input type="checkbox" checked={warnings} onChange={e=>setWarnings(e.target.checked)}/>Allow failed quality gates (training errors still roll back)</label><button className="btn btn-primary" disabled={!confirmed||!name||!Number.isInteger(seed)||seed<0||seed>2147483647||pending||state?.busy} onClick={()=>submit()}>Switch / restore &amp; train</button>
        <button className="btn" disabled={!state?.pack||pending||state?.busy} onClick={()=>submit(true)}>Retrain active dataset</button>
      </>}{error&&<p role="alert" className="text-danger text-xs">{error}</p>}
    </section>}
  </div>;
}
export function DatasetProgress({state}:{state:DatasetState}) {const j=state.job;return <div className="card max-w-xl mx-auto mt-10 space-y-3"><p className="text-accent text-xs uppercase tracking-widest">Dataset lifecycle</p><h2 className="text-2xl font-semibold">{j?.kind==="pack.swap"?"Switching datasets":"Updating models"}</h2><p className="text-sm text-slate-300">All pages are paused to avoid mixing old and new records. You can leave this tab open; progress is recovered from the backend.</p><progress className="w-full dataset-progress" max={1} value={j?.progress??0}/><div role="status" className="text-sm">{Math.round((j?.progress??0)*100)}% · {j?.message||j?.status||"Queued"}</div></div>;}
