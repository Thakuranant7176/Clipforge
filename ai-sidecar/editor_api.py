"""Editor drafts and queued renders; retained files are addressed only by candidate/job IDs."""
import json,time
from pathlib import Path
from caption_preview import CaptionSample,render_caption_preview
from fastapi import APIRouter,HTTPException
from fastapi.responses import FileResponse
from pydantic import Field
from quality import Strict,validate_words
from editing import EditDecision,Word,Crop,validate_plan,presets
import quality_store as store
import job_queue
router=APIRouter(prefix='/editor')

def candidate(key):
 row=store.candidate(key)
 if row is None:raise HTTPException(404,'Candidate not found')
 return row|{'source_exists':store.available(row['asset']),
     'output_exists':store.available(row['output'])}

def connect():
 db=store.connect();db.executescript('''CREATE TABLE IF NOT EXISTS edit_revisions(id INTEGER PRIMARY KEY AUTOINCREMENT,candidate_id TEXT NOT NULL,body TEXT NOT NULL,created REAL NOT NULL);
 CREATE TRIGGER IF NOT EXISTS preserve_edit_update BEFORE UPDATE ON edit_revisions BEGIN SELECT RAISE(ABORT,'Edit revisions are immutable'); END;''');return db

class Submission(Strict):
 start:float=Field(ge=0)
 end:float=Field(gt=0)
 edit:EditDecision
 words:list[Word]|None=Field(None,max_length=10000)
 preview:bool=False

class FrameRequest(Strict):
 edit:EditDecision
 position:float=Field(ge=0)
 width:int=Field(ge=2,le=32768)
 height:int=Field(ge=2,le=32768)

@router.post('/{key}/framing')
def framing(key:str,request:FrameRequest):
 from panel_geometry import frame_geometry
 p=candidate(key)['original']
 try:
  return frame_geometry(request.edit,p,request.position,(request.width,request.height))
 except ValueError as exc:
  raise HTTPException(422,str(exc)) from None

def updated_camera(row):
 # The old automatic camera suggestions were padded face estimates. Recheck
 # the retained window, keeping the original prediction and user edits intact.
 p=row['original'];plan=p.get('auto_framing') or {}
 if plan.get('panel_version') or not row['source_exists']:return p
 from context_ai import gameplay_inset
 scene=p.get('scene') or {}
 settings=p.get('settings') or {}
 check_inset=(plan.get('mode')=='fit' and p.get('source_raw') and p.get('output_mode')!='highlights'
              and settings.get('shape')=='vertical' and settings.get('content_type')=='auto'
              and scene.get('method')=='Qwen vision' and gameplay_inset(scene))
 if plan.get('mode')!='split' and not check_inset:return p
 from auto_framing import video_regions
 origin=p['source_origin']
 try:
  fresh=video_regions(row['asset'],p['start']-origin,p['end']-origin,dict(p.get('scene') or {},type='gaming'))
 except (RuntimeError,ValueError,OSError):
  return p
 if fresh.get('mode')=='split':
  if check_inset:
   if not fresh.get('measured_edges'):return p
   return dict(p,content_type='gaming',source_regions=fresh['regions'],auto_framing=fresh)
  return dict(p,source_regions=fresh['regions'],auto_framing=fresh)
 return p

def validate(key,request):
 row=candidate(key);p=row['original']
 try:
  validate_plan(request.edit,request.start,request.end,p)
  if request.words is not None:validate_words([w.model_dump() for w in request.words],p['available_end']-p['available_start'])
 except ValueError as e:raise HTTPException(422,str(e)) from None
 if not Path(row['asset'] or '').is_file():raise HTTPException(409,'Retained source is missing')
 return row

@router.get('/{key}')
def read(key:str):
 row=candidate(key);p=row['original']
 from editing import default_edit
 suggested=updated_camera(row)
 edit=default_edit(suggested)
 with connect() as db:revisions=db.execute('SELECT id,body,created FROM edit_revisions WHERE candidate_id=? ORDER BY id DESC',(key,)).fetchall()
 from feedback import latest_feedback
 fb=latest_feedback(key)
 default={'start':p['start'],'end':p['end'],'edit':edit.model_dump(),'words':[{k:w[k] for k in ('start','end','text')} for w in p['transcript'] if w['end']>w['start']],'preview':False}
 if fb:default.update(start=fb['start'],end=fb['end'])
 if fb and fb.get('edit_decision'):default['edit']=fb['edit_decision']
 if fb and fb.get('captions') is not None:default['words']=fb['captions']
 return {'prediction_edit':edit.model_dump(),'candidate':row,'frame_reason':(suggested.get('auto_framing') or {}).get('reason'),'draft':json.loads(revisions[0]['body']) if revisions else default,'revisions':[{'id':r['id'],'created':r['created'],'draft':json.loads(r['body'])} for r in revisions],'presets':presets(),'feedback':fb}

