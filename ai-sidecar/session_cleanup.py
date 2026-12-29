"""Preview and retire one inactive source. No account, publishing or remote delete calls."""
from contextlib import ExitStack
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, Field
from typing import Literal

import creator_browser
import quality_store as store

log = logging.getLogger('clipforge-cleanup')
SCHEMA = """CREATE TABLE IF NOT EXISTS cleanup_in_progress(
    sid TEXT PRIMARY KEY, folder TEXT NOT NULL, manifest TEXT NOT NULL)"""
BUSY = 'This session is still in use. Wait for capture, processing and transfers to finish.'
UNSAFE = 'ClipForge could not verify file ownership. Check the session folder and any shared or linked files.'
STALE = 'The session changed. Check the new file and clip counts before confirming again.'
COMPANIONS = ('.ass', '.edit.json', '.posting.json', '.social.txt')
TRANSFERRING = {'uploading','sending','checking','processing','ig_sending','ig_processing',
                'ig_polling','ig_publishing','publishing'}


class Confirmation(BaseModel):
    confirm: Literal[True]
    revision: str = Field(pattern=r'^[a-f0-9]{64}$')


def require(ok, message=UNSAFE):
    if not ok:
        raise HTTPException(409, message)


def roots(job):
    sid = job['id']
    root, scratch = Path(job['storage_root']), Path(job['scratch'])
    require(root.is_absolute() and root != Path('/') and root.resolve(strict=True) == root)
    archive = job.get('archive')
    folder = None
    accepted = [root/'.smart-work'/sid]
    if archive:
        folder = Path(archive['folder'])
        require(archive['sessionId'] == sid and folder.parent.parent == root
                and re.fullmatch(r'\d{4}-\d{2}-\d{2}', folder.parent.name)
                and re.fullmatch(r'.+--[0-9a-f]{10}', folder.name)
                and folder.resolve() == folder)
        accepted.append(folder/'.sessions'/sid/'Recordings')
    require(scratch in accepted and scratch.resolve(strict=True) == scratch)
    progress = scratch/'progress.json'
    require(not progress.is_symlink() and progress.is_file())
    saved = json.loads(progress.read_text())
    require(saved['id'] == sid and saved['url'] == job['url'] and saved.get('group_id') == job.get('group_id')
            and saved.get('archive') == archive and Path(saved['storage_root']) == root
            and Path(saved['scratch']) == scratch)
    return root, scratch, folder


def upload_history(db, tables, sid, rows):
    """Conservative across app versions, disconnected accounts and earlier test receipts."""
    keys = {r['id'] for r in rows}
    selected = {r['id'] for r in rows if r['state']=='uploaded'}
    if 'social_plans' in tables:
        plan = db.execute('SELECT accounts FROM social_plans WHERE session=?',(sid,)).fetchone()
        if plan and json.loads(plan[0]):
            selected.update(keys)
    for table, column in [('social_deliveries','clip'),('library_approvals','clip'),
                          ('social_samples','clip'),('social_exports','id'),('posting_reviews','candidate')]:
        if table not in tables:
            continue
        for r in db.execute(f'''SELECT t.* FROM {table} t JOIN quality_candidates c
                                 ON c.id=t.{column} WHERE c.session_id=?''',(sid,)):
            if table=='social_deliveries':
                require(r['state'] not in TRANSFERRING, BUSY)
            selected.add(r[column])
    receipts = creator_browser.SUPPORT/'ClipForge'/'private-upload-tests'
    if receipts.exists():
        require(receipts.is_dir() and not receipts.is_symlink())
        selected.update(p.name.split('-',1)[0] for p in receipts.iterdir() if p.suffix=='.json')
    return selected & keys


def protected_paths(db, tables, jobs, removable):
    """An export or review file can itself have been imported as another source."""
    saved = set()
    def protect(*values):
        for value in values:
            if isinstance(value,str) and value.startswith('/'):
                saved.add(Path(value).resolve())
    for j in jobs.values():
        protect(j.get('url'),j.get('chat_path'))
    for r in db.execute("""SELECT id,asset,output,json_extract(original,'$.source'),
                      json_extract(original,'$.source_file') FROM quality_candidates"""):
        protect(r[3])
        if r[0] not in removable:
            protect(r[1],r[2],r[4])
    for row in db.execute("SELECT json_extract(request,'$.url'),json_extract(request,'$.chat_path') FROM night_sources"):
        protect(*row)
    # Older desktop imports can still be referenced outside the smart queue.
    if 'sources' in tables:
        for row in db.execute('SELECT file_path FROM sources WHERE file_path IS NOT NULL'):
            protect(row[0])
    if 'social_exports' in tables:
        for row in db.execute('SELECT path FROM social_exports'):
            protect(row[0])
    return saved


