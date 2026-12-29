"""Brand configuration, browser identity and immutable source settings."""
import json
from pathlib import Path
import re
import threading
import time
from typing import Literal
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import Field
import creator_browser as browser
from quality import Strict

router = APIRouter()
lock = threading.RLock()


def connect():
    import social
    return social.connect()


def migrate(db):
    # Migrate existing 0.6 installations without assigning any legacy media.
    with lock:
        db.execute("""CREATE TABLE IF NOT EXISTS content_groups(
          id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
          folder TEXT UNIQUE NOT NULL, style TEXT NOT NULL, tags TEXT NOT NULL,
          route TEXT, archived INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL)""")
        for table, fields in {
            'content_groups': {'voice':"TEXT NOT NULL DEFAULT 'auto'"},
            'social_accounts': {'group_id':'TEXT','username':'TEXT','ig_id':'TEXT','ig_page':'TEXT','ig_checked':'REAL',
                                'ig_method':'TEXT','ig_business':'TEXT','ig_status':'TEXT','ig_auto':'INTEGER DEFAULT 0',
                                'ig_expires_at':'REAL','ig_next_check':'REAL','ig_renew_after':'REAL','ig_uploaded_at':'REAL',
                                'ig_renew_failed':'INTEGER DEFAULT 0'},
            'social_plans': {'group_id':'TEXT','brand':'TEXT','ig_grants':'TEXT'},
            'social_exports': {'group_id':'TEXT'},
            'social_deliveries': {'group_id':'TEXT','ig_owner':'TEXT','ig_container':'TEXT','ig_expires':'REAL','opened':'INTEGER DEFAULT 0','posted':'REAL','checked':'REAL','metrics_error':'TEXT','refresh_at':'REAL DEFAULT 0',
                                  'ig_permalink':'TEXT','ig_attempted':'INTEGER DEFAULT 0','ig_link_due':'REAL',
                                  'ig_link_tries':'INTEGER DEFAULT 0','ig_publish_pending':'INTEGER DEFAULT 0'},
        }.items():
            columns = {r[1] for r in db.execute('PRAGMA table_info('+table+')')}
            for field,kind in fields.items():
                if field not in columns:
                    db.execute(f'ALTER TABLE {table} ADD COLUMN {field} {kind}')
        db.execute("""UPDATE social_accounts SET ig_method='facebook',ig_status='connected',ig_auto=1
                      WHERE ig_id IS NOT NULL AND ig_page IS NOT NULL AND ig_method IS NULL AND active=1""")
        db.execute('CREATE INDEX IF NOT EXISTS social_group ON social_accounts(group_id,active)')
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS instagram_owner ON social_accounts(ig_id) WHERE active=1 AND ig_id IS NOT NULL")
        db.commit()


class Group(Strict):
    name: str = Field(min_length=1,max_length=64)
    description: str = Field('',max_length=500)
    voice: Literal['auto','gaming','podcast','standup','education','general'] = 'auto'
    style: Literal['natural','punchy','editorial'] = 'natural'
    tags: str = Field('',max_length=100)


class Profile(Strict):
    repair: bool = False
    folder: str
    identity: str
    alias: str = Field('',max_length=48)


def require(db,key,active=True):
    row=db.execute('SELECT * FROM content_groups WHERE id=?',(key,)).fetchone()
    if not row or (active and row['archived']):
        raise HTTPException(409,'This content group is archived or deleted. Choose an active group.')
    return row


def checked(route):
    try:
        browser._selected(route)
    except browser.BrowserError:
        raise HTTPException(409,'Browser profile unavailable. Restore the original or choose Repair profile in Social → Groups.') from None
    return route


def route_for(db,key):
    raw=require(db,key)['route']
    if not raw:
        raise HTTPException(409,'Connect a browser profile for this group first.')
    return checked(json.loads(raw))


def check_account(db,row,group_id):
    if not row or not row['active']:
        raise HTTPException(409,'This account is disconnected. Reconnect it in Social.')
    if row['group_id'] != group_id:
        raise HTTPException(409,'This account belongs to a different content group.')
    if group_id:
        expected=route_for(db,group_id)
        route=json.loads(row['route'])
        if any(route.get(k)!=expected.get(k) for k in ('selected','identity')):
            raise HTTPException(409,'The saved browser profile changed. Reconnect this account.')
        if not row['channel'] and not row['username']:
            raise HTTPException(409,'Verify the account in Social before selecting it.')


def snapshot(row):
    return {k:row[k] for k in ('id','name','folder','style','tags','voice')}


