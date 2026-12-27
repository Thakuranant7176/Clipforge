import {useEffect, useRef, useState} from 'react';
import {api} from './Preferences';

type Preview={id:string;title:string;description:string;hashtags:string;choices:string[];manual:boolean;
  signals:{tag:string;provider:string;region:string;checked:number}[]};
type Group = {id:string;name:string;archived:number};

export default function GroupPost({base,clips,close}:{base:string;clips:string[];close:()=>void}){
  const ref=useRef<HTMLDialogElement>(null);
  const [groups,setGroups]=useState<Group[]|null>(null);
  const [group,setGroup]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);

  useEffect(()=>{
    ref.current?.showModal();
    void api<Group[]>(base+'/social/groups')
      .then(items=>setGroups(items.filter(item=>!item.archived)))
      .catch(e=>setError(String(e)));
  },[base]);

  const [preview,show]=useState<Preview[]>();
  const [titles,edit]=useState<Record<string,string>>({});
  const [refresh,setRefresh]=useState<string[]>([]);
  const [pending,setPending]=useState(false);
  const key=JSON.stringify(clips);
  useEffect(()=>{
    setError('');show(undefined);edit({});setRefresh([]);
  },[group,base,key]);
  useEffect(()=>{
    if(!group)return;
    let active=true;setPending(true);
    void api<Preview[]>(base+'/social/preview-group',{clips:JSON.parse(key),group,refresh})
      .then(rows=>{if(active)show(rows);}).catch(e=>{if(active)setError(String(e));}).finally(()=>{if(active)setPending(false);});
    return ()=>{active=false;};
  },[group,base,key,refresh]);
  async function submit(){
    setBusy(true);
    try {
      await api(base+'/social/prepare-group',{clips,group,titles,refresh});
      close();
    } catch(e) {setError(String(e));}
    finally {setBusy(false);}
  }

  return <dialog ref={ref} className="group-post" aria-labelledby="post-title"
      onCancel={e=>{if(busy)e.preventDefault();else close();}}>
    <h3 id="post-title">Post {clips.length} {clips.length===1?'clip':'clips'}</h3>
    {groups?.length===0?<p>Create a group in Social to prepare uploads.</p>:<>
      <label>Content group
        <select value={group} onChange={e=>setGroup(e.target.value)} disabled={busy||!groups}>
          <option value="">{groups||error?'Choose a group':'Loading groups…'}</option>
          {groups?.map(g=><option key={g.id} value={g.id}>{g.name}</option>)}
        </select>
      </label>
      {group&&<details>
        <summary>Review titles and tags</summary>
        {!preview&&!error&&<p>Preparing suggestions…</p>}
        {preview?.map((row,i)=><section key={row.id}>
          <label>Clip {i+1}{row.manual&&!refresh.includes(row.id)?' · Saved copy':''}
            <input type="text" disabled={busy} maxLength={180} value={titles[row.id]??row.title}
              onChange={e=>edit({...titles,[row.id]:e.target.value})}/>
          </label>
          {Array.from(new Set([row.title,...row.choices])).filter(t=>t!==(titles[row.id]??row.title)).map(t=>
            <button key={t} disabled={busy} className="text-button" onClick={()=>edit({...titles,[row.id]:t})}>{t}</button>)}
          {row.manual&&<button className="text-button" disabled={busy||pending} onClick={()=>{
            edit(old=>{const next={...old};delete next[row.id];return next;});
            setRefresh(old=>old.includes(row.id)?old.filter(k=>k!==row.id):[...old,row.id]);
          }}>{refresh.includes(row.id)?'Restore saved copy':'Suggest fresh copy for this post'}</button>}
          <p>{row.description}</p>
          <p>{row.hashtags}</p>
          {row.signals.filter(h=>row.hashtags.toLowerCase().split(/\s+/).includes(('#'+h.tag.replace(/^#/,'')).toLowerCase())).map(h=>
            <small key={h.tag+h.provider}>{h.tag} · {h.provider} {h.region} · {new Date(h.checked*1000).toLocaleString()}<br/></small>)}
        </section>)}
      </details>}
      <p>ClipForge opens the group’s upload pages. Choose your files and review them in the browser before publishing.</p>
    </>}
    {error&&<p role="alert">{error}</p>}
    <div className="button-row">
      <button className="secondary-button" disabled={busy} onClick={close}>Cancel</button>
      <button className="primary-button" disabled={busy||pending||!group||Object.values(titles).some(t=>!t.trim())} onClick={()=>void submit()}>{busy?'Preparing…':'Prepare uploads'}</button>
    </div>
  </dialog>;
}
