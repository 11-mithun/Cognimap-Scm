import { describe, expect, it } from "vitest";
import { can, fmtINR, pct, riskColor } from "@/lib/api";
import { INVALIDATE } from "@/hooks/useSSE";
import { useUI } from "@/store/ui";

describe("formatting", () => {
  it("formats INR in lakh/crore", () => { expect(fmtINR(1.5e7)).toBe("₹1.50 Cr"); expect(fmtINR(250000)).toBe("₹2.5 L"); expect(fmtINR(null)).toBe("–"); });
  it("formats percentages", () => { expect(pct(0.256, 1)).toBe("25.6%"); expect(pct(undefined)).toBe("–"); });
  it("maps risk to colours", () => { expect(riskColor(0.95)).toBe("#f43f5e"); expect(riskColor(0.1)).toBe("#22c55e"); expect(riskColor(null)).toBe("#64748b"); });
});
describe("roles", () => {
  it("ranks roles", () => { expect(can("admin", "planner")).toBe(true); expect(can("viewer", "analyst")).toBe(false); expect(can("auditor", "viewer")).toBe(true); expect(can(undefined, "viewer")).toBe(false); });
});
describe("cross-page sync", () => {
  it("every SSE event type invalidates the queries pages read", () => {
    expect(INVALIDATE["pack.changed"]).toContain("*");
    expect(INVALIDATE["node.moved"]).toEqual(expect.arrayContaining(["nodes", "lanes"]));
    expect(INVALIDATE["alert.created"]).toEqual(expect.arrayContaining(["alerts", "summary"]));
  });
  it("vehicle batches patch the store without replacing others", () => {
    useUI.getState().patchVehicles([{ id: 1, lat: 1, lon: 2 }, { id: 2, lat: 3, lon: 4 }]);
    useUI.getState().patchVehicles([{ id: 1, lat: 9, lon: 2, heading: 90 }]);
    const v = useUI.getState().vehicles; expect(v[1].lat).toBe(9); expect(v[1].heading).toBe(90); expect(v[2].lon).toBe(4);
  });
});
