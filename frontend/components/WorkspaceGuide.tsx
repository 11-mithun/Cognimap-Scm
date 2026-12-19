"use client";
import {useEffect,useState} from "react";
const GUIDES:Record<string,string[]>={
 '/control':['Review open alerts and the recommended actions.','Record a decision or run the daily check.','Open My work to resolve or undo your saved records.'],
 '/map':['Choose an operations or risk layer preset.','Plan a route or drop a disruption on the map.','Save the geographic scenario to My work.'],
 '/risk':['Enter your baseline and stress assumptions.','Compare before and after estimates, or run the online optimiser.','Save your scenario and review the model drivers.'],
 '/sourcing':['Search a part by name or SKU.','Review alternates and run the split optimiser online.','Save a quote request to My work.'],
 '/inventory':['Choose a part and enter demand and available stock.','Adjust the simulation horizon and uncertainty.','Save a purchase request if replenishment is needed.'],
 '/mro':['Choose an asset to review its remaining life.','Compare transfer and buy recommendations.','Record a maintenance note.'],
 '/carbon':['Enter freight distance and weight.','Compare the mode estimates.','Export your comparison to CSV.'],
 '/compliance':['Paste or upload the two-column BoM.','Choose a policy threshold and review the gap.','Save the screening result.'],
 '/shipments':['Enter a shipment ID from the active pack.','Review its progress and scheduled arrival.','Save it to your private watchlist.'],
 '/models':['Read the quality evidence in plain language.','Expand expert details for stored metrics.','Review missing or failed quality evidence.'],
 '/analytics':['Select a chart or analytical view.','Review its data and model evidence.'],
 '/copilot':['Select a suggested prompt or type a question.','Review the evidence and source.','Save a follow-up or feedback record.'],
 '/admin':['Validate a part master CSV before committing.','Review users, pack status and system health.','Check the audit trail after changes.']};
export default function WorkspaceGuide({path}:{path:string}){const steps=GUIDES[path];const [step,setStep]=useState<number|null>(null);useEffect(()=>{setStep(null);try{if(steps&&!localStorage.getItem('cm-guide:'+path))setStep(0);}catch{}},[path,steps]);if(!steps)return null;function dismiss(){try{localStorage.setItem('cm-guide:'+path,'1');}catch{}setStep(null);}return <div className="mb-3"><button className="btn text-xs" onClick={()=>setStep(0)}>Quick guide</button>{step!==null&&<section className="card mt-2" aria-label="Workspace guide"><p className="text-xs text-accent">Quick guide · {step+1}/{steps.length}</p><p className="my-2 text-sm">{steps[step]}</p><div className="flex gap-2"><button className="btn" onClick={dismiss}>Dismiss</button><button className="btn btn-primary" onClick={()=>step+1<steps.length?setStep(step+1):dismiss()}>{step+1<steps.length?'Next':'Done'}</button></div></section>}</div>}
