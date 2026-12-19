import {describe,it,expect} from "vitest";
import {driversOf,label,quality} from "@/lib/labels";
import {distanceKm,demoRoute} from "@/lib/demo";
describe("V2 explain and offline calculations",()=>{
 it("reads legacy string drivers safely",()=>{expect(driversOf('[{"feature":"crit_spend","contribution":1}]')).toHaveLength(1);expect(driversOf("invalid")).toEqual([]);expect(label("crit_spend")).toBe("Critical part spend");});
 it("does not invent accuracy",()=>{expect(quality("delay",{mae:1.2})).toContain("1.2 days");expect(quality("failure",{gate:{passed:false}})).toContain("Did not meet");});
 it("labels a straight-line demo route approximate",()=>{expect(distanceKm([0,0],[0,1])).toBeCloseTo(111.19,1);expect(demoRoute([{o:[0,0],d:[0,1],mode:"road"}]).legs[0].approximate).toBe(true);});
});
