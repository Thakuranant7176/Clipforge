"""Channel-specific draft routing and durable, private-only transfers."""
from contextlib import contextmanager
import hashlib
import json
import logging
from pathlib import Path
import re
import stat
import subprocess
import threading
import time
from typing import Literal
from urllib.error import HTTPError
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import Field
import creator_browser as browser
import content_groups as groups
from quality import Strict
import quality_store as store
import social_youtube as youtube
import social_instagram as instagram
import library_uploads as library
import upload_progress
from social_text import NAMES

router = APIRouter(prefix='/social')
router.include_router(groups.router)
router.include_router(instagram.router)
router.include_router(library.router)
lock = groups.lock
auth_lock = threading.Lock()
stop = threading.Event()
wake = threading.Event()
worker = None
logger = logging.getLogger('clipforge-social')

SCHEMA = """
CREATE TABLE IF NOT EXISTS social_accounts(
 id TEXT PRIMARY KEY, provider TEXT NOT NULL, name TEXT NOT NULL, channel TEXT,
 route TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS linked_channel ON social_accounts(provider,channel) WHERE channel IS NOT NULL;
CREATE TABLE IF NOT EXISTS social_plans(session TEXT PRIMARY KEY, source TEXT NOT NULL, accounts TEXT NOT NULL, cleanup INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS social_exports(
 id TEXT PRIMARY KEY, path TEXT NOT NULL, files TEXT NOT NULL, posts TEXT NOT NULL, cleanup INTEGER NOT NULL,
 state TEXT NOT NULL, detail TEXT DEFAULT '', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS social_deliveries(
 clip TEXT NOT NULL, account TEXT NOT NULL, state TEXT NOT NULL, remote TEXT, detail TEXT DEFAULT '',
 due REAL DEFAULT 0, attempts INTEGER DEFAULT 0, PRIMARY KEY(clip,account));
CREATE TABLE IF NOT EXISTS social_samples(
 id INTEGER PRIMARY KEY,clip TEXT NOT NULL,account TEXT NOT NULL,group_id TEXT,remote TEXT,
 source TEXT NOT NULL,values_json TEXT NOT NULL,created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS sample_history ON social_samples(clip,account,id);
CREATE INDEX IF NOT EXISTS social_due ON social_deliveries(state,due);
"""


def connect():
    db = store.connect()
    db.executescript(SCHEMA + library.SCHEMA)
    groups.migrate(db)
    return db


def confirm(title, text):
    script = '''on run argv
display dialog (item 2 of argv) with title (item 1 of argv) buttons {"Cancel","Confirm"} default button "Cancel" cancel button "Cancel"
end run'''
    try:
        ok = subprocess.run(['/usr/bin/osascript', '-e', script, title, text],
                            timeout=180, capture_output=True).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    if not ok:
        raise HTTPException(409, 'Cancelled. No changes were made.')


class Account(Strict):
    group_id: str | None = None
    username: str | None = None
    verified: bool = False
    provider: Literal['youtube','instagram','twitch']
    name: str = Field(min_length=1, max_length=80)
    folder: str | None = None


class BrowserRoute(Strict):
    group_id: str | None = None
    folder: str | None = None


class SignIn(BrowserRoute):
    client_source: Literal['default','file','saved'] = 'default'
    reconnect_id: str | None = Field(None, pattern=r'^[a-f0-9]{32}$')


def binding(folder):
    try:
        route = browser.bind_profile(folder)
    except browser.BrowserError as exc:
        raise HTTPException(409, str(exc)) from None
    label = route['aliases'].get(route.get('identity'))
    route['aliases'] = {route['identity']: label} if label else {}
    return route


def account_route(item):
    if item.group_id is None:
        return binding(item.folder)
    if item.folder is not None:
        raise HTTPException(409,'Use the browser assigned to the group.')
    with connect() as db:
        return groups.route_for(db,item.group_id)


def present(item):
    return dict(id=item['id'], ig_id=item['ig_id'], ig_checked=item['ig_checked'], group_id=item['group_id'],username=item['username'],provider=item['provider'], name=item['name'], channel=item['channel'],
                ig_status=instagram.connection(item),ig_method=item['ig_method'],ig_auto=bool(item['ig_auto']),
                ig_expires_at=item['ig_expires_at'],ig_uploaded_at=item['ig_uploaded_at'],ig_renew_failed=bool(item['ig_renew_failed']),
                browser=browser._label(json.loads(item['route'])), active=bool(item['active']))


def accounts(db, ids):
    if not ids or len(set(ids)) != len(ids):
        raise HTTPException(422, 'Select distinct accounts for this source.')
    result = []
    for key in ids:
        row = db.execute('SELECT * FROM social_accounts WHERE id=? AND active=1', (key,)).fetchone()
        if not row:
            raise HTTPException(409, 'An account was removed. Refresh your selection in Social.')
        result.append(row)
    return result


@router.get('/accounts')
def list_accounts():
    with connect() as db:
        rows = db.execute('SELECT * FROM social_accounts WHERE active=1 ORDER BY provider,created').fetchall()
    return {'accounts': [present(r) for r in rows], 'youtube': youtube.configured(),
            'managed': bool(youtube.distribution.client)}


