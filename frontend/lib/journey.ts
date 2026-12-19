export const SCENE_IDS = ['container','truck','ship','warehouse','chip','transformer','engine'] as const;
export const CHAPTER_IDS = ['problem','twin','predict','decide','integrity','compliance','mro'] as const;
export const PALETTE = ['#92b5d5','#ffb374','#60d8d0','#efd3a6','#a6afff','#f4db76','#f59a7d'];
export const clamp = (n:number, min=0, max=1) => Math.max(min,Math.min(max,n));
export const smooth = (n:number) => {const t=clamp(n);return t*t*(3-2*t);};
// Hold the product for most of the chapter; switch in the central boundary window.
export function journeyProgress(centres:number[], viewportCentre:number) {
  if(centres.length<2)return 0;
  for(let i=0;i<centres.length-1;i++){
    if(viewportCentre<=centres[i+1]){
      const t=clamp((viewportCentre-centres[i])/Math.max(1,centres[i+1]-centres[i]));
      return i+smooth((t-.28)/.44);
    }
  }
  return centres.length-1;
}
export function sceneColor(p:number){const lo=clamp(Math.floor(p),0,6),hi=Math.min(6,lo+1),t=clamp(p-lo);return '#'+[1,3,5].map(i=>Math.round(parseInt(PALETTE[lo].slice(i,i+2),16)*(1-t)+parseInt(PALETTE[hi].slice(i,i+2),16)*t).toString(16).padStart(2,'0')).join('');}
export function scenePose(p:number,i:number){const delta=p-i;const visibility=1-smooth(Math.abs(delta)/.95);return {scale:Math.max(.001,visibility),rotation:.25+delta*1.4,offset:-delta*.85};}
