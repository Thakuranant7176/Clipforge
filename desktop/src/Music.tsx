import {useEffect,useState} from 'react';
import {open} from '@tauri-apps/plugin-dialog';
import {api} from './Preferences';
import './Music.css';

type Track={id:string;title:string;genre:string;allowed:boolean;mood:string;isrc:string;bpm:number;download:string;credit:string;features:{tempo:number|null}};
type Options={enabled:boolean;intensity:number;genres:string[];learning:boolean};
type Library={library:Track[];catalog:Track[];options:Options;moods:string[];feedback:number;models:number};
type Choice={id:string|null;title:string;confidence:number;reason:string};
type Result={scene:{inspiration?:{style:string;source:string};mood:string;cue:number|null};recommended:Choice;choices:Choice[];selected:Track|null;library:Track[];reason:string;intensity:number;learning:boolean;model:number|null};
const clean={title:'',genre:'',rights:'owned',mood:'calm',context:'',license_note:'',credit:'',isrc:'',vocals:false,confirmed:false};
function Level({value,set}:{value:number;set:(n:number)=>void}){
  return <label>Music intensity · {value}%<input type="range" min="0" max="100" value={value} onChange={e=>set(+e.target.value)}/></label>
}
export function MusicSettings({port}:{port:number}){
  const base='http://127.0.0.1:'+port+'/music';
  const [data,set]=useState<Library>(),[msg,say]=useState(''),[busy,wait]=useState(false);
  const [search,filter]=useState(''),[group,choose]=useState('All'),[playing,listen]=useState('');
  const [batch,select]=useState<string[]>([]),[rights,confirmRights]=useState(false);
  const [form,fill]=useState(clean),[tempo,bpm]=useState(''),[file,path]=useState('');
  async function send(route='',body?:unknown){
    wait(true);say('');
    try{
      if(route==='/catalog-files'){
        const result=await api<{imported:number;skipped:string[]}>(base+route,body);
        say('Imported '+result.imported+'. '+(result.skipped.length?'Skipped '+result.skipped.join(', '):''));
        select([]);confirmRights(false);route='';body=undefined
      }
      if(route==='/train')say((await api<{message:string}>(base+route,body)).message);
      set(await api<Library>(base+(route==='/train'?'':route),route==='/train'?undefined:body));
      if(route==='/import'){fill(clean);path('');bpm('');say('Added to your allowed library. Keep the original file in place.')}
    }catch(e){
      say(String(e));
      if(route==='/settings')try{set(await api<Library>(base))}catch{set(undefined)}
    }finally{wait(false)}
  }
  useEffect(()=>{void send()},[base]);
  const o=data?.options;
  const entry=data?.catalog.find(x=>x.isrc===form.isrc);
  const change=(v:Partial<Options>)=>o&&set({...data!,options:{...o,...v}});
  const save=(v:Partial<Options>)=>{change(v);void send('/settings',{...o,...v})};
  const groups:Record<string,string>={driving:'Gaming',groove:'Lifestyle',epic:'Action',playful:'Comedy',tense:'Suspense',curious:'Education',warm:'Wholesome',calm:'Podcast',triumphant:'Sports',tender:'Emotional'};
  const belongs=(t:Track,k:string)=>k==='All'||(k==='Funk & phonk'?/funk|phonk/i.test(t.genre):groups[t.mood]===k);
  const rows=(data?.library??[]).filter(t=>belongs(t,group)&&[t.title,t.genre,t.mood,groups[t.mood]].join(' ').toLowerCase().includes(search.trim().toLowerCase())).sort((a,b)=>a.title.localeCompare(b.title));
  const active=data?.library.find(t=>t.id===playing);
  return <div className="sound-space"><section className="panel music-tools"><div className="sound-bar"><h3>Soundtrack library</h3><input type="search" aria-label="Search tracks" value={search} onChange={e=>filter(e.target.value)} placeholder="Search tracks or genres"/></div>
    {data&&o?<fieldset disabled={busy}>
      <div className="music-row"><label><input type="checkbox" checked={o.enabled} onChange={e=>save({enabled:e.target.checked})}/> Choose music automatically</label>
      <span>{data.library.filter(x=>x.allowed).length} allowed</span></div>
      <p>Only your approved files can be mixed. ClipForge can keep the original sound when a scene needs space.</p>
      <div onPointerUp={()=>save({})} onKeyUp={()=>save({})}><Level value={o.intensity} set={intensity=>change({intensity})}/></div>
      <div className="sound-filters">{['All','Funk & phonk',...Object.values(groups)].filter(k=>k==='All'||data.library.some(t=>belongs(t,k))).map(k=><button key={k} aria-pressed={group===k} onClick={()=>choose(k)}>{k}</button>)}</div>
      {active&&<div className="now-playing"><strong>{active.title}</strong><audio key={playing} autoPlay controls src={base+'/listen/'+playing} onError={()=>say('Cannot play this track. Check the file or import it again.')}/><button className="text-button" onClick={()=>listen('')}>Close</button></div>}
      {rows.length===0&&<p>{data.library.length?'No matching tracks.':'Add a licensed track to start your local library.'}</p>}
      {rows.map(t=><article key={t.id} className="sound-entry">
        <button className="preview-key" aria-label={'Preview '+t.title} aria-pressed={playing===t.id} onClick={()=>listen(playing===t.id?'':t.id)}>{playing===t.id?'■':'▶'}</button>
        <div><strong>{t.title}</strong><small>{groups[t.mood]} · {t.genre} · {t.mood} · {t.bpm||t.features.tempo||'Unknown'} BPM</small></div>
        <label><input type="checkbox" checked={t.allowed} aria-label={'Allow '+t.title} onChange={e=>void send('/allow',{id:t.id,allowed:e.target.checked})}/>Allowed</label>
      </article>)}
      <details><summary>Import several catalog tracks</summary>
        <p>Choose local files with their original catalog names. Exact matches receive their category, tempo and credits. Unrecognized names are skipped.</p>
        <button className="secondary-button" onClick={async()=>{try{const files=await open({multiple:true,filters:[{name:'Audio',extensions:['wav','mp3','m4a','flac','aiff','ogg']}]});if(files){select(files);confirmRights(false)}}catch(e){say(String(e))}}}>Choose files</button>
        {!!batch.length&&<><p>{batch.length} selected</p><label><input type="checkbox" checked={rights} onChange={e=>confirmRights(e.target.checked)}/>I verified these are the matching Kevin MacLeod CC BY 4.0 recordings.</label>
        <button disabled={!rights||batch.length>150} className="primary-button" onClick={()=>void send('/catalog-files',{files:batch,confirmed:rights})}>Analyze and add</button>{batch.length>150&&<p>Choose up to 150 files.</p>}</>}
      </details>
      <details><summary>Add a licensed track</summary>
        <p>Use a local file you may edit and share commercially. Catalog entries are suggestions. Confirm the exact track and terms at the source.</p>
        <label>Usage rights<select value={form.rights} onChange={e=>fill({...clean,rights:e.target.value})}>
          <option value="owned">My own audio</option><option value="licensed">Commercial license</option><option value="catalog">Kevin MacLeod · CC BY 4.0</option>
        </select></label>
        {form.rights==='catalog'?<>
          <label>Acquisition list<select value={form.isrc} onChange={e=>fill({...form,isrc:e.target.value,confirmed:false})}><option value="">Choose a track</option>
          {data.catalog.map(t=><option key={t.isrc} value={t.isrc}>{t.mood} · {t.title} · {t.bpm} BPM</option>)}</select></label>
          {entry&&<><p>{entry.credit}</p><button onClick={()=>void navigator.clipboard.writeText(entry.download).then(()=>say('Source link copied.')).catch(()=>say(entry.download))}>Copy source link</button></>}
        </>:<>
          {(['title','genre','license_note','credit'] as const).map(k=><label key={k}>{{title:'Track name',genre:'Genre',license_note:'License or permission',credit:'Credit to include with the post'}[k]}<input value={form[k]} onChange={e=>fill({...form,[k]:e.target.value})}/></label>)}
          <label>Mood<select value={form.mood} onChange={e=>fill({...form,mood:e.target.value})}>{data.moods.map(x=><option key={x}>{x}</option>)}</select></label>
          <label>BPM · optional<input type="number" value={tempo} placeholder="Estimate from audio" onChange={e=>bpm(e.target.value)}/></label>
        </>}
        <label>Occasion or audience · optional<input value={form.context} placeholder="e.g. Diwali" onChange={e=>fill({...form,context:e.target.value})}/></label>
        <label><input type="checkbox" checked={form.vocals} onChange={e=>fill({...form,vocals:e.target.checked})}/> Contains vocals</label>
        <div className="music-row"><button onClick={async()=>{try{const p=await open({multiple:false,filters:[{name:'Audio',extensions:['wav','mp3','m4a','flac','aiff','ogg']}]});if(p){path(p);fill({...form,confirmed:false})}}catch(e){say(String(e))}}}>Choose audio file</button>{file.split('/').pop()}</div>
        <label><input type="checkbox" checked={form.confirmed} onChange={e=>fill({...form,confirmed:e.target.checked})}/> I verified this file, its rights and the required credits.</label>
        <button className="primary-button" disabled={!form.confirmed||!file} onClick={()=>void send('/import',{...form,path:file,bpm:tempo?Number(tempo):null})}>Analyze and allow</button>
      </details>
      <details><summary>Advanced · genres and learning</summary>
        <label>Preferred genres, separated by commas<input defaultValue={o.genres.join(', ')} onBlur={e=>{const genres=e.target.value.split(',').map(x=>x.trim()).filter(Boolean);if(JSON.stringify(genres)!==JSON.stringify(o.genres))save({genres})}}/></label>
        <label><input type="checkbox" checked={o.learning} onChange={e=>save({learning:e.target.checked})}/> Learn from my music feedback on this Mac</label>
        <p>Checks every 20 decisions per group and category. Only improvements on separate sources are applied. Turning this off stops collection and uses the original rules.</p>
        <p>{data.feedback} decisions · {data.models} learned profiles</p>
        <div className="music-row"><button disabled={!o.learning} onClick={()=>void send('/train',{})}>Evaluate now</button>
        <button disabled={!data.models} onClick={()=>void send('/reset',{})}>Reset music profiles</button></div>
      </details>
    </fieldset>:!busy&&<button onClick={()=>void send()}>Reload music settings</button>}
    <p role="status">{busy?'Checking library…':msg}</p></section></div>
}

