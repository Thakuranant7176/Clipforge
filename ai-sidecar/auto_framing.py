"""Conservative local facecam suggestions; originals are never cropped at ingestion."""
import threading
from pathlib import Path
import cv2
import numpy as np
_guard=threading.Lock()
_cascade=None
FULL={'x':0.,'y':0.,'width':1.,'height':1.}

def landmarks(frame,confidence=.85):
 """Full-frame YuNet boxes and landmarks in normalized source coordinates."""
 global _cascade
 h,w=frame.shape[:2];small=cv2.resize(frame,(960,round(h*960/w))) if w>960 else frame
 sh,sw=small.shape[:2]
 with _guard:
  if _cascade is None:
   model=Path(__file__).parent/'models/face_detection_yunet_2023mar.onnx'
   if not model.is_file():raise RuntimeError('Local face detector model unavailable')
   _cascade=cv2.FaceDetectorYN.create(str(model),'',(sw,sh),.85,.3,5000)
  _cascade.setInputSize((sw,sh))
  _cascade.setScoreThreshold(confidence)
  _,faces=_cascade.detect(small)
 if faces is None:return []
 return [(r[:14].reshape(7,2)/[sw,sh]).ravel().tolist() for r in faces if np.isfinite(r).all() and min(r[2:4])>=12]

def detect_faces(frame):
 return [(x,y,bw,bh) for x,y,bw,bh,*_ in landmarks(frame) if .0008<bw*bh<.07 and (x<.28 or x+bw>.72 or y<.2 or y+bh>.8)]

def corner_bounds(frame,face):
 """Measure a corner overlay's straight edges, independently of face size.

 A face by itself doesn't tell us where the streamer's shirt or the rest of
 the camera inset ends. Look for high contrast across a long shared seam on
 *both* sides of the face. A lack of evidence keeps the tracking estimate.
 """
 x,y,bw,bh=face
 w=min(frame.shape[1],960)
 h=round(w*frame.shape[0]/frame.shape[1])
 if x+bw/2>.5:x=1-x-bw;frame=frame[:,::-1]
 if y+bh/2>.5:y=1-y-bh;frame=frame[::-1,:]
 if x+bw/2>.32 or y+bh/2>.37:return None
 gray=cv2.cvtColor(cv2.resize(frame,(w,h)),cv2.COLOR_BGR2GRAY).astype(np.float32)
 def edge(rows,limit,minimum,maximum):
  low,high=max(1,int(len(rows)*minimum)),min(len(rows)-1,int(len(rows)*maximum))
  if low>=high or limit<12:return
  # Clip extreme differences, so a few bright chat glyphs do not win over
  # a continuous boundary. Select the first comparable seam outside the face.
  deltas=np.abs(np.diff(rows[low-1:high,:limit],axis=0))
  scores=np.minimum(55,deltas).mean(axis=1)
  peaks=np.flatnonzero(scores>=max(14,float(np.max(scores))*.88))
  if len(peaks):return (low+int(peaks[0]))/len(rows)
 right=edge(gray.T,int(h*(y+bh)),x+bw*1.12,min(.48,x+bw*3.4))
 bottom=edge(gray,int(w*(x+bw)),y+bh*1.13,min(.57,y+bh*2.8))
 if not right or not bottom or not .85<right*w/(bottom*h)<2.6:return None
 return dict(x=1-right if face[0]+bw/2>.5 else 0.,y=1-bottom if face[1]+bh/2>.5 else 0.,
             width=right,height=bottom)