@router.post('/accounts')
def add(item: Account):
    name = item.name.strip().lstrip('@')
    if not name or not name.isprintable():
        raise HTTPException(422, 'Enter a profile name or handle.')
    route = account_route(item)
    with lock, connect() as db:
        username=None
        if item.group_id is not None:
            if groups.route_for(db,item.group_id)!=route:
                raise HTTPException(409,'Browser changed. Verify the account again.')
            if item.provider=='youtube' or not item.verified:
                raise HTTPException(409,'Verify the signed-in account first. YouTube requires Google sign-in.')
            username=groups.handle(item.provider,item.username or '')
            if db.execute('SELECT 1 FROM social_accounts WHERE provider=? AND lower(username)=lower(?) AND active=1',
                          (item.provider,username)).fetchone():
                raise HTTPException(409,'This username already belongs to an active destination.')
        previous = db.execute('SELECT * FROM social_accounts WHERE provider=? AND channel IS NULL AND group_id IS ?',
                              (item.provider,item.group_id)).fetchall()
        if any(r['active'] and name.casefold() == r['name'].casefold() for r in previous):
            raise HTTPException(409, 'This profile already exists. Use a distinct handle.')
        key = uuid.uuid4().hex
        db.execute('INSERT INTO social_accounts(id,provider,name,route,created,group_id,username) VALUES(?,?,?,?,?,?,?)',
                   (key,item.provider,name,json.dumps(route),time.time(),item.group_id,username))
    return {'id':key}


@contextmanager
def exclusive():
    if not auth_lock.acquire(False):
        raise HTTPException(409, 'Finish the open sign-in window first.')
    try:
        yield
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(409, 'Could not authorize the account. Check the desktop client, channel and network.') from None
    finally:
        auth_lock.release()


@router.post('/youtube/console/{page}')
def console(page: Literal['api','clients','audience'], item: BrowserRoute):
    url = {'api':'https://console.cloud.google.com/apis/library/youtube.googleapis.com',
           'audience':'https://console.cloud.google.com/auth/audience',
           'clients':'https://console.cloud.google.com/auth/clients'}[page]
    try:
        return browser._launch(url,route=account_route(item))
    except browser.BrowserError as exc:
        raise HTTPException(409,str(exc)) from None


def check_youtube_account(db, row, group_id):
    if row['provider'] != 'youtube' or not row['channel']:
        raise HTTPException(409,'Select a connected YouTube channel.')
    groups.check_account(db,row,group_id)


@router.post('/accounts/{key}/youtube/check')
def check_youtube(key: str):
    with exclusive():
        with connect() as db:
            row = accounts(db,[key])[0]
            check_youtube_account(db,row,row['group_id'])
        # Refresh and verify mine=true. No upload, publication or queue change.
        youtube.token(row)
        with connect() as db:
            current=accounts(db,[key])[0]
            check_youtube_account(db,current,row['group_id'])
            if current['channel']!=row['channel']:
                raise HTTPException(409,'The YouTube connection changed. Check it again.')
            return {'channel':current['channel'],'name':current['name']}


@router.post('/youtube/connect')
def link(item: SignIn):
    with exclusive():
        route = account_route(item)
        if item.client_source == 'file' and youtube.distribution.client:
            raise HTTPException(409,'This installation manages its Google client.')
        if item.reconnect_id:
            with connect() as db:
                target = accounts(db,[item.reconnect_id])[0]
                check_youtube_account(db,target,item.group_id)
        channel, name, grant = youtube.authorize(route,item.client_source,item.reconnect_id)
        if item.reconnect_id and target['channel'] != channel:
            raise HTTPException(409,'You selected a different YouTube channel. Sign in again and choose '+target['name']+'. The original connection is unchanged.')
        with lock, connect() as db:
            if item.group_id is not None and groups.route_for(db,item.group_id)!=route:
                raise HTTPException(409,'Browser changed. Sign in again.')
            old = db.execute("SELECT * FROM social_accounts WHERE provider='youtube' AND channel=?", (channel,)).fetchone()
            if item.reconnect_id and (not old or not old['active'] or old['id']!=item.reconnect_id):
                raise HTTPException(409,'The connection changed. Refresh this group and try again.')
            if old and old['group_id']!=item.group_id:
                if old['active']:
                    raise HTTPException(409,'That YouTube channel is already linked to a different group.')
                db.execute('UPDATE social_accounts SET channel=NULL WHERE id=?',(old['id'],))
                old=None
            if old and old['active'] and not item.reconnect_id and item.client_source=='file':
                raise HTTPException(409,'This channel is already linked. Use Reconnect on the saved channel to change its client.')
            key = old['id'] if old else uuid.uuid4().hex
            db.execute("""INSERT INTO social_accounts(id,provider,name,channel,route,active,created,group_id) VALUES(?,?,?,?,?,1,?,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name,route=excluded.route,active=1""",
                (key, 'youtube', name, channel, json.dumps(route), time.time(),item.group_id))
            youtube.vault('grant-' + key, 'write', grant)
        return {'id':key,'name':name,'channel':channel}