def inspect_paths(root, paths, protected):
    size = count = 0
    fingerprint = hashlib.sha256()
    device = root.stat().st_dev
    def inspect(path):
        nonlocal size, count
        info = path.lstat()
        require(path not in protected and info.st_dev==device)
        fingerprint.update(json.dumps([str(path),info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns]).encode())
        if stat.S_ISDIR(info.st_mode):
            for child in sorted(path.iterdir()):
                inspect(child)
        else:
            require(stat.S_ISREG(info.st_mode) and info.st_nlink==1)
            size += info.st_size
            count += 1
    for path in paths:
        require(path != root and path.is_relative_to(root) and path.resolve(strict=True)==path)
        inspect(path)
    return size, count, fingerprint.hexdigest()


def plan(db, job, jobs):
    import job_queue
    sid = job['id']
    capture = job.get('capture') or {}
    require(job['state'] in ('stopped','complete','error') and not job.get('dismissed')
            and not job.get('download_process') and not job.get('worker_active')
            and not capture.get('recorder_active') and capture.get('state') not in
            ('starting','recording','reconnecting','stopping'), BUSY)
    root, scratch, folder = roots(job)
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    queue = db.execute('SELECT state,request FROM night_sources WHERE id=?',(sid,)).fetchone()
    if queue:
        require(queue[0] in ('completed','rejected','failed','stopped','needs_access','replaced'), BUSY)
        request = json.loads(queue[1])
        require(request['url']==job['url'] and request.get('group_id')==job.get('group_id'))
    rows = list(db.execute("""SELECT c.id,c.asset,c.output,c.state,
        (SELECT MAX(id) FROM clip_ratings WHERE clip=c.id AND export_path IS c.output) AS rated
        FROM quality_candidates c WHERE c.session_id=? AND (c.asset IS NOT NULL OR c.output IS NOT NULL
        OR c.state='uploaded') ORDER BY c.id""",(sid,)))
    require(all(re.fullmatch('[0-9a-f]{24}',r['id']) for r in rows))
    keys = {r['id'] for r in rows}
    if 'pending_exports' in tables:
        require(not db.execute("""SELECT 1 FROM pending_exports p JOIN quality_candidates c ON p.id=c.id
                   WHERE c.session_id=?""",(sid,)).fetchone(), BUSY)
    renders = list(db.execute("""SELECT j.id,j.state,c.id AS clip,json_extract(j.result,'$.path') AS path
        FROM pipeline_jobs j JOIN quality_candidates c ON json_extract(j.payload,'$.candidate_id')=c.id
        WHERE c.session_id=? AND j.kind='render'""",(sid,))) if 'pipeline_jobs' in tables else []
    require(not any(r['state'] in ('running','queued') or r['id'] in job_queue.active for r in renders), BUSY)
    keep = upload_history(db,tables,sid,rows)
    remove = keys - keep
    protected = protected_paths(db,tables,jobs,remove)
    paths = {scratch}
    require(not rows or folder is not None)
    if folder:
        review = folder/'.review'/sid
        require(review.resolve()==review)
        # A review window may back multiple clips. Keep the entire window
        # whenever any protected clip still references it.
        if not keep and review.exists():
            paths.add(review)
        for row in rows:
            if row['id'] not in remove or not row['asset']:
                continue
            asset = Path(row['asset'])
            require(asset.parent==review and re.fullmatch(r'(passage-[0-9a-f]+|window-\d+)\.mp4',asset.name))
            if keep and asset not in protected and (asset.is_symlink() or asset.exists()):
                paths.add(asset)
        # Restrict exports to recorded render receipts or the current DB path.
        # Never glob a shared creator folder, or touch a custom export folder.
        outputs = {(r['id'],r['output']) for r in rows if r['output']}
        outputs.update((r['clip'],r['path']) for r in renders if r['path'])
        for key, name in outputs:
            if key not in remove:
                continue
            path = Path(name)
            preview = path.parent == review/'previews'
            require(path.parent in (folder,review/'previews') and
                    re.fullmatch(key+r'-[0-9a-f]{16}_'+('preview' if preview else 'captioned')+r'\.mp4',path.name),
                    'There is a custom or renamed export. Check its location before cleaning this session.')
            if not preview or keep:
                for item in [path] + ([] if preview else [path.with_suffix(ext) for ext in COMPANIONS]):
                    if item.is_symlink() or item.exists():
                        paths.add(item)
            edit = review/('edit-'+path.name[len(key)+1:len(key)+17])
            if keep and edit.exists() and not any(edit.name[5:] in Path(n).name for k,n in outputs if k in keep):
                paths.add(edit)
    paths = sorted(paths)
    size, count, digest = inspect_paths(root,paths,protected)
    status = dict(clips=len(rows),ungraded=sum(not r['rated'] for r in rows),
                  unselected=len(remove),protected=len(keep),bytes=size,files=count,
                  live=job.get('source_kind')=='live',resumable=job['state']!='complete')
    status['revision'] = hashlib.sha256(json.dumps([sid,digest,status,sorted(keep),
                            [tuple(r) for r in rows]],sort_keys=True).encode()).hexdigest()
    return status, root, paths, remove


