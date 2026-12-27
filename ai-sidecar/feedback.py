"""Append-only local feedback and reproducible source-grouped datasets. No training."""
import json,hashlib,time,uuid
from pathlib import Path
from collections import Counter,defaultdict
from typing import Literal
from pydantic import Field,model_validator
from fastapi import APIRouter,HTTPException
from quality import Strict,SCHEMA_VERSION,Edit,validate_words,ContentType
from editing import EditDecision,Word,validate_plan
import quality_store as store
router=APIRouter(prefix='/feedback')
REASONS=['Boring moment','Missing buildup','Climax cut off','Missing streamer reaction','Incorrect timestamps','Excessive duration','Insufficient context','Poor captions','Poor cropping','Unnecessary editing effects','Duplicate clip','Missing footage','Other']

def connect():
    db=store.connect()
    db.executescript('''CREATE TABLE IF NOT EXISTS quality_feedback(id INTEGER PRIMARY KEY AUTOINCREMENT,candidate_id TEXT NOT NULL,body TEXT NOT NULL,created REAL NOT NULL);
    CREATE TRIGGER IF NOT EXISTS preserve_feedback_update BEFORE UPDATE ON quality_feedback BEGIN SELECT RAISE(ABORT,'Feedback is append-only'); END;
    CREATE TRIGGER IF NOT EXISTS preserve_feedback_delete BEFORE DELETE ON quality_feedback BEGIN SELECT RAISE(ABORT,'Feedback is append-only'); END;
    CREATE TABLE IF NOT EXISTS quality_exports(version TEXT PRIMARY KEY,manifest TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS feedback_candidate_latest ON quality_feedback(candidate_id,id DESC);''')
    return db

class Feedback(Strict):
    status: Literal['approved','rejected']
    rating: int|None=Field(None,ge=1,le=5)
    start: float=Field(ge=0)
    end: float=Field(gt=0)
    reasons: list[str]=Field(default_factory=list,max_length=13)
    note: str=Field(default='',max_length=2000)
    editing: Edit|None=None
    edit_decision: EditDecision|None=None
    captions: list[Word]|None=Field(None,max_length=10000)
    corrected_content: ContentType|None=None
    training_authorized: bool=False
    commercial_authorized: bool=False
    game: str=Field(default="",max_length=100)
    @model_validator(mode='after')
    def valid(self):
        if self.start>=self.end:raise ValueError('Start must precede end')
        if set(self.reasons)-set(REASONS):raise ValueError('Unknown rejection reason')
        if self.status=='rejected' and not self.reasons:raise ValueError('Choose at least one rejection reason')
        return self


def latest_feedback(key):
    with connect() as db:r=db.execute('SELECT body FROM quality_feedback WHERE candidate_id=? ORDER BY id DESC LIMIT 1',(key,)).fetchone()
    return json.loads(r[0]) if r else None


def validate_feedback(record,f):
    if f.captions is not None:validate_words([w.model_dump() for w in f.captions],record['available_end']-record['available_start'])
    if f.edit_decision and f.status=='approved':validate_plan(f.edit_decision,f.start,f.end,record)
    if not record['available_start']<=f.start<f.end<=record['available_end']:raise ValueError('Corrected timestamps exceed retained source window')
    if f.status=='approved':
        if any(f.start<b and f.end>a for a,b in (record.get('gaps') or [])):raise ValueError('Approved interval cannot cross missing footage')
        director=record.get('director')
        if director:
            origin=record['source_origin']
            if not f.start<=origin+director['climax']<=origin+director['payoff_end']<=f.end:raise ValueError('Correction removes the identified climax/payoff; reject and mark incorrect timestamps instead')
            if record.get('settings',{}).get('preserve_reaction',True) and director.get('reaction_end') is not None and origin+director['reaction_end']>f.end:raise ValueError('Correction removes the identified reaction')

