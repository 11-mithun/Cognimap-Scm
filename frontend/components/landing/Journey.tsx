"use client";
import dynamic from 'next/dynamic';
import {useEffect,useState,useCallback,type CSSProperties} from 'react';
import Image from 'next/image';
import {CHAPTER_IDS,SCENE_IDS,journeyProgress,sceneColor} from '@/lib/journey';
const JourneyCanvas=dynamic(()=>import('./JourneyCanvas'),{ssr:false});
const TITLES=['Network visibility','Digital twin','Predictive intelligence','Sourcing decisions','Inventory integrity','Compliance','Asset resilience'];
export default function Journey(){
  const [enabled,setEnabled]=useState(false);const [allowed,setAllowed]=useState(false);const [progress,setProgress]=useState(0);const [visible,setVisible]=useState(true);const [loaded,setLoaded]=useState<string[]>([]);const [failed,setFailed]=useState(false);
  const index=Math.round(progress);const id=SCENE_IDS[index];const color=sceneColor(progress);
  const markLoaded=useCallback((name:string)=>setLoaded(old=>old.includes(name)?old:[...old,name]),[]);
  const fail=useCallback(()=>setFailed(true),[]);
  useEffect(()=>{
    const mq=matchMedia('(prefers-reduced-motion: reduce)');const connection=(navigator as Navigator&{connection?:{saveData?:boolean}}).connection;
    const preference=()=>{const ok=!mq.matches&&!connection?.saveData;setAllowed(ok);let off=false;try{off=localStorage.getItem('cm-landing-static')==='1';}catch{}setEnabled(ok&&!off);};
    const t=window.setTimeout(preference,750);mq.addEventListener('change',preference);return()=>{clearTimeout(t);mq.removeEventListener('change',preference);};
  },[]);
  useEffect(()=>{const root=document.querySelector<HTMLElement>('.journey-page');if(!root)return;
    root.classList.toggle('journey-enhanced',enabled&&!failed);root.classList.toggle('journey-static-mode',!enabled||failed);
    return()=>{root.classList.remove('journey-enhanced','journey-static-mode');};
  },[enabled,failed]);
  useEffect(()=>{
    const root=document.querySelector<HTMLElement>('.journey-page');const chapters=CHAPTER_IDS.map(s=>document.getElementById(s));const hero=document.querySelector<HTMLElement>('[data-hero]');let raf=0,active=-1;let centres:number[]=[];let bottom=0;let prev=-1;
    function measure(){centres=chapters.map(el=>el?el.getBoundingClientRect().top+scrollY+el.offsetHeight/2:0);const last=chapters.at(-1);bottom=last?last.getBoundingClientRect().bottom+scrollY:0;update();}
    function update(){if(raf)return;raf=requestAnimationFrame(()=>{raf=0;const p=journeyProgress(centres,scrollY+innerHeight/2);const n=Math.round(p);const v=scrollY<bottom-innerHeight*.15;const quantized=Math.round(p*48)/48;if(quantized!==prev){prev=quantized;setProgress(quantized);}setVisible(v);root?.style.setProperty('--scene-color',sceneColor(p));root?.style.setProperty('--journey-progress',String(p/6));root?.style.setProperty('--scene-phase',String(p-Math.floor(p)));if(n!==active){chapters[active]?.removeAttribute('data-active');chapters[n]?.setAttribute('data-active','true');active=n;} });}
    const ro=new ResizeObserver(measure);if(hero)ro.observe(hero);chapters.forEach(e=>{if(e)ro.observe(e);});measure();window.addEventListener('scroll',update,{passive:true});window.addEventListener('resize',measure);return()=>{cancelAnimationFrame(raf);ro.disconnect();window.removeEventListener('scroll',update);window.removeEventListener('resize',measure);chapters.forEach(e=>e?.removeAttribute('data-active'));};
  },[]);
  function toggle(){const next=!enabled;setEnabled(next);setLoaded([]);try{localStorage.setItem('cm-landing-static',next?'0':'1');}catch{}}
  const cinematic=enabled&&!failed;const modelReady=loaded.includes(id);
  return <>
    <div className="journey-visual" aria-hidden="true" hidden={!cinematic||!visible} style={{'--scene-color':color} as CSSProperties}>
      <div className="journey-atmosphere"/><div className="journey-orbit orbit-one"/><div className="journey-orbit orbit-two"/><div className="journey-grid"/><div className="journey-scanline"/><div className="journey-hud"/>
      <div className="journey-stage"><div className="journey-poster" style={{opacity:modelReady?0:1}}><Image src={`/img/posters/${id}.webp`} alt="" fill sizes="50vw" unoptimized/></div>{cinematic&&visible&&<JourneyCanvas progress={progress} color={color} onLoaded={markLoaded} onFailure={fail}/>}</div>
      <div className="journey-stage-caption"><span>SCENE / {String(index+1).padStart(2,'0')}</span><span>{TITLES[index]}</span><span>{modelReady?'3D asset':'Illustration'}</span></div>
    </div>
    {cinematic&&visible&&<nav className="journey-rail" aria-label="Product journey">{CHAPTER_IDS.map((s,i)=><a key={s} href={`#${s}`} aria-label={`${i+1}. ${TITLES[i]}`} aria-current={index===i?'step':undefined}><span>{String(i+1).padStart(2,'0')}</span><span className="journey-rail-label">{TITLES[i]}</span></a>)}</nav>}
    {allowed&&!failed&&<button className="journey-mode" type="button" onClick={toggle} aria-pressed={!cinematic}>{cinematic?'Lite mode':'Enable 3D'}</button>}
  </>;
}