@router.delete('/accounts/{key}')
def remove(key: str):
    with exclusive(), lock, connect() as db:
        row = accounts(db, [key])[0]
        if db.execute("SELECT 1 FROM social_deliveries WHERE account=? AND state IN ('sending','ig_sending','ig_polling','ig_publishing')", (key,)).fetchone():
            raise HTTPException(409, 'Wait for this transfer to finish.')
        if row['channel']:
            youtube.vault('grant-' + key, 'delete')
        if row['ig_id']:
            instagram.vault(key,'delete')
        db.execute('UPDATE social_accounts SET active=0,ig_id=NULL,ig_page=NULL,ig_checked=NULL WHERE id=?', (key,))
        db.execute("""UPDATE social_deliveries SET state='paused',detail='Account removed. Local file kept.'
                      WHERE account=? AND state IN ('queued','checking','manual','failed','ig_queued','ig_processing','ig_ready')""", (key,))
    return {'removed':True}


@router.post('/accounts/{key}/open')
def visit(key: str):
    with connect() as db:
        row = accounts(db, [key])[0]
        groups.check_account(db,row,row['group_id'])
    if row['username']:
        return groups.launch(json.loads(row['route']),groups.manual_url(row['provider'],row['username']))
    url = browser.DASHBOARDS[row['provider']]
    if row['provider']=='youtube':
        url = (url + 'channel/' + row['channel'] + '/videos') if row['channel'] else browser.DASHBOARDS['youtube-upload']
    elif row['provider']=='twitch' and re.fullmatch(r'[A-Za-z0-9_]{1,25}', row['name']):
        url += 'u/' + row['name'].lower() + '/content/video-producer'
    try:
        return browser._launch(url, route=json.loads(row['route']))
    except browser.BrowserError as exc:
        raise HTTPException(409, str(exc)) from None


def source_key(url):
    return hashlib.sha256(url.encode()).hexdigest()


def plan_source(request, sid, resume=False):
    """Bind authorization to a source and immutable account IDs before capture starts."""
    ids = request.social_accounts
    gid=request.group_id
    if not ids and gid is None:
        return
    source = source_key(request.url)
    cleanup = bool(request.cleanup_uploaded)
    with connect() as db:
        brand=groups.snapshot(groups.require(db,gid)) if gid is not None else None
        selected = accounts(db, ids) if ids else []
        for row in selected:groups.check_account(db,row,gid)
        if resume:
            existing = db.execute('SELECT * FROM social_plans WHERE session=?', (sid,)).fetchone()
            if (not existing or existing['group_id']!=gid or existing['source'] != source or json.loads(existing['accounts']) != ids
                    or bool(existing['cleanup']) != cleanup):
                raise HTTPException(409, 'Social choices changed. Please requeue this recording.')
            return json.loads(existing['brand'] or 'null')
    # Never promote an older manual queue entry when a grant is connected later.
    ig_grants = {r['id']:r['ig_id'] for r in selected if r['provider']=='instagram' and r['ig_id']}
    if any(r['id'] in ig_grants and (not r['ig_auto'] or instagram.connection(r)!='connected'
           or r['ig_method']=='instagram') for r in selected):
        raise HTTPException(409,'Check the Instagram connection and enable automatic uploads in Social, or use Upload after export.')
    direct = [r['name'] + ' (' + r['channel'] + ')' for r in selected if r['channel']]
    if ig_grants or direct:
        from urllib.parse import urlsplit
        url = urlsplit(request.url)
        title = Path(request.url).name if request.source_kind == 'local' else (url.hostname or '') + url.path
        if url.path == '/watch':
            from urllib.parse import parse_qs
            title += ' ' + parse_qs(url.query).get('v',[''])[0]
    if ig_grants:
        handles=', '.join('@'+r['username'] for r in selected if r['id'] in ig_grants)
        confirm('Upload Reels for review', f"Send the first final export of each clip from {title[:180]} to {handles} in {brand['name']}?\n\nThese uploads expire in 24 hours. Review in ClipForge. Nothing will be published automatically.")
    if direct:
        confirm('Private YouTube uploads', 'Send the first final version of each clip from ' + title[:180] +
                ' to these YouTube channels as private videos?\n\n' + '\n'.join(direct) +
                '\n\nNo public posting.' + (' Remove local exports only after posting is confirmed everywhere and you rate each clip.' if cleanup else ' Keep local exports.'))
    with connect() as db:
        if gid is not None:groups.require(db,gid)
        for row in accounts(db,ids) if ids else []:
            groups.check_account(db,row,gid)
            if row['ig_id']!=ig_grants.get(row['id']) or (row['ig_id'] and (not row['ig_auto'] or instagram.connection(row)!='connected')):
                raise HTTPException(409,'Instagram connection changed. Select your destinations again.')
        db.execute('INSERT INTO social_plans(session,source,accounts,cleanup,group_id,brand,ig_grants) VALUES(?,?,?,?,?,?,?)',
                   (sid,source,json.dumps(ids),int(cleanup),gid,json.dumps(brand),json.dumps(ig_grants)))
    return brand


def file_hash(path):
    with path.open('rb') as data:
        return hashlib.file_digest(data, 'sha256').hexdigest()