@router.post('/{key}/draft')
def save_draft(key:str,request:Submission):
 validate(key,request)
 with connect() as db:cursor=db.execute('INSERT INTO edit_revisions(candidate_id,body,created) VALUES(?,?,?)',(key,request.model_dump_json(),time.time()));revision=cursor.lastrowid
 return {'revision':revision}

@router.get('/{key}/source')
def source(key:str):
 row=candidate(key);path=Path(row['asset'] or '')
 if not path.is_file():raise HTTPException(404,'Source footage unavailable')
 return FileResponse(path,media_type='video/mp4')

@router.get('/renders/{job_id}/media')
def rendered(job_id:str):
 job=next((r for r in job_queue.jobs() if r['id']==job_id),None)
 if not job or job['state']!='complete' or not job['result']:raise HTTPException(404,'Render not ready')
 path=Path(job['result']['path'])
 if not path.is_file():raise HTTPException(404,'Rendered file missing')
 return FileResponse(path,media_type='video/mp4')

@router.post('/{key}/render')
def enqueue(key:str,request:Submission):
 row=validate(key,request)
 from feedback import latest_feedback
 fb=latest_feedback(key)
 if not request.preview:
  if not fb or fb['status']!='approved':raise HTTPException(409,'Save your approval before exporting')
  # Normalize stored revisions before comparison. JSON stringifies shot indices
  # and older approved edits predate per-shot overrides.
  approved=EditDecision.model_validate(fb['edit_decision']) if fb.get('edit_decision') else None
  if (fb['start'],fb['end'],approved,fb.get('captions'))!=(request.start,request.end,request.edit,[w.model_dump() for w in request.words] if request.words is not None else None):
   raise HTTPException(409,'Edits changed after approval. Save approval for this version before export')
 payload={'candidate_id':key,'record':row['original'],'asset':row['asset'],'start':request.start,'end':request.end,'edit':request.edit.model_dump(),'words':[w.model_dump() for w in request.words] if request.words is not None else row['original']['transcript'],'preview':request.preview}
 return job_queue.enqueue('render',payload,priority=1 if request.preview else 0)

@router.post('/{key}/finalize')
def finalize(key:str,request:Submission):
 # Explicit local export selection is separate from a human quality rating.
 # Do not manufacture approval/training feedback when making a final file.
 row=validate(key,request)
 if request.preview:raise HTTPException(422,'Final clips cannot be previews')
 if row['state'] not in ('ready for review','validated','approved','exported'):
  raise HTTPException(409,'Choose a complete retained candidate before creating a final clip')
 from feedback import latest_feedback
 fb=latest_feedback(key)
 if fb and fb['status']=='rejected':raise HTTPException(409,'This clip was rejected; review it again before exporting')
 payload={'candidate_id':key,'record':row['original'],'asset':row['asset'],'start':request.start,'end':request.end,'edit':request.edit.model_dump(),'words':[w.model_dump() for w in request.words] if request.words is not None else row['original']['transcript'],'preview':False}
 # Retain exactly the camera placement the user chose when regenerating.
 # Approval, training consent and the export pointer remain independent.
 if row['original'].get('output_mode')=='highlights' or request.edit.layout in ('split','reaction','follow'):
  body=request.model_dump_json()
  with connect() as db:
   last=db.execute('SELECT body FROM edit_revisions WHERE candidate_id=? ORDER BY id DESC LIMIT 1',(key,)).fetchone()
   if not last or last['body']!=body:
    db.execute('INSERT INTO edit_revisions(candidate_id,body,created) VALUES(?,?,?)',(key,body,time.time()))
 return job_queue.enqueue('render',payload)

@router.get('/{key}/final')
def final_media(key:str):
 row=candidate(key)
 path=Path(row['output']) if row.get('output') else None
 if path is None or not path.is_file():raise HTTPException(404,'Final clip has not been created or is missing')
 return FileResponse(path,media_type='video/mp4')

class Batch(Strict):
 ids:list[str]=Field(min_length=1,max_length=20)

@router.post('/batch/export')
def batch_export(request:Batch):
 from feedback import latest_feedback
 queued=[];errors=[]
 for key in dict.fromkeys(request.ids):
  try:
   fb=latest_feedback(key)
   if not fb or fb['status']!='approved' or not fb.get('edit_decision'):raise HTTPException(409,'Save approval in Clip Editor before batch export')
   sub=Submission(start=fb['start'],end=fb['end'],edit=fb['edit_decision'],words=fb.get('captions'))
   queued.append({'candidate_id':key,**enqueue(key,sub)})
  except HTTPException as exc:errors.append({'candidate_id':key,'error':exc.detail})
 return {'queued':queued,'errors':errors}

# Short read-only style checks. No draft, job, posting or training records.

class CaptionCheck(Submission):
 position:float=Field(ge=0)

@router.post('/caption-sample')
def caption_sample(request:CaptionSample):
 return render_caption_preview(request)

@router.post('/{key}/caption-preview')
def caption_preview(key:str,request:CaptionCheck):
 return render_caption_preview(request,validate(key,request))
