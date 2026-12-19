"use client";
import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { API, demoMode } from "@/lib/api";
import { useUI } from "@/store/ui";

// event type -> query-key prefixes to invalidate. One change anywhere refreshes every page that shows it.
export const INVALIDATE: Record<string, string[]> = {
  "pack.changed": ["*"],
  "risk.updated": ["risk", "nodes", "alerts", "summary", "vendors", "models", "inventory", "compliance", "lanes", "shipments"],
  "alert.created": ["alerts", "summary"], "alert.updated": ["alerts", "summary"],
  "inventory.flag": ["inventory", "summary"],
  "node.moved": ["nodes", "lanes", "node"], "node.added": ["nodes"], "node.removed": ["nodes"],
  "vehicle.updated": ["vehicles", "shipments"], "vehicle.removed": ["vehicles", "shipments"],
};

export function useSSE() {
  const qc = useQueryClient();
  const { patchVehicles, removeVehicle, setJob, setLive, setLastEvent } = useUI.getState();
  useEffect(() => {
    if (demoMode.on) return;
    const es = new EventSource(`${API}/api/stream`, { withCredentials: true });
    es.onopen = () => setLive(true);
    es.onerror = () => setLive(false);
    const handle = (type: string) => (e: MessageEvent) => {
      const data = JSON.parse(e.data || "{}");
      setLastEvent(`${type} @ ${new Date().toLocaleTimeString()}`);
      if (type === "vehicle.batch") { if(Array.isArray(data.vehicles)) patchVehicles(data.vehicles); return; }
      if (type === "vehicle.removed") removeVehicle(data.id);
      if (type === "job.progress") { setJob(data); if(data.status==="done"||data.status==="failed")qc.invalidateQueries({queryKey:["dataset-status"]}); return; }
      const keys = INVALIDATE[type] || [];
      if (keys.includes("*")) { useUI.setState({selectedNode:null,vehicles:{}}); qc.invalidateQueries({queryKey:["dataset-status"]}); }
      else keys.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    };
    const types = [...Object.keys(INVALIDATE), "vehicle.batch", "job.progress"];
    types.forEach((t) => es.addEventListener(t, handle(t) as EventListener));
    return () => {es.close();setLive(false);};
  }, []);
}
