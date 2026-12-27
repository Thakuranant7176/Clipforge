"""Two-pass VOD selection and bounded continuous highlights for live sources."""
import hashlib
import json
from pathlib import Path
import shutil
import uuid

import directors
import inference
import job_queue
import passage_review as review
import pipeline
import quality_store
import scheduler
import source_index as ix
from quality import Boundary, Edit, PIPELINE_VERSION, SCHEMA_VERSION, Quality, preset


def policy(job,q):
    overrides={k:job[k] for k in ('manual_review','content_type','export_preset','shape') if job.get(k) is not None}
    if job.get('output_mode')=='highlights':
        overrides.update(shape='landscape',layout='full_frame',caption_style='podcast',caption_y=80)
    # A retry must honor the decisions already made for this job.
    if job.get('analysis_settings'):
        # Do not invalidate model calls from an interrupted pre-upgrade recording.
        return Quality.model_validate({'story_weight':0, **job['analysis_settings']})
    if job['source_kind']!='live' and q.preset=='Balanced':
        # Apply the stricter defaults only to untouched controls. Preserve
        # custom thresholds, learned preferences, and the user's hourly cap.
        baseline,strict=preset('Balanced'),preset('Maximum Quality')
        for name in ('minimum_score','minimum_context'):
            if getattr(q,name)==getattr(baseline,name):
                overrides[name]=getattr(strict,name)
    q=q.model_copy(update=overrides)
    job['analysis_settings']=q.model_dump()
    return q


def retain(job,selected,chapters):
    """Keep only selected review footage, including a few seconds of trim handles."""
    import smart_capture as smart
    long=job.get('output_mode')=='highlights'
    a=max(chapters[0]['start'],selected['start']-3)
    b=min(chapters[-1]['end'],selected['end']+3)
    key=hashlib.sha256(json.dumps([a,b,long]).encode()).hexdigest()[:20]
    folder=Path(job['archive']['folder'])/'.review'/job['id']
    folder.mkdir(parents=True,exist_ok=True)
    asset=folder/f'passage-{key}.mp4'
    if asset.exists():
        try:
            smart.check_part(asset,b-a)
            return asset,a,b
        except smart.MediaTimingError:
            # Keep the bad media for diagnosis. A retry must obtain a fresh copy.
            asset.rename(asset.with_suffix('.incomplete-'+uuid.uuid4().hex+'.mp4'))
    if shutil.disk_usage(folder).free<2*1024**3+(b-a)*3_000_000:
        raise ValueError('Free space for the selected passage, then retry. Analysis was saved.')
    # Distinct scratch space for each range, so a same-length download can never
    # be confused with an earlier cut, even after a hard shutdown.
    scratch=Path(job['scratch'])/('excerpt-'+key)
    scratch.mkdir(exist_ok=True)
    if job['source_kind']=='live':
        rows=[job['captured_segments'][part['index']] for part in chapters if part['start']<b and part['end']>a]
        if not rows or len({tuple(r[3:]) for r in rows})!=1 or any(
                abs(float(r[2])-float(s[1]))>.05 for r,s in zip(rows,rows[1:])):
            raise ValueError('The broadcast was interrupted during this passage. Segments were kept separate.')
        paths=[Path(r[0]) if Path(r[0]).is_absolute() else Path(job['scratch'])/Path(r[0]).name for r in rows]
        if not all(p.resolve().is_relative_to(Path(job['scratch']).resolve()) for p in paths):
            raise ValueError('Capture path does not match the session.')
        master=paths[0]
        if len(rows)>1:
            master=smart.join_parts(paths,scratch/'contiguous.mp4',[float(r[2])-float(r[1]) for r in rows])
        prepared=scratch/'excerpt.mp4'
        smart.trim(master,prepared,a-float(rows[0][1]),b-a)
    else:
        request=dict(job,scratch=str(scratch),next_index=0,source_raw=True)
        prepared=smart.download_part(request,a,b)
    try:
        smart.check_part(prepared,b-a)
    except ValueError:
        # Keep the failed evidence but do not reuse an incomplete picture on retry.
        prepared.rename(scratch/('invalid-'+uuid.uuid4().hex+'.mp4'))
        raise
    prepared.replace(asset)
    for p in list(scratch.glob('download.*'))+[scratch/'contiguous.mp4']:
        smart.remove_owned(job,p)
    return asset,a,b