def stage(db, candidate, path, bundle):
    # Called in the same transaction as pending_exports. No delivery starts
    # until commit_export has indexed the final file.
    row = db.execute("SELECT session_id,json_extract(original,'$.group_id') AS group_id,json_extract(original,'$.source') AS source FROM quality_candidates WHERE id=?",
                     (candidate,)).fetchone()
    if not row:
        return
    plan = db.execute('SELECT * FROM social_plans WHERE session=?', (row['session_id'],)).fetchone()
    if not plan or not json.loads(plan['accounts']):
        return
    # If a stale checkpoint pointed at a different source, preserve its local
    # export and require manual review before any action.
    gid=plan['group_id']
    mismatch = (source_key(row['source'] or '') != plan['source'] or row['group_id']!=gid
                or bundle.get('group_id')!=gid)
    if db.execute("SELECT 1 FROM social_exports WHERE id=? AND state='prepared'", (candidate,)).fetchone():
        db.execute("DELETE FROM social_deliveries WHERE clip=?", (candidate,))
        db.execute("DELETE FROM social_exports WHERE id=? AND state='prepared'", (candidate,))
    inserted = db.execute("""INSERT OR IGNORE INTO social_exports(id,path,files,posts,cleanup,state,created,group_id)
                  VALUES(?,?,?,?,?,'prepared',?,?)""",
        (candidate, str(path), json.dumps(bundle['files']), json.dumps(bundle['posts']), plan['cleanup'], time.time(),gid))
    if not inserted.rowcount:
        return
    for key in json.loads(plan['accounts']):
        account = db.execute('SELECT * FROM social_accounts WHERE id=?', (key,)).fetchone()
        ig_owner=json.loads(plan['ig_grants'] or '{}').get(key)
        state = 'ig_queued' if ig_owner else 'queued' if account and account['channel'] else 'manual'
        detail=''
        if not account or not account['active']:
            state = 'paused'
            detail='The selected account is disconnected. Local copy kept.'
        if mismatch or (account and (account['group_id']!=gid or (ig_owner and ig_owner!=account['ig_id']))):
            state = 'blocked'
        db.execute('INSERT INTO social_deliveries(clip,account,state,detail,group_id,ig_owner) VALUES(?,?,?,?,?,?)',
                   (candidate,key,state,'Source or account changed. Local files kept.' if state=='blocked' else detail,gid,ig_owner))


@router.get('')
def overview():
    with connect() as db:
        rows = db.execute("""SELECT e.id,e.group_id,a.username,e.path,e.posts,e.cleanup,e.state AS export_state,e.detail AS storage,
                   d.account,d.state,d.detail,d.ig_owner,d.ig_expires,d.ig_container,d.remote,d.posted,d.checked,d.metrics_error,a.provider,a.name,a.channel,a.active,
                   d.due,d.attempts,d.ig_permalink,la.scheduled,la.created AS approved_at,
                   (SELECT rating FROM clip_ratings WHERE clip=e.id AND export_path=e.path ORDER BY id DESC LIMIT 1) AS rating,
                   (SELECT values_json FROM social_samples m WHERE m.clip=e.id AND m.account=d.account AND m.group_id IS e.group_id ORDER BY m.id DESC LIMIT 1) AS metrics,
                   (SELECT created FROM social_samples m WHERE m.clip=e.id AND m.account=d.account AND m.group_id IS e.group_id ORDER BY m.id DESC LIMIT 1) AS sampled
                   FROM social_exports e JOIN social_deliveries d ON e.id=d.clip
                   JOIN social_accounts a ON d.account=a.id
                   LEFT JOIN library_approvals la ON la.clip=d.clip AND la.account=d.account
                   WHERE e.state!='prepared' AND e.group_id IS d.group_id AND a.group_id IS e.group_id ORDER BY e.created DESC, a.provider, a.created""").fetchall()
    return [dict(r) | {'metrics':json.loads(r['metrics'] or '{}'),'posts':json.loads(r['posts'])[r['provider']],
                       'path': None if r['export_state']=='cleared' else r['path']} for r in rows]


@router.get('/progress')
def progress():
    # Startup initializes Social. Poll without running migrations or waiting
    # for the account lock during a transfer.
    with store.readonly() as db:
        return upload_progress.snapshot(db)


def delivery(db, clip, account):
    row = db.execute("""SELECT d.*,e.group_id AS owner,e.files,e.path,e.posts,e.cleanup,e.state AS export_state
        FROM social_deliveries d JOIN social_exports e ON d.clip=e.id WHERE clip=? AND account=?""",
        (clip, account)).fetchone()
    if not row:
        raise HTTPException(404, 'Social destination not found.')
    if row['owner']!=row['group_id']:
        raise HTTPException(409,'Upload group mismatch. Local copy kept.')
    return row


def update(db, clip, account, state, detail='', **fields):
    assert fields.keys() <= {'due','attempts','remote'}
    extra = ''.join(', ' + k + '=?' for k in fields)
    db.execute('UPDATE social_deliveries SET state=?, detail=?' + extra + ' WHERE clip=? AND account=?',
               (state, detail, *fields.values(), clip, account))


