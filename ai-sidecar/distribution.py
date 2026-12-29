"""Review-only posting drafts. Upload requires a registered desktop client and per-file approval."""
import base64,hashlib,json,os,secrets,subprocess,threading,time
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs,urlparse,urlencode
from urllib.request import Request,build_opener,HTTPRedirectHandler
from fastapi import APIRouter,HTTPException
from pydantic import AwareDatetime,Field,model_validator
import quality_store
import upload_progress
import creator_browser
from editing import PostingDraft
from quality import Strict
from browser_session import LocalDraft

router=APIRouter(prefix='/distribution')
lock=threading.Lock()
client=os.environ.get('CLIPFORGE_YOUTUBE_CLIENT_ID','')
DELETED_CLIENT = ('Google says this OAuth client was deleted (401 deleted_client). Restore it in Google Cloud '
                  'or select a valid Desktop JSON and sign in again for this channel.')
ACCESS_DENIED = ('Google sign-in was cancelled or denied. If the app is in testing, add the sign-in email '
                 'to the project’s test users under Google Auth Platform → Audience.')
providers=('youtube','instagram','twitch','tiktok')

class Review(Strict):
    provider:Literal['youtube','instagram','twitch','tiktok']
    draft:PostingDraft
    revision:str=Field(pattern=r'^[0-9a-f]{64}$')
    publish_at:AwareDatetime|None=None

    @model_validator(mode='after')
    def check_time(self):
        if self.publish_at and self.publish_at.timestamp()<time.time()+600:
            raise ValueError('Schedule at least ten minutes from now.')
        return self

def connect():
    db=quality_store.connect()
    db.execute("""CREATE TABLE IF NOT EXISTS posting_reviews (
      candidate TEXT, revision TEXT, provider TEXT, body TEXT, state TEXT,
      updated REAL, remote_id TEXT, PRIMARY KEY(candidate,revision,provider))""")
    return db

def current(key):
    row=quality_store.candidate(key)
    if not row or not quality_store.available(row['output']):raise HTTPException(404,'Choose an available export.')
    if row['original'].get('group_id'):
        raise HTTPException(409,'Review this group’s destinations in Social.')
    path=Path(row['output'])
    if path.suffix.lower()!='.mp4' or path.is_symlink():raise HTTPException(409,'Choose the original MP4.')
    with path.open('rb') as stream:revision=hashlib.file_digest(stream,'sha256').hexdigest()
    return path,revision,row['original']

@router.get('/{key}')
def review(key:str):
    path,revision,source=current(key)
    try:
        document=LocalDraft.model_validate_json(path.with_suffix('.posting.json').read_text())
        if document.clip_id!=key:raise ValueError()
        draft=PostingDraft(**document.model_dump(include=set(PostingDraft.model_fields)))
    except (ValueError,OSError):draft=PostingDraft(title=source['title'][:180])
    with connect() as db:
        rows=db.execute('SELECT * FROM posting_reviews WHERE candidate=? AND revision=?',(key,revision)).fetchall()
    return dict(revision=revision,draft=draft,providers=providers,youtube_api=bool(client),
        browser=creator_browser.current(),
        saved={r['provider']:dict(json.loads(r['body']),state=r['state'],remote_id=r['remote_id']) for r in rows})

