export type Quote = { name:string; price:number; capacity:number; moq:number; days:number; risk:number; local:number; carbon:number };
export type Constraints = { demand:number; sources:number; maxDays:number; maxRisk:number; minLocal:number; maxShare:number; carbonPrice:number };
export type Plan = { quantities:number[]; cost:number; carbon:number; local:number; score:number };
// Exact integer enumeration for three entered quotes and <=500 units. No model or network claims.
export function planQuotes(quotes:Quote[],c:Constraints):Plan|null {
  const finite=(x:number)=>Number.isFinite(x)&&x>=0;
  if(quotes.length!==3||!Object.values(c).every(finite)||!Number.isInteger(c.demand)||c.demand<1||c.demand>500||!Number.isInteger(c.sources)||c.sources<1||c.sources>3||c.minLocal>100||c.maxShare>100||c.maxRisk>100||quotes.some(q=>!q.name.trim()||![q.price,q.capacity,q.moq,q.days,q.risk,q.local,q.carbon].every(finite)||q.risk>100||q.local>100))throw Error('Enter valid values; demand must be 1–500 whole units and percentages 0–100.');
  const caps=quotes.map(q=>q.days>c.maxDays||q.risk>c.maxRisk?0:Math.min(Math.floor(q.capacity),Math.floor(c.maxShare*c.demand/100)));
  let best:Plan|null=null;
  for(let a=0;a<=Math.min(c.demand,caps[0]);a++)for(let b=0;b<=Math.min(c.demand-a,caps[1]);b++){
    const quantities=[a,b,c.demand-a-b];if(quantities.some((n,i)=>n>caps[i]||(n>0&&n<Math.ceil(quotes[i].moq)))||quantities.filter(n=>n>0).length<c.sources)continue;
    const local=quantities.reduce((s,n,i)=>s+n*quotes[i].local,0)/c.demand;if(local+1e-8<c.minLocal)continue;
    const cost=quantities.reduce((s,n,i)=>s+n*quotes[i].price,0),carbon=quantities.reduce((s,n,i)=>s+n*quotes[i].carbon,0),score=cost+carbon*c.carbonPrice;
    if(!best||score<best.score-1e-8)best={quantities,cost,carbon,local,score};
  }
  return best;
}