def record_for(job,q,choice,chapters,asset,origin,end,review_model=None):
    """Convert source seconds to the retained file clock exactly once."""
    p=choice['evidence']
    words,cues=review.evidence(job,chapters,origin,end)
    transcript=ix.ranges(words,origin,end,origin)
    cues=ix.signals(cues,origin,end,origin)
    source_scene=next(ix.read(job,c['index'])['scene'] for c in chapters if c['start']<=choice['core']<c['end'])
    scene=dict(source_scene)
    when=scene.pop('time',None)
    if when is not None:
        if origin<=when<end:scene['time']=when-origin
        else:scene={'type':p['content_type']}
    a,b=choice['start'],choice['end']
    director=Boundary(start=a-origin,end=b-origin,climax=choice['core']-origin,payoff_end=choice['payoff']-origin,
                      complete=True,context_score=choice['review']['context_score'],reason=choice['review']['reason'])
    ver=review_model or ix.versions(job)
    long=job.get('output_mode')=='highlights'
    speech=' '.join(w['text'] for w in ix.ranges(words,a,b))
    # The review may narrow a wide proposal. Preserve its full extent separately.
    detector=dict(p['detector'],start=max(origin,p['start'])-origin,end=min(end,p['end'])-origin)
    label=p['category']
    record=dict(session_id=job['id'],group_id=job.get('group_id'),brand=job.get('brand'),
        source=job['url'],source_group=directors.source_group(job['url']),original_identity=job.get('original_identity'),
        source_file=str(asset),source_origin=origin,source_raw=True,available_start=origin,available_end=end,
        output_mode=job.get('output_mode','short'),captions_enabled=job.get('highlight_captions',False) if long else True,
        start=a,end=b,title=choice['title'],streamer=job['archive']['creator'],content_type=p['content_type'],
        event_key=detector['event_key']+':full-review',transcript=transcript,features=cues,scene=scene,text=speech,
        settings=q.model_dump(),preset=q.preset,source_regions=None if long else job.get('regions'),
        detector=detector,director=director.model_dump(),validation=director.reason,category=label,
        full_review=choice['review'],source_citations=choice['citations'],gaps=job.get('gaps') or [],
        source_detector=p['detector'],source_scene=source_scene,
        score=choice['score'],base_score=p['base_score'],preference_version=p['preference_version'],
        preferred_style=p['preferred_style'],inference=ver['models'],model_revisions=ver['revisions'],
        model=ver['models'].get('reason','local')+'@'+ver['adapter'],pipeline_version=PIPELINE_VERSION,
        schema_version=SCHEMA_VERSION,prompt_version=ix.VERSION,fallbacks=job.get('fallbacks') or [],
        nonverbal=not speech,no_audio=bool(job.get('no_audio')),silent_source=bool(job.get('no_audio') or
            (any(a<=x['time']+origin<b for x in cues['audio']) and
             all(x['silent'] for x in cues['audio'] if a<=x['time']+origin<b))))
    if job.get('source_kind')=='video' and job.get('cached_recording'):
        record['recording_identity']=job['cached_recording']['file']
    if 'editorial' in choice:
        record.update(editorial=choice['editorial'],prompt_version=ix.EDITORIAL_VERSION)
    edit=Edit(caption_style=q.caption_style,reason='Preserve the continuous passage and the saved caption settings.')
    if q.automatic_editing and speech:
        import editorial
        brief=editorial.brief(record)
        brief.update(transcript=ix.compact(speech,1700),boundary=director.model_dump(),
                     title=choice['title'],caption_preference=q.caption_style)
        brief['instruction']+=' Preserve dialogue. No cuts or distracting zooms.'
        try:
            edit=ix.query(job,'Editing Director',Edit,brief)
        except ix.InvalidReply:
            inference.note(job,'Copy suggestions were unavailable. Used the verified passage title and transcript.')
        if long:
            edit=edit.model_copy(update=dict(caption_style=q.caption_style,emphasis_start=None,emphasis_end=None))
    record['edit']=edit.model_dump()
    if not long and job.get('framing_mode')=='auto' and q.shape=='vertical':
        from auto_framing import frame_candidate
        try:frame_candidate(record,director,q)
        except Exception as exc:
            inference.note(job,f'Reduced visual coverage: automatic framing unavailable ({type(exc).__name__}). Review the full frame in Edit.')
            record.update(source_regions=None,auto_framing={'mode':'gameplay','reason':'Framing unavailable. Review the full picture.'})
    return record