@router.post('/{clip}/{account}/review')
def review(clip: str, account: str):
    with connect() as db:
        item = delivery(db,clip,account)
        row = accounts(db,[account])[0]
        groups.check_account(db,row,item['group_id'])
    if not row['channel'] or not re.fullmatch(r'[A-Za-z0-9_-]{11}',item['remote'] or ''):
        raise HTTPException(409,'No YouTube receipt yet. Check Studio.')
    try:
        return browser._launch(browser.DASHBOARDS['youtube']+'video/'+item['remote']+'/edit',
                               route=json.loads(row['route']))
    except browser.BrowserError as exc:
        raise HTTPException(409,str(exc)) from None


@router.post('/{clip}/{account}/retry')
def retry(clip: str, account: str):
    with lock, connect() as db:
        item = delivery(db, clip, account)
        row = accounts(db,[account])[0]
        groups.check_account(db,row,item['group_id'])
        approved=library.approval(db,clip,account)
        if approved and approved['scheduled']>time.time():
            raise HTTPException(409,'This transfer is scheduled for later. Retry at the selected time.')
        if item['ig_owner']:
            if item['state'] not in ('failed','paused','ig_expired'):
                raise HTTPException(409,'This upload is not awaiting a retry.')
            instagram.retry(db,item)
            wake.set()
            return {'ok':True}
        if item['state'] not in ('failed','uncertain','paused') or item['export_state']!='ready':
            raise HTTPException(409, 'Only a stopped transfer can be retried.')
        if item['state']=='uncertain' and not item['remote']:
            confirm('Check YouTube Studio', 'Retry only if the last video is absent in Studio. A retry could create a duplicate.')
        update(db,clip,account,'checking' if item['remote'] else 'queued' if row['channel'] else 'manual',
               due=0, attempts=0)
    wake.set()
    return {'ok':True}


@router.post('/{clip}/{account}/confirm')
def manual(clip: str, account: str):
    with connect() as db:
        item = delivery(db, clip, account)
        row = db.execute('SELECT * FROM social_accounts WHERE id=?',(account,)).fetchone()
        if item['group_id'] is not None:
            groups.check_account(db,row,item['group_id'])
            if row['channel']:
                raise HTTPException(409,'Use YouTube processing verification for this channel.')
    if item['ig_owner']:
        raise HTTPException(409,'Temporary Instagram containers cannot be confirmed as saved copies.')
    if item['export_state']!='ready' or item['state'] not in ('manual','uncertain','paused','failed'):
        raise HTTPException(409, 'Check the current delivery status.')
    title = json.loads(item['posts'])['youtube']['title']
    confirm('Verify your saved copy', f"{title}\n{NAMES[row['provider']]} · {row['name']}\n\n"
            'Confirm only if you have checked a complete, playable upload on this account. Do not count temporary drafts.'
            + (' Files stay until posting is confirmed everywhere and the clip is rated.' if item['cleanup'] else ''))
    with lock, connect() as db:
        if item['group_id'] is not None:
            groups.check_account(db,accounts(db,[account])[0],item['group_id'])
        if delivery(db,clip,account)['state'] != item['state']:
            raise HTTPException(409, 'The upload changed. Check it again.')
        update(db,clip,account,'confirmed','You confirmed a playable copy.')
    wake.set()
    return {'ok':True}


def check_path(item):
    path = Path(item['path'])
    if (not path.is_absolute() or path.resolve() != path or
            not re.fullmatch(re.escape(item['id'])+r'-[a-f0-9]{16}_captioned\.mp4', path.name)):
        raise ValueError('Unexpected export path')
    return path