def root_for(base,brand):
    if not brand:
        return base
    target=base.resolve()/'Groups'/brand['folder']
    if target.resolve()!=target or target.parent!=base.resolve()/'Groups':
        raise HTTPException(409,'The group folder is no longer safe. Check your Clips folder.')
    return target


@router.get('/groups')
def listing():
    with connect() as db:
        rows=db.execute('SELECT * FROM content_groups ORDER BY created').fetchall()
    result=[]
    for row in rows:
        item=dict(row)
        route=json.loads(item.pop('route') or 'null')
        item.update(profile=None,problem='')
        if route:
            item['profile']={'folder':route['selected'],'identity':route.get('identity',route['selected']),
                             'label':browser._label(route),'alias':route['aliases'].get(route.get('identity'),'')}
            try:checked(route)
            except HTTPException as exc:item['problem']=exc.detail
        result.append(item)
    return result


@router.post('/groups')
def create(item:Group):
    return write(item)


@router.post('/groups/{key}')
def edit(key:str,item:Group):
    return write(item,key)


def write(item,key=None):
    name=item.name.strip()
    if not name or not name.isprintable():
        raise HTTPException(422,'Enter a group name.')
    tags=item.tags.replace(',',' ').split()
    if len(tags)>3 or any(not re.fullmatch(r'#?\w{2,28}',t) for t in tags):
        raise HTTPException(422,'Enter up to three hashtags of 2–28 letters or numbers.')
    values=(name,item.description.strip(),item.style,' '.join('#'+t.lstrip('#') for t in tags))
    with lock,connect() as db:
        if any(r['name'].casefold()==name.casefold() and r['id']!=key for r in db.execute('SELECT id,name FROM content_groups')):
            raise HTTPException(409,'That group name is already in use.')
        if key:
            require(db,key,False)
            db.execute('UPDATE content_groups SET name=?,description=?,style=?,tags=? WHERE id=?',(*values,key))
        else:
            key=uuid.uuid4().hex
            folder=(re.sub(r'[^\w -]+','',name).strip() or 'Brand')+'--'+key[:12]
            db.execute('INSERT INTO content_groups(name,description,style,tags,id,folder,created) VALUES(?,?,?,?,?,?,?)',
                       (*values,key,folder,time.time()))
        db.execute('UPDATE content_groups SET voice=? WHERE id=?',(item.voice,key))
    return {'id':key}


@router.post('/groups/{key}/archive')
def archive(key:str, archived:bool=True):
    return retire(key,archived)


@router.delete('/groups/{key}')
def delete(key:str):
    return retire(key,True,True)


def retire(key,archived,delete=False):
    import social
    with social.exclusive(),lock,connect() as db:
        require(db,key,False)
        if db.execute("SELECT 1 FROM social_deliveries WHERE group_id=? AND state IN ('sending','ig_sending','ig_publishing','ig_polling')",(key,)).fetchone():
            raise HTTPException(409,'Finish the current transfer first.')
        if archived:
            db.execute("""UPDATE social_deliveries SET state='paused',detail='Group unavailable. Local copy kept.'
                WHERE group_id=? AND state IN ('manual','queued','checking','failed','ig_queued','ig_processing','ig_ready')""",(key,))
        if delete:
            db.execute('DELETE FROM library_routes WHERE group_id=?',(key,))
            for row in db.execute("SELECT id FROM social_accounts WHERE group_id=? AND active=1 AND channel IS NOT NULL",(key,)):
                social.youtube.vault('grant-'+row['id'],'delete')
            for row in db.execute("SELECT id FROM social_accounts WHERE group_id=? AND active=1 AND ig_id IS NOT NULL",(key,)):
                social.instagram.vault(row['id'],'delete')
            db.execute("UPDATE social_accounts SET active=0,ig_id=NULL,ig_page=NULL,ig_checked=NULL,channel=NULL,route='{}',username=NULL WHERE group_id=?",(key,))
            db.execute('''DELETE FROM social_accounts WHERE group_id=? AND id NOT IN (SELECT account FROM social_deliveries)
                AND id NOT IN (SELECT value FROM social_plans, json_each(social_plans.accounts) WHERE group_id=?)''',(key,key))
            db.execute('DELETE FROM content_groups WHERE id=?',(key,))
        else:
            db.execute('UPDATE content_groups SET archived=? WHERE id=?',(int(archived),key))
    return {'id':key}


