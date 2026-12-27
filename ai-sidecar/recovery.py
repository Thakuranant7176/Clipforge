"""Bounded per-stream recovery. Clock/wait are injectable for deterministic outage tests."""
from dataclasses import dataclass
import time,threading,csv,json,logging,math
logger=logging.getLogger("clipforge.recovery")
from pathlib import Path
from quality import RecoverySettings

@dataclass
class RetryPolicy:
    settings: RecoverySettings
    lost_at: float
    attempts: int=0
    last_attempt: float|None=None
    def next_time(self):return (self.last_attempt if self.last_attempt is not None else self.lost_at)+self.settings.interval
    def remaining(self,now):return max(0,self.lost_at+self.settings.deadline-now)
    def allowed(self,now):return self.settings.enabled and self.attempts<self.settings.attempts and now<self.lost_at+self.settings.deadline
    def begin(self,now):
        if not self.allowed(now) or now<self.next_time():return False
        self.attempts+=1;self.last_attempt=now;return True

def closed_rows(index):
    try:
        text=index.read_text()
    except OSError:return []
    result=[]
    # FFmpeg may be writing its last CSV line while this thread polls.
    for row in csv.reader(text[:text.rfind('\n')+1].splitlines()):
        if len(row)!=3:continue
        try:
            a,b=map(float,row[1:])
            if math.isfinite(a+b) and 0<=a<b:result.append(row)
        except ValueError:continue
    return result

def has_media(folder):
    for p in folder.glob('part-*.mp4'):
        try:
            if p.stat().st_size>65536:return True
        except OSError:pass
    return False

