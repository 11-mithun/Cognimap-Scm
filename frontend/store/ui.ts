import { create } from "zustand";

export type VehiclePos = { id: number; lat: number; lon: number; heading?: number; speed?: number; status?: string; progress?: number; source?: string };
export type JobInfo = { id: number; kind?: string; status: string; progress: number; message?: string; error?: string };
type State = {
  user: { email: string; role: string } | null; setUser: (u: State["user"]) => void;
  selectedNode: number | null; selectNode: (id: number | null) => void;
  layers: Record<string, boolean>; toggleLayer: (k: string) => void;
  vehicles: Record<number, VehiclePos>; patchVehicles: (v: VehiclePos[]) => void; removeVehicle: (id: number) => void;
  jobs: Record<number, JobInfo>; setJob: (j: JobInfo) => void;
  live: boolean; setLive: (b: boolean) => void;
  lastEvent: string; setLastEvent: (s: string) => void;
};
export const useUI = create<State>((set) => ({
  user: null, setUser: (user) => set({ user }),
  selectedNode: null, selectNode: (selectedNode) => set({ selectedNode }),
  layers: { plant: true, supplier_site: true, warehouse: true, dark_wh: true, mro_depot: true, port: true, airport: false, rail_node: false, origin: true, office: true, rnd: true, data_centre: true, lanes: true, vehicles: true, events: true, boundaries: false, roads: false, rail: false },
  toggleLayer: (k) => set((s) => ({ layers: { ...s.layers, [k]: !s.layers[k] } })),
  vehicles: {}, patchVehicles: (arr) => set((s) => { const v = { ...s.vehicles }; for (const p of arr) v[p.id] = { ...v[p.id], ...p }; return { vehicles: v }; }),
  removeVehicle: (id) => set((s) => { const v = { ...s.vehicles }; delete v[id]; return { vehicles: v }; }),
  jobs: {}, setJob: (j) => set((s) => ({ jobs: { ...s.jobs, [j.id]: { ...s.jobs[j.id], ...j } } })),
  live: false, setLive: (live) => set({ live }),
  lastEvent: "", setLastEvent: (lastEvent) => set({ lastEvent }),
}));