@router.post('/{key}')
def save(key:str,f:Feedback):
    row=store.candidate(key)
    if not row:raise HTTPException(404,'Candidate not found')
    try:validate_feedback(row['original'],f)
    except ValueError as e:raise HTTPException(422,str(e)) from None
    if f.status=='approved' and not Path(row['asset'] or '').is_file():raise HTTPException(409,'Source footage missing; cannot approve for rendering')
    with connect() as db:db.execute('INSERT INTO quality_feedback(candidate_id,body,created) VALUES(?,?,?)',(key,f.model_dump_json(),time.time()))
    store.update_candidate(key,f.status)
    return {'saved':True,'feedback':f.model_dump()}

@router.get('/records')
def records():
    with connect() as db:rows=db.execute('SELECT candidate_id,body,id FROM quality_feedback ORDER BY id').fetchall()
    return [dict(r)|{'body':json.loads(r['body'])} for r in rows]

class Missing(Strict):
    reference_id: str
    start: float=Field(ge=0)
    end: float=Field(gt=0)
    note: str=Field(min_length=1,max_length=2000)

@router.post('/missing/add')
def missing(request:Missing):
    row=store.candidate(request.reference_id)
    if not row:raise HTTPException(404,'Choose a candidate from the same retained source window')
    original=row['original']
    f=Feedback(status='approved',start=request.start,end=request.end,note=request.note)
    check=dict(original);check.pop('director',None)
    try:validate_feedback(check,f)
    except ValueError as e:raise HTTPException(422,str(e)) from None
    if not Path(row['asset'] or '').is_file():raise HTTPException(409,'Source window unavailable')
    record=dict(original,start=request.start,end=request.end,event_key='human-missed-'+uuid.uuid4().hex,
        title='Human-marked missed highlight',human_missing=True,detector=None,raw_detector=None,director=None,raw_director=None,edit=None,raw_editor=None,score=None)
    if original.get('auto_framing'):
        from auto_framing import video_regions
        from quality import FramingPolicy
        try:
            plan=video_regions(Path(row['asset']),request.start-original['source_origin'],request.end-original['source_origin'],
                dict(original.get('scene') or {},type=original.get('content_type','general')),
                words=original['transcript'],policy=FramingPolicy.model_validate(original['settings'].get('framing',{})))
        except (ValueError,RuntimeError,OSError):
            plan=dict(mode='fit',regions=None,reason='Tracking unavailable for this selection. Review the full frame.')
        record.update(auto_framing=plan,source_regions=plan['regions'])
    key=store.add_candidate(record,'ready for review',row['asset'])
    save(key,f)
    return {'id':key}


def split_for(session):
    value=int(hashlib.sha256(session.encode()).hexdigest()[:8],16)%100
    return 'train' if value<80 else ('validation' if value<90 else 'test')


def latest_feedback_map():
    with connect() as db:
        rows=db.execute('SELECT f.candidate_id,f.body FROM quality_feedback f JOIN (SELECT candidate_id,MAX(id) id FROM quality_feedback GROUP BY candidate_id) latest ON f.id=latest.id').fetchall()
    return {r['candidate_id']:json.loads(r['body']) for r in rows}


def regeneration_counts():
    # An export is an action, never a positive or negative rating.
    with connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pipeline_jobs'").fetchone():return {}
        rows=db.execute("""SELECT json_extract(payload,'$.candidate_id') AS candidate, COUNT(*) AS total
            FROM pipeline_jobs WHERE kind='render' AND state='complete'
            AND COALESCE(json_extract(payload,'$.preview'),0)=0 GROUP BY candidate HAVING COUNT(*)>1""").fetchall()
    return {r['candidate']:r['total']-1 for r in rows}