def supervise(session,record_once,clock=time.monotonic,wait=None):
    wait=wait or session['stop'].wait
    settings=RecoverySettings.model_validate(session.get('recovery',{}))
    from pipeline import segment_ledger
    if session.get('batch_id') and settings.enabled:
        # The scheduler must not restart this budget when a live capture fails.
        settings=settings.model_copy(update={'attempts':16,'interval':30,'deadline':480})
    else:
        settings=settings.model_copy(update={'attempts':min(5,settings.attempts),'interval':max(30,settings.interval),'deadline':min(300,settings.deadline)})
    policy=None;generation=session.get('resume_generation',0);offset=0;last_end=max([float(r[2]) for r in session.get('segments',[])] or [0]);lost_wall=clock() if generation else None
    session.setdefault('segments',[]);session.setdefault('gaps',[])
    session['last_success']=session.get('connection',{}).get('last_success')
    while not session['stop'].is_set():
        if policy:
            while policy.allowed(clock()) and clock()<policy.next_time():
                session.update(state='reconnecting',connection={'status':'Connection lost','attempt':policy.attempts+1,
                    'maximum':settings.attempts,'countdown':max(0,round(policy.next_time()-clock())),
                    'elapsed':round(clock()-policy.lost_at)})
                if wait(min(.5,max(0,policy.next_time()-clock()))):break
            if session['stop'].is_set():break
            if not policy.begin(clock()):
                session.update(state='disconnected',detail='Recovery failed — manual reconnection required.',connection={'status':'Recovery failed','attempt':policy.attempts,'notify':settings.notifications});return
            session['connection']={'status':'Reconnecting','attempt':policy.attempts,'maximum':settings.attempts}
        attempt=dict(session,state='starting',detail='',attempt_generation=generation)
        attempt.pop('process',None)
        if session.get('archive'):attempt['fixed_archive']=session['archive']
        attempt.pop('archive',None)
        attempt['folder']=str(Path(session['folder'])/('.connecting-'+str(generation)))
        logger.info(json.dumps({'event':'capture_attempt','session':session.get('id'),'generation':generation,'attempt':policy.attempts if policy else 0}))
        attempt['resolve_timeout']=min(30,policy.remaining(clock())) if policy else 30
        attempt['recovery_deadline']=policy.lost_at+settings.deadline if policy else None
        attempt_start=clock();thread=threading.Thread(target=record_once,args=(attempt,),daemon=True);thread.start()
        seen=set();connected=False;stable_since=None
        while thread.is_alive():
            if attempt.get('archive'):session.update(archive=attempt['archive'],folder=attempt['folder'],title=attempt['title'])
            if attempt.get('process'):session['process']=attempt['process']
            index=Path(attempt['folder'])/'segments.csv'
            media_started=has_media(index.parent)
            if media_started and not connected:
                connected=True;stable_since=clock();session['last_success']=time.time()
                if lost_wall is not None:
                    offset=last_end+max(0,clock()-lost_wall);session['gaps'].append([last_end,offset])
                session['connection']={'status':'Connection restored' if generation else 'Connected','last_success':time.time()}
                attempt['recovery_deadline']=None
            if index.exists():
                rows=closed_rows(index)
                for row in rows:
                    if len(row)!=3 or row[0] in seen:continue
                    seen.add(row[0]);start,end=map(float,row[1:]);path=str(index.parent/Path(row[0]).name)
                    if not connected:
                        connected=True;stable_since=clock();session['last_success']=time.time()
                        if lost_wall is not None:
                            offset=last_end+max(0,clock()-lost_wall)
                            session['gaps'].append([last_end,offset])
                        session['connection']={'status':'Connection restored' if generation else 'Connected','last_success':time.time()}
                    session['segments'].append([path,start+offset,end+offset,generation]);last_end=end+offset
                    segment_ledger(session)
            # Do not count URL resolution as stable capture. Closed media establishes stability.
            if connected:
                session['state']='recording'
                if clock()-(stable_since if stable_since is not None else clock())>=30:policy=None;lost_wall=None
            elif attempt.get('state')=='recording' and not policy:
                session['connection']={'status':'Waiting for video'}
                if not attempt.get('recovery_deadline'):
                    attempt['recovery_deadline']=clock()+30
            if policy and clock()>=(attempt.get('recovery_deadline') or float('inf')) and not connected:
                session.update(state='disconnected',detail='Recovery deadline reached',connection={'status':'Recovery failed','notify':settings.notifications})
                attempt['stop'].set()
            if len(session['segments'])-session.get('processed_count',0)>=session.get('maximum_pending_windows',6):
                session.update(state='disconnected',detail='Analysis queue is full. Captured footage is preserved; reconnect after processing.',connection={'status':'Recovery failed','notify':settings.notifications})
                session['stop'].set()
            if session['stop'].is_set():thread.join(.2)
            else:wait(.2)
        if attempt.get('archive'):session.update(archive=attempt['archive'],folder=attempt['folder'],title=attempt['title'])
        # Collect final closed row after graceful recorder exit.
        index=Path(attempt['folder'])/'segments.csv'
        if index.exists():
            if not connected and lost_wall is not None:
                offset=last_end+max(0,clock()-lost_wall);session['gaps'].append([last_end,offset])
            rows=closed_rows(index)
            for row in rows:
                if len(row)==3 and row[0] not in seen:
                    start,end=map(float,row[1:]);session['segments'].append([str(index.parent/Path(row[0]).name),start+offset,end+offset,generation]);last_end=end+offset
        segment_ledger(session)
        if session['stop'].is_set():break
        kind=attempt.get('failure_kind','transient')
        if kind in ('ended','permanent') or attempt.get('detail','').startswith('Capture stopped because disk'):
            session.update(state='stopped' if kind=='ended' else 'error',detail=attempt.get('detail',''),connection={'status':'Stream ended' if kind=='ended' else 'Connection failed'});return
        if policy is None:policy=RetryPolicy(settings,clock());lost_wall=clock()
        else:policy.last_attempt=clock()
        logger.info(json.dumps({'event':'connection_lost','session':session.get('id'),'generation':generation,'attempts':policy.attempts}))
        generation+=1
    if session.get('state')!='disconnected':session['state']='stopped';session['connection']={'status':'Stopped'}