@router.get('/profiles')
def profiles():
    options=browser.choices()
    result=[]
    for choice in options['choices']:
        if choice['id']==browser.SYSTEM:continue
        try:identity=browser._identity(choice['id'])
        except browser.BrowserError:continue
        result.append(dict(choice,identity=identity))
    result.extend(dict(id=name,identity=name,label=name) for name in browser.installed() if browser.safari_work() is None)
    with connect() as db:
        for row in db.execute("SELECT id,name,route FROM content_groups WHERE route IS NOT NULL"):
            route=json.loads(row['route'])
            for opt in result:
                if route.get('identity',route['selected'])==opt['identity']:
                    opt['owner']=row['id']
                    opt['label']=browser._label(route)
                    opt['alias']=route['aliases'].get(opt['identity'],'')
    return dict(choices=result,selected=options['selected'],brave=browser.safari_work() is None and browser._installed())


def profile(item):
    folder=item.folder
    alias=item.alias.strip()
    if alias and not alias.isprintable():raise HTTPException(422,'Choose a readable profile name.')
    if folder in browser.APPS:
        if item.identity!=folder:raise HTTPException(409,'Select the installed browser again.')
        return checked({'selected':folder,'aliases':{}})
    try:identity=browser._identity(folder)
    except browser.BrowserError:
        raise HTTPException(409,'This profile is unavailable. Refresh the profile list.') from None
    if item.identity!=identity:raise HTTPException(409,'Browser profile changed. Select the current profile.')
    return checked({'selected':folder,'identity':identity,'aliases':{identity:alias} if alias else {}})


@router.post('/groups/{key}/profile')
def bind(key:str,item:Profile):
    with lock,connect() as db:
        row=require(db,key)
        route=profile(item)
        def identity(r):return (r.get('selected'),r.get('identity'))
        prior=json.loads(row['route'] or '{}')
        if identity(route)!=identity(prior):
            if item.repair and prior:
                try:
                    browser._selected(prior)
                except browser.BrowserError:
                    pass
                else:
                    raise HTTPException(409,'The original profile is available again. Refresh the group.')
                if db.execute("SELECT 1 FROM social_accounts WHERE group_id=? AND active=1 AND (provider!='youtube' OR channel IS NULL)",(key,)).fetchone():
                    raise HTTPException(409,'Remove manual accounts first. Verify them again after repair.')
                if db.execute("SELECT 1 FROM social_deliveries WHERE group_id=? AND state IN ('sending','ig_sending','ig_publishing','ig_polling')",(key,)).fetchone():
                    raise HTTPException(409,'Finish the current transfer before repair.')
            elif db.execute('SELECT 1 FROM social_accounts WHERE group_id=? AND active=1',(key,)).fetchone():
                raise HTTPException(409,'Remove the connected accounts before changing browser profiles.')
            for other in db.execute('SELECT id,route FROM content_groups WHERE id!=? AND route IS NOT NULL',(key,)):
                if identity(json.loads(other['route']))==identity(route):
                    raise HTTPException(409,'That browser profile already belongs to another group.')
        raw=json.dumps(route)
        db.execute('UPDATE content_groups SET route=? WHERE id=?',(raw,key))
        db.execute('UPDATE social_accounts SET route=? WHERE group_id=? AND active=1',(raw,key))
    return {'label':browser._label(route)}


@router.post('/profiles/create')
def new_profile():
    try:browser.create_profile()
    except browser.BrowserError as exc:raise HTTPException(409,str(exc)) from None
    return {'opened':True}


def launch(route,url):
    try:return browser._launch(url,route=route)
    except browser.BrowserError as exc:raise HTTPException(409,str(exc)) from None


@router.post('/profiles/test')
def test_profile(item:Profile):
    return launch(profile(item),'https://www.youtube.com/')


def manual_url(provider,username):
    if provider=='twitch':
        return browser.DASHBOARDS['twitch']+'u/'+username.lower()+'/content/video-producer'
    return browser.DASHBOARDS['instagram']


def handle(provider,value):
    username=value.strip().lstrip('@')
    if not re.fullmatch(r'[a-zA-Z0-9_]{1,25}' if provider=='twitch' else r'[a-zA-Z0-9_.]{1,30}',username):
        raise HTTPException(422,'Enter a valid platform username.')
    return username


class Manual(Strict):
    provider: Literal['instagram','twitch']
    username: str


@router.post('/groups/{key}/signin')
def sign_in(key:str,item:Manual):
    with connect() as db:route=route_for(db,key)
    return launch(route,manual_url(item.provider,handle(item.provider,item.username)))


@router.post('/groups/{key}/dashboard/{provider}')
def dashboard(key:str,provider:Literal['youtube','twitch']):
    with connect() as db:route=route_for(db,key)
    return launch(route,browser.DASHBOARDS[provider])
