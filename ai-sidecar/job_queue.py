"""Durable bounded local work queue. Interruptions require explicit retry."""
import json,time,uuid,threading,hashlib
from fastapi import APIRouter,HTTPException
import quality_store as store
router=APIRouter(prefix='/jobs');handlers={};active={};guard=threading.RLock();wake=threading.Event();shutdown=threading.Event();worker=None

def connect():
 db=store.connect();db.executescript('''CREATE TABLE IF NOT EXISTS pipeline_jobs(id TEXT PRIMARY KEY,kind TEXT NOT NULL,state TEXT NOT NULL,payload TEXT NOT NULL,fingerprint TEXT NOT NULL,priority INTEGER NOT NULL DEFAULT 0,progress REAL NOT NULL DEFAULT 0,result TEXT,error TEXT,created REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS jobs_render_candidate ON pipeline_jobs(json_extract(payload,'$.candidate_id'),created) WHERE kind='render';
 CREATE INDEX IF NOT EXISTS jobs_state ON pipeline_jobs(state,priority,created);
 CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY,applied REAL NOT NULL);''')
 store.group_column(db,'pipeline_jobs')
 db.execute('INSERT OR IGNORE INTO schema_migrations VALUES(2,?)',(time.time(),));db.commit();return db

def update(key,**values):
 allowed={'state','progress','result','error'}
 if not set(values)<=allowed:raise ValueError('Invalid job update')
 values['updated']=time.time()
 if values.get('result') is not None:values['result']=json.dumps(values['result'])
 with connect() as db:db.execute('UPDATE pipeline_jobs SET '+','.join(k+'=?' for k in values)+' WHERE id=?',(*values.values(),key))

@router.get('')
def jobs():
 with connect() as db:rows=db.execute("SELECT id,kind,state,priority,progress,result,error,created,updated,group_id,json_extract(payload,'$.candidate_id') AS candidate_id,json_extract(payload,'$.preview') AS preview FROM pipeline_jobs ORDER BY created DESC LIMIT 200").fetchall()
 return [dict(r)|{'result':json.loads(r['result']) if r['result'] else None} for r in rows]

def enqueue(kind,payload,priority=0):
 if kind not in handlers:raise ValueError('Unsupported job kind')
 if kind=='render' and payload.get('record',{}).get('group_id'):
  payload=dict(payload,group_id=payload['record']['group_id'])
 raw=json.dumps(payload,sort_keys=True,allow_nan=False);fingerprint=hashlib.sha256((kind+raw).encode()).hexdigest()
 with guard,connect() as db:
  if kind=='render' and db.execute("SELECT 1 FROM quality_candidates WHERE id=? AND state='removed'",(payload.get('candidate_id'),)).fetchone():
   raise HTTPException(409,'This session was removed. Refresh My clips.')
  old=db.execute("SELECT id FROM pipeline_jobs WHERE fingerprint=? AND state IN ('queued','running')",(fingerprint,)).fetchone()
  if old:return {'id':old['id'],'existing':True}
  count=db.execute("SELECT COUNT(*) FROM pipeline_jobs WHERE state IN ('queued','running')").fetchone()[0]
  if count>=20:raise HTTPException(409,'Export queue is full; wait for current jobs or cancel some')
  key=uuid.uuid4().hex;now=time.time()
  db.execute('INSERT INTO pipeline_jobs(id,kind,state,payload,fingerprint,priority,created,updated,group_id) VALUES(?,?,?,?,?,?,?,?,?)',(key,kind,'queued',raw,fingerprint,priority,now,now,payload.get('group_id')))
 wake.set();return {'id':key,'existing':False}

@router.post('/{key}/cancel')
def cancel(key:str):
 with guard,connect() as db:
  row=db.execute('SELECT state FROM pipeline_jobs WHERE id=?',(key,)).fetchone()
  if not row:raise HTTPException(404,'Job not found')
  if row['state']=='queued':update(key,state='cancelled')
  elif key in active:active[key].set()
 return {'requested':True}

@router.post('/{key}/retry')
def retry(key:str):
 with guard,connect() as db:
  row=db.execute('SELECT state,kind FROM pipeline_jobs WHERE id=?',(key,)).fetchone()
  if not row:raise HTTPException(404,'Job not found')
  if row['kind'] in ('training','compatibility','model-evaluation'):
   import model_lab
   model_lab.idle()
  if row['state'] not in ('failed','cancelled','interrupted'):raise HTTPException(409,'Only stopped or failed jobs can be retried')
  if db.execute("SELECT COUNT(*) FROM pipeline_jobs WHERE state IN ('queued','running')").fetchone()[0]>=20:raise HTTPException(409,'Queue is full')
  update(key,state='queued',error=None,progress=0)
 wake.set();return {'id':key}

def loop():
 while not shutdown.is_set():
  with guard,connect() as db:
   row=db.execute("SELECT * FROM pipeline_jobs WHERE state='queued' ORDER BY priority DESC,created LIMIT 1").fetchone()
   if row:
    key=row['id'];event=threading.Event();active[key]=event;update(key,state='running',error=None)
  if not row:wake.wait(.5);wake.clear();continue
  try:
   result=handlers[row['kind']](json.loads(row['payload']),event,lambda p:update(key,progress=max(0,min(.99,p))))
   update(key,state='cancelled' if event.is_set() else 'complete',progress=1,result=result)
   if row['kind']=='render' and not event.is_set():
    payload=json.loads(row['payload'])
    if not payload.get('preview') and payload.get('candidate_id'):
     import recording_cache
     recording_cache.after_render(payload['candidate_id'])
  except Exception as exc:
   # A shutdown can interrupt FFmpeg even after analysis has been saved.
   # Keep this distinct from a user's deliberate Cancel.
   state='cancelled' if event.is_set() else 'failed'
   if shutdown.is_set() and row['kind']=='render' and event.is_set():state='interrupted'
   update(key,state=state,error=str(exc)[:1000])
  finally:
   with guard:active.pop(key,None)

def start():
 global worker
 if worker and worker.is_alive():return
 with connect() as db:db.execute("UPDATE pipeline_jobs SET state='interrupted',error='Application stopped during this job; source preserved. Retry when ready.' WHERE state='running'")
 shutdown.clear();worker=threading.Thread(target=loop,name='clipforge-exports',daemon=True);worker.start()

def stop():
 shutdown.set();wake.set()
 with guard:
  for event in active.values():event.set()
 if worker:worker.join(timeout=40)