def cleanup(clip):
    """Only unchanged generated siblings of this exact rendition are eligible."""
    import job_queue
    with lock, job_queue.guard, connect() as db:
        item = db.execute('SELECT * FROM social_exports WHERE id=?',(clip,)).fetchone()
        if not item or not item['cleanup'] or item['state'] not in ('ready','cleaning'):
            return
        if not db.execute('SELECT 1 FROM clip_ratings WHERE clip=? AND export_path=?',(clip,item['path'])).fetchone():
            return
        states = db.execute('SELECT state,posted,metrics_error FROM social_deliveries WHERE clip=?',(clip,)).fetchall()
        if any(not r['posted'] or r['metrics_error'] for r in states):return
        if db.execute("""SELECT 1 FROM social_deliveries d LEFT JOIN social_accounts a ON d.account=a.id
                WHERE d.clip=? AND (a.id IS NULL OR a.active!=1 OR a.group_id IS NOT ? OR d.group_id IS NOT ?)""",
                (clip,item['group_id'],item['group_id'])).fetchone():return
        if item['group_id']:
            try:
                groups.require(db,item['group_id'])
                for dest in db.execute('SELECT * FROM social_deliveries WHERE clip=?',(clip,)):
                    if dest['group_id']!=item['group_id']:return
                    groups.check_account(db,accounts(db,[dest['account']])[0],item['group_id'])
                    check_owner(db,clip,dest['account'],item)
            except HTTPException:
                db.execute("UPDATE social_exports SET state='retained',detail='Account or group unavailable. Local copy kept.' WHERE id=?",(clip,))
                return
        if not states or any(r[0] not in ('confirmed','verified') for r in states):
            return
        try:
            path = check_path(item)
            files = json.loads(item['files'])
            if not {'.mp4','.edit.json','.posting.json','.social.txt'} <= files.keys():
                raise ValueError
            if not files.keys() <= {'.mp4','.ass','.edit.json','.posting.json','.social.txt'}:
                raise ValueError
            candidate = db.execute("SELECT output,asset,json_extract(original,'$.source') FROM quality_candidates WHERE id=?",(clip,)).fetchone()
            if not candidate or candidate[0] != str(path):
                raise ValueError
            protected = {Path(p).resolve() for p in candidate[1:] if p and str(p).startswith('/')}
            for row in db.execute("SELECT asset,json_extract(original,'$.source'),json_extract(original,'$.source_file') FROM quality_candidates"):
                protected.update(Path(v).resolve() for v in row if v and str(v).startswith('/'))
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pipeline_jobs'").fetchone():
                return
            if db.execute("""SELECT 1 FROM pipeline_jobs WHERE kind='render' AND state IN ('queued','running')
                       AND json_extract(payload,'$.candidate_id')=?""",(clip,)).fetchone():
                return
            todo = []
            for ext in sorted(files, key=lambda k:k=='.mp4'):
                sibling = path.with_suffix(ext)
                if item['state']=='cleaning' and not sibling.exists() and not sibling.is_symlink():
                    continue
                meta = sibling.lstat()
                if (sibling in protected or not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1
                        or file_hash(sibling) != files[ext]):
                    raise ValueError
                todo.append((sibling,meta))
            db.execute("UPDATE social_exports SET state='cleaning' WHERE id=?",(clip,))
            db.commit()
            for sibling, before in todo:
                after = sibling.lstat()
                if (after.st_ino,after.st_mtime_ns,after.st_ctime_ns) != (before.st_ino,before.st_mtime_ns,before.st_ctime_ns):
                    raise ValueError
                sibling.unlink()
            db.execute("""UPDATE quality_candidates SET state='uploaded',output=NULL
                          WHERE id=? AND output=?""",(clip,str(path)))
            db.execute("""UPDATE pipeline_jobs SET result=json_set(json_remove(result,'$.path'),'$.uploaded',1)
                WHERE kind='render' AND json_extract(payload,'$.candidate_id')=?
                AND json_extract(result,'$.path')=?""",(clip,str(path)))
            db.execute("UPDATE social_exports SET state='cleared',detail='Local export removed' WHERE id=?", (clip,))
        except (OSError, ValueError, TypeError):
            db.execute("""UPDATE social_exports SET state='retained',
                detail='Cleanup stopped. A file was moved, changed or could not be removed.' WHERE id=?""",(clip,))


def process(clip, key):
    with lock, connect() as db:
        try:
            item = delivery(db,clip,key)
        except HTTPException:
            update(db,clip,key,'blocked','Upload group mismatch. Local copy kept.')
            return
        if item['state'] not in ('queued','checking') or item['export_state']!='ready':
            return
        approved=library.approval(db,clip,key)
        if approved and max(approved['scheduled'],item['due'])>time.time():
            return
        account = db.execute('SELECT * FROM social_accounts WHERE id=?',(key,)).fetchone()
        try:
            groups.check_account(db,account,item['group_id'])
            if item['group_id']:check_owner(db,clip,key,item)
        except HTTPException as exc:
            update(db,clip,key,'paused',str(exc.detail))
            return
        if not account['channel'] or account['provider'] != 'youtube':
            update(db,clip,key,'paused','Reconnect the original channel.')
            return
        if not item['remote'] and not approved:
            import editorial
            editorial.refresh_delivery(db,clip,item['path'],item['group_id'])
            item=delivery(db,clip,key)
        update(db,clip,key,'sending' if not item['remote'] else 'checking')
    remote = item['remote']
    dispatched = False
    try:
        access = youtube.token(account)
        if not remote:
            path = check_path(dict(item) | {'id':clip})
            with path.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest() != json.loads(item['files'])['.mp4']:
                    raise HTTPException(409,'Export changed. No file was sent.')
                stream.seek(0)
                if stop.is_set():
                    raise HTTPException(409, 'ClipForge closed before transfer. Retry when ready.')
                dispatched = True
                with upload_progress.monitor(clip,key,stream):
                    remote = youtube.send(stream, json.loads(item['posts'])['youtube'], access)
            with connect() as db:
                update(db,clip,key,'checking','Waiting for YouTube processing.',remote=remote)
        done = youtube.verified(remote,account,access)
        with connect() as db:
            if done:
                update(db,clip,key,'verified','Private video processed on YouTube.')
            elif item['attempts'] >= 60:
                update(db,clip,key,'failed','Processing not confirmed. Check again later.')
            else:
                update(db,clip,key,'checking','Waiting for YouTube processing.',
                       due=time.time()+60,attempts=item['attempts']+1)
    except Exception as exc:
        with connect() as db:
            if isinstance(exc,HTTPError) and exc.code in (400,401,403,413,429):
                message={400:'YouTube rejected the request. Check this video and its details.',
                         401:'Google access expired. Reconnect this channel in Social.',
                         403:'YouTube denied access. Check API access, quota and channel permissions.',
                         413:'The video exceeds the upload limit.',
                         429:'YouTube rate limit reached. Try again later.'}[exc.code]
                update(db,clip,key,'failed',message)
            elif dispatched and not remote:
                update(db,clip,key,'uncertain','No receipt. Check Studio before retrying.')
            elif isinstance(exc,HTTPException):
                update(db,clip,key,'failed',str(exc.detail)[:220])
            elif isinstance(exc,FileNotFoundError):
                update(db,clip,key,'failed','The export file is missing.')
            elif item['attempts']<3:
                update(db,clip,key,'checking' if remote else 'queued','Connection problem. Retrying shortly.',
                       due=time.time()+30*(item['attempts']+1), attempts=item['attempts']+1)
            else:
                update(db,clip,key,'failed','Check your connection or reconnect the same YouTube channel.')


