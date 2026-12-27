"""Local shot analysis. All times in a framing plan are relative to the selected clip."""
from collections import defaultdict
from dataclasses import dataclass
import math
import re

import cv2
import numpy as np

from auto_framing import landmarks
from quality import FramingPolicy


@dataclass
class Frame:
    time: float
    faces: dict  # ephemeral track number -> (x, y, w, h, mouth change)
    action: tuple | None = None


def _mouth_patch(gray, face):
    """Use eye angle and lip midpoint to compensate for the head moving."""
    h,w = gray.shape
    _,_,fw,fh,ex,ey,fx,fy,_,_,lx,ly,rx,ry = face
    center = ((lx+rx)*w/2,(ly+ry)*h/2)
    angle = math.degrees(math.atan2((fy-ey)*h,(fx-ex)*w))
    scale = 52/max(fw*w,fh*h*.7)
    transform = cv2.getRotationMatrix2D(center,angle,scale)
    transform[:,2] += [32-center[0],29-center[1]]
    return cv2.warpAffine(gray,transform,(64,52),borderMode=cv2.BORDER_REFLECT)


def _motion(before, after):
    # Align on the upper lip surroundings. Remove shared light or camera changes.
    reference = before[5:19,8:56]
    result = cv2.matchTemplate(after[:24],reference,cv2.TM_SQDIFF)
    x,y = cv2.minMaxLoc(result)[2]
    delta = after[y:y+42,x:x+48].astype('float32') - before[5:47,8:56]
    delta = np.abs(delta-np.median(delta[:13]))
    lips = delta[17:32,9:39].mean()
    rest = (delta[:13].mean()+delta[16:33,:7].mean()+delta[16:33,-7:].mean())/3
    return max(0.,float(lips-rest))


def _match(gray, detections, t, previous, policy):
    faces = {}
    taken = set()
    for box in detections:
        x,y,w,h = box[:4]
        patch = _mouth_patch(gray,box)
        matches = []
        for key,(time,old,_) in previous.items():
            if key in taken or t-time>policy.max_track_gap:
                continue
            a,b,c,d = old
            distance = math.hypot((x+w/2-a-c/2)/max(.08,w,c),(y+h/2-b-d/2)/max(.1,h,d))
            if distance<.8 and .55<w/c<1.8:
                matches.append((distance,key))
        key = min(matches)[1] if matches else max(previous,default=-1)+1
        motion = _motion(previous[key][2],patch) if matches else 0.
        taken.add(key)
        faces[key] = (x,y,w,h,motion)
        previous[key] = (t,box[:4],patch)
    return faces


