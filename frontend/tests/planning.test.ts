import {describe,it,expect} from "vitest";
import {affectedNodes,stockoutProbability,stressEstimate} from "@/lib/planning";
describe('planning estimates',()=>{
 it('excludes nodes outside the radius',()=>{expect(affectedNodes([{id:1,name:'near',lat:0,lon:0},{id:2,name:'far',lat:0,lon:2}],[0,0],100).map(n=>n.id)).toEqual([1]);});
 it('handles deterministic and uncertain demand',()=>{expect(stockoutProbability(9,10,1,0)).toBe(1);expect(stockoutProbability(10,10,1,0)).toBe(0);expect(stockoutProbability(10,10,1,2)).toBeCloseTo(.5,5);expect(stockoutProbability(20,10,1,2)).toBeLessThan(.001);});
 it('retains baseline without shocks',()=>{expect(stressEstimate({baseCost:100,baseCarbon:20,baseService:95,steelShare:20,steelShock:0,delayDays:0,demandSpike:0,outageShare:0})).toEqual({cost:100,carbon:20,service:95});});
});
