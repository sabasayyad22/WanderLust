import { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Polyline, useMap } from 'react-leaflet';
import { ArrowRight, Route, RefreshCw, Clock3, MapPin } from 'lucide-react';
import { request } from './api';
import 'leaflet/dist/leaflet.css';

type Alternative={id:string;label:string;distance_km:number;duration_minutes:number;geometry:{type:string;coordinates:[number,number][]};confidence:string;scores?:any};
function FitRoute({points}:{points:[number,number][]}){const map=useMap();useEffect(()=>{if(points.length)map.fitBounds(points.map(([lat,lon])=>[lat,lon] as [number,number]),{padding:[28,28]})},[map,points]);return null}
export default function RouteDiscovery(){
 const [origin,setOrigin]=useState('Pune, India'),[destination,setDestination]=useState('Mumbai, India');
 const [mode,setMode]=useState<'car'|'bike'|'road_trip'>('car'),[alternatives,setAlternatives]=useState<Alternative[]>([]);
 const [selected,setSelected]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[strategy,setStrategy]=useState<any>({});
 const active=alternatives[selected];
 const points=active?.geometry?.coordinates?.map(([lon,lat])=>[lat,lon] as [number,number])||[];
 async function calculate(){setBusy(true);setError('');setNotice('');try{const result=await request<any>('/routes/alternatives',{method:'POST',body:JSON.stringify({origin,destination,profile:mode})});setAlternatives(result.alternatives||[]);setSelected(0);setStrategy(result.strategy_availability||{});setNotice(result.notice||'')}catch(e:any){setError(e.message||'Could not calculate routes.')}finally{setBusy(false)}}
 return <section className="panel p-6 mt-5">
  <div className="flex items-center gap-2 font-semibold"><Route size={18}/> Route alternatives</div>
  <p className="text-xs text-[#879086] mt-1">Compare calculated road routes before saving a journey. This currently uses the public OSRM demo service.</p>
  <div className="grid md:grid-cols-[1fr_1fr_150px_auto] gap-2 mt-4">
   <input className="rounded-xl border border-[#e8e5dc] bg-white px-3 py-3 text-sm" value={origin} onChange={e=>setOrigin(e.target.value)} placeholder="Starting point"/>
   <input className="rounded-xl border border-[#e8e5dc] bg-white px-3 py-3 text-sm" value={destination} onChange={e=>setDestination(e.target.value)} placeholder="Destination"/>
   <select className="rounded-xl border border-[#e8e5dc] bg-white px-3 py-3 text-sm" value={mode} onChange={e=>setMode(e.target.value as any)}><option value="car">Car</option><option value="bike">Bike</option><option value="road_trip">Road trip</option></select>
   <button className="primary whitespace-nowrap" disabled={busy||!origin.trim()||!destination.trim()} onClick={calculate}>{busy?'Calculating…':'Compare routes'} <ArrowRight size={14} className="inline ml-1"/></button>
  </div>
  {error&&<p className="text-sm text-red-700 mt-3">{error}</p>}
  {alternatives.length>0&&<div className="grid xl:grid-cols-[1fr_1fr] gap-4 mt-5">
   <div className="space-y-2">{alternatives.map((r,i)=><button key={r.id} onClick={()=>setSelected(i)} className={`w-full text-left rounded-xl border p-4 ${selected===i?'border-[#8ba087] bg-[#eef2eb]':'border-[#e8e5dc] bg-white'}`}><div className="flex justify-between gap-3"><b className="text-sm">{r.label}</b><span className="text-xs text-[#71836e]">{r.distance_km} km</span></div><div className="flex items-center gap-4 text-xs text-[#838b80] mt-2"><span><Clock3 size={12} className="inline mr-1"/>{Math.floor(r.duration_minutes/60)}h {r.duration_minutes%60}m</span><span><MapPin size={12} className="inline mr-1"/>{r.distance_km} km</span></div></button>)}</div>
   {active&&<div className="min-h-[280px] rounded-xl overflow-hidden border border-[#e8e5dc]"><MapContainer center={points[0]||[18.52,73.85]} zoom={8} scrollWheelZoom={true} style={{height:'100%',minHeight:280,width:'100%'}}><TileLayer attribution='&copy; OpenStreetMap contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>{points.length>1&&<><Polyline positions={points} pathOptions={{color:'#718b70',weight:5,opacity:.85}}/><FitRoute points={points}/></>}</MapContainer></div>}
  </div>}
  {alternatives.length>0&&<div className="mt-5 grid sm:grid-cols-2 lg:grid-cols-5 gap-2">{[['Shortest', 'shortest'],['Fastest','fastest'],['Scenic','scenic'],['Adventure','adventure'],['Better road','better_road']].map(([label,key])=><div className="rounded-xl border border-[#e8e5dc] p-3"><div className="text-xs font-semibold">{label}</div><div className="text-[11px] text-[#7e887c] mt-1">{strategy[key]==='available'?(key==='shortest'?'Distance ranking': 'Duration ranking'):'Needs additional data'}</div>{(key==='shortest'||key==='fastest')&&<div className="text-[10px] text-[#8d9589] mt-1">Provider-derived</div>}</div>)}</div>}
  {notice&&<p className="text-[11px] text-[#858d83] mt-3">{notice}</p>}
  <p className="text-[10px] text-[#9a9e96] mt-3">Route estimates are provider output, not live traffic or road-condition guarantees. Scenic value, surface quality, tolls, closures and bike-specific restrictions are not currently verified.</p>
 </section>
}
