"""Measured multimodal evidence, not emotion or universal game-event classification."""
import json,hashlib,subprocess
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
import live_capture as live
VERSION='features-1'

def chat_features(path,offset=0,delay=2):
 p=Path(path).expanduser()
 if not p.is_absolute() or not p.is_file():raise ValueError('Choose an existing timestamped chat JSONL file')
 if p.stat().st_size>20*1024**2:raise ValueError('Chat import exceeds 20 MB; split it before importing')
 buckets=defaultdict(lambda:{'messages':0,'reactions':0,'seen':set(),'authors':set(),'author_counts':Counter()})
 for line in p.read_text().splitlines():
  if not line.strip():continue
  item=json.loads(line);when=float(item['time'])+offset-delay
  if not np.isfinite(when):raise ValueError('Chat timestamp must be finite')
  if when<0:continue
  text=str(item.get('text',''))[:500].strip().lower()
  if not text:continue
  author=hashlib.sha256(str(item.get('author','anonymous')).encode()).hexdigest()[:12]
  bucket=buckets[int(when//10)*10];signature=(author,text)
  if signature in bucket['seen']:continue
  if bucket['author_counts'][author]>=5:continue
  bucket['seen'].add(signature);bucket['author_counts'][author]+=1;bucket['authors'].add(author);bucket['messages']+=1
  if any(word in text.split() for word in ('lol','lmao','pog','pogchamp','wow','gg','omegalul','kekw','😂','🤣')):bucket['reactions']+=1
 return [{'time':t,'messages':v['messages'],'reaction_messages':v['reactions'],'unique_senders':len(v['authors'])} for t,v in sorted(buckets.items())]

def extract(path,q,regions=None):
 result={'version':VERSION,'loudest_seconds':[],'largest_visual_changes':[],'audio':[],'visual':[],'facecam_motion':[], 'unavailable':['semantic_game_events','facial_emotions','laughter_classifier']}
 audio=subprocess.run([live.FFMPEG,'-v','error','-i',str(path),'-vn','-ac','1','-ar','4000','-f','f32le','pipe:1'],capture_output=True,timeout=120)
 peaks=[]
 if audio.returncode==0 and audio.stdout:
  samples=np.frombuffer(audio.stdout,dtype='<f4')
  bins=[samples[i:i+4000] for i in range(0,len(samples),4000)]
  rms=[float(np.sqrt(np.mean(a*a))) for a in bins if len(a)]
  median=float(np.median(rms));base=20*np.log10(max(median,1e-7))
  for t,(value,chunk) in enumerate(zip(rms,bins)):
   db=float(20*np.log10(max(value,1e-7)));zcr=float(np.mean(np.diff(np.signbit(chunk)))) if len(chunk)>1 else 0
   result['audio'].append({'time':t,'rms':round(value,5),'dbfs':round(db,2),'above_baseline_db':round(db-base,2),'zero_crossing_rate':round(zcr,4),'silent':db<q.silence_db})
   if db-base>=q.audio_spike_db and db>q.silence_db:peaks.append(t)
  loud=sorted(range(len(rms)),key=lambda i:rms[i],reverse=True)[:12]
  result['loudest_seconds']=[{'time':i,'rms':round(rms[i],5)} for i in loud]
 else:result['unavailable'].append('audio')
 # Decode tiny frames; spend comparison work densely around measured audio changes.
 width,height=160,90
 video=subprocess.run([live.FFMPEG,'-v','error','-i',str(path),'-an','-vf',f'fps=2,scale={width}:{height}','-pix_fmt','gray','-f','rawvideo','pipe:1'],capture_output=True,timeout=180)
 if video.returncode==0 and video.stdout:
  frames=np.frombuffer(video.stdout,dtype=np.uint8)
  if len(frames)%(width*height):raise ValueError('Incomplete visual feature frames; source preserved')
  frames=frames.reshape(-1,height,width);chosen=[]
  for i in range(len(frames)):
   t=i/2
   if i%(q.frame_interval*2)==0 or any(abs(t-p)<=1 for p in peaks):chosen.append(i)
  for a,b in zip(chosen,chosen[1:]):
   change=np.abs(frames[b].astype(np.float32)-frames[a].astype(np.float32))
   result['visual'].append({'time':b/2,'mean_pixel_change':round(float(change.mean()),2),'sample_gap':(b-a)/2})
   if regions:
    r=regions['facecam'];x,y=int(r['x']*width),int(r['y']*height);w,h=max(1,int(r['width']*width)),max(1,int(r['height']*height))
    roi=change[y:y+h,x:x+w]
    if roi.size:result['facecam_motion'].append({'time':b/2,'mean_pixel_change':round(float(roi.mean()),2)})
  result['largest_visual_changes']=sorted(result['visual'],key=lambda r:r['mean_pixel_change'],reverse=True)[:12]
 else:result['unavailable'].append('visual')
 return result

def shortlist_evidence(words,cues,q):
 signals=[]
 if cues.get('events'):signals.append('audio event')
 if any(r.get('above_baseline_db',0)>=q.audio_spike_db and not r.get('silent',True) for r in cues.get('audio',[])):signals.append('audio change')
 if any(r.get('mean_pixel_change',0)>=q.visual_change_threshold for r in cues.get('visual',[])):signals.append('visual change')
 chat=cues.get('chat',[]);baseline=float(np.median([r['messages'] for r in chat])) if chat else 0
 if any(r['messages']>=max(3,baseline*q.chat_spike_multiplier) for r in chat):signals.append('chat engagement')
 # This is an observed lexical cue, not a claim that the event is funny.
 if any(str(w['text']).lower().strip('.,!?') in ('wow','what','crazy','unbelievable','no','yes','wait') for w in words):signals.append('speech cue')
 return {'promising':len(signals)>=q.minimum_gate_signals,'signals':signals,'available':['transcript']+(['audio'] if cues.get('audio') else [])+(['visual'] if cues.get('visual') else [])+(['chat'] if chat else [])}

def for_model(cues):
 """Bound inference context; full measured evidence remains in the immutable record."""
 audio=cues.get('audio',[])
 return {'loudest_seconds':cues.get('loudest_seconds',[])[:12],
  'largest_visual_changes':cues.get('largest_visual_changes',[])[:12],
  'facecam_motion':sorted(cues.get('facecam_motion',[]),key=lambda r:r['mean_pixel_change'],reverse=True)[:12],
  'audio_changes':sorted(audio,key=lambda r:r.get('above_baseline_db',0),reverse=True)[:12],
  'silence_fraction':sum(r.get('silent',False) for r in audio)/len(audio) if audio else None,
  'chat':cues.get('chat',[])[:60], 'gate':cues.get('gate'), 'unavailable':cues.get('unavailable',[])}
