"""Same authenticated local sidecar and validated candidate paths as the editor."""
import hashlib,json,time,subprocess
from typing import Literal
from fastapi import APIRouter,HTTPException
from pydantic import Field
import music_library as lib
import music_match as match
from editing import remap_words,validate_plan
from editor_api import Submission,validate
from quality import Strict

router=APIRouter(prefix='/music')

class Allowed(Strict):
    id:str
    allowed:bool

@router.get('')
def settings():
    with lib.connect() as db:
        return dict(options=lib.options(db),library=lib.tracks(db),catalog=list(lib.catalog().values()),moods=lib.MOODS,
            feedback=db.execute('SELECT count(*) FROM music_feedback').fetchone()[0],
            models=db.execute("SELECT count(*) FROM music_config WHERE name LIKE 'rank:%'").fetchone()[0])

@router.post('/settings')
def save(item:lib.Options):
    with lib.connect() as db:lib.write(db,'options',item.model_dump())
    return settings()

@router.post('/import')
def add(item:lib.Import):
    try:lib.register(item)
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    except (OSError,subprocess.SubprocessError):raise HTTPException(422,'Cannot decode that file. Check its format and local availability.') from None
    return settings()

@router.post('/allow')
def allow(item:Allowed):
    with lib.connect() as db:
        if not db.execute('UPDATE music_tracks SET allowed=? WHERE id=?',(item.allowed,item.id)).rowcount:
            raise HTTPException(404,'Track not found')
    return settings()

def evaluate(key,request):
    r=validate(key,request)['original']
    spans=validate_plan(request.edit,request.start,request.end,r)
    words=r['transcript'] if request.words is None else [w.model_dump() for w in request.words]
    return r,match.recommend(r,request.edit,spans,remap_words(words,r['source_origin'],spans))

@router.post('/suggest/{key}')
def suggest(key:str,request:Submission):
    _,result=evaluate(key,request)
    result.pop('examples')
    with lib.connect() as db:result['learning']=lib.options(db).learning
    return result

class Feedback(Strict):
    draft:Submission
    action:Literal['approve','reject','replace','level','timing','silence']
    rating:int|None=Field(None,ge=1,le=10)

@router.post('/feedback/{key}')
def feedback(key:str,item:Feedback):
    draft=item.draft
    r,result=evaluate(key,draft)
    track=result['selected']
    target=track and track['id']
    if item.action=='silence' and track:raise HTTPException(422,'Select No music before rating silence.')
    if item.action=='replace' and not target:raise HTTPException(422,'Select a replacement first.')
    source=hashlib.sha256(str(r.get('source_group') or r.get('source') or r['session_id']).encode()).hexdigest()
    group=match.scope(r)
    def log(db,pair,rating):
        row=next(x for x in result['examples'] if x['id']==pair)
        data=dict(version=1,rating=rating,baseline=row['baseline'],vector=row['vector'],intensity=result['intensity'],
                  offset=draft.edit.music.offset,start=draft.start,end=draft.end,model=result['model'])
        db.execute('INSERT INTO music_feedback(scope,source,clip,track,event,data,created) VALUES(?,?,?,?,?,?,?)',
                   (group,source,key,pair,item.action,json.dumps(data),time.time()))
    with lib.connect() as db:
        if not lib.options(db).learning:raise HTTPException(409,'Enable local music learning first.')
        if item.action in ('replace','silence') and result['recommended']['id']!=target:
            log(db,result['recommended']['id'],0.)
        value={'approve':1.,'reject':0.,'replace':1.,'silence':1.}.get(item.action)
        log(db,target,(item.rating-1)/9 if item.rating else value)
        count=db.execute('SELECT count(*) FROM music_feedback WHERE scope=?',(group,)).fetchone()[0]
        message='Music feedback saved on this Mac.'
        if count%20==0:message+=' '+match.train(db,group)
    return dict(message=message)

@router.post('/train')
def retrain():
    with lib.connect() as db:
        if not lib.options(db).learning:raise HTTPException(409,'Enable local learning first.')
        messages=[match.train(db,row[0]) for row in db.execute('SELECT DISTINCT scope FROM music_feedback').fetchall()]
    return dict(message=' '.join(messages) or 'No music feedback yet.')

@router.post('/reset')
def reset():
    with lib.connect() as db:db.execute("DELETE FROM music_config WHERE name LIKE 'rank:%'")
    return settings()

@router.get('/listen/{key}')
def listen(key:str):
    from fastapi.responses import FileResponse
    with lib.connect() as db:
        row=db.execute('SELECT data FROM music_tracks WHERE id=?',(key,)).fetchone()
    if row is None:raise HTTPException(404,'Unknown track')
    try:path=lib.resolve(json.loads(row['data']),preview=True)
    except (OSError,ValueError):
        raise HTTPException(409,'File missing or changed. Import it again.') from None
    return FileResponse(path,headers={'Cache-Control':'private, no-store'})

class CatalogFiles(Strict):
    files:list[str]=Field(min_length=1,max_length=150)
    confirmed:Literal[True]

@router.post('/catalog-files')
def catalog_files(request:CatalogFiles):
    """Use exact catalog names only. Never guess the rights of a near match."""
    from pathlib import Path
    from urllib.parse import unquote,urlsplit
    by_name={}
    for t in lib.catalog().values():
        names={t['title'],Path(unquote(urlsplit(t['download']).path)).stem}
        for name in names:by_name.setdefault(name.casefold(),set()).add(t['isrc'])
    done=0
    skipped=[]
    for filename in dict.fromkeys(request.files):
        p=Path(filename)
        ids=by_name.get(p.stem.casefold(),set())
        if len(ids)==1:
            try:
                lib.register(lib.Import(path=filename,rights='catalog',confirmed=True,isrc=next(iter(ids))))
                done+=1
                continue
            except (OSError,ValueError,subprocess.SubprocessError):pass
        skipped.append(p.name)
    return dict(imported=done,skipped=skipped)