@router.post('/{key}/review')
def save(key:str,item:Review):
    _,revision,_=current(key)
    if revision!=item.revision:raise HTTPException(409,'This video changed. Review the new version first.')
    with connect() as db:
        old=db.execute('SELECT state FROM posting_reviews WHERE candidate=? AND revision=? AND provider=?',
                       (key,revision,item.provider)).fetchone()
        if old and old[0]!='reviewed':raise HTTPException(409,'Check the existing upload in your creator dashboard first.')
        db.execute('INSERT OR REPLACE INTO posting_reviews VALUES(?,?,?,?,?,?,NULL)',
            (key,revision,item.provider,item.model_dump_json(),'reviewed',time.time()))
    return {'state':'reviewed'}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def authorize(app=None,route=None):
    # The single-file workflow uses a temporary grant. Connected channels also
    # need read-only identity/processing checks and an offline refresh grant.
    app_id=app['client_id'] if app else client
    secret=app.get('client_secret') if app else os.environ.get('CLIPFORGE_YOUTUBE_CLIENT_SECRET')
    scopes='https://www.googleapis.com/auth/youtube.upload'
    if app:scopes+=' https://www.googleapis.com/auth/youtube.readonly'
    state=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(64)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    received={}
    class Callback(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            url=urlparse(self.path)
            params=parse_qs(url.query)
            if url.path!='/callback' or params.get('state')!=[state]:
                self.send_error(400)
                return
            received.update(params)
            self.send_response(200)
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.end_headers()
            self.wfile.write(b'Return to ClipForge. You may close this page.')
    with HTTPServer(('127.0.0.1',0),Callback) as http:
        http.timeout=1
        redirect=f'http://127.0.0.1:{http.server_port}/callback'
        query=urlencode(dict(client_id=app_id,redirect_uri=redirect,response_type='code',state=state,
            prompt='select_account consent',scope=scopes,
            access_type='offline' if app else 'online',code_challenge=challenge,code_challenge_method='S256'))
        try:
            creator_browser.open_google_consent('https://accounts.google.com/o/oauth2/v2/auth?'+query,route)
        except creator_browser.BrowserError as exc:
            raise HTTPException(409,str(exc)) from None
        end=time.monotonic()+180
        while not received and time.monotonic()<end:http.handle_request()
    error = received.get('error',[None])[0]
    if error == 'deleted_client':
        raise HTTPException(409,DELETED_CLIENT)
    if error == 'access_denied':
        raise HTTPException(403,ACCESS_DENIED)
    if error or not received.get('code'):
        # Google can show an error without redirecting to the local callback.
        raise HTTPException(403,'Sign-in did not finish. If Google showed 401 deleted_client, restore the client or choose a valid Desktop JSON. Otherwise try signing in again.')
    fields=dict(client_id=app_id,code=received['code'][0],redirect_uri=redirect,grant_type='authorization_code',code_verifier=verifier)
    if secret:fields['client_secret']=secret
    req=Request('https://oauth2.googleapis.com/token',data=urlencode(fields).encode())
    with build_opener(NoRedirect()).open(req,timeout=25) as response:grant=json.load(response)
    return grant if app else grant['access_token']

def metadata(item):
    status={'privacyStatus':'private'}
    if item.publish_at:
        if item.publish_at.timestamp()<=time.time()+120:raise HTTPException(409,'Choose a later publication time.')
        status['publishAt']=item.publish_at.astimezone(timezone.utc).isoformat().replace('+00:00','Z')
    return {'snippet':{'title':item.draft.title,'description':(item.draft.description+'\n'+item.draft.hashtags).strip()},'status':status}

def youtube(stream,item,token):
    return upload_video(stream,metadata(item),token)

def upload_video(stream,body,token):
    opener=build_opener(NoRedirect())
    headers={'Authorization':'Bearer '+token,'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Type':'video/mp4',
             'X-Upload-Content-Length':str(os.fstat(stream.fileno()).st_size)}
    request=Request('https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&notifySubscribers=false&part=snippet,status',
        data=json.dumps(body).encode(),headers=headers)
    with opener.open(request,timeout=30) as response:url=response.headers['Location']
    target=urlparse(url)
    if (target.scheme!='https' or target.netloc not in ('www.googleapis.com','youtube.googleapis.com')
            or target.path!='/upload/youtube/v3/videos' or not parse_qs(target.query).get('upload_id')):
        raise ValueError('Unexpected upload endpoint')
    request=Request(url,method='PUT',data=upload_progress.body(stream),headers={'Authorization':headers['Authorization'],'Content-Type':'video/mp4','Content-Length':headers['X-Upload-Content-Length']})
    with opener.open(request,timeout=600) as response:return json.load(response)['id']

class Approval(Strict):
    revision:str=Field(pattern=r'^[0-9a-f]{64}$')
    action:Literal['upload private','schedule publication']

@router.post('/{key}/youtube')
def upload(key:str,approval:Approval):
    if not client:raise HTTPException(409,'This build uses YouTube Studio for uploads.')
    if not lock.acquire(False):raise HTTPException(409,'An upload is already in progress.')
    try:
        path,revision,_=current(key)
        if revision!=approval.revision:raise HTTPException(409,'Review the current export first.')
        with connect() as db:
            saved=db.execute("SELECT * FROM posting_reviews WHERE candidate=? AND revision=? AND provider='youtube'",(key,revision)).fetchone()
        if not saved or saved['state']!='reviewed':raise HTTPException(409,'A fresh local review is required.')
        item=Review.model_validate_json(saved['body'])
        if not item.draft.title.strip() or len(item.draft.title)>100:raise HTTPException(422,'Choose a title of 1 to 100 characters.')
        if bool(item.publish_at)!=(approval.action=='schedule publication'):raise HTTPException(409,'Review the publication time.')
        action='Schedule PUBLIC release at '+str(item.publish_at) if item.publish_at else 'Upload privately'
        text=action+' on YouTube?\n'+path.name+'\n'+item.draft.title
        script='on run argv\ndisplay dialog (item 1 of argv) buttons {"Cancel","Continue"} default button "Cancel" cancel button "Cancel" with title "ClipForge"\nend run'
        if subprocess.run(['/usr/bin/osascript','-e',script,text],capture_output=True,timeout=120).returncode:
            raise HTTPException(403,'Upload cancelled.')
        token=authorize()
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=revision:raise HTTPException(409,'Video changed since review.')
            stream.seek(0)
            with connect() as db:
                if not db.execute("""UPDATE posting_reviews SET state='verify in Studio' WHERE candidate=? AND revision=?
                    AND provider='youtube' AND state='reviewed' AND body=?""",(key,revision,saved['body'])).rowcount:
                    raise HTTPException(409,'Review changed. Check the current draft.')
            remote=youtube(stream,item,token)
        with connect() as db:
            db.execute("UPDATE posting_reviews SET state=?,remote_id=? WHERE candidate=? AND revision=? AND provider='youtube'",
                       ('scheduled' if item.publish_at else 'private',remote,key,revision))
        return {'video_id':remote}
    except HTTPException:raise
    except Exception:raise HTTPException(502,'Could not confirm YouTube upload. Check Studio before trying again.') from None
    finally:lock.release()
