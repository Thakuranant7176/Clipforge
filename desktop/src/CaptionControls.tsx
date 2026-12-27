import {useEffect,useMemo,useRef,useState,type PointerEvent,type RefObject} from 'react';
import {FrameCanvas} from './FrameCanvas';
import './CaptionControls.css';

export const captionStyles:Record<string,string>={
  clean:'Clean white',bold:'Bold outline',boxed:'Translucent box',podcast:'Podcast',
  highlight:'Active word',karaoke:'Karaoke sweep',pop:'Gentle pop',entrance:'Phrase fade',
};
type Options={
  style:string; x:number; y:number;
  enabled:boolean; font:string; size:number; color:string; highlight:string; stroke:number; shadow:number;
};
export const defaultCaptions:Options={
  style:'highlight',x:50,y:76,enabled:true,font:'Arial',size:64,
  color:'#FFFFFF',highlight:'#FFD84D',stroke:3,shadow:1,
};
type Word={start:number;end:number;text:string};
type Clip={
  draft:{edit:any;words:Word[];start:number;end:number};id:string;
  video:RefObject<HTMLVideoElement|null>;origin:number;position:number;
};
type Props={
  base:string; value:Options; resolution:string; commit:(value:Options)=>void; clip?:Clip;
};
const sample='Every moment tells a story.'.split(' ').map((text,i)=>({text,start:i*.7,end:(i+1)*.7}));
function previewWords(clip:Clip|undefined,wide:boolean){
  if(!clip)return sample;
  const {draft,origin,position}=clip;
  const words=draft.words.filter(w=>w.end+origin>draft.start&&w.start+origin<draft.end&&
    !draft.edit.cuts.some((c:Word)=>w.start+origin>=c.start&&w.end+origin<=c.end));
  const at=words.findIndex(w=>w.end+origin>position);
  if(!words.length)return sample;
  const start=at===-1?Math.max(0,words.length-4):at;
  const page=words.slice(start,start+(wide?8:4));
  const gap=page.findIndex((word,i)=>i>0&&word.start-page[i-1].end>.55);
  return gap<0?page:page.slice(0,gap);
}

