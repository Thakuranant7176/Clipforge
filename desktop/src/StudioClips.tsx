import {ClipRating,useCategories,CategoryForm} from './Preferences';
import GroupPost from './GroupPost';
import {open} from '@tauri-apps/plugin-dialog';
import ClipPlayer from './ClipPlayer';
import {Icon} from './StudioIcons';
import {useEffect,useRef,useState} from 'react';
import {invoke} from '@tauri-apps/api/core';
import ClipEditor from './ClipEditor';

type Clip={id:string;output_mode?:'short'|'highlights';category:string;note:string|null;rating:number|null;cleanup:boolean;group_id?:string;group_name?:string;state:string;output:string|null;source_exists:boolean;output_exists:boolean;original:{title:string;start:number;end:number;streamer?:string}};
type ExportJob={candidate_id:string;preview:boolean;state:string;progress:number;error?:string};
type Filter='ready'|'review'|'missing';
const exportable=['validated','ready for review','approved','exported'];

export default function StudioClips({port,compact=false,onLibrary,initial='ready'}:{port:number;compact?:boolean;initial?:Filter;onLibrary?:(group?:Filter)=>void}){
  const base=`http://127.0.0.1:${port}`;
  const [clips,setClips]=useState<Clip[]>([]),[jobs,setJobs]=useState<ExportJob[]>([]);
  const [filter,setFilter]=useState<Filter>(initial),[search,setSearch]=useState('');
  const [limit,setLimit]=useState(12);
  const [picks,setPicks]=useState<string[]>([]),[selecting,setSelecting]=useState(false),[posting,setPosting]=useState<string[]>([]);
  const categories=useCategories(base);
  const [category,setCategory]=useState(''),[adding,setAdding]=useState(false);
  const [connection,setConnection]=useState('');
  const [error,setError]=useState(''),[loaded,setLoaded]=useState(false),[busy,setBusy]=useState(''),[editor,setEditor]=useState<Clip|null>(null);
  const editorSection=useRef<HTMLElement>(null);
  useEffect(()=>{if(editor)editorSection.current?.scrollIntoView({behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'start'});},[editor?.id]);
  async function request(path:string,body?:unknown){
    const response=await fetch(base+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data=await response.json();
    if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Could not load clips. Please try again.');
    return data;
  }
  async function load(){
    const [items,queue]=await Promise.all([request('/quality/gallery'),request('/jobs')]);
    setClips(items);setJobs(queue);setLoaded(true);
  }
  useEffect(()=>{
    let cancelled=false,failures=0;
    let timer:ReturnType<typeof setTimeout>;
    async function poll(){
      try{
        const [items,queue]=await Promise.all([request('/quality/gallery'),request('/jobs')]);
        if(cancelled)return;
        failures=0;setClips(items);setJobs(queue);setLoaded(true);setConnection('');
      }catch{
        if(!cancelled&&++failures>2)setConnection('Reconnecting to your library. Saved clips are still on your Mac.');
      }finally{
        if(!cancelled)timer=setTimeout(poll,failures?2000:5000);
      }
    }
    void poll();
    return()=>{cancelled=true;clearTimeout(timer);};
  },[base]);
  useEffect(()=>setLimit(12),[filter,search,category]);
  const exporting=new Set(jobs.filter(j=>!j.preview&&['queued','running'].includes(j.state)).map(j=>j.candidate_id));
  const groups:Record<Filter,Clip[]>={
    ready:clips.filter(c=>c.output_exists),
    review:clips.filter(c=>!c.output&&!exporting.has(c.id)&&c.source_exists&&exportable.includes(c.state)),
    missing:clips.filter(c=>(!!c.output&&!c.output_exists)||(!c.output&&!c.source_exists)),
  };
  const selected=compact?groups.ready.slice(0,4):groups[filter].filter(c=>(!category||c.category===category)&&(c.category+' '+(c.group_name||'')+' '+c.original.title+' '+(c.original.streamer||'')).toLowerCase().includes(search.toLowerCase()));
  const [message,setMessage]=useState('');
  async function findMoved(){
    setError('');setMessage('');setBusy('relink');
    try{
      const folder=await open({directory:true,multiple:false,title:'Where did you move your clips?'});
      if(typeof folder!=='string')return;
      const result=await request('/quality/relink',{folder});
      await load();
      setMessage((result.linked?'Reconnected '+result.linked+' clip(s).':'No unique matches found.')+(result.ambiguous?' Select a smaller folder to resolve duplicate filenames.':''));
      if(result.linked){setSearch('');setFilter('ready');}
    }catch(e){setError(String(e));}finally{setBusy('');}
  }
  async function reveal(path:string){try{await invoke('open_in_finder',{path});}catch(e){setError(String(e));}}
  async function create(clip:Clip){setBusy(clip.id);setError('');try{const data=await request(`/editor/${clip.id}`);await request(`/editor/${clip.id}/finalize`,{...data.draft,preview:false});await load();}catch(e){setError(String(e));}finally{setBusy('');}}
  return <section className={compact?"studio-clips recent":"studio-clips"}>
    {compact&&<div className="section-toolbar">
      <h3>Recent clips</h3>
      <button className="text-button" onClick={()=>onLibrary?.('ready')}>View all <Icon name="arrow" size={16}/></button>
    </div>}
    {connection&&<p role="status">{connection}</p>}
    {error&&<p role="alert" className="notice-banner">{error}</p>}
    {!compact&&<div className="clip-filter-bar"><div className="source-tabs" role="group" aria-label="Filter clips">{([['ready','Ready'],['review','To review'],['missing','Missing files']] as const).map(([key,label])=><button key={key} aria-pressed={filter===key} className={filter===key?'selected':''} onClick={()=>setFilter(key)}>{label} <span>{loaded?groups[key].length:'…'}</span></button>)}</div><input type="search" aria-label="Search clips" placeholder="Search clips, creators, categories" value={search} onChange={e=>setSearch(e.target.value)}/></div>}
    {!compact&&<div className="library-categories">
      <div className="category-bar" role="group" aria-label="Categories">
        {['',...Object.keys(categories)].map(n=><button key={n} aria-pressed={n===category} onClick={()=>setCategory(n)}>{n||'All categories'}</button>)}
        <button aria-expanded={adding} onClick={()=>setAdding(!adding)}>+ New category</button>
      </div>
      {adding&&<CategoryForm base={base} saved={n=>{setAdding(false);setCategory(n);}}/>}
      {filter==='ready'&&<div className="button-row pick-clips"><label><input type="checkbox" checked={selecting} onChange={e=>{setSelecting(e.target.checked);setPicks([]);}}/>Select clips</label>{selecting&&<><button onClick={()=>setPicks(selected.map(c=>c.id))}>Select filtered clips</button><button disabled={!picks.length} onClick={()=>setPosting(picks)}>Post selected ({picks.length})</button></>}</div>}
    </div>}
    {!!posting.length&&<GroupPost base={base} clips={posting} close={()=>setPosting([])}/>}
    {message&&<p role="status">{message}</p>}
    {!compact&&filter==='missing'&&groups.missing.length>0&&<div className="button-row">
      <button className="secondary-button" disabled={!!busy} onClick={()=>void findMoved()}><Icon name="folder"/>{busy==='relink'?'Searching…':'Find moved clips'}</button>
      <span className="hint">Choose the new folder. ClipForge matches unique, unchanged filenames.</span>
    </div>}
    {compact&&!!groups.review.length&&<button className="text-button" onClick={()=>onLibrary?.('review')}>{groups.review.length} waiting for review <Icon name="arrow" size={16}/></button>}
    {compact&&!groups.ready.length&&!!groups.missing.length&&<button className="text-button" onClick={()=>onLibrary?.('missing')}>Find moved clips <Icon name="folder" size={16}/></button>}
    {!compact&&!!exporting.size&&<p role="status">{exporting.size} exporting · Follow progress in Activity</p>}
    {!loaded&&!connection&&<div className="finished-grid loading-clips" role="status" aria-label="Loading your clips">{[1,2,3,4].map(i=><div key={i}/>)}</div>}
    {loaded&&!selected.length&&(!compact||(!groups.review.length&&!groups.missing.length))&&<div className="calm-empty"><Icon name="clips" size={28}/><strong>{search||category?'No matching clips.':filter==='review'&&!compact?'All caught up.':filter==='missing'&&!compact?'No missing exports.':'Your finished clips will appear here.'}</strong><p>{search||category?'Try another category or search term.':filter==='ready'||compact?'Finished videos are saved by start date and creator in your clips folder.':filter==='review'?'Clips waiting for your review will appear in this view.':'Files moved outside ClipForge are listed here when their original path is unavailable.'}</p></div>}
    <div className="finished-grid">{selected.slice(0,limit).map(clip=>{
      const job=jobs.find(j=>j.candidate_id===clip.id&&!j.preview);
      const rendering=job&&['queued','running'].includes(job.state);
      return <article className="finished-card" data-output={clip.output_mode} key={clip.id}>
        {clip.output_exists&&clip.output?
          <ClipPlayer key={clip.output} path={clip.output} title={clip.original.title} duration={clip.original.end-clip.original.start}
            src={`${base}/editor/${clip.id}/final?v=${encodeURIComponent(clip.output.split('/').pop()||'')}`}/>:
          <div className="clip-placeholder"><Icon name={rendering?'activity':clip.source_exists?'clips':'folder'} size={28}/>
            <p>{rendering?'Creating your clip…':clip.output?'File moved or deleted':'Ready for review'}</p>
          </div>}
        <div className="finished-card-body">
          {selecting&&clip.output_exists&&<label><input type="checkbox" checked={picks.includes(clip.id)} onChange={e=>setPicks(old=>e.target.checked?[...old,clip.id]:old.filter(id=>id!==clip.id))}/>Select clip</label>}
          <h4 title={clip.original.title}>{clip.original.title}</h4>
          <p className="quiet-label">{clip.output_mode==='highlights'&&'Highlight · '}{clip.group_name&&clip.group_name+' · '}{clip.original.streamer||'Your video'}</p>
          {rendering&&<progress aria-label="Export progress" max={1} value={job.progress}/>}
          {job&&['failed','interrupted'].includes(job.state)&&<p role="alert">Export needs review. {job.error}</p>}
          {!clip.output_exists&&!clip.source_exists&&<p className="hint">Import the original video again to create new clips.</p>}
          <div className="button-row clip-actions">{clip.output_exists?<button title="Show in Finder" className="finder-link" onClick={()=>void reveal(clip.output!)}><Icon name="folder" size={16}/><span>Show in Finder</span></button>:clip.source_exists&&<button className="primary-button" disabled={busy===clip.id||!!rendering} onClick={()=>void create(clip)}>{rendering?'Creating…':'Create final clip'}</button>}{clip.source_exists&&<button className="secondary-button" onClick={()=>setEditor(clip)}><Icon name="edit" size={15}/>Edit</button>}
            {!compact&&clip.output_exists&&<button className="text-button post-clip" onClick={()=>setPosting([clip.id])}><Icon name="social" size={15}/>Post</button>}
          </div>
          {(clip.output_exists||clip.source_exists)&&<ClipRating key={'rating-'+(clip.output||clip.id)} clip={clip} base={base} categories={categories} reload={load}/>}
        </div>
      </article>;
    })}</div>
    {selected.length>limit&&<button className="secondary-button more-clips" onClick={()=>setLimit(n=>n+12)}>Show more clips</button>}
    {editor&&<section ref={editorSection} className="inline-editor panel" aria-label={`Editing ${editor.original.title}`}><div className="section-toolbar"><h3>{editor.original.title}</h3><button className="secondary-button" onClick={()=>setEditor(null)}>Close editor</button></div><ClipEditor key={editor.id} id={editor.id} base={base} onSaved={load}/></section>}
  </section>;
}