def refine_inset(result,edges,faces):
 """Only adopt a stable two-axis boundary that encloses the tracked face."""
 pairs=result.get('regions')
 if not pairs:return
 hits=[box for box in edges if box]
 if len(hits)<max(2,len(edges)*.45):return
 keys=('x','y','width','height')
 cluster=max(([b for b in hits if all(abs(b[k]-a[k])<.008 for k in keys)] for a in hits),key=len)
 if len(cluster)<max(2,len(edges)*.4):return
 box={k:float(np.median([a[k] for a in cluster])) for k in keys}
 def contains(rect,point):
  x,y,w,h=point
  return rect['x']<=x and rect['y']<=y and x+w<=rect['x']+rect['width'] and y+h<=rect['y']+rect['height']
 tracked=[f for detections in faces for f in detections if contains(pairs['facecam'],f)]
 if not tracked or not all(contains(box,f) for f in tracked):return
 play=gameplay_without(box)
 if play==FULL:return
 result['regions']=dict(facecam=box,gameplay=play)
 result['measured_edges']=len(cluster)
 result['reason']='Stable face and camera borders. The main view excludes the embedded camera.'

def crop_for_face(face,frame_aspect=16/9):
 x,y,w,h=face
 # A tight face box becomes a very soft close-up in a vertical export.
 # Keep a landscape context crop around the speaker instead of enlarging the face.
 width=min(1,max(.22,w*5))
 height=min(1,max(h*2.2,width*frame_aspect/(16/9)))
 width=min(1,max(width,height*(16/9)/frame_aspect))
 left=max(0,min(1-width,x+w/2-width/2));right=left+width
 top=max(0,min(1-height,y+h*.5-height*.65));bottom=top+height
 return {'x':left,'y':top,'width':right-left,'height':bottom-top}

def gameplay_without(camera):
 x,y,w,h=(camera[k] for k in ('x','y','width','height'))
 options=[{'x':0.,'y':0.,'width':x,'height':1.},{'x':x+w,'y':0.,'width':1-x-w,'height':1.},{'x':0.,'y':0.,'width':1.,'height':y},{'x':0.,'y':y+h,'width':1.,'height':1-y-h}]
 # An inset in a corner is safest to exclude horizontally for portrait video.
 # Retain the full action height instead of slicing above or below the player.
 side=max(options[:2],key=lambda r:r['width'])
 best=side if side['width']>=.55 else max(options,key=lambda r:r['width']*r['height'])
 # Prefer preserving the source if an exclusion would discard most gameplay.
 return best if best['width']*best['height']>=.55 else dict(FULL)

