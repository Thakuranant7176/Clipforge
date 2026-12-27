import CaptionControls,{defaultCaptions} from './CaptionControls';
import {useState,useEffect} from 'react';

export const contentNames:Record<string,string>={
 auto:'Auto detect',gaming:'Gaming',podcast:'Podcast or interview',standup:'Stand-up or panel show',
 education:'Tutorial, class or presentation',speech:'Speech',movie:'Movie or scene',
 sports:'Sports',music:'Music or live performance',vlog:'Vlog or behind the scenes',
 entertainment:'Entertainment',reaction:'Reaction',talking_head:'Talking head',general:'General'
};
const options:Record<string,Record<string,string>>={
 export_preset:{Fast:'Fast · 720p',Balanced:'Balanced', 'High Quality':'High Quality'},
 shape:{vertical:'Vertical · 9:16',landscape:'Landscape · 16:9',square:'Square · 1:1'},
};
export default function QualityControl({port,advanced=false}:{port:number;advanced?:boolean}){
 const [config,update]=useState<Record<string,any>>({});
 const [error,setError]=useState(''),[note,setNote]=useState(''),[saving,setSaving]=useState(false);
 const base='http://127.0.0.1:'+port+'/quality/settings';
 useEffect(()=>{
   let stopped=false;
   fetch(base).then(r=>r.json()).then(d=>{if(!stopped&&d.config)update(d.config);})
     .catch(()=>{if(!stopped)setError('Preferences unavailable. Reopen settings once the engine is ready.');});
   return()=>{stopped=true;};
 },[base]);
 function change(k:string,v:unknown){update(c=>({...c,[k]:v}));setNote('');}
 async function save(){
   setSaving(true);setError('');
   try{
    const res=await fetch(base,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({scope:'global',config})});
    const data=await res.json();
    if(!res.ok)throw Error(data.detail?.[0]?.msg||'Check the selected values.');
    update(data);setNote('Preferences saved.');
   }catch(e){setError(String(e));}finally{setSaving(false);}
 }
 const select=(key:string,label:string)=><label>{label}<select value={config[key]} onChange={e=>change(key,e.target.value)}>
   {Object.entries(options[key]).map(([value,text])=><option key={value} value={value}>{text}</option>)}
 </select></label>;
 const slider=(key:string,label:string,min:number,max:number)=><label>{label} · {config[key]}<input type="range" min={min} max={max} value={config[key]} onChange={e=>change(key,Number(e.target.value))}/></label>;
 return <section className="panel clip-preferences">
  <h3>{advanced?'Highlight selection':'Export defaults'}</h3>
  {config.shape&&<>
    <div className="option-grid">
     {advanced?<>{slider('minimum_score','Selection threshold',0,100)}{slider('minimum_context','Required context',0,100)}{slider('clips_per_hour','Clips per hour',1,60)}
       {slider('story_weight','Category ranking',0,10)}
       <label>Second boundary check<input type="checkbox" checked={config.second_pass} onChange={e=>change('second_pass',e.target.checked)}/></label></>:
       <>{select('shape','Format')}{select('export_preset','Quality')}
       <label>After analysis<select value={config.manual_review?'review':'automatic'} onChange={e=>change('manual_review',e.target.value==='review')}>
       <option value="automatic">Export automatically</option><option value="review">Review before export</option></select></label></>}
    </div>
    {advanced&&<p>Category ranking adjusts recorded Shorts by up to {config.story_weight} points for the opening, turning point, ending and pacing. Set it to 0 to use the original selector. Live streams and long Highlights stay unchanged.</p>}
    {!advanced&&<CaptionControls base={'http://127.0.0.1:'+port}
      resolution={config.shape==='landscape'?'1920x1080':config.shape==='square'?'1080x1080':'1080x1920'}
      value={{...defaultCaptions,style:config.caption_style,x:config.caption_x,y:Math.min(85,config.caption_y)}}
      commit={value=>{update(c=>({...c,caption_style:value.style,caption_x:value.x,caption_y:value.y}));setNote('');}}/>}
    <div className="button-row"><button className="primary-button" disabled={saving} onClick={()=>void save()}>{saving?'Saving…':'Save preferences'}</button>
    {note&&<span role="status">{note}</span>}</div>
  </>}
  {error&&<p role="alert">{error}</p>}
 </section>;
}