def check_owner(db,clip,key,item):
    if library.check_owner(db,clip,key,item):
        return True
    owner=db.execute("""SELECT c.group_id, c.output, p.accounts, p.brand, p.source,
                   json_extract(c.original,'$.source') AS url FROM quality_candidates c
                   JOIN social_plans p ON p.session=c.session_id AND p.group_id=c.group_id
                   WHERE c.id=?""",(clip,)).fetchone()
    if (not owner or owner['group_id']!=item['group_id'] or key not in json.loads(owner['accounts'])
            or owner['source']!=source_key(owner['url']) or owner['output']!=item['path']
            or Path(item['path']).parent.parent.parent.name!=json.loads(owner['brand'])['folder']):
        raise HTTPException(409,'This export no longer matches its group or source. Local copy kept.')


def open_manual(clip,key):
    # Claim once, even if the application quits while the browser launches.
    with lock,connect() as db:
        try:
            item=delivery(db,clip,key)
        except HTTPException:
            update(db,clip,key,'blocked','Upload group mismatch. Local copy kept.')
            return
        if item['opened'] or item['state']!='manual' or item['export_state']!='ready':return
        db.execute('UPDATE social_deliveries SET opened=1 WHERE clip=? AND account=?',(clip,key))
        db.commit()
        try:
            account=accounts(db,[key])[0]
            groups.check_account(db,account,item['group_id'])
            check_owner(db,clip,key,item)
            if not account['username']:raise HTTPException(409,'Verify your browser account.')
            visit(key)
            instruction='Choose Create on Instagram.' if account['provider']=='instagram' else 'Choose Upload in Video Producer.'
            update(db,clip,key,'manual',instruction+' Check @'+account['username']+' before choosing the MP4.')
        except HTTPException as exc:
            update(db,clip,key,'paused',str(exc.detail))


def tick():
    with connect() as db:
        db.execute("""UPDATE social_deliveries SET state='ig_expired',detail='Unpublished upload expired. Local export kept.'
                   WHERE state='ig_ready' AND ig_expires<=?""",(time.time(),))
        pending = db.execute("""SELECT d.clip,d.account,d.ig_owner FROM social_deliveries d
            JOIN social_exports e ON e.id=d.clip WHERE e.state='ready' AND
            d.state IN ('queued','checking','ig_queued','ig_processing') AND due<=? ORDER BY due,d.rowid LIMIT 1""",(time.time(),)).fetchone()
        manual_job = db.execute("""SELECT d.clip,d.account FROM social_deliveries d
            JOIN social_exports e ON e.id=d.clip WHERE e.state='ready' AND d.group_id IS NOT NULL
            AND d.state='manual' AND d.opened=0 ORDER BY e.created LIMIT 1""").fetchone()
        completed = db.execute("""SELECT id FROM social_exports e WHERE cleanup=1 AND state IN ('ready','cleaning')
            AND EXISTS(SELECT 1 FROM clip_ratings r WHERE r.clip=e.id AND r.export_path=e.path)
            AND NOT EXISTS(SELECT 1 FROM social_deliveries d WHERE d.clip=e.id AND (d.posted IS NULL OR d.metrics_error IS NOT NULL OR d.state NOT IN ('verified','confirmed')))""").fetchall()
    for item in completed:
        cleanup(item['id'])
    if manual_job:
        open_manual(*manual_job)
        return True
    if pending:
        (instagram.process if pending[2] else process)(pending[0],pending[1])
        return True
    return False


def run():
    maintenance_at=0
    while not stop.is_set():
        try:
            if tick():
                continue
            if time.monotonic()>=maintenance_at:
                maintenance_at=time.monotonic()+60
                with connect() as db:
                    link=db.execute("""SELECT d.clip,d.account FROM social_deliveries d
                       JOIN social_accounts a ON a.id=d.account WHERE d.ig_link_due<=?
                       AND d.ig_link_tries<6 AND d.ig_permalink IS NULL AND d.remote IS NOT NULL
                       AND a.active=1 AND a.ig_status='connected' AND d.state='confirmed' LIMIT 1""",(time.time(),)).fetchone()
                if link:instagram.sync_link(*link)
                instagram.maintain()
        except Exception as exc:
            logger.error('Social delivery stalled (%s). Retaining local files.',type(exc).__name__)
        wake.wait(6)
        wake.clear()