def choose(detections,provisional=False,frame_aspect=16/9):
 required=1 if provisional else max(2,(len(detections)+1)//2)
 tracks=[]
 for frame_id,faces in enumerate(detections):
  for face in faces:
   x,y,w,h=face;center=np.array([x+w/2,y+h/2])
   match=next((t for t in tracks if frame_id not in t['frames'] and np.linalg.norm(center-t['center'])<.06 and .45<w/t['faces'][-1][2]<2.2),None)
   if match:match['faces'].append(face);match['frames'].add(frame_id);match['center']=center
   else:tracks.append({'faces':[face],'frames':{frame_id},'center':center})
 valid=[t for t in tracks if len(t['frames'])>=required]
 if len(valid)!=1:return {'mode':'gameplay','regions':None,'reason':'No single stable facecam found; preserving the complete source.','provisional':provisional}
 # Keep a stable crop enclosing the central 90% of measured movement.
 samples=np.asarray(valid[0]['faces'])
 left,top=np.percentile(samples[:,:2],5,axis=0)
 right,bottom=np.percentile(samples[:,:2]+samples[:,2:],95,axis=0)
 face=np.median(samples,axis=0).tolist()
 camera=crop_for_face(face,frame_aspect)
 bounds=[float(left),float(top),float(right),float(bottom)]
 if not (camera['x']<=left and camera['y']<=top and camera['x']+camera['width']>=right and camera['y']+camera['height']>=bottom):
  # A moving face must remain inside the facecam panel throughout its track.
  l=max(0,min(camera['x'],bounds[0]-.012));t=max(0,min(camera['y'],bounds[1]-.012))
  camera=dict(x=l,y=t,width=min(1,max(bounds[2]+.012,camera['x']+camera['width']))-l,
              height=min(1,max(bounds[3]+.012,camera['y']+camera['height']))-t)
 if gameplay_without(camera)==FULL:return {'mode':'gameplay','regions':None,'reason':'Camera exclusion would lose too much detail. Preserving the source.','provisional':provisional}
 return {'mode':'split','regions':{'facecam':camera,'gameplay':gameplay_without(camera)},'reason':'Stable facecam with a wider context crop to avoid a soft close-up. Check the suggested camera area.','provisional':provisional,'supporting_frames':len(valid[0]['frames']),'sampled_frames':len(detections)}

def image_regions(encoded):
 frame=cv2.imdecode(np.frombuffer(encoded,dtype=np.uint8),cv2.IMREAD_COLOR)
 if frame is None:raise ValueError('Could not decode framing preview')
 return choose([detect_faces(frame)],provisional=True,frame_aspect=frame.shape[1]/frame.shape[0])

def inset_track(inset,detections,edges):
 """Keep a measured camera through brief occlusions and faces inside the game.

 A screenshot is only a hint. Reject a fixed layout if the two camera edges
 move or disappear for consecutive samples. Fall back to the dynamic tracker.
 """
 if not inset or not edges or len(edges)!=len(detections):return
 keys=('x','y','width','height')
 hits=[e for e in edges if e and max(abs(e[k]-inset[k]) for k in keys)<.055]
 if len(hits)<max(3,len(edges)*.85):return
 box={k:float(np.median([e[k] for e in hits])) for k in keys}
 same=[bool(e and all(abs(e[k]-box[k])<.008 for k in keys)) for e in edges]
 if sum(same)<len(edges)*.85 or not same[0] or not same[-1]:return
 if any(not a and not b for a,b in zip(same,same[1:])):return
 def inside(face):
  x,y,w,h=face
  return box['x']<=x+w/2<=box['x']+box['width'] and box['y']<=y+h/2<=box['y']+box['height']
 counts=[sum(inside(f) for f in faces) for faces in detections]
 if counts.count(1)<len(counts)*.65 or counts.count(0)+counts.count(1)<len(counts)*.9:return
 play=gameplay_without(box)
 if play==FULL:return
 return dict(mode='split',regions=dict(facecam=box,gameplay=play),measured_edges=sum(same),
             supporting_frames=counts.count(1),sampled_frames=len(edges),provisional=False,
             reason='Camera borders and face position agree across the clip. The main view excludes this inset.')

def track(detections,start,end,aspect,scene=None,edges=None):
 scene=scene or {};boxes=scene.get('boxes',{})
 keep={'mode':'gameplay','regions':None,'reason':'Preserve the complete scene and existing speaker or shared-screen layout.','provisional':False}
 if scene.get('type') not in (None,'gaming','reaction') or (boxes.get('shared_screen') and scene.get('type')!='gaming'):return keep
 if scene.get('type')=='gaming' and not boxes.get('shared_screen'):
  fixed=inset_track(boxes.get('facecam'),detections,edges)
  if fixed:return fixed
 def locate(frames):
  result=choose(frames,frame_aspect=aspect)
  # A screenshot can refine a stable face track but never create one on its own.
  inset=boxes.get('facecam')
  if result['regions'] and inset:
   a=result['regions']['facecam']
   if .55<a['height']/inset['height']<1.8 and .55<a['width']/inset['width']<1.8 and abs(a['x']+a['width']/2-inset['x']-inset['width']/2)<.10 and abs(a['y']+a['height']/2-inset['y']-inset['height']/2)<.13:
    left=min(a['x'],inset['x']);top=min(a['y'],inset['y'])
    merged=dict(x=left,y=top,width=max(a['x']+a['width'],inset['x']+inset['width'])-left,height=max(a['y']+a['height'],inset['y']+inset['height'])-top)
    play=gameplay_without(merged)
    if play==FULL:return keep
    result['regions']=dict(facecam=merged,gameplay=play)
  return result
 def same(a,b):
  if not a or not b:return a==b
  return max(abs(a['facecam'][k]-b['facecam'][k]) for k in ('x','y'))<.105
 n=len(detections)
 def complete(left,right):
  result=locate(detections[left:right])
  if edges:refine_inset(result,edges[left:right],detections[left:right])
  return result
 if n<6:return complete(0,n)
 groups=[]
 for i in range(n):
  area=locate(detections[max(0,i-1):min(n,i+2)])['regions']
  if groups and same(area,groups[-1][2]):groups[-1][1]=i+1
  else:groups.append([i,i+1,area])
 # Remove one-frame detections and brief occlusions. An unstable layout is kept whole.
 stable=[g for g in groups if g[1]-g[0]>=2]
 if not stable or len(stable)>4:return keep
 if len(stable)==1:return complete(0,n) if stable[0][1]-stable[0][0]>=n*.7 else keep
 changes=[0]+[round((end-start)*(a[1]+b[0])/(2*n),4) for a,b in zip(stable,stable[1:])]+[end-start]
 timeline=[dict(start=changes[i],end=changes[i+1],regions=complete(a,b)['regions']) for i,(a,b,_) in enumerate(stable)]
 if not any(t['regions'] for t in timeline):return keep
 return dict(mode='dynamic',regions=timeline[0]['regions'],timeline=timeline,reason='Stable camera changes detected. Automatic export follows the scene. Manual edits use a fixed layout.')

def video_regions(path,start,end,scene=None,*,words=(),policy=None,reactions=()):
 if not Path(path).is_file():raise ValueError('Source unavailable for automatic framing')
 scene=scene or {}
 kind=scene.get('type','general')
 if kind=='education' or (scene.get('boxes',{}).get('shared_screen') and kind!='gaming'):
  return dict(mode='fit',regions=None,reason='Keeping the full presentation, presenter and demonstration visible.')
 if kind not in ('gaming','reaction'):
  from subject_framing import follow
  return follow(path,start,end,dict(scene,type=kind),words,policy,reactions)
 capture=cv2.VideoCapture(str(path));detections=[];edges=[];frame_aspect=16/9
 hint=(scene.get('boxes') or {}).get('facecam') if kind=='gaming' else None
 anchor=None
 try:
  if not capture.isOpened():raise ValueError('Could not open source for automatic framing')
  count=min(36,max(5,int(np.ceil((end-start)/2))))
  for t in start+(np.arange(count)+.5)*(end-start)/count:
   capture.set(cv2.CAP_PROP_POS_MSEC,float(t)*1000);ok,frame=capture.read()
   if ok:
    frame_aspect=frame.shape[1]/frame.shape[0];faces=detect_faces(frame)
    detections.append(faces)
    edge=None
    if hint:
     # Re-measure the actual edges at each frame, even when the player looks
     # away. Do not repeat a cached box when the inset is no longer visible.
     inside=[f for f in faces if hint['x']<=f[0]+f[2]/2<=hint['x']+hint['width']
             and hint['y']<=f[1]+f[3]/2<=hint['y']+hint['height']]
     if anchor:edge=corner_bounds(frame,anchor)
     if len(inside)==1 and edge is None:
      edge=corner_bounds(frame,inside[0])
      if edge:anchor=inside[0]
    if edge is None and len(faces)==1:edge=corner_bounds(frame,faces[0])
    edges.append(edge)
 finally:capture.release()
 if len(detections)<3:return {'mode':'gameplay','regions':None,'reason':'Too few usable frames; preserving the complete source.','provisional':False}
 return dict(track(detections,start,end,frame_aspect,scene,edges),aspect=frame_aspect,panel_version=2)


def frame_candidate(record,b,q):
 # Match word, director and event timestamps to the retained window, including carry-over.
 scene=dict(record.get('scene') or {},type=record['content_type'])
 reactions=[]
 if scene['type']=='standup' and b.reaction_end and b.reaction_end>b.payoff_end:
  reactions.append((b.payoff_end-b.start,b.reaction_end-b.start))
 plan=video_regions(Path(record['source_file']),b.start,b.end,scene,words=record['transcript'],
                    policy=q.framing,reactions=reactions)
 record.update(auto_framing=plan,source_regions=plan['regions'])