def _action(old, new, policy):
    # Subtract global camera translation, then ignore score strips and the outer edge.
    h,w = new.shape
    (dx,dy),quality = cv2.phaseCorrelate(old.astype('float32'),new.astype('float32'))
    if quality>.15 and abs(dx)<w/4 and abs(dy)<h/4:
        old = cv2.warpAffine(old,np.float32([[1,0,dx],[0,1,dy]]),(w,h),borderMode=cv2.BORDER_REPLICATE)
    active = cv2.absdiff(old,new)>policy.action_change
    xs = np.where(active[h//9:-h//12,w//16:-w//16])[1]+w//16
    if len(xs)<20 or len(xs)>h*w*.35:
        return None
    return tuple(float(x/w) for x in np.percentile(xs,[8,92]))


def sample_shots(path,start,end,category,policy):
    """Decode once, retaining only observations and the last patch per live track."""
    source = cv2.VideoCapture(str(path))
    try:
        if not source.isOpened():
            raise ValueError('Could not open the source for subject tracking')
        if start and not source.set(cv2.CAP_PROP_POS_MSEC,start*1000):
            raise ValueError('Could not seek to the selected clip')
        fps = source.get(cv2.CAP_PROP_FPS) or 30
        spacing = max(1/policy.samples_per_second,(end-start)/2400)
        previous,shots,thumb = {},[],None
        next_time = 0
        index = 0
        last = -1
        while source.grab():
            t = source.get(cv2.CAP_PROP_POS_MSEC)/1000-start
            if not math.isfinite(t) or t<=last or t<-.5:
                t = index/fps
            last = t
            index += 1
            if t>=end-start:
                break
            if t+.001<next_time:
                continue
            ok,image = source.retrieve()
            if not ok:
                continue
            next_time += spacing
            h,w = image.shape[:2]
            aspect = w/h
            if max(w,h)>960:
                image = cv2.resize(image,(round(w*960/max(w,h)),round(h*960/max(w,h))),interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            small = cv2.resize(gray,(128,72),interpolation=cv2.INTER_AREA)
            cut = thumb is None or cv2.absdiff(thumb,small).mean()>policy.shot_change
            if cut:
                previous = {}
                shots.append([])
            action = _action(thumb,small,policy) if not cut and category in ('sports','vlog') else None
            detections = [] if category=='sports' else landmarks(image,policy.face_confidence)
            faces = _match(gray,detections,max(t,0),previous,policy)
            # Never re-use a track number in a shot, even after an occlusion.
            newest = max(previous,default=-1)
            previous = {k:v for k,v in previous.items() if k==newest or t-v[0]<=policy.max_track_gap}
            shots[-1].append(Frame(max(t,0),faces,action))
            thumb = small
        if not shots:
            raise ValueError('No usable frames for tracking')
        return shots,aspect
    finally:
        source.release()


def speaker_turns(frames,words,policy,breaks=()):
    """Vote at word times, then backdate each confirmed handoff to its first word."""
    if not frames:
        return []
    runs = []
    for start,end,count in words:
        activity = defaultdict(list)
        for frame in frames:
            if frame.time>end+.08:
                break
            # A delta describes motion since the previous sample.
            if frame.time>start:
                for key,face in frame.faces.items():
                    activity[key].append(face[4])
        if not activity:
            continue
        scores = sorted(((sum(v)/len(v),key) for key,v in activity.items()),reverse=True)
        top,key = scores[0]
        if top<policy.mouth_change or (len(scores)>1 and top<policy.dominance*scores[1][0]):
            continue
        # A listener's hand or a laugh can briefly outscore a continuous speaker.
        # Count clear wins separately, so a close contest needs a longer turn.
        clear = (len(scores)==1 or scores[1][0]<policy.mouth_change
                 or top>=policy.handoff_dominance*scores[1][0])
        if runs and runs[-1][0]==key and start-runs[-1][2]<=policy.turn_pause:
            runs[-1][2] = end
            runs[-1][3] += count
            runs[-1][4] += count if clear else 0
        else:
            runs.append([key,start,end,count,count if clear else 0])
    turns = []
    for i,(key,a,b,count,clear_words) in enumerate(runs):
        if count<policy.minimum_words:
            continue
        if not turns or turns[-1][1]!=key:
            if turns and count<policy.minimum_words*2 and clear_words*2<count:
                continue
            # The opening words can precede a thinking pause. Once the same
            # speaker is confirmed, include their earlier unopposed speech.
            if not turns and i and runs[i-1][0]==key and a-runs[i-1][2]<=3*policy.turn_pause:
                a = runs[i-1][1]
            turns.append((a,key))
    # A quick cut away and back during one uninterrupted phrase is usually a
    # nod or gesture. Keep short replies at a sentence boundary or speech gap.
    kept = []
    for i,(time,key) in enumerate(turns):
        if kept and i+1<len(turns) and turns[i+1][1]==kept[-1][1]:
            until = turns[i+1][0]
            if until-time<policy.brief_return and not any(time<=b<=until for b in breaks):
                continue
        if not kept or key!=kept[-1][1]:
            kept.append((time,key))
    return kept


def portrait(face,others,aspect,stage=False):
    """Keep shoulders and microphone space. Stop at the adjacent participant."""
    x,y,w,h = face[:4]
    cx,cy = x+w/2,y+h/2
    left,right = 0.,1.
    for other in others:
        a,b,c,d = other[:4]
        if a+c<=x:
            left = max(left,a+c+.012)
        elif a>=x+w:
            right = min(right,a-.012)
        elif b+d>y-h and b<y+2*h:
            return None
    if left>x or right<x+w:
        return None
    vertical = 9/16/aspect
    width = min(right-left,max(w*(5 if stage else 2.65),(.68 if not stage else .9)*vertical))
    if not stage:
        # Fill the portrait on close-ups where the head fits with side margins.
        width = min(width,max(vertical,w*1.65))
    height = min(1.,max(width*aspect*16/9,h*2.3))
    if stage:
        height = 1.
    if width<=.02 or height<=.02:
        return None
    return dict(x=max(left,min(cx-width/2,right-width)),y=max(0.,min(cy-height*.31,1-height)),
                width=width,height=height)


def _context(left,right,minimum):
    width = min(1.,max(minimum,right-left+.16))
    if width>=.94:
        return None
    return dict(x=max(0.,min((left+right-width)/2,1-width)),y=0.,width=width,height=1.)


def _composition(frame,active,category,aspect,reaction,stable):
    faces = {k:f for k,f in frame.faces.items() if k in stable}
    if category=='sports' or (category=='vlog' and not faces):
        if frame.action:
            return 'action',_context(*frame.action,.68)
        return 'wide',None
    if not faces or reaction:
        return 'wide',None
    if len(faces)==1 and len(stable)==1:
        active = next(iter(faces))
    if category in ('podcast','talking_head','standup'):
        if active not in faces:
            return 'wide',None
        others = [f for k,f in faces.items() if k!=active]
        return active,portrait(faces[active],others,aspect,category=='standup')
    if len(faces)>1 or category=='music':
        left = min(f[0] for f in faces.values())
        right = max(f[0]+f[2] for f in faces.values())
        return 'scene',_context(left,right,.82 if category=='music' else .7)
    face = next(iter(faces.values()))
    return 'subject',_context(face[0],face[0]+face[2],.68 if category in ('movie','speech') else .56)


def shot_plan(frames,words,category,aspect,policy,reactions,breaks=()):
    support = defaultdict(int)
    for f in frames:
        for key in f.faces:
            support[key] += 1
    stable = {k for k,n in support.items() if n>=min(2,len(frames))}
    turns = speaker_turns(frames,words,policy,breaks)
    active = None
    if turns and turns[0][0]-frames[0].time<1.5:
        active = turns[0][1]
    observations = []
    for frame in frames:
        while turns and turns[0][0]<=frame.time+.07:
            active = turns.pop(0)[1]
        reaction = category=='standup' and any(a<=frame.time<b for a,b in reactions)
        key,box = _composition(frame,active,category,aspect,reaction,stable)
        observations.append((frame.time,key,box,reaction))
    # Bridge a missed detection only if the same subject immediately returns.
    for i,(t,key,box,reaction) in enumerate(observations):
        if box is not None or i==0 or reaction:
            continue
        prev = observations[i-1]
        for nt,nkey,nbox,_ in observations[i+1:]:
            if nt-t>policy.max_track_gap:
                break
            if nbox:
                if prev[1]==nkey:
                    observations[i] = (t,nkey,prev[2],False)
                break
    # Median boxes suppress detector jitter. Keep sustained movement as pan anchors.
    groups = []
    for t,key,box,_ in observations:
        if not groups or key!=groups[-1][1] or bool(box)!=bool(groups[-1][2]):
            groups.append([t,key,[]])
        elif box and abs(box['x']-groups[-1][2][0]['x'])>policy.pan_distance and t-groups[-1][0]>=.5:
            groups.append([t,key,[]])
        if box:
            groups[-1][2].append(box)
    plan = []
    for t,key,boxes in groups:
        crop = None
        if boxes:
            crop = {k:float(np.median([b[k] for b in boxes])) for k in boxes[0]}
            for axis,size in (('x','width'),('y','height')):
                crop[axis] = max(0.,min(crop[axis],1-crop[size]))
        plan.append(dict(start=t,crop=crop,subject=key))
    return plan


def follow(path,start,end,scene,words,policy=None,reactions=()):
    category = scene['type']
    policy = policy or FramingPolicy()
    shots,aspect = sample_shots(path,start,end,category,policy)
    tokens,breaks = [],[]
    previous = None
    for word in words:
        if word['end']<=start or word['start']>=end:
            continue
        time = max(0,word['start']-start)
        if previous and (previous['text'].rstrip().endswith(('.','!','?','।','。','！','？'))
                         or word['start']-previous['end']>=policy.turn_pause):
            breaks.append(time)
        count = sum(bool(re.search(r'\w',token)) for token in word['text'].split())
        if count:
            tokens.append((time,min(end,word['end'])-start,count))
        previous = word
    plan = []
    for index,shot in enumerate(shots):
        until = shots[index+1][0].time if index+1<len(shots) else end-start
        local = [w for w in tokens if shot[0].time<=(w[0]+w[1])/2<until]
        runs = shot_plan(shot,local,category,aspect,policy,reactions,breaks)
        for run in runs:
            run['shot'] = index
            if plan and plan[-1]['crop']==run['crop']:
                continue
            plan.append(run)
    plan[0]['start'] = 0.
    for i,run in enumerate(plan):
        run['end'] = plan[i+1]['start'] if i+1<len(plan) else end-start
    framed = any(r['crop'] for r in plan)
    reason = ('Following visible speakers using speech timing and mouth movement.'
              if category in ('podcast','talking_head','standup') else
              'Keeping the subject and surrounding action visible.')
    if not framed:
        reason = 'No reliable subject crop. Keeping the scene visible.'
    elif any(not r['crop'] for r in plan):
        reason += ' Wider shots preserve reactions or uncertain turns.'
    return dict(mode='follow' if framed else 'fit',regions=None,timeline=plan,reason=reason,
                sampled_frames=sum(map(len,shots)),shots=len(shots))