type MusicEdit={mode:string;track?:string|null;offset?:number;intensity?:number|null;context?:string};
export function ClipMusic({id,base,draft,update,preview}:{id:string;base:string;draft:{edit:{music?:MusicEdit}};update:(v:MusicEdit)=>void;preview:()=>void}){
  const [shown,show]=useState(false),[r,set]=useState<Result>(),[msg,say]=useState(''),[rating,rate]=useState('');
  const value=draft.edit.music??{mode:'inherit'};
  function change(v:Partial<MusicEdit>){update({...value,...v})}
  useEffect(()=>{
    if(!shown)return;
    let active=true;
    const t=setTimeout(()=>void api<Result>(base+'/music/suggest/'+id,draft).then(v=>{if(active){set(v);say('')}}).catch(e=>{if(active){set(undefined);say(String(e))}}),240);
    return ()=>{active=false;clearTimeout(t)}
  },[shown,base,id,draft]);
  async function log(action:string){
    try{say((await api<{message:string}>(base+'/music/feedback/'+id,{draft,action,rating:rating?+rating:null})).message);rate('')}catch(e){say(String(e))}
  }
  return <details className="music-tools" onToggle={e=>show(e.currentTarget.open)}><summary>Music · {value.mode==='inherit'?'Use settings':value.mode}</summary>
    <label>Soundtrack<select value={value.mode==='manual'?value.track??'':value.mode} onChange={e=>{const k=e.target.value;change(k.length===64?{mode:'manual',track:k}:{mode:k,track:null})}}>
      <option value="inherit">Use music settings</option><option value="auto">Choose automatically</option><option value="off">No music</option>
      {r?.library.map(t=><option key={t.id} value={t.id}>{t.title}</option>)}
    </select></label>
    {r&&<>
      <p>{r.scene.mood} · {r.scene.cue!=null?'Cue at '+r.scene.cue.toFixed(1)+'s':'No reliable cue'} · {r.model?'Personalized':'Baseline'}</p>
      {r.scene.inspiration&&<p>Trend · {r.scene.inspiration.style} from {r.scene.inspiration.source}</p>}
      <p>Recommended · {r.recommended.title} · {r.recommended.reason}</p>
      <p>Preview and export · {r.selected?.title||'Source audio'} · {r.reason}</p>
      {r.choices.length>0&&<details><summary>Alternatives · fit out of 100</summary>
        {r.choices.map(c=><div className="music-row" key={c.id}><button onClick={()=>change({mode:'manual',track:c.id})}>{c.title} · {c.confidence}</button><small>{c.reason}</small></div>)}</details>}
      <Level value={value.intensity??r.intensity} set={intensity=>change({intensity})}/>
      <label>Timing · {(value.offset??0).toFixed(2)} s<input type="range" min="-10" max="10" step=".05" value={value.offset??0} onChange={e=>change({offset:+e.target.value})}/></label>
      <label>Occasion or audience<input value={value.context??''} onChange={e=>change({context:e.target.value})}/></label>
      <div className="music-row"><button onClick={preview}>Render audio preview</button><button onClick={()=>update({mode:'inherit'})}>Reset mix</button></div>
      {r.learning?<details><summary>Rate music fit</summary>
        <label>Optional score<input type="number" min="1" max="10" placeholder="1–10" value={rating} onChange={e=>rate(e.target.value)}/></label>
        <div className="music-row">{['approve','reject',...(r.selected?['replace','level','timing']:['silence'])].map((a,i)=><button key={a} onClick={()=>void log(a)}>{['Good fit','Poor fit',r.selected?'Prefer replacement':'Prefer silence','Save volume','Save timing'][i]}</button>)}</div>
      </details>:<p>Enable local learning in Music to rate this mix.</p>}
    </>}<p role="status">{msg}</p></details>
}
