"""Durable source scheduling. Network probes, capture and MLX run outside the queue lock."""
import json,logging,math,os,re,shutil,subprocess,threading,time,uuid
from pathlib import Path
from urllib.parse import urlparse
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
import job_queue,model_lab,pipeline,quality_store,smart_capture as smart
from directors import source_group
from live_capture import access_issue

router=APIRouter(prefix='/overnight')
guard=threading.RLock()
stop=threading.Event()
wake=threading.Event()
worker=None
inhibitor=None
logger=logging.getLogger('clipforge-overnight')
ACTIVE=('running','waiting','queued')
FINAL=('completed','rejected','failed')
MAX_RETRIES=2
OUTAGE_SECONDS=480
UNTIL_EMPTY=253402300799
checking=set()
probing={}

def connect():
    db=quality_store.connect()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS night_control (id INTEGER PRIMARY KEY,deadline REAL,message TEXT,started REAL);
    INSERT OR IGNORE INTO night_control VALUES(1,0,'',0);
    CREATE TABLE IF NOT EXISTS night_sources (
        id TEXT PRIMARY KEY, created REAL, source TEXT, request TEXT, state TEXT,
        attempts INTEGER DEFAULT 0, next_try REAL DEFAULT 0, detail TEXT DEFAULT '',
        clips INTEGER DEFAULT 0, reviews INTEGER DEFAULT 0, finished REAL);
    CREATE UNIQUE INDEX IF NOT EXISTS night_identity ON night_sources(source)
        WHERE state IN ('running','waiting','queued');
    """)
    quality_store.group_column(db,'night_sources')
    # Existing rows keep their original request, account binding and creation time.
    with guard_migration:
        columns={c[1] for c in db.execute('PRAGMA table_info(night_sources)')}
        for field,kind in [('position','INTEGER'),('kind','TEXT'),('retry_until','REAL DEFAULT 0'),
                           ('failures','INTEGER DEFAULT 0'),('marker','TEXT')]:
            if field not in columns:db.execute(f'ALTER TABLE night_sources ADD COLUMN {field} {kind}')
        if db.execute('SELECT 1 FROM night_sources WHERE position IS NULL LIMIT 1').fetchone():
            db.execute("""UPDATE night_sources SET position=rowid,kind=json_extract(request,'$.source_kind')
                          WHERE position IS NULL""")
            db.commit()
    return db

guard_migration=threading.Lock()

def update(key,**values):
    if not values.keys()<=set('state attempts next_try detail clips reviews finished position kind retry_until failures marker'.split()):raise ValueError('Invalid batch update')
    with connect() as db:db.execute('UPDATE night_sources SET '+','.join(k+'=?' for k in values)+' WHERE id=?',(*values.values(),key))

def control(message,deadline=None):
    with connect() as db:
        db.execute('UPDATE night_control SET message=?,deadline=coalesce(?,deadline) WHERE id=1 AND (message<>? OR deadline<>?)',
                   (message,deadline,message,deadline))

@router.get('')
def summary():
    with connect() as db:
        cfg=dict(db.execute('SELECT * FROM night_control').fetchone())
        rows=db.execute("""SELECT n.*,
            (SELECT COUNT(*) FROM quality_candidates c WHERE c.session_id=n.id AND c.state='uploaded') AS removed,
            (SELECT COUNT(*) FROM quality_candidates c WHERE c.session_id=n.id AND c.state='exported') AS local_count
            FROM night_sources n WHERE state IN ('queued','waiting','running','needs_access')
            OR state IN ('failed','stopped') OR finished>=? ORDER BY position,created""",(cfg['started'],)).fetchall()
    items=[]
    for row in rows:
        item=dict(row)
        request=json.loads(item.pop('request'))
        item.pop('source')
        item.pop('marker')
        job=smart.jobs.get(item['id']) or {}
        item['kind']=job.get('source_kind') or item['kind'] or request['source_kind']
        item['model']=(job.get('models') or {}).get('reason')
        item['phase']=('Checking for live video' if item['id'] in probing else
            job.get('phase','Starting') if item['state']=='running' else '')
        item['retries_left']=max(0,MAX_RETRIES-item['failures'])
        if item['retry_until']:
            item['retries_left']=max(0,math.ceil((item['retry_until']-max(time.time(),item['next_try']))/30))
        removed,local_count=item.pop('removed'),item.pop('local_count')
        if removed and item['state'] in FINAL:
            item['clips']=local_count
            if 'removed locally' not in item['detail']:
                item['detail']+=' Uploaded clips removed locally. See Social.'
        if request['source_kind']!='local':
            item['link']=request['url']
        item.update(group_id=request.get('group_id'),mode=job.get('processing_mode') or request.get('processing_mode','Balanced'),name=Path(request['url']).name if request['source_kind']=='local' else request['url'].split('&')[0])
        if job.get('title') and job['title']!='Connecting':item['name']=job['title']
        items.append(item)
    return dict(cfg,active=cfg['deadline']>time.time(),until_empty=cfg['deadline']==UNTIL_EMPTY,items=items,
        pending=sum(r['state'] in ACTIVE for r in rows),clips=sum(i['clips'] for i in items),
        needs_access=sum(i['state']=='needs_access' for i in items),
        reviews=sum(i['reviews'] for i in items),failed=sum(i['state']=='failed' for i in items))

@router.post('/add')
def add(request:smart.Request,start_now:bool=False):
    if request.source_kind=='local':
        path=Path(request.url).expanduser()
        if not path.is_absolute() or not path.is_file():raise HTTPException(422,'Choose an existing recording.')
        request.url=str(path.resolve())
    else:
        url=urlparse(request.url)
        if url.scheme!='https' or url.hostname not in ('youtube.com','www.youtube.com','m.youtube.com','youtu.be','twitch.tv','www.twitch.tv','clips.twitch.tv') or url.username or url.password:
            raise HTTPException(422,'Choose a public YouTube or Twitch recording.')
        if request.source_kind=='auto' and smart.stream_address(request.url):request.source_kind='live'
    request.brave_profile=None
    request.use_brave_session=False
    if not Path(request.storage_root).expanduser().is_absolute():raise HTTPException(422,'Choose an output folder.')
    identity=source_group(request.url)
    with guard,connect() as db:
        ensure_unique(db,identity)
    sid=uuid.uuid4().hex
    if request.social_accounts or request.group_id:
        import social
        social.plan_source(request,sid)
    with guard,connect() as db:
        ensure_unique(db,identity)
        if not db.execute("SELECT 1 FROM night_sources WHERE state IN ('queued','waiting','running')").fetchone():
            db.execute("UPDATE night_control SET deadline=0,message='Ready to start',started=? WHERE id=1",(time.time(),))
        db.execute("""INSERT INTO night_sources(id,created,source,request,state,group_id,kind,position)
            VALUES(?,?,?,?,?,?,?,(SELECT coalesce(max(position),0)+1 FROM night_sources))""",
            (sid,time.time(),identity,request.model_dump_json(),'queued',request.group_id,request.source_kind))
        if start_now:run_if_paused(db)
    wake.set()
    return dict(summary(),added_id=sid)

def run_if_paused(db):
    db.execute("UPDATE night_control SET deadline=?,message='Checking source queue' WHERE id=1 AND deadline<=?",
               (UNTIL_EMPTY,time.time()))

def ensure_unique(db,identity):
    if db.execute("SELECT 1 FROM night_sources WHERE source=? AND state IN ('queued','running','waiting','needs_access')",(identity,)).fetchone():
        raise HTTPException(409,'Already in the source queue. Check Activity to review this item.')


def hold(key,detail,clips=0,reviews=0):
    update(key,state='needs_access',detail=detail,next_try=0,retry_until=0,finished=None,clips=clips,reviews=reviews)


def paused_item(key,states):
    with connect() as db:
        row=db.execute("SELECT * FROM night_sources WHERE id=?",(key,)).fetchone()
        if not row or row['state'] not in states or key in checking:
            raise HTTPException(409,'This item changed. Refresh the queue and try again.')
        # Held items are excluded from dispatch. Rechecking one or attaching
        # an authorized copy must not require pausing unrelated analysis.
        if row['state']!='needs_access' and db.execute("SELECT deadline FROM night_control").fetchone()[0]>time.time():
            raise HTTPException(409,'Pause the overnight queue first.')
        return row


@router.post('/{key}/check')
def check_link(key:str):
    # No scheduler lock around network I/O. A check never starts analysis, opens
    # a login window, reads browser data or retains a resolved media URL.
    with guard:
        row=paused_item(key,('queued','needs_access'))
        request=json.loads(row['request'])
        if request['source_kind']=='local':
            raise HTTPException(422,'Only links need an access check.')
        checking.add(key)
    try:
        try:
            info=smart.recording_info(request,automatic=True)
            if not info or info.get('has_drm'):
                raise ValueError('Choose a video that allows access.')
            length=float(info.get('duration') or 0)
            is_live=info.get('is_live') or info.get('live_status')=='is_live'
            if not is_live and (not math.isfinite(length) or length<=0):
                raise ValueError('No recorded duration was available.')
        except Exception as exc:
            detail=pipeline.error_text(exc)
            issue=access_issue(detail)
            if issue in ('verification','restricted'):
                hold(key,detail,row['clips'],row['reviews'])
            else:
                # An inconclusive network check should not remove a runnable item.
                message=detail if issue=='rate_limit' else 'Could not confirm access. Check the link or try again later.'
                if row['state']=='needs_access':
                    message='Still on hold. '+message
                update(key,detail=message)
        else:
            update(key,state='queued',detail='Link accessible at last check',next_try=0,retry_until=0,finished=None,
                   kind='live' if is_live else 'video',attempts=0,failures=0)
        return summary()
    finally:
        with guard:checking.discard(key)


class Recording(BaseModel):
    path:str=Field(min_length=1)


@router.post('/{key}/recording')
def use_recording(key:str,body:Recording):
    # A different source needs a new identity and separate upload consent.
    with guard:
        row=paused_item(key,('needs_access',))
    path=Path(body.path).expanduser()
    if not path.is_absolute() or not path.is_file():
        raise HTTPException(422,'Choose an existing video on this Mac.')
    try:
        _,streams=smart.media_info(path.resolve())
        if not any(s.get('codec_type')=='video' for s in streams):raise ValueError()
    except (OSError,ValueError,KeyError,subprocess.SubprocessError):
        raise HTTPException(422,'Could not read the recording. Choose a playable video file.') from None
    original=smart.Request.model_validate_json(row['request'])
    replacement=smart.Request(url=str(path.resolve()),source_kind='local',group_id=original.group_id,
        storage_root=original.storage_root,processing_mode=original.processing_mode,content_type=original.content_type,
        category=original.category,manual_review=original.manual_review,creator_name=original.creator_name,
        export_preset=original.export_preset,shape=original.shape,output_mode=original.output_mode,
        preferred_minutes=original.preferred_minutes,highlight_captions=original.highlight_captions)
    with guard:
        paused_item(key,('needs_access',))
        if row['clips'] or row['reviews']:
            raise HTTPException(409,'Some clips already exist. Queue only the remaining footage as a new file.')
        add(replacement)
        update(key,state='replaced',detail='Replaced by a local recording',finished=None)
    return summary()


class Limit(BaseModel):
    until_empty:bool=Field(False,strict=True)
    hours:float=Field(12,ge=.25,le=24,allow_inf_nan=False)

@router.post('/start')
def begin(limit:Limit):
    with guard,connect() as db:
        state=summary()
        if checking:raise HTTPException(409,'Wait for link checks to finish.')
        if not state['pending']:raise HTTPException(409,'Queue at least one source first.')
        if state['active']:raise HTTPException(409,'The overnight queue is already running.')
        now=time.time()
        db.execute('UPDATE night_control SET deadline=?,message=? WHERE id=1',
            (UNTIL_EMPTY if limit.until_empty else now+limit.hours*3600,'Preparing the next source'))
        db.execute("""UPDATE night_sources SET kind='auto' WHERE state='queued'
            AND json_extract(request,'$.source_kind')='auto' AND marker IS NULL""")
    wake.set()
    return summary()

@router.post('/pause')
def pause():
    with guard:
        control('Pausing after the current segment',0)
        for job in list(smart.jobs.values()):
            if job.get('batch_id') and job['state']=='processing' and job.get('source_kind')!='live':
                yield_recording(job)
    wake.set()
    return summary()

@router.delete('/{key}')
def remove(key:str):
    with guard,connect() as db:
        if key in checking:raise HTTPException(409,'Wait for the link check to finish.')
        if not db.execute("DELETE FROM night_sources WHERE id=? AND state IN ('waiting','queued','needs_access','stopped','failed')",(key,)).rowcount:
            raise HTTPException(409,'Pause and wait for the current segment to finish first.')
        probing.pop(key,None)
        smart.probed.pop(key,None)
    return summary()

class Move(BaseModel):
    before:str|None

@router.post('/{key}/move')
def move(key:str,body:Move):
    """The client names neighbors, never stale numerical indices."""
    with guard,connect() as db:
        db.execute('BEGIN IMMEDIATE')
        pending=db.execute("""SELECT id,kind,position FROM night_sources
            WHERE state IN ('queued','waiting') ORDER BY position,created""").fetchall()
        row=next((r for r in pending if r['id']==key),None)
        if not row:raise HTTPException(409,'That source has started. Refresh the queue.')
        lane=[r for r in pending if (r['kind']=='live')==(row['kind']=='live')]
        keys=[r['id'] for r in lane if r['id']!=key]
        if body.before is not None and body.before not in keys:
            raise HTTPException(409,'Queue changed. Move sources within the same priority group.')
        keys.insert(keys.index(body.before) if body.before else len(keys),key)
        db.executemany('UPDATE night_sources SET position=? WHERE id=?',
                       [(r['position'],sid) for r,sid in zip(lane,keys)])
    wake.set()
    return summary()

@router.post('/{key}/retry')
def retry(key:str):
    with guard,connect() as db:
        row=db.execute('SELECT * FROM night_sources WHERE id=?',(key,)).fetchone()
        if not row or row['state'] not in ('failed','stopped') or key in checking:
            raise HTTPException(409,'Only failed or stopped sources can be retried.')
        ensure_unique(db,row['source'])
        db.execute("""UPDATE night_sources SET state='queued',next_try=0,attempts=0,
            retry_until=0,failures=0,finished=NULL,detail='Retry from saved progress' WHERE id=?""",(key,))
        run_if_paused(db)
    wake.set()
    return summary()

def resume_saved(job):
    """Reattach an older direct session without requesting new upload destinations."""
    key=job['id']
    with guard,connect() as db:
        row=db.execute('SELECT state FROM night_sources WHERE id=?',(key,)).fetchone()
        if row:return retry(key)
        if job['state'] not in ('error','stopped') or job.get('dismissed'):
            raise HTTPException(409,'This source is not available for retry.')
        identity=source_group(job['url'])
        ensure_unique(db,identity)
        fields={k:job[k] for k in smart.Request.model_fields if job.get(k) is not None}
        fields.update(creator_name=job.get('creator_override') or '',use_brave_session=False,brave_profile=None,
                      social_accounts=[],cleanup_uploaded=False)
        request=smart.Request.model_validate(fields)
        db.execute("""INSERT INTO night_sources(id,created,source,request,state,group_id,kind,position,marker)
            VALUES(?,?,?,?,?,?,?,(SELECT coalesce(max(position),0)+1 FROM night_sources),'resume')""",
            (key,time.time(),identity,request.model_dump_json(),'queued',request.group_id,request.source_kind))
        run_if_paused(db)
    wake.set()
    return summary()

def inhibit(enabled):
    global inhibitor
    if enabled and (inhibitor is None or inhibitor.poll() is not None):
        try:inhibitor=subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(os.getpid())])
        except OSError:logger.warning('Unable to prevent idle sleep')
    elif not enabled and inhibitor:
        if inhibitor.poll() is None:inhibitor.terminate()
        inhibitor.wait(timeout=3)
        inhibitor=None

def resources(root):
    from system_api import memory
    root=Path(root).expanduser()
    while not root.exists() and root!=root.parent:root=root.parent
    if shutil.disk_usage(root).free<4*1024**3:return 'Waiting for at least 4 GB of storage'
    if memory().get('warning'):return 'Waiting for memory to become available'
    try:
        report=subprocess.check_output(['/usr/bin/pmset','-g','therm'],timeout=3,text=True)
        if any(int(v)<85 for v in re.findall(r'CPU_(?:Speed_Limit|Scheduler_Limit)\s*=\s*(\d+)',report)):
            return 'Cooling down before the next segment'
    except (OSError,subprocess.SubprocessError):pass
    return ''

def checkpoint_pause(job):
    if not job.get('batch_id'):return False
    with connect() as db:deadline=db.execute('SELECT deadline FROM night_control').fetchone()[0]
    return bool(stop.is_set() or job.get('pause_requested') or deadline<=time.time() or resources(job['storage_root']))

def yield_recording(job):
    job['pause_requested']=True
    if job.get('yield_event'):job['yield_event'].set()


def retry_or_finish(row,detail,clips=0,reviews=0,*,exhausted=False):
    """Retry the same source and cursor. Another outage gets a new budget after progress."""
    key=row['id']
    now=time.time()
    issue=access_issue(detail)
    job=smart.jobs.get(key) or {}
    remote=row['kind']!='local'
    mark=json.dumps([job.get('next_index',0),bool(job.get('analysis_complete')),clips,reviews])
    progressed=dict(row).get('marker') not in (None,mark,'resume')
    failures=0 if progressed else row['failures']
    until=0 if progressed else row['retry_until']
    fields=dict(detail=detail,clips=clips,reviews=reviews,marker=mark,finished=None)
    logger.warning('Source %s attempt %d: %s',key,row['attempts']+1,detail)
    if issue in ('verification','restricted') and remote:
        hold(key,detail,clips,reviews)
        return
    terminal=exhausted or any(token in detail.lower() for token in (
        'protected','already active','changed since','user cancelled','recovery failed','recovery deadline',
        'queue is full. captured','no accessible live stream','removed. choose','choose an existing',
        'changed. start a new','not live right now','manual reconnection required'))
    delay=None
    if not terminal and smart.live.network_error(detail) and issue!='rate_limit':
        until=until or now+OUTAGE_SECONDS
        if now<until:
            # One last attempt near the end of the recovery window.
            delay=min(30,until-now)
    elif not terminal and failures<MAX_RETRIES:
        failures+=1
        until=0
        delay=30*failures
        if issue=='rate_limit':
            delay=max(delay,smart.live._youtube_retry_at-time.monotonic()+1)
    if delay is None:
        if until and now>=until:fields['detail']='Connection did not recover within 8 minutes. '+detail
        fields.update(state='failed',finished=now,next_try=0,retry_until=0)
    else:
        fields.update(state='waiting',attempts=row['attempts']+1,retry_until=until,next_try=now+delay,failures=failures)
    update(key,**fields)


def finish(row,job,v):
    if v['status']=='completed':
        import recording_cache
        recording_cache.cleanup(job)
    if v['status']=='failed':
        retry_or_finish(row,' '.join([v['detail'],*v['caption_errors']]).strip(),v['captioned'],v['review_pending'],
                        exhausted=(v.get('connection') or {}).get('status')=='Recovery failed')
    else:
        update(row['id'],state=v['status'],detail=v['detail'],clips=v['captioned'],reviews=v['review_pending'],
               finished=time.time(),next_try=0,retry_until=0)
    with connect() as db:
        final=db.execute('SELECT state FROM night_sources WHERE id=?',(row['id'],)).fetchone()
    if final and final['state'] in FINAL:
        import report
        report.finished(job,final['state'])


def classify(row,token):
    """A metadata-only check can identify a live broadcast even behind a long recording."""
    key=row['id']
    request=json.loads(row['request'])
    try:
        info=smart.recording_info(request,automatic=True)
        if not info:raise ValueError('No video metadata. Check your connection or choose a recording.')
        if info.get('has_drm'):raise ValueError('Protected recording. Choose a permitted local recording.')
        kind='live' if info.get('is_live') or info.get('live_status')=='is_live' else 'video'
        data=smart.live.live_playback(info) if kind=='live' else {
            k:info.get(k) for k in ('id','title','channel','channel_id','uploader','uploader_id',
                                    'extractor_key','duration','live_status','is_live')}
    except Exception as exc:
        error=pipeline.error_text(exc)
    else:error=None
    with guard:
        if probing.get(key) is not token:return
        probing.pop(key,None)
        try:
            if error:retry_or_finish(row,error)
            else:
                # Never persist signed URLs, platform headers or raw response data.
                smart.probed[key]=(time.monotonic(),kind,data)
                update(key,kind=kind,state='queued',detail='',next_try=0,retry_until=0,failures=0,marker=None)
        finally:wake.set()


def cooldown(row):
    if row['kind']=='local':return 0
    host=urlparse(json.loads(row['request'])['url']).hostname or ''
    if 'twitch.tv' in host:return 0
    return max(0,smart.live._youtube_retry_at-time.monotonic())


def dispatch(row):
    key=row['id']
    try:
        request=smart.Request.model_validate_json(row['request'])
        request.source_kind=row['kind']
        smart.recover_jobs(request.storage_root)
        job=smart.jobs.get(key)
        if job and job.get('dismissed'):raise ValueError('Removed. Choose a new source.')
        update(key,state='running',detail='',next_try=0)
        if job is None:
            if row['marker']=='resume':
                raise ValueError('The saved session is missing. Restore its folder or add it again.')
            smart.begin_source(request,key)
        elif job['state'] in ('stopped','error'):
            job.pop('pause_requested',None)
            job['batch_id']=key
            if job.get('source_kind')=='live' and job.get('archive') and not job.get('interrupted_tail'):
                smart.reconnect(key)
            else:smart.resume_source(key,night=True)
        else:
            retry_exports(key)
            v=smart.view(job)
            if not v['rendering']:finish(row,job,v)
    except Exception as exc:
        retry_or_finish(row,pipeline.error_text(exc),row['clips'],row['reviews'])


def retry_exports(key):
    for render in pipeline.render_states(key).values():
        if render['state'] in ('failed','interrupted'):
            job_queue.retry(render['job_id'])


def collect(row,deadline):
    """Return True while the source still owns a slot, including its final renders."""
    key=row['id']
    smart.recover_jobs(json.loads(row['request'])['storage_root'])
    job=smart.jobs.get(key)
    if not job:
        # Crash between claiming the row and persisting the source.
        update(key,state='queued')
        return False
    v=smart.view(job)
    if job['state']=='processing' or v['rendering']:
        if deadline<=time.time() and job.get('source_kind')!='live':yield_recording(job)
        return True
    if job['state']=='stopped':
        # On restart a freshly loaded event is clear. Only an explicit stop
        # on this run should retire a row still owned by the queue.
        if (job.get('paused_at_checkpoint') or job.get('pause_requested')
                or (job.get('stop') is not None and not job['stop'].is_set())):
            update(key,state='queued',detail='Saved progress',marker='resume',retry_until=0,next_try=0,failures=0)
        else:
            update(key,state='stopped',finished=time.time(),detail='Stopped by user',clips=v['captioned'],
                   reviews=v['review_pending'],retry_until=0)
        return False
    interrupted=any(r['state']=='interrupted' for r in pipeline.render_states(key).values())
    if job['phase']=='Interrupted' or (interrupted and job['state']=='complete'):
        update(key,state='queued',detail='Resuming saved work',marker='resume',retry_until=0,next_try=0,failures=0)
    else:finish(row,job,v)
    return False


def tick():
    import server,inference
    now=time.time()
    with connect() as db:
        deadline=db.execute('SELECT deadline FROM night_control').fetchone()[0]
        rows=[dict(r) for r in db.execute("""SELECT * FROM night_sources
            WHERE state IN ('running','queued','waiting') ORDER BY position,created""")]
    for key,(created,_,_) in list(smart.probed.items()):
        if time.monotonic()-created>60:smart.probed.pop(key,None)
    if not rows:
        inhibit(False)
        if deadline:control('Queue finished',0)
        return
    running=[]
    changed=False
    for row in rows:
        if row['state']=='running':
            if collect(row,deadline):running.append(row)
            else:changed=True
    if changed:
        wake.set()
        return
    if deadline<=now:
        inhibit(bool(running))
        control(('Queue paused. Live capture continues.' if any(r['kind']=='live' for r in running)
                 else 'Saving progress before pausing' if running else
                 'Time limit reached. Progress saved.' if deadline else 'Paused. Progress saved.'),0)
        return
    inhibit(True)
    pending=[]
    for r in rows:
        if r['state']=='running' or r['id'] in checking:continue
        if r['retry_until'] and r['next_try']<=now and now>=r['retry_until']:
            update(r['id'],state='failed',finished=now,next_try=0,retry_until=0,
                   detail='Connection did not recover within 8 minutes. '+r['detail'])
            wake.set()
            return
        if r['next_try']<=now and (wait:=cooldown(r))>0:
            update(r['id'],state='waiting',next_try=now+wait+1,detail='YouTube rate limit. Waiting for the pause to end.')
            wake.set()
            return
        if r['kind']=='auto' and r['next_try']<=now:
            if not probing:
                token=object()
                probing[r['id']]=token
                threading.Thread(target=classify,args=(r,token),name='clipforge-link-check',daemon=True).start()
        pending.append(r)
    live=next((r for r in pending if r['kind']=='live' and r['next_try']<=now),None)
    working=[j for j in list(smart.jobs.values()) if j['state']=='processing']
    if live:
        for j in working:
            if j.get('batch_id') and j.get('source_kind')!='live':
                yield_recording(j)
        if len(working)>=3:
            control('Waiting for a free live capture slot')
            return
        target=live
    elif running or working:
        phases=[smart.jobs[r['id']].get('phase') if smart.jobs[r['id']]['state']=='processing'
                else 'Checking final exports' for r in running]
        control(' · '.join(str(p) for p in phases if p) or 'Waiting for the current source')
        return
    elif probing or checking:
        control('Checking links for live broadcasts')
        return
    else:
        # A provider cooldown should not starve work on another service or a local file.
        target=next((r for r in pending if r['kind']!='auto' and
                     not (r['next_try']>now and access_issue(r['detail'])=='rate_limit')),None)
        if not target or target['next_try']>now:
            control('Waiting to retry a source')
            return
    if model_lab.active() or (server.model is None and not inference.switching.is_set()):
        control('Waiting for local model setup')
        return
    reason=resources(json.loads(target['request'])['storage_root'])
    if reason:
        control(reason)
        return
    dispatch(target)
    wake.set()


def loop():
    while not stop.is_set():
        try:
            with guard:tick()
        except Exception as exc:
            logger.exception('Overnight scheduler paused')
            control('Queue paused. '+pipeline.error_text(exc),0)
            inhibit(False)
        wake.wait(3)
        wake.clear()
    inhibit(False)

def launch():
    global worker
    if worker and worker.is_alive():return
    stop.clear()
    worker=threading.Thread(target=loop,name='clipforge-overnight',daemon=True)
    worker.start()

def shutdown():
    stop.set()
    wake.set()
    if worker:worker.join(timeout=5)