def start():
    global worker
    if worker and worker.is_alive():
        return
    with connect() as db:
        db.execute("""UPDATE social_deliveries SET state='uncertain',
            detail='Interrupted upload. Check Studio before retrying.' WHERE state='sending'""")
        db.execute("""UPDATE social_deliveries SET state='ig_processing',due=?,
             detail='Checking saved Meta receipt after restart.'
             WHERE state IN ('ig_sending','ig_polling','ig_publishing') AND ig_container IS NOT NULL""",(time.time()+60,))
        db.execute("""UPDATE social_deliveries SET state='failed',detail=CASE WHEN ig_attempted=1
             THEN 'Container unconfirmed. Wait 24 hours before requesting another transfer.' ELSE 'Interrupted before transfer. Retry the upload.' END
             WHERE state='ig_sending' AND ig_container IS NULL""")
    stop.clear()
    worker = threading.Thread(target=run,daemon=True,name='clipforge-social')
    worker.start()





def shutdown():
    stop.set()
    wake.set()
    if worker:
        worker.join(timeout=3)



class GroupPreparation(Strict):
    group: str
    clips: list[str] = Field(min_length=1,max_length=100)
    titles: dict[str,str] = Field(default_factory=dict,max_length=100)
    refresh: list[str] = Field(default_factory=list,max_length=100)


def group_copy(db,row,brand,title=None,refresh=False):
    import editorial
    record=json.loads(row['original'])
    if row['group_id'] not in (None,brand['id']) or record.get('group_id')!=row['group_id']:
        raise HTTPException(409,'Select clips from one content group at a time.')
    record.update(brand=brand,group_id=brand['id'],clip_id=row['id'])
    previous=editorial.saved(db,row)
    inputs=dict(previous,overrides={}) if refresh else previous
    draft,posts,audit=editorial.compose(record,inputs)
    if title is not None and inputs.get('music_credit'):
        draft,posts,audit=editorial.compose(record,dict(inputs,overrides=dict(inputs.get('overrides',{}),title=title.strip())))
    elif title is not None:
        # Switching hooks must keep the same description and tag set that the editor reviewed.
        import social_text
        draft,posts=social_text.drafts(record,draft.model_copy(update={'title':title.strip()}),
            [dict(text=inputs['spoken'])],manual=dict(title=title,description=draft.description,hashtags=draft.hashtags))
    return posts,dict(id=row['id'],title=draft.title,description=draft.description,
                      hashtags=draft.hashtags,choices=audit['choices'],signals=audit['signals'],
                      manual=bool(previous['overrides']))


@router.post('/preview-group')
def preview_group(item:GroupPreparation):
    with connect() as db:
        brand=groups.snapshot(groups.require(db,item.group))
        results=[]
        for key in dict.fromkeys(item.clips):
            row=db.execute('SELECT * FROM quality_candidates WHERE id=?',(key,)).fetchone()
            if not row or not store.available(row['output']):raise HTTPException(409,'Clip unavailable.')
            _,preview=group_copy(db,row,brand,refresh=key in item.refresh)
            results.append(preview)
        return results


@router.post('/prepare-group')
def prepare_group(item:GroupPreparation):
    import tempfile,shutil
    import social_text
    with lock,connect() as db:
        brand=groups.snapshot(groups.require(db,item.group))
        route=groups.route_for(db,item.group)
        destinations=db.execute('SELECT * FROM social_accounts WHERE group_id=? AND active=1',(item.group,)).fetchall()
        if not destinations:raise HTTPException(409,'Connect accounts to this group in Social first.')
        for account in destinations:groups.check_account(db,account,item.group)
        records=[]
        for key in dict.fromkeys(item.clips):
            row=db.execute('SELECT * FROM quality_candidates WHERE id=?',(key,)).fetchone()
            if not row or not row['output'] or not store.available(row['output']):raise HTTPException(409,'A selected export is unavailable. Refresh My clips.')
            record=json.loads(row['original'])
            if record.get('group_id') not in (None,item.group):raise HTTPException(409,'Select clips from one content group at a time.')
            title=item.titles.get(key)
            if title is not None and not 1<=len(title.strip())<=180:raise HTTPException(422,'Check title length.')
            posts,_=group_copy(db,row,brand,title,refresh=key in item.refresh)
            records.append((key,Path(row['output']),posts))
        folder=Path(tempfile.mkdtemp(prefix='ClipForge-post-',dir=Path(records[0][1]).parent))
        try:
            for key,path,posts in records:
                target=folder/path.name
                shutil.copy2(path,target)
                target.with_suffix('.posting.json').write_text(json.dumps(dict(group_id=item.group,clip_id=key,posts=posts),ensure_ascii=False,indent=2))
                target.with_suffix('.social.txt').write_text(social_text.as_text(posts))
        except Exception:
            shutil.rmtree(folder)
            raise
    subprocess.run(['/usr/bin/open',str(folder)],check=True)
    for provider in dict.fromkeys(a['provider'] for a in destinations):
        url={'youtube':'https://studio.youtube.com','instagram':'https://www.instagram.com','twitch':'https://dashboard.twitch.tv/content/video-producer'}[provider]
        groups.launch(route,url)
    return {'folder':str(folder),'count':len(records),'status':'manual'}