def dataset_rows(candidate_rows=None,feedback_map=None):
    regenerations=regeneration_counts()
    result=[];seen=set();comparable=defaultdict(list);skipped=Counter()
    candidate_rows=store.candidates() if candidate_rows is None else candidate_rows
    feedback_map=latest_feedback_map() if feedback_map is None else feedback_map
    for row in sorted(candidate_rows,key=lambda r:r['id']):
        f=feedback_map.get(row['id']);p=row['original']
        if not f:continue
        try:
            f=Feedback.model_validate(f);validate_feedback(p,f)
            if not f.training_authorized:raise ValueError('training rights not confirmed')
            required=('session_id','transcript','features','settings','model','pipeline_version','prompt_version','schema_version')
            if any(k not in p for k in required):raise ValueError('missing fields')
            if not p['transcript']:raise ValueError('empty transcript')
            validate_words(p['transcript'],p['available_end']-p['available_start'])
            if not Path(row['asset'] or '').is_file():raise ValueError('missing source footage')
            if f.status=='approved' and f.rating is not None and f.rating<3:raise ValueError('low rated approval')
            if any(f.start<b and f.end>a for a,b in (p.get('gaps') or [])):raise ValueError('missing footage')
        except (ValueError,KeyError):skipped['invalid_or_missing']+=1;continue
        # No names, local filesystem paths, URLs or optional personal notes in ML inputs.
        group=p.get('source_group') or p['session_id']
        session=hashlib.sha256(group.encode()).hexdigest()
        from features import for_model
        inputs={'predicted_content':p.get('content_type'),'original_regions':p.get('source_regions'),'visual_layout':p.get('auto_framing'),'transcript':p['transcript'],'features':for_model(p['features']),'chat':p.get('chat'),
            'available_start':p['available_start'],'available_end':p['available_end'],'source_origin':p['source_origin'],'proposed_start':p['start'],'proposed_end':p['end'],
            'gaps':(p.get('gaps') or []),'settings':p['settings'],'model':p['model'],'prompt_version':p['prompt_version'],'pipeline_version':p['pipeline_version']}
        fingerprint=hashlib.sha256(json.dumps({k:v for k,v in inputs.items() if k not in ('proposed_start','proposed_end')},sort_keys=True).encode()).hexdigest()
        output={'highlight':f.status=='approved','start':f.start,'end':f.end,'reasons':f.reasons}
        key=(session,f.start,f.end,f.status)
        if key in seen:skipped['duplicate']+=1;continue
        seen.add(key)
        common={'regenerations':regenerations.get(row['id'],0),'test_fixture':bool(p.get('test_fixture',False)),'sample_id':row['id'],'schema_version':SCHEMA_VERSION,'commercial_authorized':f.commercial_authorized,'game':f.game,'session_group':session,'split':split_for(group),'input':inputs}
        result.append(common|{'task':'highlight_detection','input':inputs|{'proposed_start':p['start'],'proposed_end':p['end']},'output':output})
        if f.corrected_content:
            result.append(common|{'task':'content_classification','output':{'content_type':f.corrected_content}})
        if f.status=='approved':
            result.append(common|{'task':'boundary_correction','input':inputs|{'proposed_start':p['start'],'proposed_end':p['end']},'output':{'start':f.start,'end':f.end}})
            if f.captions is not None and [w.model_dump() for w in f.captions]!=p['transcript']:
                result.append(common|{'task':'caption_correction','output':{'words':[w.model_dump() for w in f.captions]}})
            if f.edit_decision:result.append(common|{'task':'editing','output':f.edit_decision.model_dump(exclude={'output_folder','posting'})})
            elif f.editing:result.append(common|{'task':'editing','output':f.editing.model_dump()})
        comparable[(session,fingerprint)].append((common,output,f))
    for group in comparable.values():
        good=[r for r in group if r[2].status=='approved'];bad=[r for r in group if r[2].status=='rejected']
        for a,b in zip(good,bad):result.append(a[0]|{'input':{k:v for k,v in a[0]['input'].items() if k not in ('proposed_start','proposed_end')},'task':'preference','chosen':a[1],'rejected':b[1]})
    result.sort(key=lambda r:(r['session_group'],r['sample_id'],r['task']))
    return result,dict(skipped)

