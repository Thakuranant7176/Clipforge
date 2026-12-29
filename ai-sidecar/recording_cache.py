"""One private transfer per recorded source. Review assets never live in this cache."""
import hashlib
import json
import logging
import math
from pathlib import Path
import re
import sys
import threading
import uuid
import subprocess
from urllib.parse import urlparse

from evidence_cache import source_identity
import live_capture as live
import media_timeline as media
import source_index as ix

_guard = threading.Lock()
_formats = ('download.mp4', 'download.mkv', 'download.webm')
_changed = 'The temporary recording changed. Restore the original cache or import a permitted recording.'


def folder(job):
    scratch = Path(job['scratch'])
    if (scratch.name != job['id'] or scratch.parent.name != '.smart-work'
            or scratch.is_symlink() or scratch.parent.is_symlink()):
        raise ValueError('Recording folder does not match this source.')
    root = scratch / 'source-cache'
    if root.is_symlink():
        raise ValueError(_changed)
    return root


def identity(job):
    return dict(session=job['id'], group=job.get('group_id'), media=job['remote_identity'],
                url=hashlib.sha256(job['url'].encode()).hexdigest())


def saved_duration(job):
    """Only skip the platform lookup for a previously identified recording."""
    remote = job.get('remote_identity')
    if (job['source_kind'] == 'video' and job.get('archive') and remote and len(remote) == 3
            and remote[1] and math.isfinite(remote[2]) and remote[2] > 0
            and (job.get('next_index') or (folder(job) / 'owner.json').is_file())):
        return remote[2]


