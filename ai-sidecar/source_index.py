"""Durable first pass. All persisted evidence is in seconds from source zero.

The extractor and the editor consume asset-local times. The only changes of
origin are at ingestion and when constructing a retained review excerpt.
"""
import json
import math
import os
from pathlib import Path
import re
import tempfile

import audio_events
import context_ai
import directors
import features
import inference
import preferences
from quality import Detection, Weights, score, validate_words
from evidence_cache import cached

VERSION = 'source-time-1'
EDITORIAL_VERSION = 'recorded-editor-2'
SIGNALS = ('audio','visual','panns','loudest_seconds','largest_visual_changes',
           'facecam_motion','events','observations','chat')


def save(path, value):
    """A cursor must never point past a partially written analysis record."""
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf-8') as f:
        try:
            json.dump(value,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            Path(f.name).unlink(missing_ok=True)
            raise
    os.replace(f.name,path)


def folder(job):
    return Path(job['scratch'])/'timeline'


def file(job,i):
    return folder(job)/f'part-{i:06}.json'


def read(job,i):
    path=file(job,i)
    try:
        row=json.loads(path.read_text())
        if (row['version']!=VERSION or row['session_id']!=job['id'] or
            row['group_id']!=job.get('group_id') or row['index']!=i or
            row['end']<=row['start'] or any(w['start']<row['start'] for w in row['words'])):
            raise ValueError('Unexpected timeline segment')
        validate_words(row['words'],row['end'])
        return row
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise ValueError(f'Analysis checkpoint {i+1} is missing or damaged. Restore the source and retry.') from exc


def versions(job):
    from model_setup import manifest
    import model_lab
    names=job.get('models') or {}
    return dict(models=dict(names),adapter=model_lab.selected(),
                revisions={k:manifest[m]['revision'] for k,m in names.items()
                           if isinstance(m,str) and m in manifest})


def turns(words):
    """Use explicit speaker changes if present, otherwise estimate turn breaks.
    Do not label speakers from silence. Keep utterances whole across shard edges.
    """
    groups=[]
    for w in words:
        new=not groups
        if groups:
            last=groups[-1]
            new=(w.get('speaker')!=last.get('speaker') or w['start']-last['end']>.65 or
                 bool(re.search(r'[.!?。！？।][”"’]?$',last['text'].rstrip())))
        if new:
            groups.append(dict(start=w['start'],end=w['end'],text=w['text'],speaker=w.get('speaker')))
        else:
            groups[-1]['text']+=' '+w['text']
            groups[-1]['end']=max(groups[-1]['end'],w['end'])
    return groups


def ranges(words,a,b,origin=0):
    """Intersect half-open intervals with a real excerpt, not invalid ASR times."""
    return [dict(w,start=max(a,w['start'])-origin,end=min(b,w['end'])-origin)
            for w in words if w['end']>a and w['start']<b and w['end']>w['start']]


def signals(cues,a,b,origin=0):
    return {k:[dict(v,time=v['time']-origin) for v in cues.get(k,[]) if a<=v['time']<b]
            for k in SIGNALS}


class Paused(Exception):
    """Control flow for a recording relinquishing the single MLX worker."""


def yield_if_requested(job):
    if job.get('source_kind')=='live':return
    if job.get('pause_requested'):
        job['paused_at_checkpoint']=True
        raise Paused
    if job.get('stop') and job['stop'].is_set():raise Paused


class InvalidReply(ValueError):
    """A structured answer failed validation on both attempts."""


def query(job,role,schema,payload,check=None):
    """Persist successful calls, including the exact model and schema revision."""
    yield_if_requested(job)
    def compute():
        payload_retry='Return valid JSON. Use only the exact ids provided in the input.'
        # Only the first, required recorded passage judgement gets a compact third try.
        rescue=(role=='Passage review' and job.get('source_kind')!='live'
                and payload.get('lines') and not payload.get('revision'))
        attempts=3 if rescue else 2
        for attempt in range(attempts):
            yield_if_requested(job)
            request=payload if not attempt else dict(payload,retry=payload_retry)
            if attempt==2:
                # Keep every numbered line, the candidate, and the observations. Remove
                # competing topic summaries and give an explicit output contract.
                request.pop('whole_source_outline',None)
                request.pop('outline_range',None)
                request['retry']=(payload_retry+' Return just one JSON object with keep, complete, '
                    'coherent (booleans), setup, core, payoff (integer line ids), context_score, '
                    'audience_value (numbers 0 to 100), title and reason (brief strings). '
                    'If context is missing, reject. No markdown or extra fields.')
            try:
                with inference.watch(None if job.get('source_kind')=='live' else job):
                    reply,raw=directors.ask(role,schema,request)
                if check:check(reply)
                return dict(result=reply.model_dump(),raw=raw)
            except InterruptedError:
                yield_if_requested(job)
                raise
            except (ValueError,TypeError,KeyError) as exc:
                if not attempt and payload.get('lines'):
                    payload_retry=f"Use integer line IDs 0 through {len(payload['lines'])-1}. Never return seconds. Require setup <= core <= payoff. If unsure reject using zero IDs."
                if attempt==attempts-1:
                    count='twice' if attempts==2 else 'three times'
                    raise InvalidReply(f'{role} returned an invalid answer {count}. Retry to continue from saved evidence.') from exc
    models=job.get('models') or {}
    active=models.get('scan',models.get('reason')) if schema is Detection else models.get('reason')
    identity=[VERSION,EDITORIAL_VERSION,role,active,versions(job),schema.model_json_schema(),payload]
    result=cached(folder(job)/'calls','result',identity,compute)
    # A pause arriving at the end of inference retains the successful response.
    yield_if_requested(job)
    try:
        answer=schema.model_validate(result['result'])
        if check:check(answer)
        return answer
    except (ValueError,TypeError,KeyError):
        result=cached(folder(job)/'calls','result',identity,compute,refresh=True)
        return schema.model_validate(result['result'])


def compact(text,limit):
    text=' '.join(text.split())
    if len(text)<=limit:return text
    return text[:limit//2]+' … '+text[-limit//2:]


def topic(words,proposals,cues):
    # Extractive summaries stay linked to the unabridged words and measured events.
    parts=[p['title'] for p in proposals]
    parts.extend(obs['event'] for obs in cues.get('observations',[])[:1] if obs.get('event'))
    sentences=turns(words)
    if sentences:
        parts.extend([sentences[0]['text'],max(sentences,key=lambda r:len(r['text']))['text'],sentences[-1]['text']])
    return compact(' · '.join(dict.fromkeys(parts)),360)


def store(job,i,start,end,words,cues,proposals,scene,q,**extra):
    validate_words(words,end)
    if any(w['start']<start for w in words):raise ValueError('Negative excerpt offset. Retry transcription.')
    row=dict(version=VERSION,index=i,session_id=job['id'],group_id=job.get('group_id'),
             model=versions(job),start=start,end=end,words=words,cues=cues,scene=scene,
             turns=turns(words),turn_method='ASR speaker labels when present, otherwise estimated from punctuation and pauses',
             scene_changes=[v['time'] for v in cues['visual'] if v['mean_pixel_change']>=q.visual_change_threshold],
             summary=topic(words,proposals,cues),proposals=proposals,**extra)
    save(file(job,i),row)
    return row


def legacy(job,i,start,end,q):
    """Import only the fresh interval from each old overlapping window.

    Never feed legacy concat files to a decoder. Previously committed decisions
    stay final. They supply context and exclusions for the unfinished portion.
    """
    path=Path(job['scratch'])/f'selection-{i:05d}.json'
    data=json.loads(path.read_text())
    origin=data['origin']
    left=start-origin
    if data.get('group_id')!=job.get('group_id') or left<-.05 or abs(origin+data['duration']-end)>.15:
        raise ValueError('This checkpoint does not cover its source range')
    validate_words(data['transcript'],data['duration'])
    words=ranges(data['transcript'],left,end-origin,-origin)
    cues=signals(data['measured_cues'],left,end-origin,-origin)
    scene=dict(data['measured_cues'].get('scene') or {'type':'general'})
    if 'time' in scene:scene['time']+=origin
    if not cues['visual'] or cues['visual'][-1]['time']<end-max(q.frame_interval+1,3):
        inference.note(job,'Reduced visual coverage: partial picture in a recovered window. Its speech and prior decisions were preserved.')
    return store(job,i,start,end,words,cues,[],scene,q,legacy=True,decision=data['decision'])


def recover(job,offset,duration,step,q):
    """Reconcile the journal before scheduling more work, including crash
    after writing a segment and before updating progress.json."""
    committed=job['next_index']
    job['measured_end']=None
    i=0
    while offset+i*step<duration-.1:
        yield_if_requested(job)
        start=offset+i*step
        end=duration if duration-start-step<=.1 else start+step
        if file(job,i).exists():
            try:
                row=read(job,i)
                if abs(row['start']-start)>.001:break
                if abs(row['end']-end)>.001:
                    if not (end==duration and job['source_kind']=='video' and row.get('reported_end')==end
                            and row['end']<end and math.ceil(row['end'])==end):break
                    job['measured_end']=row['end']
            except ValueError:break
        elif i<committed and (Path(job['scratch'])/f'selection-{i:05d}.json').is_file():
            try:row=legacy(job,i,start,end,q)
            except (OSError,ValueError,KeyError,TypeError):break
        else:break
        i+=1
    job.update(next_index=i,analyzed_seconds=min(i*step,duration-offset),
               carry_duration=0,carry_file=None,carry_words=[],carry_cues={})
    if i and duration-offset-i*step<=.1:job['analyzed_seconds']=(job['measured_end'] or duration)-offset
    return i


def detect(job,q,words,cues,scene,duration,start,previous):
    if not words and not (cues.get('events') or cues.get('observations')):return []
    signals_for_ai=features.for_model(cues)
    # Bound the prompt even for unusually fast speech and small 4K models.
    budget=3100 if (job.get('models') or {}).get('context',4096)<=4096 else 6200
    stride=max(10,math.ceil(len(words)/32))
    transcript=[]
    for i in range(0,len(words),stride):
        group=words[i:i+stride]
        transcript.append(dict(start=round(group[0]['start'],2),end=round(group[-1]['end'],2),
            text=compact(' '.join(w['text'] for w in group),budget//32)))
    payload=dict(content_type=scene['type'],transcript=transcript,duration=round(duration,3),
                 preceding_context=previous,scene=scene,observations=cues.get('observations',[])[:4],
                 audio_events=cues['events'][:6],sensitivity=q.sensitivity,
                 peak_times={k:[round(v['time'],2) for v in signals_for_ai[k][:5]]
                      for k in ('audio_changes','largest_visual_changes','facecam_motion')},
                 chat=signals_for_ai['chat'][:5],output=job.get('output_mode','short'),
                 instruction='Identify a specific turning point or insight even if the setup or payoff is in adjacent footage. Include the setup, core and expected payoff in evidence. For highlights seek a substantial continuous discussion, story or event.')
    if job.get('source_kind')!='live':
        payload['instruction']+=(' Prefer one strong proposal over several similar takes. An empty list is valid. '
            'Distinguish a specific revelation, reversal, lesson or surprising outcome from a routine process. '
            'A promise to do something, ordinary chatter or generic excitement by itself is insufficient. '
            'The current excerpt starts at zero. Preceding context cannot supply timestamps.')
        if q.story_weight and payload['output']=='short':
            from category_ranker import guide
            payload['story_guide']=guide(scene['type'])
            payload['instruction']+=(' Nominate the most unusual specific change, even when it lasts only seconds. '
                'Skip routine activity. Describe the moment before and after the turn in at most 30 words. '
                'A noisy passage is not automatically interesting.')
    reply=query(job,'Highlight Detector',Detection,payload)
    category=job.get('category') or preferences.category_for(scene['type'])
    profile=preferences.active(job.get('group_id'),category)
    available=set(Weights.model_fields)
    if not cues.get('chat'):available.discard('chat')
    if not cues.get('audio'):available.discard('reaction')
    if scene['type'] in context_ai.SPEECH:available.difference_update({'humor','reaction','entertainment','chat'})
    if scene['type']=='gaming':available.discard('information')
    proposals=[]
    for c in reply.candidates:
        raw=c.model_dump()
        base=score(c,q,available)
        value=min(100,max(0,base+preferences.adjustment(profile,raw)))
        a,b=start+c.start,start+c.end
        supported=c.supported and c.end<=duration and (
            any(c.start<w['end'] and c.end>w['start'] for w in words) or
            any(c.start<=v['time']<c.end for k in ('events','observations') for v in cues[k]))
        proposals.append(dict(start=a,end=b,title=c.title,evidence=c.evidence,category=category,
            content_type=scene['type'],detector=dict(raw,start=a,end=b),base_score=base,score=value,
            preference_version=profile and profile['version'],preferred_style=profile and profile.get('caption_style'),
            supported=supported,context=[max(0,a-q.pre_context),b+q.post_context]))
    return proposals


def index(job,path,start,end,q,generation=0):
    import smart_capture as smart
    i=job['next_index']
    total=job.get('total_seconds')
    label=f'{i+1} of {math.ceil((total-.10)/120)}' if total else str(i+1)
    job['phase']='Transcribing · section '+label
    duration,streams=smart.check_part(path,end-start,allow_partial_video=True)
    if abs(duration-(end-start))>.25:
        raise ValueError('Source range duration changed. Check the recording and retry.')
    a,b=smart.video_span(streams,duration)
    if a>.15 or b<duration-.25:
        inference.note(job,'Reduced visual coverage: partial picture. Only verified ranges may be exported.')
    yield_if_requested(job)
    data=inference.evidence(job,path,q)
    yield_if_requested(job)
    validate_words(data['words'],duration)
    words=ranges(data['words'],0,end-start)
    cues=data['cues']
    if job.get('chat_path'):
        chat=features.chat_features(job['chat_path'],job.get('chat_offset',0),q.chat_delay_seconds)
        cues['chat']=[dict(c,time=c['time']-start) for c in chat if start<=c['time']<end]
    cues['events']=audio_events.events(cues.get('panns',[]),q.event_confidence)
    times=context_ai.peaks(cues,q)
    job['phase']='Analyzing scenes · section '+label
    scene=context_ai.visual_evidence(path,words,cues,duration,job,q,times)
    yield_if_requested(job)
    previous=''
    if i:
        prev=read(job,i-1)
        if prev.get('generation',0)==generation:
            scene=context_ai.reconcile_scene(scene,prev['scene']['type'],q.content_type)
            previous=prev['summary']+' '+compact(' '.join(w['text'] for w in prev['words'][-42:]),200)
    job['classification']=scene['type']
    job['phase']='Finding moments · section '+label
    inference.stage(job,'reason' if job['source_kind']=='live' else 'scan')
    proposals=detect(job,q,words,cues,scene,end-start,start,previous)
    if 'time' in scene:scene=dict(scene,time=scene['time']+start)
    return store(job,i,start,end,ranges(words,0,end-start,-start),signals(cues,0,end-start,-start),
                 proposals,scene,q,generation=generation,video_span=[start+a,start+b],
                 reported_end=(job.get('video_info') or {}).get('duration'),
                 unavailable=cues.get('unavailable',[]),event_coverage=job.get('event_coverage'),excerpt_clock=data.get('timing'))