export default function CaptionControls({base,value,resolution,commit,clip}:Props){
  const [tryStyle,tryIt]=useState<string|null>(null);
  const [run,replay]=useState(0);
  const [time,setTime]=useState(0);
  const [drag,move]=useState<{x:number;y:number}|null>(null);
  const [rendered,show]=useState('');
  const [rendering,setRendering]=useState(false);
  const [error,warn]=useState('');
  const bed=useRef<HTMLDivElement>(null);
  const lettering=useRef<HTMLDivElement>(null);
  const request=useRef<AbortController|null>(null);
  const [width,height]=resolution==='source'?[clip?.video.current?.videoWidth||16,clip?.video.current?.videoHeight||9]:resolution.split('x').map(Number);
  const wide=width>height;
  const words=useMemo(()=>previewWords(clip,wide),[clip?.draft,clip?.position,clip?.origin,wide]);
  const style=tryStyle??value.style;
  const selected=captionStyles[style];
  const origin=words[0].start;
  const duration=Math.max(.35,words[words.length-1].end-origin);
  const current=Math.max(0,words.reduce((last,w,i)=>w.start-origin<=time?i:last,0));
  const animated=['highlight','karaoke','pop','entrance'].includes(style);
  const point=drag??value;
  const size=value.size*(style==='podcast' ? .91 : 1)/(wide?13.2:19.2);
  const clean=style==='clean'||style==='podcast';
  const label=words===sample?'Sample text':"Clip transcript";
  const settings=JSON.stringify(value);
  // Keep the complete line inside the frame, just as the ASS safe area does.
  useEffect(()=>{
    const container=bed.current, line=lettering.current;
    if(!line||!container)return;
    const observer=new ResizeObserver(()=>{
      const {clientWidth:w,clientHeight:h}=container;
      line.style.setProperty('--pad-x',Math.min(w/2,w*.05+line.offsetWidth/2)+'px');
      line.style.setProperty('--pad-y',Math.min(h/2,h*.05+line.offsetHeight/2)+'px');
    });
    observer.observe(line);observer.observe(container);
    return ()=>observer.disconnect();
  },[rendered,style,run,value.enabled]);
  useEffect(()=>{
    request.current?.abort();
    show('');warn('');setRendering(false);
    return ()=>request.current?.abort();
  },[settings,resolution,clip?.draft,clip?.position]);
  useEffect(()=>()=>{if(rendered)URL.revokeObjectURL(rendered);},[rendered]);
  useEffect(()=>{
    setTime(0);
    if(!animated||!value.enabled||rendered||window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;
    const start=performance.now();
    const tick=window.setInterval(()=>{
      const elapsed=(performance.now()-start)/1000;
      if(elapsed>duration){window.clearInterval(tick);return;}
      setTime(elapsed);
    },40);
    return ()=>window.clearInterval(tick);
  },[run,style,origin,duration,animated,rendered,value.enabled]);
  function change(patch:Partial<Options>){commit({...value,...patch});}
  function audition(name:string){show('');tryIt(name);replay(n=>n+1);}
  async function check(){
    clip?.video.current?.pause();
    const ctrl=new AbortController();
    request.current=ctrl;
    warn('');setRendering(true);show('');
    try{
      const response=await fetch(base+(clip?'/editor/'+clip.id+'/caption-preview':'/editor/caption-sample'),{
        method:'POST',headers:{'Content-Type':'application/json'},signal:ctrl.signal,
        body:JSON.stringify(clip?{...clip.draft,position:clip.position}:{captions:value,resolution}),
      });
      if(!response.ok){
        const {detail}=await response.json();
        throw Error(typeof detail==='string'?detail:'Check the clip range, captions and framing.');
      }
      const blob=await response.blob();
      if(!ctrl.signal.aborted)show(URL.createObjectURL(blob));
    }catch(e){if(!ctrl.signal.aborted)warn(e instanceof Error?e.message:'Preview unavailable.');}
    finally{if(!ctrl.signal.aborted)setRendering(false);}
  }
  function pointer(e:PointerEvent<HTMLDivElement>){
    const rect=e.currentTarget.getBoundingClientRect();
    return {
      x:Math.max(10,Math.min(90,Math.round(100*(e.clientX-rect.left)/rect.width))),
      y:Math.max(10,Math.min(85,Math.round(100*(e.clientY-rect.top)/rect.height))),
    };
  }
  const shade=clean?Math.min(value.stroke,.6):value.stroke+(style==='bold'?1:0);
  return <div className="caption-settings">
    <div className="caption-controls">
      <div className="caption-title"><strong>Captions</strong>
        {clip&&<label><input type="checkbox" checked={value.enabled} onChange={e=>change({enabled:e.target.checked})}/>Show captions</label>}
      </div>
      <fieldset disabled={!value.enabled} className="caption-controls-body">
        <legend className="visually-hidden">Caption style and position</legend>
        <div className="caption-styles" role="group" aria-label="Caption style">
          {Object.entries(captionStyles).map(([name,title])=>
            <button type="button" key={name} className="caption-choice" aria-pressed={value.style===name}
              onPointerEnter={e=>{if(e.pointerType!=='touch')audition(name);}} onPointerLeave={()=>tryIt(null)}
              onFocus={()=>audition(name)} onBlur={()=>tryIt(null)} onClick={()=>{change({style:name});audition(name);}}>
              {title}
            </button>)}
        </div>
        <div className="caption-position">
          {(['x','y'] as const).map(k=>
            <label key={k}>{k==='x'?'Horizontal':'Vertical'} · {point[k]}%
              <input type="range" min={10} max={k==='x'?90:85} value={point[k]} onChange={e=>change({[k]:e.target.valueAsNumber})}/>
            </label>)}
        </div>
        <div className="button-row">
          <button type="button" className="text-button" onClick={()=>change({x:50,y:76})}>Reset position</button>
          <button type="button" className="secondary-button" disabled={rendering||!!clip&&words===sample} onClick={()=>void check()}>
            {rendering?'Rendering…':'Render 4 s preview'}
          </button>
        </div>
        {clip&&<details><summary>Typeface and details</summary><div className="quality-review-fields">
          <label>Font<select value={value.font} onChange={e=>change({font:e.target.value})}>
            {['Arial','DM Sans','Helvetica','Times New Roman'].map(name=><option key={name}>{name}</option>)}
          </select></label>
          {([['size','Size',24,120,1],['stroke','Outline',0,8,.5],['shadow','Shadow',0,6,.5]] as const).map(([k,name,min,max,step])=>
            <label key={k}>{name} · {value[k]}<input type="range" min={min} max={max} step={step} value={value[k]} onChange={e=>change({[k]:e.target.valueAsNumber})}/></label>)}
          {(['color','highlight'] as const).map(k=><label key={k}>{k==='color'?'Text':'Highlight'}<input type="color" value={value[k]} onChange={e=>change({[k]:e.target.value})}/></label>)}
        </div></details>}
      </fieldset>
      {error&&<p role="alert">{error}</p>}
    </div>
    <div className="caption-stage-wrap">
      <div ref={bed} className="caption-stage" style={{aspectRatio:width+'/'+height,maxWidth:Math.min(410,324*width/height)}}
        onPointerDown={e=>{if(!value.enabled||rendered||e.button!==0)return;e.currentTarget.setPointerCapture(e.pointerId);move(pointer(e));}}
        onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))move(pointer(e));}}
        onPointerUp={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId)&&!rendered){move(null);change(pointer(e));}}}
        onPointerCancel={()=>move(null)}>
        {clip&&<FrameCanvas base={base} id={clip.id} edit={clip.draft.edit} video={clip.video} position={clip.position}/>}
        {rendered?<video className="caption-exact" src={rendered} controls muted playsInline autoPlay/>:value.enabled&&<>
          <div className="caption-guides"/>
          <div ref={lettering} key={style+run} className={'caption-demo style-'+style} style={{
            left:'clamp(var(--pad-x,5%),'+point.x+'%,calc(100% - var(--pad-x,5%)))',top:'clamp(var(--pad-y,5%),'+point.y+'%,calc(100% - var(--pad-y,5%)))',fontFamily:value.font,fontWeight:clean?400:700,
            fontSize:size+'cqh',color:value.color,WebkitTextStroke:shade/Math.max(1,value.size)+'em #111',
            textShadow:'0 '+(value.shadow/value.size)+'em .08em #000b',
          }}>
            {words.map((word,i)=>{
              const lit=(style==='highlight'&&current===i)||(style==='karaoke'&&current>=i);
              if(style==='pop'&&current!==i)return null;
              return <span key={i} style={{color:lit?value.highlight:undefined}}>{i>0&&style!=='pop'?' ':''}{word.text}</span>;
            })}
          </div>
        </>}
      </div>
      <p className="hint">{!value.enabled?'Captions off':rendered?'Rendered · '+label:label+' · '+selected+' · Approximate'}</p>
      {rendered?<button type="button" className="text-button" onClick={()=>show('')}>Back to positioning</button>:
        value.enabled&&<p className="hint">Drag to position. Render to check actual spacing and timing.</p>}
    </div>
  </div>;
}
