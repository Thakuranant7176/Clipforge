import {useEffect,useState} from 'react';
import {api} from './Preferences';
import {Icon} from './StudioIcons';
import './Music.css';

type Config={auto:boolean;apply:boolean;pin:string};
type Entry={id:string;source:string;url:string;title:string;published:number;sound:string;rank:number|null;views:string|null;style:string|null;idea:string};
type Feed={source:string;updated:number|null;count:number;error:string};
type Result={items:Entry[];feeds:Feed[];config:Config;configured:boolean;busy:boolean};
const stamp=(t:number)=>new Date(t*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
function entryDate(row:Entry){
  return new Date(row.published*1000).toLocaleDateString(undefined,{month:'short',...(row.source.includes('Buffer')?{year:'numeric'}:{day:'numeric'}),timeZone:'UTC'});
}
export default function Creative({port}:{port:number}){
  const base='http://127.0.0.1:'+port;
  const [d,set]=useState<Result>(),[busy,wait]=useState(false),[error,fail]=useState(''),[note,say]=useState('');
  const [platform,choose]=useState('All'),[filter,find]=useState(''),[query,enter]=useState(''),[limit,more]=useState(12);
  async function load(path='',body?:unknown){
    wait(true);fail('');say('');
    try{
      if(path==='/key'){await api(base+'/research/key',{});path='';body=undefined}
      const next=await api<Result>(base+'/creative'+path,body);
      set(next);
      if(path==='/search'){choose('Search results');find('');more(12)}
      if(path==='/refresh')say('Showing recent results. Each source is checked at most once a minute.');
    }catch(e){fail(String(e))}finally{wait(false)}
  }
  useEffect(()=>{void load()},[base]);
  useEffect(()=>{
    if(!d||busy||(!d.config.auto&&!d.busy))return;
    const t=setInterval(()=>void api<Result>(base+'/creative').then(set).catch(()=>fail('Could not refresh the view.')),d.busy?2500:30000);
    return ()=>clearInterval(t)
  },[d?.config.auto,d?.busy,busy,base]);
  function save(change:Partial<Config>){if(d)void load('/settings',{...d.config,...change})}
  const rows=(d?.items??[]).filter(r=>{
    if(platform==='Search results'&&r.source!=='YouTube search')return false;
    if(platform==='Edit ideas'&&!r.style)return false;
    if(platform==='Instagram'&&!r.source.startsWith('Instagram'))return false;
    if(platform==='YouTube'&&!r.source.startsWith('YouTube'))return false;
    return [r.source,r.title,r.sound,r.style,r.idea].join(' ').toLowerCase().includes(filter.trim().toLowerCase())
  }).sort((a,b)=>Number(b.id===d?.config.pin)-Number(a.id===d?.config.pin)||Number(!!b.style)-Number(!!a.style)||b.published-a.published);
  return <div className="sound-space">
    <section className="panel">
      <div className="sound-bar"><div><h3>Creative research</h3><p>Discover edit ideas, music and themes for short clips.</p></div>
      <button className="primary-button" disabled={busy||d?.busy} onClick={()=>void load('/refresh',{})}><Icon name="search"/>{busy||d?.busy?'Checking…':'Refresh trends'}</button></div>
      {d&&<>
        <div className="sound-switches">
          <label><input type="checkbox" checked={d.config.auto} disabled={busy} onChange={e=>save({auto:e.target.checked})}/> Refresh every six hours</label>
          <label><input type="checkbox" checked={d.config.apply} disabled={busy} onChange={e=>save({apply:e.target.checked})}/> Apply matching ideas to new shorts</label>
        </div>
        <p>ClipForge matches local scene analysis to caption styles and music cues. Only allowed audio from Music can play. Manual edits and silence take priority.</p>
        <details className="feed-info"><summary>Sources and freshness</summary>
          <p>YouTube’s public Shorts feed, the worldwide Kworb YouTube music chart and Reels roundups from Buffer and Later. Dates refer to the video, chart or roundup. Only numbered entries have chart ranks. Ideas are local suggestions inferred from text.</p>
          <p>Automatic checks use public pages. No clip text or account data is sent. Cached results expire after 48 hours.</p>
          {d.feeds.map(f=><p key={f.source}><strong>{f.source}</strong> · {f.count} references · {f.updated?stamp(f.updated):'No successful check yet'} {f.error}</p>)}
        </details>
        {d.feeds.some(f=>f.error)&&<p role="alert">Some sources could not refresh. See Sources and freshness.</p>}
        <details className="feed-info"><summary>Search YouTube by keyword</summary>
        {d.configured?<form onSubmit={e=>{e.preventDefault();void load('/search',{query})}}>
          <p>Only this phrase is sent to YouTube. Searches short videos from the past four weeks, sorted by views. Uses API quota.</p>
          <div className="sound-bar"><input aria-label="Public YouTube query" placeholder="e.g. gaming phonk edits" maxLength={72} value={query} onChange={e=>enter(e.target.value)}/><button className="secondary-button" disabled={!query.trim()||busy}>Search YouTube</button></div>
        </form>:<><p>Optional. Use a YouTube Data API v3 key restricted to that API. The existing Social research key is shared and stored in Keychain.</p><button className="secondary-button" disabled={busy} onClick={()=>void load('/key')}>Add research key</button></>}
        </details>
      </>}
      {error&&<p role="alert">{error}</p>}{note&&<p role="status">{note}</p>}
    </section>
    {d&&<section className="panel">
      <div className="sound-bar"><h3>References · {rows.length}</h3><input aria-label="Filter trends" type="search" placeholder="Search references" value={filter} onChange={e=>{find(e.target.value);more(12)}}/></div>
      <div className="sound-filters">{['All','Edit ideas','Instagram','YouTube',...(d.feeds.some(x=>x.source==='YouTube search')?['Search results']:[])].map(k=><button key={k} aria-pressed={platform===k} onClick={()=>{choose(k);more(12)}}>{k}</button>)}</div>
      {d.config.pin&&<div className="sound-bar"><p>Preferred for matching scenes · {d.items.find(r=>r.id===d.config.pin)?.title}</p><button className="text-button" onClick={()=>save({pin:''})}>Clear preference</button></div>}
      {!rows.length&&<p>{d.items.length?'No matching references.':'Refresh trends to check the public feeds.'}</p>}
      {rows.slice(0,limit).map(r=><article key={r.id} className="sound-entry">
        <div><small>{r.source} · {entryDate(r)}{r.rank?' · #'+r.rank:''}{r.views?' · '+Number(r.views).toLocaleString()+' views':''}</small>
        <strong>{r.title}</strong>{!r.style&&<small>Reference only</small>}{r.sound&&<p>Sound · {r.sound}</p>}
        {r.style&&<p><b>{r.style}</b> · {r.idea}</p>}</div>
        <div className="sound-actions">{r.style&&<button className="secondary-button" aria-pressed={d.config.pin===r.id} disabled={busy} onClick={()=>save({pin:d.config.pin===r.id?'':r.id})}>{d.config.pin===r.id?'Preferred':'Prefer idea'}</button>}
        <button className="text-button" onClick={()=>void navigator.clipboard.writeText(r.url).then(()=>say('Link copied.')).catch(()=>fail(r.url))}>Copy link</button></div>
      </article>)}
      {rows.length>limit&&<button className="secondary-button" onClick={()=>more(limit+12)}>Show more</button>}
    </section>}
  </div>
}
