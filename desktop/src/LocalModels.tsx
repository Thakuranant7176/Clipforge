import {useEffect, useState} from 'react';
import {open} from '@tauri-apps/plugin-dialog';
import {api} from './Preferences';
import {Icon} from './StudioIcons';

export type ModelRoles = {
  speech: string; vision: string; scan?:string; reason: string; audio?: string | null; ssd_experts?: boolean;
};
type Mode = ModelRoles & {mode: string; notes: string[]; download_bytes: number};
const roles = [
  ['speech', 'Transcription'], ['audio', 'Audio events'], ['vision', 'Vision'], ['reason', 'Clip selection'],
] as const;

export function modelName(name: string | null | undefined) {
  switch (name) {
    case 'levels': return 'Audio levels';
    case 'whisper-small-mlx': return 'Whisper Small';
    case 'whisper-large-v3-turbo': return 'Whisper Large V3 Turbo';
    case 'panns_Cnn6': return 'PANNs CNN6';
    default: return name?.replace('-Instruct', '').replace('-4bit', ' · 4-bit')
      .replace(/-(\d+B)/, ' $1') || 'Audio levels';
  }
}

export function ModelRolesList({models}: {models: ModelRoles}) {
  return <dl className="model-roles">
    {models.scan&&models.scan!==models.reason&&<div><dt>First pass</dt><dd>{modelName(models.scan)}</dd></div>}
    {roles.map(([key,label]) => <div key={key}>
      <dt>{label}</dt><dd>{modelName(models[key])}{key === 'reason' && models.ssd_experts && ' · SSD'}</dd>
    </div>)}
  </dl>;
}

type Weight={name:string;size:number;storage:string;protected:boolean;required:number;revision:string;installed:boolean;problem:string};
type Library={
  roles:Record<string,string[]>;models:Weight[];plans:Mode[];config:Record<string,Record<string,string>>;
  progress:{name:string;done:number;total:number;message:string;busy:boolean;error:string};
  auto_route:boolean;routes?:{live:string;recording:string;notes:string[]};
  root:string;default_root:string;resident:string;ram:number;adapter:boolean;
};
const bytes=(n:number)=>n>1e9?(n/1e9).toFixed(2)+' GB':Math.round(n/1e6)+' MB';

