import {useEffect,useState} from 'react';
import {invoke} from '@tauri-apps/api/core';
export default function ProcessingQueue({port}:{port:number}){
 const [jobs,setJobs]=useState<any[]>([]),[error,setError]=useState('');const base=`http://127.0.0.1:${port}`;
 async function load(){try{const r=await fetch(base+'/jobs');if(!r.ok)throw Error('Queue unavailable');setJobs(await r.json());setError('');}catch(e){setError(String(e));}}
 useEffect(()=>{void load();const t=setInterval(()=>void load(),1500);return()=>clearInterval(t);},[base]);
 async function act(id:string,action:string){try{const r=await fetch(`${base}/jobs/${id}/${action}`,{method:'POST'});if(!r.ok)throw Error(JSON.stringify(await r.json()));await load();}catch(e){setError(String(e));}}
 return <section className="panel"><h3>Exports and background jobs</h3><p role="alert">{error}</p>{jobs.length===0&&<p>No render jobs yet. Open a highlight in Clip Editor to preview or export it.</p>}{jobs.map(j=><article className="live-session" key={j.id}><strong>{j.kind==='render'?(j.preview?'Preview':'Export'):j.kind} · {j.state==='running'&&j.kind==='render'?'rendering':j.state==='complete'?'completed':j.state}</strong><progress max={1} value={j.progress}/><p>{Math.round(j.progress*100)}% · {new Date(j.created*1000).toLocaleString()}</p>{j.error&&<p role="alert">{j.error}</p>}{['queued','running'].includes(j.state)&&<button onClick={()=>void act(j.id,'cancel')}>Cancel</button>}{['failed','cancelled','interrupted'].includes(j.state)&&<button onClick={()=>void act(j.id,'retry')}>Retry</button>}{!!j.result?.uploaded&&<p>Uploaded · See Social for details</p>}{j.result?.path&&<button onClick={()=>void invoke('open_in_finder',{path:j.result.path}).catch(e=>setError(String(e)))}>Show file</button>}</article>)}</section>;
}