def publish_plan(job,plan,key,checkpoint):
    """Submit to the local review/render queue only. Social stays in the existing pipeline."""
    import smart_capture as smart
    q=Quality.model_validate(plan['quality'])
    chapters=review.load_chapters(job,*plan['range'])
    job['selection_reason']=plan['reason']
    for n,choice in enumerate(plan['selected'],1):
        ix.yield_if_requested(job)
        start,end=choice['start'],choice['end']
        job['phase']=f'Preparing selected passage · {n} of {len(plan["selected"])}'
        if any(min(end,y)-max(start,x)>.05 for x,y in job['intervals']):continue
        # Recover a crash after DB insertion but before queue/checkpoint. A saved
        # row wins even if models changed or the user has since reviewed it.
        with quality_store.connect() as db:
            existing=db.execute("""SELECT id,state,asset,output FROM quality_candidates WHERE session_id=?
                AND asset IS NOT NULL AND json_extract(original,'$.start')=?
                AND json_extract(original,'$.end')=?""",(job['id'],start,end)).fetchone()
        if existing:
            ident=existing['id']
            asset=existing['asset']
        else:
            asset,origin,last=retain(job,choice,chapters)
            with smart.analysis_lock:
                ix.yield_if_requested(job)
                if q.automatic_editing:inference.stage(job,'reason')
                record=record_for(job,q,choice,chapters,asset,origin,last,plan.get('model'))
            record['plan']=key
            ident=quality_store.add_candidate(record,'ready for review' if q.manual_review else 'validated',str(asset))
        if not q.manual_review and (not existing or existing['state']=='validated' and not existing['output']):
            job['phase']=f'Queueing renders · {n} of {len(plan["selected"])}'
            while True:
                ix.yield_if_requested(job)
                try:
                    pipeline.submit(ident,asset)
                    break
                except job_queue.HTTPException as exc:
                    if exc.status_code!=409 or 'queue is full' not in str(exc.detail):raise
                    job['phase']='Waiting for space in the render queue'
                    import time
                    time.sleep(1)
        job['intervals'].append([start,end])
        checkpoint(job)
    return True


def recorded(job,duration,offset,step,q):
    try:
        return _recorded(job,duration,offset,step,q)
    except ix.Paused:
        import smart_capture as smart
        smart.checkpoint(job)


