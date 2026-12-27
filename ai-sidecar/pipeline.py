"""Derive visible outcomes from the durable source, export queue and physical files."""
import json, re, subprocess
from pathlib import Path
import job_queue
import quality_store as store


def error_text(exc):
    if isinstance(exc,subprocess.TimeoutExpired):
        return 'Media processing timed out. Retry from the saved window.'
    if isinstance(exc,subprocess.CalledProcessError):
        raw=exc.stderr or b''
        if isinstance(raw,bytes):raw=raw.decode(errors='replace')
        text='Media tool exited with code '+str(exc.returncode)+'. '+raw[-480:]
    else:
        text=str(getattr(exc,'detail',None) or exc) or type(exc).__name__
    text=re.sub(r'https?://\S+','[source]',text)
    text=re.sub(r'(?i)(cookie|authorization|token)[:=].*','[redacted]',text)
    return text[:600]


def submit(key,asset):
    from editing import default_edit
    row=store.candidate(key)
    if row['state']=='uploaded' or store.available(row['output']):return
    p=row['original']
    payload=dict(candidate_id=key,record=p,asset=str(asset),start=p['start'],end=p['end'],
                 edit=default_edit(p).model_dump(),words=p['transcript'],preview=False,automatic=True)
    import smart_capture
    origin=smart_capture.jobs.get(p.get('session_id')) or {}
    job_queue.enqueue('render',payload,priority=3 if origin.get('source_kind')=='live' else 0)


def render_states(session_id):
    with job_queue.connect() as db:
        rows=db.execute("""SELECT j.state,j.error,j.progress,j.id AS job_id,c.id FROM pipeline_jobs j
            JOIN quality_candidates c ON json_extract(j.payload,'$.candidate_id')=c.id
            WHERE c.session_id=? AND j.kind='render' AND COALESCE(json_extract(j.payload,'$.preview'),0)=0
            ORDER BY j.created""",(session_id,)).fetchall()
    return {row['id']:dict(row) for row in rows}


def outcome(job,rows,ready):
    renders=render_states(job['id'])
    busy=[r for r in renders.values() if r['state'] in ('queued','running')]
    errors=[r['error'] or 'Export interrupted. Retry in Activity.' for r in renders.values()
            if r['state'] in ('failed','interrupted')]
    review=sum(1 for r in rows if not r['output'] and r['state'] in ('validated','ready for review','approved')
               and renders.get(r['id'],{}).get('state') not in ('queued','running'))
    archived=sum(1 for r in rows if r['state']=='uploaded')
    missing=sum(1 for r in rows if r['output'] and r['output'] not in ready)
    state=job['state']
    if state=='error':status='failed'
    elif busy:status='rendering' if any(r['state']=='running' for r in busy) else 'queued'
    elif state=='processing':status='queued' if job.get('phase') in ('Starting','Waiting for analysis') else 'analyzing'
    elif errors:status='failed'
    elif state=='stopped':status='stopped'
    elif missing and not ready:status='failed'
    elif ready or review or archived:status='completed'
    else:status='rejected'
    detail=job.get('detail','')
    if archived:detail+=f' {archived} uploaded and removed locally. See Social for details.'
    if missing:detail+=f' {missing} export(s) moved or deleted. See My clips → Missing files.'
    if review and not ready and status=='completed' and not detail:
        detail='Analysis finished. Review the selection before creating a final video.'
    if status=='rejected' and not detail:
        detail=job.get('selection_reason') or 'No complete highlight qualified in the analyzed footage.'
    return dict(status=status,archived=archived,detail=detail.strip(),review_pending=review,caption_errors=errors[:3],
                rendering=len(busy),progress=max((r['progress'] for r in busy),default=0),
                analyzed_windows=job.get('next_index',0),total_seconds=(
                    job['measured_end']-(job.get('start_seconds') or 0) if job.get('measured_end') else job.get('total_seconds')),
                selection_reason=job.get('selection_reason',''),content=job.get('classification'),
                parallel=job.get('parallel',False))


def reconcile_segments(job):
    # Capture keeps this separate from analysis so a crash during inference loses no closed rows.
    ledger=Path(job['scratch'])/'captured.json'
    if not ledger.exists():return
    try:
        saved=json.loads(ledger.read_text())
        rows=saved['segments']
        if saved['id']!=job['id'] or len(rows)<len(job.get('captured_segments') or []):return
        if any(not Path(row[0]).resolve().is_relative_to(ledger.parent.resolve()) for row in rows):return
        job.update(captured_segments=rows,gaps=saved['gaps'])
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        job['detail']='Capture index could not be read. Retained files are available in Source details.'


def segment_ledger(session):
    if not session.get('archive') or not session.get('segments'):return
    path=Path(session['archive']['folder'])/'.sessions'/session['id']/'Recordings'
    path.mkdir(parents=True,exist_ok=True)
    tmp=path/'captured.tmp'
    tmp.write_text(json.dumps({key:session.get(key) for key in ('id','group_id','segments','gaps')}))
    tmp.replace(path/'captured.json')


def fragment_prefix(path):
    """Last complete mdat following a movie fragment. No scanning compressed frames."""
    size=path.stat().st_size
    offset=usable=0
    init=fragment=False
    with path.open('rb') as data:
        while offset+8<=size:
            data.seek(offset)
            length=int.from_bytes(data.read(4),'big')
            kind=data.read(4)
            header=8
            if length==1:
                header=16
                length=int.from_bytes(data.read(8),'big')
            if length<header or offset+length>size:break
            offset+=length
            if kind==b'moov':init=True
            if kind==b'moof' and init:fragment=True
            if kind==b'mdat' and fragment:
                usable=offset
                fragment=False
    return usable


def unfinished(job):
    # Only inspect the next sequential file in the known capture generation.
    root=Path(job['scratch'])
    rows=job.get('captured_segments') or []
    if root.name!='Recordings' or root.parent.name!=job['id'] or len(rows)<(job.get('next_index') or 0):return None
    gen=rows[-1][3] if rows and len(rows[-1])>3 else 0
    if type(gen)!=int or gen<0:return None
    parent=root/f'reconnect-{gen}' if gen else root
    index=sum(1 for r in rows if len(r)==3 or r[3]==gen)
    path=parent/f'part-{index:05d}.mp4'
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):return None
    return path,gen,fragment_prefix(path)


def recover_tail(job):
    """Retry from whole fragments, leaving the original unclosed recording untouched."""
    from smart_capture import media_info
    item=unfinished(job)
    if not item or not item[2]:return
    path,generation,length=item
    target=path.with_suffix('.recovered.mp4')
    import tempfile
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.mp4',delete=False) as dest:
        temp=Path(dest.name)
    try:
        with path.open('rb') as source,temp.open('wb') as out:
            while length:
                data=source.read(min(length,1024*1024))
                if not data:raise ValueError('Capture changed during recovery. Retry the saved recording.')
                out.write(data)
                length-=len(data)
        duration,streams=media_info(temp)
        if not {'audio','video'}<={s['codec_type'] for s in streams}:
            raise ValueError('Interrupted recording lacks a complete audio and video fragment.')
        temp.replace(target)
        rows=job.get('captured_segments') or []
        start=float(rows[-1][2]) if rows else 0
        job['captured_segments']=[*rows,[str(target),start,start+duration,generation]]
    finally:
        temp.unlink(missing_ok=True)