def restore(stage, manifest):
    """Undo only renames that completed. Never overwrite a replacement."""
    root = stage.parent
    require(re.fullmatch(r'ClipForge cleanup [0-9a-f]{32}',stage.name) and stage.resolve()==stage)
    for name in reversed(manifest):
        src, dest = stage/name, root/name
        require(not Path(name).is_absolute() and '..' not in Path(name).parts
                and src.resolve()==src and dest.resolve()==dest)
        if src.exists():
            require(not dest.exists(), 'A recovery path is occupied. Keep both copies and check the cleanup folder.')
            src.rename(dest)
            parent = src.parent
            while parent != stage and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
    if stage.exists() and not any(stage.iterdir()):
        stage.rmdir()


def recover():
    # The journal is removed in the same SQLite commit as the gallery update.
    # A crash before that commit must put the old session back before discovery.
    with store.connect() as db:
        db.execute(SCHEMA)
        for sid, folder, raw in db.execute('SELECT * FROM cleanup_in_progress').fetchall():
            try:
                restore(Path(folder),json.loads(raw))
                db.execute('DELETE FROM cleanup_in_progress WHERE sid=?',(sid,))
            except Exception:
                log.exception('Recovery pending for session %s',sid)


def trash(folder):
    subprocess.run(['/usr/bin/trash','-s',str(folder)],check=True,timeout=30,capture_output=True)


def retire(db, job, jobs, revision):
    status, root, paths, remove = plan(db,job,jobs)
    require(revision==status['revision'], STALE)
    sid = job['id']
    stage = root/('ClipForge cleanup '+uuid.uuid4().hex)
    names = [str(p.relative_to(root)) for p in paths]
    db.execute(SCHEMA)
    require(not db.execute('SELECT 1 FROM cleanup_in_progress WHERE sid=?',(sid,)).fetchone(),
            'This session has a pending recovery. Restart ClipForge and check the cleanup folder.')
    db.execute('INSERT INTO cleanup_in_progress VALUES(?,?,?)',(sid,str(stage),json.dumps(names)))
    db.commit()
    try:
        db.execute('BEGIN IMMEDIATE')
        require(plan(db,job,jobs)[0]['revision']==revision, STALE)
        stage.mkdir(mode=0o700)
        for path, name in zip(paths,names):
            target = stage/name
            target.parent.mkdir(parents=True,exist_ok=True)
            require(path.resolve(strict=True)==path and target.parent.resolve()==target.parent)
            path.rename(target)
        for key in remove:
            db.execute("""UPDATE quality_candidates SET state='removed',asset=NULL,output=NULL
                          WHERE id=? AND session_id=?""",(key,sid))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pipeline_jobs'").fetchone():
            db.executemany("DELETE FROM pipeline_jobs WHERE kind='render' AND json_extract(payload,'$.candidate_id')=?",
                           [(key,) for key in remove])
        db.execute('DELETE FROM night_sources WHERE id=?',(sid,))
        db.execute('DELETE FROM cleanup_in_progress WHERE sid=?',(sid,))
        db.commit()
    except Exception:
        db.rollback()
        restore(stage,names)
        db.execute('DELETE FROM cleanup_in_progress WHERE sid=?',(sid,))
        db.commit()
        raise
    jobs.pop(sid,None)
    job['dismissed'] = True
    return status, stage


def cleanup(sid, confirmation=None):
    import distribution, job_queue, overnight, render_engine, smart_capture as smart, social
    if not re.fullmatch('[0-9a-f]{32}',sid):
        raise HTTPException(404,'Session not found.')
    try:
        # Never wait for a network operation or a render under the scheduler lock.
        with ExitStack() as stack:
            for lock in (overnight.guard,smart.lock,social.lock,job_queue.guard,
                         distribution.lock,render_engine.render_lock):
                require(lock.acquire(timeout=.25), 'ClipForge is busy. Try again after the current operation finishes.')
                stack.callback(lock.release)
            require(sid not in overnight.checking and sid not in overnight.probing and sid not in smart._link_checks,BUSY)
            if sid not in smart.jobs:
                raise HTTPException(404,'This session has already closed. Refresh Activity.')
            job = smart.jobs[sid]
            with overnight.connect() as db:
                db.execute('BEGIN IMMEDIATE' if confirmation else 'BEGIN')
                if confirmation is None:
                    return plan(db,job,smart.jobs)[0]
                status, stage = retire(db,job,smart.jobs,confirmation.revision)
                smart.probed.pop(sid,None)
        try:
            trash(stage)
        except (OSError,subprocess.SubprocessError):
            if stage.exists():
                return dict(status, recovery_folder=str(stage))
        return status
    except HTTPException:
        raise
    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,RuntimeError,subprocess.SubprocessError):
        log.exception('Could not safely clean session %s',sid)
        raise HTTPException(409,'Cleanup could not finish. Check folder permissions and free space, then refresh Activity. Restart ClipForge if a recovery is pending.') from None
