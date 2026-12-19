export function validPoint(lat:unknown,lon:unknown):lat is number {return typeof lat==="number"&&typeof lon==="number"&&Number.isFinite(lat)&&Number.isFinite(lon)&&Math.abs(lat)<=90&&Math.abs(lon)<=180;}
export function lanePath(l:{path?:unknown;olat:number;olon:number;dlat:number;dlon:number}):[number,number][] {
  if(Array.isArray(l.path)&&l.path.length>=2&&l.path.every(p=>Array.isArray(p)&&validPoint(p[0],p[1])))return l.path.map(p=>[p[0],p[1]]);
  return validPoint(l.olat,l.olon)&&validPoint(l.dlat,l.dlon)?[[l.olat,l.olon],[l.dlat,l.dlon]]:[];
}
export function mapLabelCandidates<T extends {name?:string;city?:string;type:string;lat:number;lon:number}>(nodes:T[],zoom:number):T[] {
  if(zoom<6)return [];
  const seen=new Set<string>();const out:T[]=[];
  const ranked=[...nodes].sort((a,b)=>Number(b.type==="port")-Number(a.type==="port"));
  for(const n of ranked){if(!validPoint(n.lat,n.lon)||!["port","plant","airport"].includes(n.type))continue;const name=n.type==="port"?n.name:n.city;if(!name||seen.has(name))continue;seen.add(name);out.push(n);if(out.length>=80)break;}
  return out;
}