class ExportRequest(Strict):
    folder: str|None=None

@router.post('/datasets/export')
def export_dataset(request:ExportRequest|None=None):
    rows,skipped=dataset_rows()
    if not rows:raise HTTPException(409,'No validated reviewed examples with available source footage yet')
    payload=''.join(json.dumps(r,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n' for r in rows)
    digest=hashlib.sha256(payload.encode()).hexdigest()
    destination=Path(request.folder).expanduser() if request and request.folder else Path.home()/'Movies/ClipForge/Datasets'
    if not destination.is_absolute():raise HTTPException(422,'Choose an absolute dataset folder')
    root=destination/('schema-1-'+digest[:16]);root.mkdir(parents=True,exist_ok=True)
    for split in ('train','validation','test'):
        text=''.join(json.dumps(r,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n' for r in rows if r['split']==split)
        tmp=root/(split+'.tmp');tmp.write_text(text);tmp.replace(root/(split+'.jsonl'))
    manifest={'version':digest,'schema_version':SCHEMA_VERSION,'examples':len(rows),'skipped':skipped,'split_policy':'sha256 source-session 80/10/10; small datasets can have empty splits','files':['train.jsonl','validation.jsonl','test.jsonl']}
    (root/'manifest.json').write_text(json.dumps(manifest,sort_keys=True,indent=2))
    with connect() as db:db.execute('INSERT OR REPLACE INTO quality_exports VALUES(?,?)',(digest,json.dumps(manifest)))
    return manifest|{'folder':str(root)}

@router.get('/analytics/summary')
def analytics():
    reviews=[];presets=defaultdict(lambda:Counter());configs=defaultdict(lambda:Counter());reasons=Counter();errors=[];ratings=[]
    candidate_rows=store.candidates();feedback_map=latest_feedback_map()
    for row in candidate_rows:
        f=feedback_map.get(row['id'])
        if not f:continue
        p=row['original'];reviews.append(f)
        name=p.get('preset','unknown');presets[name][f['status']]+=1
        conf=hashlib.sha256(json.dumps(p.get('settings',{}),sort_keys=True).encode()).hexdigest()[:12];configs[conf][f['status']]+=1
        reasons.update(f['reasons'])
        if f.get('rating') is not None:ratings.append(f['rating'])
        errors.append((abs(f['start']-p['start']),abs(f['end']-p['end'])))
    count=len(reviews);approved=sum(r['status']=='approved' for r in reviews)
    examples,skipped=dataset_rows(candidate_rows,feedback_map)
    with connect() as db:exports=db.execute('SELECT COUNT(*) FROM quality_exports').fetchone()[0]
    processing=[r['original']['processing_seconds'] for r in candidate_rows if r['original'].get('processing_seconds') is not None]
    return {'reviewed':count,'approved':approved,'rejected':count-approved,'approval_rate':approved/count if count else None,
        'average_rating':sum(ratings)/len(ratings) if ratings else None,
        'correction_rate':sum(a>0 or b>0 for a,b in errors)/count if count else None,
        'average_start_error':sum(a for a,b in errors)/count if count else None,'average_end_error':sum(b for a,b in errors)/count if count else None,
        'incomplete_rate':sum(any(x in r['reasons'] for x in ('Climax cut off','Missing streamer reaction','Missing buildup')) for r in reviews)/count if count else None,
        'reasons':dict(reasons),'presets':dict(presets),'configurations':dict(configs),'validated_examples':len(examples),'exports':exports,
        'peak_process_memory_mb':max([r['original'].get('peak_process_memory_mb',0) for r in candidate_rows] or [0]),'average_processing_seconds':sum(processing)/len(processing) if processing else None,'skipped':skipped,'rejection_reasons':REASONS}