def _check(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(_changed)
    return source_identity(path)


def require(job):
    if job.get('deferred_access_error'):
        raise live.StreamAccessError(job['deferred_access_error'])
    receipt = job['cached_recording']
    path = Path(receipt['file'][0])
    end = receipt.get('end')
    advertised = job['remote_identity'][2]
    if (not isinstance(end,(int,float)) or not math.isfinite(end) or end<=0
            or (end!=advertised and (not float(advertised).is_integer() or abs(end-advertised)>=1))
            or receipt['owner'] != identity(job) or path.name not in _formats
            or _check(path) != receipt['file']):
        raise ValueError(_changed)
    return path


def _download(job, root, media_id):
    import smart_capture as smart
    if not re.fullmatch(r'[\w-]+', media_id):
        raise ValueError('Invalid recording identity. Import the original recording.')
    job['phase'] = 'Downloading recording'
    args = [sys.executable, '-m', 'yt_dlp', '--ignore-config', '--quiet', '--no-warnings',
            '--no-playlist', '--no-progress', '--no-simulate', '--continue',
            '--socket-timeout', '20', '--retries', '0', '--fragment-retries', '0',
            '--abort-on-unavailable-fragments', '--match-filter', '!is_live & !has_drm & id = '+media_id,
            '--js-runtimes', 'node:'+str(live.SUPPORT/'runtime/node/bin/node'),
            '--ffmpeg-location', str(live.SUPPORT/'runtime/bin'),
            '--format', smart.RECORDING_FORMAT, '--merge-output-format', 'mkv',
            '--print-to-file', 'after_move:%(id)s', str(root/'finished.id'),
            '-o', str(root/'download.%(ext)s'), '--', job['url']]
    code, error = smart._run_download(job, args, timeout=86400, folder=root)
    if code:
        if live.network_error(error.lower()) and not live.access_issue(error):
            raise live.StreamAccessError('Temporary connection failure during transfer. Check your internet connection.')
        if 'twitch.tv' in (urlparse(job['url']).hostname or '').lower():
            if live.access_issue(error) in ('verification', 'restricted'):
                raise live.StreamAccessError('Twitch requires sign-in or human verification. Import a permitted recording.')
            raise ValueError('Twitch transfer failed. Retry or import a permitted recording.')
        raise live.access_error(Exception(error))


def prepare(job):
    """A completed receipt survives restarts. Only the downloader can resume partial files."""
    import smart_capture as smart
    if job['source_kind'] != 'video':
        raise ValueError('Only recorded links can be cached.')
    job.pop('deferred_access_error', None)
    job.pop('cached_recording', None)
    root = folder(job)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    owner, ready, done = root/'owner.json', root/'ready.json', root/'finished.id'
    expected = identity(job)
    if any(p.is_symlink() or not p.is_file() or p.stat().st_nlink != 1 for p in root.iterdir()):
        raise ValueError(_changed)
    if owner.exists():
        if json.loads(owner.read_text()) != expected:
            raise ValueError(_changed)
    elif any(root.iterdir()):
        raise ValueError(_changed)
    else:
        ix.save(owner, expected)
    if ready.exists():
        receipt = json.loads(ready.read_text())
        if Path(receipt['file'][0]).parent != root.resolve():
            raise ValueError(_changed)
        job['cached_recording'] = receipt
        return require(job)
    _, media_id, duration = expected['media']
    if not done.exists():
        _download(job, root, str(media_id))
    paths = [root/name for name in _formats if (root/name).is_file()]
    if len(paths) != 1:
        raise ValueError('The complete recording was unavailable or changed. Retry or import a permitted copy.')
    path = paths[0]
    fingerprint = _check(path)
    job['phase'] = 'Checking complete recording'
    try:
        if not done.exists() or done.read_text().strip() != str(media_id):
            raise ValueError('Could not verify the recording ID. Check the link and retry.')
        actual, streams = media.media_info(path)
        end = smart.recording_end(job, 0, duration, actual, streams, whole_file=True)
        if not media.track_span(streams, actual, 'audio'):
            raise media.MediaTimingError('Recording has no audio track. Import a complete recording with audio.')
        media.check_part(path, end)
    except (ValueError, subprocess.SubprocessError):
        # Never promote an incomplete file on the next attempt simply because
        # the downloader sees a file with its expected final name.
        if _check(path) == fingerprint:
            path.rename(root/('incomplete-'+uuid.uuid4().hex+path.suffix))
            done.unlink(missing_ok=True)
        raise
    if _check(path) != fingerprint:
        raise ValueError(_changed)
    receipt = dict(owner=expected, file=fingerprint, end=end)
    ix.save(ready, receipt)
    job['cached_recording'] = receipt
    return path


def _all_exported(job):
    import pipeline
    import job_queue
    plan = json.loads((ix.folder(job)/'reviewed.json').read_text())
    if (plan['session_id'] != job['id'] or plan['group_id'] != job.get('group_id')
            or plan['mode'] != job.get('output_mode', 'short') or plan['range'] != [0,job['next_index']]
            or plan.get('unverified') or not plan['selected']):
        return False
    ranges = {(s['start'],s['end']) for s in plan['selected']}
    renders = pipeline.render_states(job['id'])
    if any(r['state'] != 'complete' for r in renders.values()):
        return False
    with job_queue.connect() as db:
        rows = db.execute("""SELECT c.id,c.state,c.output,c.group_id,r.seconds,
            json_extract(c.original,'$.start') AS a,json_extract(c.original,'$.end') AS b
            FROM quality_candidates c LEFT JOIN export_ranges r ON c.id=r.candidate_id AND c.output=r.path
            WHERE c.session_id=?""", (job['id'],)).fetchall()
        if (len(rows) != len(plan['selected']) or len(rows) != len(ranges)
                or len({r['output'] for r in rows}) != len(rows)
                or {(r['a'],r['b']) for r in rows} != ranges):
            return False
        for row in rows:
            render = renders.get(row['id'])
            if (not render or row['group_id'] != job.get('group_id') or row['state'] != 'exported'
                    or (row['seconds'] or 0) <= 0 or not row['output']):
                return False
            result = db.execute("SELECT result FROM pipeline_jobs WHERE id=? AND state='complete'",
                                (render['job_id'],)).fetchone()
            if not result or not result['result']:
                return False
            receipt = json.loads(result['result'])
            output = Path(row['output'])
            if (receipt.get('path') != str(output) or receipt.get('preview') or output.is_symlink()
                    or not output.is_file() or not output.stat().st_size):
                return False
            with output.open('rb') as data:
                if hashlib.file_digest(data,'sha256').hexdigest() != receipt.get('sha256'):
                    return False
    return True


def cleanup(job):
    """Fail closed. Only unlink the pinned generated file after every final render commits."""
    if not (job.get('source_kind') == 'video' and job.get('state') == 'complete'
            and job.get('analysis_complete')):
        return False
    try:
        with _guard:
            root = folder(job)
            ready = root/'ready.json'
            if not ready.exists():
                return False
            receipt = json.loads(ready.read_text())
            path = Path(receipt['file'][0])
            if (path.parent != root.resolve() or path.name not in _formats or not path.exists()
                    or receipt['owner'] != identity(job) or not _all_exported(job)):
                return False
            if path.is_symlink() or _check(path) != receipt['file']:
                return False
            path.unlink()
            import report
            report.reclaimed(job['id'],receipt['file'][3])
            return True
    except Exception:
        logging.getLogger('clipforge').warning('Recording cleanup skipped for %s', job.get('id'), exc_info=True)
        return False


def after_render(candidate_id):
    """A render can finish well after analysis or on a later launch."""
    import quality_store as store
    try:
        with store.connect() as db:
            row = db.execute('SELECT session_id,asset FROM quality_candidates WHERE id=?',(candidate_id,)).fetchone()
        if not row or not row['asset']:
            return
        session = row['session_id']
        review = Path(row['asset']).parent
        if review.name != session or review.parent.name != '.review':
            return
        scratch = review.parents[3]/'.smart-work'/session
        if (scratch/'source-cache'/'ready.json').is_file():
            job = json.loads((scratch/'progress.json').read_text())
            if job['id'] == session and Path(job['scratch']) == scratch:
                cleanup(job)
    except Exception:
        logging.getLogger('clipforge').warning('Could not check recording after export', exc_info=True)
