import {useEffect,useState,type CSSProperties} from 'react';
import {contentNames} from './QualityControl';

export async function api<T>(url:string,body?:unknown):Promise<T>{
  const res=await fetch(url,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await res.json();
  if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:data.detail?.[0]?.msg||'Could not save changes.');
  return data;
}

type Categories=Record<string,string>;
const defaults:Categories={Podcast:'podcast',Gaming:'gaming',Latent:'standup',Anonymous:'general'};
export function useCategories(base:string){
  const [categories,set]=useState<Categories>(defaults);
  useEffect(()=>{
    const reload=()=>void api<Categories>(base+'/preferences/categories').then(set).catch(()=>{});
    reload();window.addEventListener('category-change',reload);
    return()=>window.removeEventListener('category-change',reload);
  },[base]);
  return categories;
}

export function CategoryForm({base,saved}:{base:string;saved:(label:string,kind:string)=>void}){
  const [name,setName]=useState(''),[kind,setKind]=useState('auto'),[error,setError]=useState('');
  async function create(){
    try{
      await api(base+'/preferences/categories',{name:name.trim(),kind});
      window.dispatchEvent(new Event('category-change'));
      saved(name.trim(),kind);
    }catch(reason){setError(String(reason));}
  }
  return <form className="category-form" onSubmit={e=>{e.preventDefault();void create();}}>
    <input placeholder="Category name" aria-label="New category name" maxLength={42} required value={name} onChange={e=>setName(e.target.value)}/>
    <label>Editing style<select value={kind} onChange={e=>setKind(e.target.value)}>{Object.entries(contentNames).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
    <button type="submit" disabled={!name.trim()} className="secondary-button">Add category</button>
    {error&&<span role="alert">{error}</span>}
  </form>;
}

export function SourceCategories({base,value,onSelect,disabled}:{base:string;value:string;onSelect:(value:string,kind:string)=>void;disabled:boolean}){
  const categories=useCategories(base);
  const [more,setMore]=useState(false);
  return <div className="category-choice">
    <div className="category-bar" role="group" aria-label="Clip category">
      {['',...Object.keys(categories),'Other'].map(name=><button type="button" key={name} disabled={disabled}
        aria-pressed={name==='Other'?more:name===value&&!more}
        onClick={()=>{if(name==='Other'){setMore(!more);return;}setMore(false);onSelect(name,categories[name]||'auto');}}>
        {name==='Other'?'+ Other':name||'Auto Detect'}</button>)}
    </div>
    {more&&<CategoryForm base={base} saved={(n,k)=>{setMore(false);onSelect(n,k);}}/>}
  </div>;
}

type RatedClip={id:string;category:string;output:string|null;note:string|null;rating:number|null;cleanup?:boolean};
export function ClipRating({clip,base,categories,reload}:{clip:RatedClip;base:string;categories:Categories;reload:()=>Promise<void>}){
  const [draft,setDraft]=useState<number|null>(null);
  const score=draft??clip.rating;
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  async function send(data:Record<string,unknown>,keep=false){
    setBusy(true);setError('');
    try{
      if(keep)await api(base+'/social/'+clip.id+'/keep',{});
      else await api(base+'/preferences/clips/'+clip.id,{...data,rendition:clip.output});
      await reload();
    }catch(e){setError(String(e));}finally{setDraft(null);setBusy(false);}
  }
  return <div className="clip-rating">
    <div className="rate-top">
      <select disabled={busy} aria-label="Clip category" value={clip.category} onChange={e=>void send({category:e.target.value})}>
        {Object.keys(categories).map(n=><option key={n}>{n}</option>)}
      </select>
      <span aria-live="polite">{busy?'Saving…':score!=null?score.toFixed(1)+' / 10':'Rate clip'}</span>
    </div>
    {clip.cleanup&&<small>Removal after rating and all posts are confirmed. <button disabled={busy} className="text-button" onClick={()=>void send({},true)}>Keep local</button></small>}
    <input type="range" aria-label="Clip rating" min="1" max="10" step="0.1" value={score??5} disabled={busy}
      aria-valuetext={score==null?'Unrated':score.toFixed(1)+' out of 10'}
      style={{'--rated':score==null?'0%':(score-1)*100/9+'%'} as CSSProperties}
      onChange={e=>setDraft(e.currentTarget.valueAsNumber)} onPointerCancel={()=>setDraft(null)}
      onPointerUp={e=>void send({rating:e.currentTarget.valueAsNumber})}
      onKeyUp={e=>{if(draft!==null)void send({rating:e.currentTarget.valueAsNumber});}}/>
    {error&&<p role="alert">{error}</p>}
  </div>;
}

type Report={sources?:number;trained?:boolean;performance?:number;performance_evaluated?:boolean;category:string;group_name?:string;group_id:string|null;train:number;test:number;ranking:boolean;editing:boolean;before?:number;after?:number;style_before?:number;style_after?:number};
type Learning={enabled:boolean;current:number|null;count:number;history:{id:number;report:Report[]}[]};
const pct=(n:number)=>Math.round(n*100)+'%';
export function LearningPanel({port}:{port:number}){
  const [usePerformance,include]=useState(false);
  const [state,set]=useState<Learning>(),[error,setError]=useState(''),[busy,wait]=useState(false);
  const base='http://127.0.0.1:'+port+'/preferences/';
  async function load(action='learning',body?:unknown){
    try{wait(true);setError('');set(await api<Learning>(base+action,body));}
    catch(e){setError(String(e));}finally{wait(false);}
  }
  useEffect(()=>{void load();},[base]);
  return <section className="panel learning-panel">
    <h3>Learn from my ratings</h3>
    <p>Compare preferences on separate sources within each category and content group. Your ratings stay on this Mac. You choose whether to apply improvements.</p>
    {state&&<>
      <label><input type="checkbox" disabled={busy} checked={state.enabled} onChange={e=>void load('learning',{enabled:e.target.checked})}/> Enable local learning</label>
      <small>{state.count} {state.count===1?'clip':'clips'} rated · {state.enabled&&state.current?'Using version '+state.current:'Original preferences'}</small>
      {state.enabled&&<>
        <label><input type="checkbox" checked={usePerformance} disabled={busy} onChange={e=>include(e.target.checked)}/> Include manually recorded audience retention for clips with at least 50 views</label>
        <p>A draft can learn from a few different ratings. To apply it, we need at least 8 training clips and 4 test clips from other recordings, plus a better result on those test clips.</p>
        <div className="button-row">
          <button className="secondary-button" disabled={busy||!state.count} onClick={()=>void load('evaluate',{use_performance:usePerformance})}>Evaluate ratings</button>
          {state.current&&<button className="text-button" disabled={busy} onClick={()=>void load('learning',{enabled:true})}>Restore originals</button>}
        </div>
        {state.history.map(({id,report})=><details key={id} open={id===state.history[0].id}>
          <summary>Version {id} {state.current===id?'· Active':''}</summary>
          {report.map(r=><div key={r.category+(r.group_id||'')} className="eval-row">
            <strong>{r.category} · {r.group_name||(r.group_id?'Group '+r.group_id.slice(0,6):'Ungrouped')}</strong> · {r.train} training, {r.test} held out
            {r.sources!=null&&<small>{r.sources} {r.sources===1?'recording':'recordings'} · {r.ranking?'Ranking verified':r.trained?'Draft trained locally · inactive':'Rate more clips from different recordings'}</small>}
            {!!r.performance&&<small>{r.performance} retention samples · {r.performance_evaluated?'included in evaluation':'more samples needed, used ratings alone'}</small>}
            {r.before!=null&&<small>Ranking agreement {pct(r.before)} → {pct(r.after!)}</small>}
            {r.style_before!=null&&<small>Caption style agreement {pct(r.style_before)} → {pct(r.style_after!)}</small>}
            <small>{[r.ranking&&'Highlight ranking',r.editing&&'Caption style'].filter(Boolean).join(' and ')||(r.sources==null?'No verified improvement yet.':'')}</small>
          </div>)}
          {state.current!==id&&report.some(r=>r.ranking||r.editing)&&<button disabled={busy} className="text-button" onClick={()=>void load('learning',{enabled:true,version:id})}>Apply version {id}</button>}
        </details>)}
      </>}
    </>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
