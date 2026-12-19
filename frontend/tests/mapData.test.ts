import {describe,expect,it} from "vitest";
import {validPoint,lanePath,mapLabelCandidates} from "@/lib/mapData";
import {tileConfig} from "@/lib/tiles";
describe("command map data and providers",()=>{
  it("rejects malformed coordinates and uses stored geometry",()=>{expect(validPoint(13,80)).toBe(true);expect(validPoint(null,80)).toBe(false);expect(validPoint(91,80)).toBe(false);expect(validPoint(13,NaN)).toBe(false);expect(lanePath({path:[[13,80],[13.2,80.1],[14,81]],olat:13,olon:80,dlat:14,dlon:81})).toHaveLength(3);});
  it("falls back to safe endpoint segments",()=>{expect(lanePath({path:[[13,80],[null,80]],olat:13,olon:80,dlat:14,dlon:81})).toEqual([[13,80],[14,81]]);expect(lanePath({olat:NaN,olon:80,dlat:14,dlon:81})).toEqual([]);});
  it("deduplicates labels and gates them by zoom",()=>{const nodes=[{name:"Plant 1",city:"Chennai",type:"plant",lat:13,lon:80},{name:"Plant 2",city:"Chennai",type:"plant",lat:13.1,lon:80.1},{name:"Port",city:"Chennai",type:"port",lat:13.2,lon:80.2}];expect(mapLabelCandidates(nodes,5)).toEqual([]);expect(mapLabelCandidates(nodes,8).map(n=>n.name)).toEqual(["Port","Plant 1"]);});
  it("keeps detailed providers key-free and local detail opt-in",()=>{expect(tileConfig("", "").provider).toBe("local");expect(tileConfig("osm", "").url).toBe("https://tile.openstreetmap.org/{z}/{x}/{y}.png");expect(tileConfig("local-detail", "").url).toContain("{z}/{x}/{y}");});
});
