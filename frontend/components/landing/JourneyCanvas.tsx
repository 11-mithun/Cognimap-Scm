"use client";
import {Component,Suspense,useEffect,useLayoutEffect,useMemo,useRef,useState,type ReactNode} from 'react';
import {Canvas,useThree} from '@react-three/fiber';
import {Environment,Lightformer,PerformanceMonitor,useGLTF} from '@react-three/drei';
import type {Group} from 'three';
import {fitDistance,measureEnvelope} from '@/lib/fit';
import {lightLevels,lookFrom} from '@/lib/look';
import {SCENE_IDS,scenePose} from '@/lib/journey';
const envelopeCache=new Map<string,ReturnType<typeof measureEnvelope>>();
function Product({id,progress,index,onLoaded}:{id:string;progress:number;index:number;onLoaded:(id:string)=>void}){
  const {scene}=useGLTF(`/models/${id}.glb`);const obj=useMemo(()=>scene.clone(true),[scene]);
  const env=useMemo(()=>{if(!envelopeCache.has(id))envelopeCache.set(id,measureEnvelope(obj));return envelopeCache.get(id);},[id,obj]);
  const {width,height}=useThree(s=>s.size);const invalidate=useThree(s=>s.invalidate);const group=useRef<Group>(null);
  const fit=useMemo(()=>env?5/Math.max(.0001,fitDistance(env,{fov:40,aspect:width/Math.max(height,1),margin:1.15,elevations:[10,20,26]})):1,[env,width,height]);
  useEffect(()=>onLoaded(id),[id,onLoaded]);
  useLayoutEffect(()=>{if(group.current){const pose=scenePose(progress,index);group.current.scale.setScalar(fit*pose.scale);group.current.rotation.y=pose.rotation;group.current.position.set(pose.offset,0,0);invalidate();}},[fit,index,progress,invalidate]);
  return <group ref={group}><group position={env?[-env.cx,-env.cy,-env.cz]:[0,0,0]}><primitive object={obj}/></group></group>;
}
class Boundary extends Component<{children:ReactNode;onFailure:()=>void},{failed:boolean}>{state={failed:false};static getDerivedStateFromError(){return{failed:true};}componentDidCatch(){this.props.onFailure();}render(){return this.state.failed?null:this.props.children;}}
function ContextWatch({onFailure}:{onFailure:()=>void}){const gl=useThree(s=>s.gl);useEffect(()=>{const el=gl.domElement;const lost=()=>onFailure();el.addEventListener('webglcontextlost',lost);return()=>el.removeEventListener('webglcontextlost',lost);},[gl,onFailure]);return null;}
export default function JourneyCanvas({progress,color,onLoaded,onFailure}:{progress:number;color:string;onLoaded:(id:string)=>void;onFailure:()=>void}){
  const [dpr,setDpr]=useState(1.25);const [looks,setLooks]=useState<Record<string,Record<string,unknown>>>({});const lo=Math.floor(progress),hi=Math.min(6,Math.ceil(progress)),t=progress-lo;
  useEffect(()=>{let dead=false;fetch('/models/assets.manifest.json').then(r=>r.json()).then(m=>{if(!dead)setLooks(Object.fromEntries(m.assets.map((a:Record<string,unknown>)=>[String(a.id),a])));}).catch(()=>{});return()=>{dead=true;};},[]);
  // Only adjacent assets are preloaded, rather than decoding seven files at startup.
  useEffect(()=>{const timers=[lo-1,hi+1].filter(i=>i>=0&&i<SCENE_IDS.length).map((i,n)=>window.setTimeout(()=>useGLTF.preload(`/models/${SCENE_IDS[i]}.glb`),1000+n*700));return()=>timers.forEach(clearTimeout);},[lo,hi]);
  const a=lookFrom(looks[SCENE_IDS[lo]]),b=lookFrom(looks[SCENE_IDS[hi]]);const look={env:a.env+(b.env-a.env)*t,light:a.light+(b.light-a.light)*t};const lights=lightLevels(look);
  return <Boundary onFailure={onFailure}><Canvas dpr={dpr} frameloop="demand" camera={{position:[2.7,1.65,3.87],fov:40,near:.05,far:50}} gl={{alpha:true,antialias:true,powerPreference:'low-power'}} fallback={null}><ContextWatch onFailure={onFailure}/><PerformanceMonitor onDecline={()=>setDpr(1)} onIncline={()=>setDpr(1.5)} flipflops={2} onFallback={()=>setDpr(1)}/><ambientLight intensity={lights.ambient}/><directionalLight color={color} intensity={lights.key} position={[5,8,5]}/><directionalLight color="#d3e7ff" position={[-4,1,-4]} intensity={.9}/><spotLight color={color} position={[-5+10*t,6,5]} intensity={4} angle={.48} penumbra={.9}/><Environment frames={1} resolution={128} environmentIntensity={look.env}><Lightformer form="rect" intensity={2.5} position={[0,6,-4]} scale={[14,5,1]}/><Lightformer form="rect" intensity={1.4} position={[-6,2,4]} scale={[6,5,1]}/></Environment>{[...new Set([lo,hi])].map(i=><Suspense key={SCENE_IDS[i]} fallback={null}><Product id={SCENE_IDS[i]} index={i} progress={progress} onLoaded={onLoaded}/></Suspense>)}</Canvas></Boundary>;
}
