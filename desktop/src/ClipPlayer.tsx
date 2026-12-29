import {useEffect,useRef,useState} from 'react';
import {invoke} from '@tauri-apps/api/core';
import {Icon} from './StudioIcons';

const posters=new Map<string,Promise<string>>();
export function getPoster(path:string){
  const cached=posters.get(path);
  if(cached)return cached;
  const frame=invoke<string>('extract_frame',{videoPath:path,timestamp:1.5});
  if(posters.size>=36)posters.delete(posters.keys().next().value!);
  posters.set(path,frame);
  frame.catch(()=>posters.delete(path));
  return frame;
}

export default function ClipPlayer({path,src,title,duration}:{path:string;src:string;title:string;duration:number}){
  const video=useRef<HTMLVideoElement>(null);
  const [poster,setPoster]=useState('');
  const [started,setStarted]=useState(false);
  const [failed,setFailed]=useState(false);
  const [length,setLength]=useState(Math.round(duration));
  useEffect(()=>{
    let cancelled=false;
    const observer=new IntersectionObserver(entries=>{
      if(!entries.some(entry=>entry.isIntersecting))return;
      observer.disconnect();
      void getPoster(path).then(frame=>{if(!cancelled)setPoster(frame);}).catch(()=>{});
    },{rootMargin:'150px'});
    observer.observe(video.current!);
    return ()=>{cancelled=true;observer.disconnect();};
  },[path]);
  return <div className="clip-player">
    {poster&&<img className="ambient-frame" src={poster} alt="" aria-hidden="true"/>}
    <video ref={video} controls={started} playsInline preload="metadata" poster={poster||undefined}
      src={src} aria-label={title} onLoadedMetadata={e=>{
        if(Number.isFinite(e.currentTarget.duration))setLength(Math.round(e.currentTarget.duration));
      }} onError={()=>setFailed(true)} onPlay={e=>{
        const current=e.currentTarget;
        document.querySelectorAll('video').forEach(other=>{if(other!==current)other.pause();});
        setStarted(true);
      }} onEnded={()=>setStarted(false)}/>
    {failed?<span className="play-error">Preview unavailable. Open in Finder.</span>:!started&&
      <button className="play-overlay" aria-label={'Play '+title} onClick={()=>{
        void video.current?.play().catch(()=>setStarted(true));
      }}>
        <span className="play-icon"><Icon name="play" size={18}/></span>
        <span className="duration">{Math.floor(length/60)}:{String(length%60).padStart(2,'0')}</span>
      </button>}
  </div>;
}