export default function LocalModels({port}:{port:number}){
  const [data,set]=useState<Library>(),[mode,changeMode]=useState('Balanced');
  const [draft,edit]=useState<Record<string,string>|null>(null);
  const [error,fail]=useState(''),[busy,wait]=useState(false),[confirm,ask]=useState('');
  const base='http://127.0.0.1:'+port+'/library';
  async function get(){set(await api<Library>(base));}
  useEffect(()=>{
    let stopped=false,timer:number;
    async function check(){
      let delay=8000;
      try{const d=await api<Library>(base);if(!stopped){set(d);if(d.progress.busy)delay=800;}}
      catch(e){if(!stopped)fail(String(e));}
      finally{if(!stopped)timer=window.setTimeout(check,delay);}
    }
    void check();
    return()=>{stopped=true;clearTimeout(timer);};
  },[base,busy]);
  async function update(action:string,name=''){
    wait(true);fail('');ask('');
    try{
      if(action==='routing'){set(await api<Library>(base+'/routing',{auto_route:!data?.auto_route}));return;}
      if(action==='apply'){set(await api<Library>(base+'/mode',{mode,choices:draft}));edit(null);return;}
      let path='';
      if(action==='import'||action==='storage'){
        const selected=await open({directory:true,multiple:false,title:action==='import'?'Choose the pinned model folder':'Choose a parent folder for ClipForge Models'});
        if(typeof selected!=='string')return;
        path=selected;
      }
      if(action==='storage'||action==='reset')await api(base+'/storage',{path:path||data?.default_root});
      else await api(base+'/manage',{action,name,path});
      await get();
    }catch(e){fail(String(e));}finally{wait(false);}
  }
  if(!data)return <p role="status">{error||'Reading the model library…'}</p>;
  const choices=draft??data.config[mode]??{};
  const plan=data.plans.find(p=>p.mode===mode);
  const {progress}=data;
  const disabled=busy||progress.busy;
  return <div className="model-center">
    {data.routes&&<section className="panel routing">
      <div className="section-toolbar">
        <h3>Clip selection</h3>
        <label><input type="checkbox" checked={data.auto_route} disabled={disabled||data.adapter}
          onChange={()=>void update('routing')}/>Choose by source</label>
      </div>
      {data.auto_route&&!data.adapter?<><div className="route-models">
        <div><Icon name="live"/><span>Live streams and first pass</span><strong>{modelName(data.routes.live)}</strong></div>
        <div><Icon name="file"/><span>Final review of recordings</span><strong>{modelName(data.routes.recording)}</strong></div>
      </div>
      <p className="hint">ClipForge scans for candidates first. A deeper review with 35B can take hours. Turn off Choose by source to use the selection model saved in each mode.</p>
      {data.routes.notes.map(note=><p key={note} className="hint">{note}</p>)}</>:
      <p className="hint">{data.adapter?'The active adapter controls clip selection.':'Each processing mode uses the selection model saved below.'}</p>}
    </section>}
    <section className="panel">
      <div className="section-toolbar"><h3>Processing mode</h3><small>{data.ram} GB unified memory · {data.resident?modelName(data.resident)+' loaded':'Loading on demand'}</small></div>
      <div className="category-bar">{data.plans.map(p=><button key={p.mode} disabled={disabled} aria-pressed={mode===p.mode} onClick={()=>{changeMode(p.mode);edit(null);}}>{p.mode}</button>)}</div>
      <div className="mode-roles">
        {roles.map(([key,label])=><label key={key}><span>{label}</span>
          <select value={choices[key]||''} disabled={disabled||(data.adapter&&['reason','vision'].includes(key))||(data.auto_route&&key==='reason')} onChange={e=>{const next={...choices};if(e.target.value)next[key]=e.target.value;else delete next[key];edit(next);}}>
            <option value="">Automatic</option>
            {data.roles[key].map(n=>{
              const w=data.models.find(m=>m.name===n);
              return <option key={n} value={n} disabled={!!w&&(!!w.problem||!w.installed)}>{modelName(n)}{w?.problem?' · '+w.problem:w&&!w.installed?' · download first':''}</option>;
            })}
          </select>
          <small>{data.auto_route&&!data.adapter&&key==='reason'?'Set by source above':'Current · '+modelName(plan?.[key])}</small>
        </label>)}
      </div>
      <div className="button-row">
        <button disabled={!draft||disabled} className="primary-button" onClick={()=>void update('apply')}>Save {mode}</button>
        {draft&&<button className="text-button" onClick={()=>edit(null)}>Discard changes</button>}
        {plan&&plan.download_bytes>0&&<span>Automatic downloads on first use · {bytes(plan.download_bytes)}</span>}
      </div>
      {!data.auto_route&&plan?.notes.map(note=><p className="hint" key={note}>{note}</p>)}
      {data.adapter&&<p>The active adapter controls vision and clip selection.</p>}
    </section>
    {(error||progress.error)&&<p role="alert">{error||progress.error}</p>}
    <section className="panel model-files">
      <div className="section-toolbar"><h3>Model files</h3><small>{bytes(data.models.reduce((sum,m)=>sum+m.size,0))} in installed files</small></div>
      <div className="storage-row"><p>New downloads and imports<br/><small>{data.root}</small></p>
        <button className="text-button" disabled={disabled} onClick={()=>void update('storage')}>Change folder</button>
        {data.root!==data.default_root&&<button className="text-button" disabled={disabled} onClick={()=>void update('reset')}>Use default</button>}
      </div>
      <p className="hint">Imports must match the listed revision. Switch models above to release a selected file. Base models and models in use stay protected.</p>
      {progress.message&&<p role="status">{progress.message} · {modelName(progress.name)}</p>}
      {progress.busy&&<progress aria-label="Model files" value={progress.done} max={progress.total}/>}
      {data.models.map(m=><div key={m.name} className="weight-row">
        <div><strong>{modelName(m.name)}</strong>
          <small>{m.installed?'Installed · '+bytes(m.size):bytes(m.required)+' required'} · {m.problem||'Compatible'}{m.protected?' · Protected':''}</small>
          <details><summary>File details</summary><small>{m.name} · {m.revision}</small><small>{m.storage}</small></details>
        </div>
        <div className="button-row">
          {!m.installed&&!m.problem&&<>
            <button disabled={disabled} className="secondary-button" onClick={()=>void update('download',m.name)}>Download</button>
            {!m.protected&&<button disabled={disabled} className="text-button" onClick={()=>void update('import',m.name)}>Import folder</button>}
          </>}
          {!!m.size&&!m.protected&&<>
            {m.installed&&m.storage!==data.root&&<button disabled={disabled} className="text-button" onClick={()=>void update('move',m.name)}>Move to new folder</button>}
            {confirm===m.name?<><button className="danger-button" disabled={disabled} onClick={()=>void update('delete',m.name)}>Confirm removal</button><button className="text-button" onClick={()=>ask('')}>Cancel</button></>:
            <button className="text-button" disabled={disabled} onClick={()=>ask(m.name)}>Remove</button>}
          </>}
        </div>
      </div>)}
    </section>
  </div>;
}