def _recorded(job,duration,offset,step,q):
    import smart_capture as smart
    q=policy(job,q)
    job['quality']=q.model_dump()
    job['analysis_complete']=False
    if job.get('preserved_parts') is None:
        job['preserved_parts']=[p.name for p in Path(job['scratch']).glob('part-*.mp4')] if (
            job.get('next_index') and (Path(job['scratch'])/'selection-00000.json').exists()) else []
    ix.recover(job,offset,duration,step,q)
    smart.checkpoint(job)

    def first(current,part,start,final):
        end=duration if final else start+step
        if final and current['source_kind']=='video':
            measured,streams=smart.media_info(part)
            end=smart.recording_end(current,start,end,measured,streams)
            if end<duration:
                inference.note(current,f'The platform reported {duration:g} seconds. Audio and video end at {end:.3f} seconds.')
        try:
            ix.index(current,part,start,end,q)
        finally:
            if inference.switching.is_set():inference.stage(current,'scan')
        current.update(next_index=current['next_index']+1,analyzed_seconds=end-offset)
        if final:current['measured_end']=end
        smart.checkpoint(current)
        # This is a managed intermediate, never the import or retained review asset.
        if Path(part).name==f"part-{current['next_index']-1:05d}.mp4" and Path(part).name not in current['preserved_parts']:
            smart.remove_owned(current,part)

    scheduler.recorded(job,duration,offset,step,smart.download_part,first,smart.checkpoint,smart.analysis_lock)
    if job['stop'].is_set() or job.get('paused_at_checkpoint'):return
    if job['analyzed_seconds']<(job.get('measured_end') or duration)-offset-.001 or not job['next_index']:
        raise ValueError('Incomplete source timeline. Restore the recording and retry.')
    key='reviewed'
    with smart.analysis_lock:
        ix.yield_if_requested(job)
        plan=review.plan(job,q,0,job['next_index'],True,key)
    if plan is None:return
    job['analysis_complete']=True
    smart.checkpoint(job)
    publish_plan(job,plan,key,smart.checkpoint)


def live_highlights(job,part,row,q,finished):
    """Bound live context to the longest eligible passage plus an overlap window."""
    import smart_capture as smart
    q=policy(job,q)
    job['quality']=q.model_dump()
    i=job['next_index']
    generation=row[3] if len(row)>3 else 0
    a,b=map(float,row[1:3])
    first=job.get('continuous_start') or 0
    if i:
        previous=ix.read(job,i-1)
        if previous.get('generation')!=generation or abs(previous['end']-a)>.05:
            finish_live(job,q)
            first=i
    with smart.analysis_lock:
        cached=None
        if ix.file(job,i).exists():
            try:cached=ix.read(job,i)
            except ValueError:pass
        if not cached or cached.get('generation',0)!=generation or abs(cached['start']-a)>.001 or abs(cached['end']-b)>.001:
            try:ix.index(job,part,a,b,q,generation)
            finally:
                if inference.switching.is_set():inference.stage(job,'reason')
        while first<i and b-ix.read(job,first)['end']>=900+q.overlap:first+=1
        seconds=b-ix.read(job,first)['start']
        job['continuous_seconds']=seconds
        waiting=seconds<(60 if finished else 60+q.overlap)
        key=f'live-{generation}-{i}-{int(finished)}'
        plan=None if waiting else review.plan(job,q,first,i+1,finished,key)
    if plan:publish_plan(job,plan,key,smart.checkpoint)
    if waiting:job['selection_reason']='Waiting for one continuous minute plus context.' if not finished else 'Less than one continuous minute were captured.'
    old=job.get('continuous_start') or 0
    job.update(continuous_start=first,next_index=i+1,analyzed_seconds=b,finalized_tail=finished)
    smart.checkpoint(job)
    for retired in job['captured_segments'][old:first]:
        path=Path(retired[0])
        smart.remove_owned(job,path if path.is_absolute() else Path(job['scratch'])/path.name)


def finish_live(job,q):
    import smart_capture as smart
    last=job['next_index']
    if not last or job.get('finalized_tail'):return
    row=job['captured_segments'][last-1]
    key=f"live-{row[3] if len(row)>3 else 0}-{last-1}-1"
    if job.get('continuous_seconds',0)>=60:
        with smart.analysis_lock:
            plan=review.plan(job,policy(job,q),job.get('continuous_start') or 0,last,True,key)
        publish_plan(job,plan,key,smart.checkpoint)
    else:job['selection_reason']='Less than one continuous minute were captured.'
    job['finalized_tail']=True
    smart.checkpoint(job)
