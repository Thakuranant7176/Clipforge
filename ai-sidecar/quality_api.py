from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
from pathlib import Path
import json,threading
from quality import Quality,preset
import quality_store as store
router=APIRouter(prefix='/quality')
export_lock=threading.Lock()

class SettingsRequest(BaseModel):
    scope: str=Field(default='global',min_length=1,max_length=180)
    config: Quality

@router.get('/settings')
def settings(scope:str='global'):
    return {'config':store.settings(scope).model_dump(),'schema':Quality.model_json_schema(),
        'presets':{n:preset(n).model_dump() for n in ('Maximum Quality','Balanced','High Volume','Custom')}}

@router.post('/settings')
def save(request:SettingsRequest):
    return store.save_settings(request.scope,request.config.model_dump()).model_dump()

@router.get('/candidates')
def candidates():
    return [r|{'source_exists':store.available(r['asset']),
        'output_exists':store.available(r['output'])} for r in store.candidates()]

@router.post('/candidates/{key}/export')
def export(key:str):
    # Backwards-compatible synchronous route; editor uses the durable queue.
    from editor_api import candidate
    from feedback import latest_feedback,Feedback,validate_feedback
    from editing import default_edit,EditDecision
    from render_engine import render
    row=candidate(key);p=row['original'];fb=latest_feedback(key)
    if fb and fb['status']!='approved':raise HTTPException(409,'Approve before export')
    if not fb and p['settings'].get('manual_review',True):raise HTTPException(409,'Save approval before exporting')
    if fb:validate_feedback(p,Feedback.model_validate(fb))
    edit=EditDecision.model_validate(fb['edit_decision']) if fb and fb.get('edit_decision') else default_edit(p)
    if fb and fb.get('editing'):edit.captions.style=fb['editing']['caption_style']
    return render({'candidate_id':key,'record':p,'asset':row['asset'],'start':fb['start'] if fb else p['start'],'end':fb['end'] if fb else p['end'],'edit':edit.model_dump(),'words':fb['captions'] if fb and fb.get('captions') is not None else p['transcript'],'preview':False},threading.Event(),lambda p:None)

@router.get('/gallery')
def gallery():
    """Compact gallery rows without transcripts, detector payloads or raw frames."""
    from preferences import category_for
    import social
    with store.connect() as db:
        rows=db.execute("""
            SELECT c.id,c.state,asset,output,c.created,l.category AS label,
                   json_extract(original,'$.content_type') AS kind,json_extract(original,'$.category') AS category,
                   (json_extract(original,'$.source_regions.facecam') IS NOT NULL AND
                    json_extract(original,'$.source_regions.gameplay') IS NOT NULL) AS split,
                   (SELECT rating FROM clip_ratings WHERE clip=c.id AND export_path IS c.output ORDER BY id DESC LIMIT 1) AS rating,
                   (SELECT note FROM clip_ratings WHERE clip=c.id AND export_path IS c.output ORDER BY id DESC LIMIT 1) AS note,json_extract(original,'$.group_id') AS group_id,
                   json_extract(original,'$.brand.name') AS group_name,
                   json_extract(original,'$.output_mode') AS output_mode,
                   json_extract(original,'$.title') AS title,
                   json_extract(original,'$.streamer') AS streamer,
                   COALESCE(r.start,json_extract(original,'$.start')) AS start,
                   COALESCE(r.end,json_extract(original,'$.end')) AS end
            FROM quality_candidates c LEFT JOIN clip_labels l ON c.id=l.clip
            LEFT JOIN export_ranges r ON r.candidate_id=c.id AND r.path=c.output
            WHERE output IS NOT NULL OR (asset IS NOT NULL AND
                state IN ('validated','ready for review','approved','exported'))
            ORDER BY created DESC
        """).fetchall()
    with social.connect() as db:
        pending={r[0]:r[1] for r in db.execute("SELECT id,path FROM social_exports WHERE cleanup=1 AND state='ready'")}
    items=[dict(output_mode=r['output_mode'] or 'short',cleanup=bool(r['output'] and pending.get(r['id'])==r['output']),category=r["label"] or r["category"] or category_for(r["kind"],r['split'],r['title']),rating=r["rating"],note=r["note"],id=r['id'],group_id=r['group_id'],group_name=r['group_name'],state=r['state'],output=r['output'],
                 source_exists=store.available(r['asset']),
                 output_exists=store.available(r['output']),
                 original={k:r[k] for k in ('title','streamer','start','end')})
            for r in rows]

    def newest(item):
        if item['output_exists']:
            try:return Path(item['output']).stat().st_mtime_ns
            except OSError:item['output_exists']=False
        return 0
    return sorted(items,key=newest,reverse=True)


class SearchFolder(BaseModel):
    folder:str

@router.post('/relink')
def relink(request:SearchFolder):
    import os,re
    root=Path(request.folder).expanduser()
    if not root.is_absolute() or not root.is_dir() or root.resolve()==Path('/'):
        raise HTTPException(400,'Choose the folder where your clips were moved.')
    missing={Path(r['output']).name:r for r in gallery() if r['output'] and not r['output_exists']
             and re.fullmatch(re.escape(r['id'])+r'(?:-[0-9a-f]{16})?_captioned[.]mp4',Path(r['output']).name)}
    found={}
    def unreadable(error):
        raise HTTPException(400,'Could not read a folder. Select the folder containing your exported clips.')
    if missing:
        for folder,dirs,files in os.walk(root,onerror=unreadable):
            dirs[:]=[d for d in dirs if not d.startswith('.') and not d.endswith('.app')]
            for name in missing.keys() & set(files):
                path=Path(folder)/name
                if not path.is_symlink() and path.is_file() and path.stat().st_size:
                    found.setdefault(name,[]).append(path)
    count=0
    with store.connect() as db:
        for name,paths in found.items():
            row=missing[name]
            if len(paths)==1 and not Path(row['output']).exists():
                count+=db.execute('UPDATE quality_candidates SET output=? WHERE id=? AND output=?',
                                  (str(paths[0]),row['id'],row['output'])).rowcount
    return {'linked':count,'ambiguous':sum(len(paths)>1 for paths in found.values())}
