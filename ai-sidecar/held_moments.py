"""Carry a qualified selection across windows without relying on rediscovery."""
import json
from pathlib import Path

from quality import Boundary, PIPELINE_VERSION, duplicate, validate_boundary, short_rejection
from quality_store import add_candidate, candidate, candidate_key, connect


def _held_rows(session_id, origin, carry_end):
    # Read only predictions whose video is still in this session's overlap.
    with connect() as db:
        rows = db.execute("""
            SELECT id,original FROM quality_candidates
            WHERE session_id=? AND state='awaiting additional context'
              AND json_extract(original,'$.start') >= ?
              AND json_extract(original,'$.end') <= ?
              AND json_extract(original,'$.director.complete') = 1
            ORDER BY json_extract(original,'$.score') DESC
        """, (session_id, origin, carry_end)).fetchall()
    return [(row['id'],json.loads(row['original'])) for row in rows]


def _selections(session_id):
    with connect() as db:
        rows = db.execute("""
            SELECT id,state,json_extract(original,'$.resumed_from') AS resumed_from,
                   json_extract(original,'$.start') AS start,
                   json_extract(original,'$.end') AS end,
                   json_extract(original,'$.event_key') AS event_key,
                   json_extract(original,'$.text') AS text
            FROM quality_candidates WHERE session_id=?
            AND state IN ('validated','ready for review','approved','exported','uploaded')
        """, (session_id,)).fetchall()
    return [dict(row,session_id=session_id) for row in rows]


def resume(job,q,origin,duration,carry_duration,final,words,cues):
    held = _held_rows(job['id'],origin,origin+min(carry_duration,duration))
    if not held:
        return []
    existing = _selections(job['id'])
    ready = []
    for parent,p in held:
        old = p['settings']
        # Support 2.3.0 predictions from before the explicit reason flag.
        legacy = (p.get('pipeline_version')=='2.3.0' and
                  p.get('validation')=='Complete event within available footage' and
                  p['end']>p['available_end']-old['overlap'])
        if not (p.get('held_for_overlap') or legacy):
            continue
        if p['score'] < max(old['minimum_score'],q.minimum_score) or not p['detector']['supported']:
            continue
        if q.grounded_review and not old.get('grounded_review'):
            continue
        if legacy and old.get('grounded_review'):
            continue
        if not final and p['end']>origin+duration-max(q.overlap,q.post_context if q.climax_protection else 0):
            continue
        # Source times are absolute. The editor and caption engine expect
        # detector, director and word times relative to the new retained file.
        offset = p['source_origin']-origin
        boundary = dict(p['director'])
        for field in ('start','end','climax','payoff_end','reaction_end'):
            if boundary.get(field) is not None:
                boundary[field] += offset
        boundary.update(start=p['start']-origin,end=p['end']-origin)
        if min(boundary[k] for k in ('start','climax','payoff_end'))<0:
            continue
        b = Boundary.model_validate(boundary)
        gaps = list(job.get('gaps') or [])
        state,reason = validate_boundary(b,duration,q,gaps,origin)
        if short_rejection(b.end-b.start,b.context_score,p['score'],max(b.payoff_end,b.reaction_end or 0)-b.start):
            continue
        if state not in ('validated','ready for review') or b.context_score<old['minimum_context']:
            continue
        detector = dict(p['detector'])
        detector.update(start=detector['start']+offset,end=detector['end']+offset)
        if detector['start']<0 or detector['end']>duration:
            continue
        record = {k:p[k] for k in ('session_id','source','source_group','streamer','source_raw',
            'model','prompt_version','schema_version','event_key','score','title')}
        record.update({key:p[key] for key in ('inference','fallbacks','no_audio','silent_source','nonverbal','original_identity') if key in p})
        record.update(group_id=job.get('group_id'),brand=job.get('brand'),resumed_from=parent,pipeline_version=PIPELINE_VERSION,
            content_type=p.get('content_type',cues.get('scene',{}).get('type','general')),scene=p.get('scene',{}),
            source_file=str(Path(job['scratch'])/'window.mp4'),source_origin=origin,
            available_start=origin,available_end=origin+duration,start=p['start'],end=p['end'],
            settings=q.model_dump(),preset=q.preset,detector=detector,director=boundary,
            validation=reason,features=cues,chat=cues.get('chat'),gaps=gaps,transcript=words,
            text=' '.join(w['text'] for w in words if w['end']>b.start and w['start']<b.end),
            source_regions=job.get('regions'))
        key = candidate_key(record)
        # Permit a retry after a render failure, never a second completed export.
        if any(r['id']==key and r['state'] in ('approved','exported','uploaded') for r in existing):
            continue
        others = [r for r in existing if r['id']!=key]
        if any(r.get('resumed_from')==parent or duplicate(record,r,q.duplicate_sensitivity) for r in others):
            continue
        if sum(r['start']>=record['start']-3600 for r in others)>=q.clips_per_hour:
            continue
        if job.get('framing_mode')=='auto' and record['source_raw']:
            from auto_framing import frame_candidate
            try:
                frame_candidate(record,b,q)
            except Exception:
                record.update(source_regions=None,auto_framing={'mode':'gameplay','reason':'Full source retained'})
        ident = add_candidate(record,state)
        if candidate(ident)['state'] not in ('validated','ready for review'):
            continue
        existing.append(dict(record,id=ident,state=state))
        ready.append(dict(start=b.start,end=b.end,score=p['score'],complete=True,
            title=p['title'],reason=reason,candidate_id=ident,
            review=q.manual_review or old.get('manual_review',False),caption_style=q.caption_style))
    return ready
