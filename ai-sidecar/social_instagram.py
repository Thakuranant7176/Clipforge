"""Instagram professional Reels via Unified, Instagram or Facebook Login.

A container is temporary. Only a separate, user-confirmed action may publish it.
No browser cookies or credentials in the webview.
"""
import hashlib
import instagram_auth as auth
import instagram_reels as reels
import upload_progress
import json
import re
import subprocess
import time
from typing import Literal

from fastapi import APIRouter, HTTPException

import content_groups as groups
from quality import Strict
from social_youtube import _keychain

router = APIRouter()
VERSION = auth.VERSION
SCOPES = {'instagram_basic', 'instagram_content_publish', 'pages_read_engagement', 'pages_show_list'}
LINKS = {
    'professional': 'https://help.instagram.com/502981923235522',
    'pages': 'https://www.facebook.com/pages/creation/',
    'apps': 'https://developers.facebook.com/apps/',
    'explorer': 'https://developers.facebook.com/tools/explorer/',
}


def vault(key, action='read', value=None):
    return _keychain('grant-'+key, action, value, instagram=True)


def read_grant(username):
    # The user supplies their own app grant through a secure native input.
    script = '''on run argv
    set answer to display dialog ("Enter your Meta access token for @" & (item 1 of argv) & ". Never enter your Facebook or Instagram password.") default answer "" with hidden answer buttons {"Cancel", "Check account"} default button "Check account" cancel button "Cancel" with title "ClipForge · Verify Instagram" giving up after 240
    if gave up of answer then error "Cancelled"
    return text returned of answer
    end run'''
    try:
        proc = subprocess.run(['/usr/bin/osascript','-e',script,username],capture_output=True,timeout=250)
        if proc.returncode:
            raise OSError
        value = proc.stdout.strip().decode('ascii')
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        raise HTTPException(409,'Connection cancelled. Your existing destination is unchanged.') from None
    return auth.credential(value)


def number(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,40}',value):
        raise HTTPException(409,'Meta did not return a valid account or receipt ID.')
    return value


def method(row):
    return row['ig_method'] or auth.FB


def connection(row):
    if row['ig_expires_at'] and row['ig_expires_at'] <= time.time() and row['ig_status']!='disconnected':
        return 'expired'
    return row['ig_status'] or 'disconnected'


def api(token, resource, **options):
    return auth.graph(token,resource,**options)


def pages(token, resource, fields, login):
    query={'fields':fields,'limit':100}
    for _ in range(10):
        result=api(token,resource,query=query,method=login)
        for item in result.get('data') or []:
            if isinstance(item,dict):
                yield item
        paging=result.get('paging') or {}
        after=(paging.get('cursors') or {}).get('after')
        if not paging.get('next') or not after:
            return
        query['after']=after


def require_permissions(token, required, login):
    permissions=api(token,'me/permissions',query={'limit':100},method=login).get('data') or []
    missing=required-{p.get('permission') for p in permissions if isinstance(p,dict) and p.get('status')=='granted'}
    if missing:
        raise HTTPException(409,'Grant these permissions to your Meta app and reconnect — '+', '.join(sorted(missing)))


def identify(token,row,login=None,expected_id=None):
    """Select the destination by approved numeric ID, never the first shared asset."""
    login=login or method(row)
    owner=row['ig_id'] or expected_id
    if owner is not None:
        number(owner)
    if row['ig_id'] and expected_id and row['ig_id']!=expected_id:
        raise HTTPException(409,'The saved Instagram ID does not match the requested account.')
    if row['ig_method'] and row['ig_method']!=login and row['ig_status']!='disconnected':
        raise HTTPException(409,'Disconnect the previous login method first.')
    business=page_id=None
    if login==auth.UNIFIED:
        info=api(token,'me',query={'fields':'client_business_id'},method=login)
        business=number(info.get('client_business_id'))
        if row['ig_business'] and row['ig_business']!=business:
            raise HTTPException(409,'The assigned business portfolio changed. Check the original connection.')
        require_permissions(token,{'instagram_basic','instagram_content_publish'},login)
        assets=pages(token,'me/assigned_instagram_accounts','id,username',login)
    elif login==auth.IG:
        info=api(token,'me',query={'fields':'user_id,username'},method=login)
        # /me.id can be app-scoped. Only user_id identifies the professional account.
        assets=[{'id':info.get('user_id'),'username':info.get('username')}]
    elif login==auth.FB:
        require_permissions(token,SCOPES,login)
        assets=pages(token,'me/accounts','id,tasks,instagram_business_account{id,username}',login)
    else:
        raise HTTPException(409,'Choose an Instagram login method.')
    for asset in assets:
        account=asset.get('instagram_business_account') if login==auth.FB else asset
        if not isinstance(account,dict):
            continue
        username=account.get('username')
        if owner is not None and account.get('id')!=owner:
            continue
        if not row['ig_id'] and (not isinstance(username,str) or username.casefold()!=row['username'].casefold()):
            continue
        if login==auth.FB:
            page_id=number(asset.get('id'))
            if row['ig_page'] and row['ig_page']!=page_id:
                continue
            if not {'CREATE_CONTENT','MANAGE'}.intersection(asset.get('tasks') or []):
                raise HTTPException(409,'The connected Facebook Page needs a role that can create content.')
        if not isinstance(username,str) or not re.fullmatch(r'[a-zA-Z0-9_.]{1,30}',username):
            raise HTTPException(409,'Meta did not return a valid Instagram username.')
        uid=number(account.get('id'))
        if login!=auth.FB:
            # This endpoint requires both basic and publishing access for the
            # selected asset. Instagram Login doesn't use Facebook permissions.
            try:
                usage=api(token,uid+'/content_publishing_limit',method=login,query={'fields':'quota_usage'}).get('data')
            except auth.MetaError as exc:
                if exc.code in (10,200,294):
                    scopes='instagram_business_basic and instagram_business_content_publish' if login==auth.IG else 'instagram_basic and instagram_content_publish'
                    raise HTTPException(409,'Reconnect with '+scopes+' for this Instagram account.') from None
                raise
            if not usage or not isinstance(usage[0],dict) or type(usage[0].get('quota_usage')) is not int:
                raise HTTPException(409,'Meta could not verify publishing permission for this account.')
        return page_id,uid,username,business
    raise HTTPException(409,'The Instagram ID, profile or assigned assets did not match. Check the saved account and login method.')


def destination(db,key):
    import social
    row=social.accounts(db,[key])[0]
    if row['provider']!='instagram' or not row['group_id'] or not row['username']:
        raise HTTPException(409,'Choose a verified Instagram handle in a content group.')
    groups.check_account(db,row,row['group_id'])
    return row


def binding(row):
    fixed=(row['group_id'],row['route'],row['ig_id'],row['ig_page'])
    return fixed if method(row)==auth.FB else fixed+(method(row),row['ig_business'])


def label(row,username):
    return username if row['name'].lstrip('@').casefold()==row['username'].casefold() else row['name']


def save_identity(db,row,page,owner,username,business,login):
    current=destination(db,row['id'])
    if (binding(current)!=binding(row) or current['ig_status']=='disconnected' and row['ig_status']!='disconnected'
        or (current['username']!=row['username'] and (not current['ig_id'] or current['username']!=username))):
        raise HTTPException(409,'Destination changed. Check it again.')
    now=time.time()
    db.execute("""UPDATE social_accounts SET ig_id=?,ig_page=?,ig_checked=?,username=?,name=?,
                  ig_method=?,ig_business=?,ig_status='connected',ig_next_check=? WHERE id=?""",
               (owner,page,now,username,label(current,username),login,business,now+6*3600,row['id']))


def mark_expired(row):
    import social
    with social.lock,social.connect() as db:
        db.execute("""UPDATE social_accounts SET ig_status='expired',ig_next_check=NULL
                      WHERE id=? AND active=1 AND ig_id=? AND ig_status='connected' AND ig_checked IS ?""",
                   (row['id'],row['ig_id'],row['ig_checked']))


def verify(row):
    import social
    if connection(row)!='connected':
        raise HTTPException(409,'Reconnect this Instagram account in Social before transferring clips.')
    grant=vault(row['id'])
    saved=grant.get('binding')
    if method(row)==auth.FB and isinstance(saved,list) and len(saved)==5:
        saved=saved[:1]+saved[2:]
    if not row['ig_id'] or (method(row)==auth.FB and not row['ig_page']) or saved!=list(binding(row)):
        raise HTTPException(409,'The Instagram connection changed. Reconnect this destination.')
    token=grant['token']
    try:
        page,owner,username,business=identify(token,row)
    except auth.MetaError as exc:
        if exc.code==190:
            mark_expired(row)
        raise
    with social.lock,social.connect() as db:
        save_identity(db,row,page,owner,username,business,method(row))
    return token,username


class ManualRename(Strict):
    group_id: str
    previous: str
    username: str
    verified: bool


@router.post('/accounts/{key}/instagram/username')
def rename_manual(key:str,item:ManualRename):
    """Manual destinations have no API identity. Never turn an edit into a grant."""
    import social
    username=groups.handle('instagram',item.username)
    with social.exclusive(),social.lock,social.connect() as db:
        row=destination(db,key)
        if row['ig_id'] is not None or row['ig_page'] is not None:
            raise HTTPException(409,'Use Check connection to refresh a Meta-linked username.')
        if not item.verified or row['group_id']!=item.group_id or row['username']!=item.previous:
            raise HTTPException(409,'Confirm the current account in this group before changing its username.')
        if db.execute("""SELECT 1 FROM social_accounts WHERE active=1 AND provider='instagram'
                      AND id!=? AND lower(username)=lower(?)""",(key,username)).fetchone():
            raise HTTPException(409,'That username is already saved. Check the other Instagram destination first.')
        db.execute('UPDATE social_accounts SET username=?,name=? WHERE id=?',(username,label(row,username),key))
        db.execute("""UPDATE social_deliveries SET detail=? WHERE account=? AND state='manual'
                      AND posted IS NULL AND ig_owner IS NULL AND detail LIKE 'Choose Create on Instagram.%'""",
                   ('Choose Create on Instagram. Check @'+username+' before choosing the MP4.',key))
    return {'username':username}


@router.post('/accounts/{key}/meta/{step}')
def guide(key:str,step:Literal['professional','pages','apps','explorer']):
    import social
    with social.connect() as db:
        route=json.loads(destination(db,key)['route'])
    return groups.launch(route,LINKS[step])


class Connect(Strict):
    method: Literal['unified','instagram','facebook']='unified'
    source: Literal['keychain','manual']='keychain'


def link(key,options,*,approved=None):
    """approved is only for a local operator import with a verified (group, handle, ID) tuple."""
    import social
    with social.exclusive():
        with social.connect() as db:
            row=destination(db,key)
            if approved and (options.source!='keychain' or
                    (groups.require(db,row['group_id'])['name'],row['username'])!=approved[:2]):
                raise HTTPException(409,'This destination does not match the requested group.')
        login=options.method
        token=auth.named_password(row['username']) if options.source=='keychain' else read_grant(row['username'])
        page,owner,username,business=identify(token,row,login,approved[2] if approved else None)
        if not approved:
            extra=f' · Page {page}' if page else ''
            social.confirm('Connect Instagram',f"Use @{username} · Instagram {owner}{extra} for this group? Only approved uploads can transfer clips. Publishing requires a separate confirmation.")
        with social.lock,social.connect() as db:
            if db.execute('SELECT 1 FROM social_accounts WHERE active=1 AND ig_id=? AND id!=?',(owner,key)).fetchone():
                raise HTTPException(409,'That Instagram account is already connected to another destination.')
            save_identity(db,row,page,owner,username,business,login)
            # Never infer a dashboard token's lifetime from its issue date.
            db.execute("""UPDATE social_accounts SET ig_expires_at=NULL,ig_renew_failed=0,ig_renew_after=?,
                       ig_auto=CASE WHEN ?='instagram' THEN 0 ELSE ig_auto END WHERE id=?""",
                       (time.time()+25*3600 if login==auth.IG else None,login,key))
            vault(key,'write',dict(token=token,binding=list(binding(destination(db,key)))))
    return {'username':username,'id':owner,'method':login}


@router.post('/accounts/{key}/instagram')
def connect_account(key:str,options:Connect|None=None):
    # Retain the original local endpoint for existing Facebook clients.
    return link(key,options or Connect(method='facebook',source='manual'))


@router.post('/accounts/{key}/instagram/check')
def check(key:str):
    import social
    with social.exclusive(),social.connect() as db:
        row=destination(db,key)
        _,username=verify(row)
        return {'username':username,'id':row['ig_id']}


class Automatic(Strict):
    enabled: bool


@router.post('/accounts/{key}/instagram/automatic')
def automatic(key:str,item:Automatic):
    import social
    with social.lock,social.connect() as db:
        row=destination(db,key)
        if item.enabled and (not row['ig_id'] or connection(row)!='connected' or method(row)==auth.IG):
            raise HTTPException(409,'Local uploads require a connected Unified or Facebook Login.')
        db.execute('UPDATE social_accounts SET ig_auto=? WHERE id=?',(int(item.enabled),key))
    return {'enabled':item.enabled}


@router.post('/accounts/{key}/instagram/disconnect')
def disconnect(key:str):
    import social
    with social.exclusive():
        with social.connect() as db:
            row=destination(db,key)
        social.confirm('Disconnect Instagram',f"Disconnect @{row['username']}? This removes ClipForge’s saved authorization. Original Keychain items and local clips stay on this Mac.")
        with social.lock,social.connect() as db:
            if binding(destination(db,key))!=binding(row):
                raise HTTPException(409,'Account changed. Refresh Social.')
            if db.execute("SELECT 1 FROM social_deliveries WHERE account=? AND state IN ('ig_sending','ig_polling','ig_publishing')",(key,)).fetchone():
                raise HTTPException(409,'Wait for the current transfer to finish.')
            db.execute("""UPDATE social_accounts SET ig_status='disconnected',ig_auto=0,
                          ig_next_check=NULL,ig_renew_after=NULL,ig_expires_at=NULL WHERE id=?""",(key,))
            db.execute("""UPDATE social_deliveries SET state='paused',detail='Disconnected. Reconnect and retry.'
                          WHERE account=? AND state IN ('ig_queued','ig_processing')""",(key,))
            vault(key,'delete')
    return {'disconnected':True}


def maintain():
    """Bounded account health checks between deliveries. Never exchange an app secret."""
    import social
    now=time.time()
    with social.exclusive():
        with social.lock,social.connect() as db:
            db.execute("""UPDATE social_accounts SET ig_status='expired' WHERE active=1
                AND ig_status='connected' AND ig_expires_at<=?""",(now,))
            row=db.execute("""SELECT a.* FROM social_accounts a JOIN content_groups g ON g.id=a.group_id
                       WHERE g.archived=0 AND a.active=1 AND a.ig_status='connected' AND a.ig_next_check<=?
                       ORDER BY ig_next_check LIMIT 1""",(now,)).fetchone()
            if not row:
                return
            key=row['id']
            db.execute("UPDATE social_accounts SET ig_next_check=? WHERE id=?",(now+3600,key))
        token,_=verify(row)
        if method(row)!=auth.IG or row['ig_renew_after'] is None or row['ig_renew_after']>now:
            return
        with social.lock,social.connect() as db:
            current=destination(db,key)
            db.execute('UPDATE social_accounts SET ig_renew_after=? WHERE id=?',(now+86400,key))
        try:
            result=api(token,'refresh_access_token',method=auth.IG,refresh=True)
            renewed=auth.credential(result.get('access_token'))
            lifetime=result.get('expires_in')
            if type(lifetime) is not int or lifetime<=0:
                raise HTTPException(409,'Instagram did not confirm the new expiration.')
            identity=identify(renewed,current)
        except HTTPException:
            # A rejected refresh alone does not mean the previously verified grant expired.
            with social.lock,social.connect() as db:
                db.execute('UPDATE social_accounts SET ig_renew_failed=1 WHERE id=?',(key,))
            return
        with social.lock,social.connect() as db:
            save_identity(db,current,*identity,auth.IG)
            db.execute("""UPDATE social_accounts SET ig_expires_at=?,ig_renew_after=?,ig_renew_failed=0
                          WHERE id=?""",(now+lifetime,now+max(25*3600,lifetime-10*86400),key))
            vault(key,'write',dict(token=renewed,binding=list(binding(current))))


def checked(db,clip,key):
    import social
    item=social.delivery(db,clip,key)
    row=destination(db,key)
    if (item['export_state']!='ready' or row['group_id']!=item['group_id'] or
            not item['ig_owner'] or item['ig_owner']!=row['ig_id']):
        raise HTTPException(409,'Instagram account or group changed. Local copy kept.')
    if social.check_owner(db,clip,key,item):
        # A library approval explicitly binds this Instagram ID and output.
        return item,row
    plan=db.execute("""SELECT p.ig_grants FROM social_plans p JOIN quality_candidates c
                       ON c.session_id=p.session WHERE c.id=?""",(clip,)).fetchone()
    if not plan or json.loads(plan[0] or '{}').get(key)!=item['ig_owner']:
        raise HTTPException(409,'This source has no Instagram transfer approval for that destination.')
    return item,row


def status(token,container,login):
    return api(token,number(container),method=login,query={'fields':'status_code'}).get('status_code')


def finish_check(db,item,code):
    import social
    clip,key=item['clip'],item['account']
    if code=='PUBLISHED':
        social.update(db,clip,key,'confirmed','Meta reports publication. Verify this Reel in Instagram before marking it posted.')
    elif item['ig_publish_pending']:
        social.update(db,clip,key,'failed','The publish receipt is unconfirmed. Check Instagram. This Reel cannot be submitted twice.')
    elif code=='EXPIRED' or (code=='FINISHED' and time.time()>=item['ig_expires']):
        social.update(db,clip,key,'ig_expired','The unpublished upload expired. A new upload needs your approval.')
    elif code=='FINISHED':
        db.execute('UPDATE social_accounts SET ig_uploaded_at=? WHERE id=?',(time.time(),key))
        social.update(db,clip,key,'ig_ready','Ready to review in ClipForge. Nothing has been published.')
    elif code=='IN_PROGRESS' and item['attempts']<5:
        social.update(db,clip,key,'ig_processing','Meta is processing the Reel.',due=time.time()+60)
    elif code=='ERROR':
        social.update(db,clip,key,'ig_expired','Meta could not process this Reel. Check its format before uploading again.')
    else:
        social.update(db,clip,key,'failed','Processing is unconfirmed. Check the existing upload again.')


def create(item,row,token,*,url=None,stream=None):
    import social
    clip,key=item['clip'],item['account']
    caption=reels.caption(json.loads(item['posts'])['instagram']['caption'])
    login=method(row)
    if (login==auth.IG)!=(url is not None) or (stream is None)==(url is None):
        raise HTTPException(409,'The selected login does not support this transfer method.')
    form={'media_type':'REELS','caption':caption}
    form.update({'video_url':url} if url else {'upload_type':'resumable'})
    with social.lock,social.connect() as db:
        current,dest=checked(db,clip,key)
        if (binding(dest)!=binding(row) or connection(dest)!='connected' or current['ig_attempted']
            or current['ig_container'] or current['state']!='ig_sending' or current['posts']!=item['posts']
            or social.stop.is_set()):
            raise HTTPException(409,'Transfer changed or already claimed. Check the saved delivery.')
        # Commit intent before the POST. If the receipt is lost, never recreate it in a retry.
        db.execute('UPDATE social_deliveries SET ig_attempted=1,ig_expires=? WHERE clip=? AND account=?',
                   (time.time()+86400,clip,key))
    try:
        container=number(api(token,number(row['ig_id'])+'/media',method=login,form=form).get('id'))
    except auth.MetaError as exc:
        if exc.status_code==409 and exc.code in (10,100,190,200,294,4,17,32,613):
            with social.lock,social.connect() as db:
                db.execute('UPDATE social_deliveries SET ig_attempted=0,ig_expires=NULL WHERE clip=? AND account=?',(clip,key))
        raise
    with social.lock,social.connect() as db:
        current,dest=checked(db,clip,key)
        if current['state']!='ig_sending' or current['ig_container'] or binding(dest)!=binding(row):
            raise HTTPException(409,'Upload already claimed.')
        db.execute('UPDATE social_deliveries SET ig_container=? WHERE clip=? AND account=?',(container,clip,key))
    if stream is not None:
        with upload_progress.monitor(clip,key,stream):
            if api(token,container,method=login,video=stream).get('success') is not True:
                raise HTTPException(409,'Meta did not confirm transfer. Check the saved upload.')
    with social.lock,social.connect() as db:
        social.update(db,clip,key,'ig_processing','Sent for processing. Nothing published.',due=time.time()+60,attempts=0)


def process(clip,key,*,hosted=False):
    import social,editorial
    with social.lock,social.connect() as db:
        try:
            item,row=checked(db,clip,key)
        except HTTPException as exc:
            social.update(db,clip,key,'paused',str(exc.detail))
            return
        if item['state'] not in (('ig_url',) if hosted else ('ig_queued','ig_processing')):
            return
        approved=social.library.approval(db,clip,key)
        if approved and max(approved['scheduled'],item['due'])>time.time():
            return
        polling=bool(item['ig_container'])
        if not polling:
            if item['ig_attempted']:
                social.update(db,clip,key,'failed','The previous upload receipt is unknown. Wait for the container to expire.')
                return
            if method(row)==auth.IG and not hosted:
                social.update(db,clip,key,'ig_url','Instagram Login needs a matching hosted MP4. Use Unified Login for local uploads.')
                return
            if hosted and method(row)!=auth.IG:
                raise HTTPException(409,'Refresh this delivery.')
            if not approved:
                if not row['ig_auto']:
                    social.update(db,clip,key,'paused','Automatic uploads are off. Enable them and retry.')
                    return
                editorial.refresh_delivery(db,clip,item['path'],item['group_id'])
                item=social.delivery(db,clip,key)
        social.update(db,clip,key,'ig_polling' if polling else 'ig_sending',attempts=item['attempts']+int(polling))
    try:
        token,_=verify(row)
        if polling:
            code=status(token,item['ig_container'],method(row))
            with social.lock,social.connect() as db:
                finish_check(db,social.delivery(db,clip,key),code)
            return
        path=social.check_path(dict(item,id=clip))
        expected=json.loads(item['files'])['.mp4']
        if hosted:
            if social.file_hash(path)!=expected:
                raise HTTPException(409,'Local export changed. Review it again.')
            create(item,row,token,url=reels.hosted_copy(path,expected))
        else:
            with reels.prepare(path,expected) as stream:
                create(item,row,token,stream=stream)
    except Exception as exc:
        with social.lock,social.connect() as db:
            detail=exc.detail if isinstance(exc,HTTPException) else 'Could not complete Instagram transfer. Check the local export and connection.'
            current=social.delivery(db,clip,key)
            if current['ig_attempted'] and not current['ig_container']:
                detail='Container creation is unconfirmed. No repeat uploads for 24 hours. Local file kept.'
            social.update(db,clip,key,'failed',detail)


@router.post('/{clip}/{account}/instagram-url')
def hosted_upload(clip:str,account:str):
    import social
    with social.exclusive():
        process(clip,account,hosted=True)
    return {'ok':True}


def retry(db,item):
    import social
    clip,key=item['clip'],item['account']
    _,row=checked(db,clip,key)
    if item['ig_publish_pending']:
        if item['ig_container']:
            token,_=verify(row)
            finish_check(db,item,status(token,item['ig_container'],method(row)))
            return
        raise HTTPException(409,'Check the existing post in Instagram before continuing.')
    if item['ig_attempted'] and not item['ig_container'] and (item['ig_expires'] or 0)>time.time():
        raise HTTPException(409,'No receipt was returned. Wait 24 hours after the original attempt before requesting another copy.')
    if item['state']=='ig_expired' or (item['ig_expires'] and item['ig_expires']<=time.time()):
        token,username=verify(row)
        if item['ig_container'] and item['state']!='ig_expired':
            code=status(token,item['ig_container'],method(row))
            if code not in ('ERROR','EXPIRED'):
                finish_check(db,item,code)
                return
        social.confirm('Upload again',f"Send a new copy to @{username} for review? This will not publish it.")
        db.execute('UPDATE social_deliveries SET ig_container=NULL,ig_expires=NULL,ig_attempted=0 WHERE clip=? AND account=?',(clip,key))
        state='ig_queued'
    else:
        state='ig_processing' if item['ig_container'] else 'ig_queued'
    social.update(db,clip,key,state,due=0,attempts=0)


def permalink(token,row,receipt):
    data=api(token,number(receipt),method=method(row),query={'fields':'id,permalink'})
    url=data.get('permalink')
    if (data.get('id')!=receipt or not isinstance(url,str) or
        not re.fullmatch(r'https://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.]+/)?(?:p|reel|tv)/[\w-]+/?',url)):
        raise HTTPException(409,'Instagram has not returned a valid permalink yet.')
    return url


def sync_link(clip,key,token=None):
    import social
    with social.connect() as db:
        item,row=checked(db,clip,key)
        receipt=item['remote']
        if not receipt or item['ig_permalink'] or item['state']!='confirmed':
            return
    try:
        if not token:
            token,_=verify(row)
        url=permalink(token,row,receipt)
    except Exception:
        with social.connect() as db:
            db.execute("""UPDATE social_deliveries SET ig_link_due=?,ig_link_tries=ig_link_tries+1
                       WHERE clip=? AND account=? AND remote=?""",(time.time()+300,clip,key,receipt))
        return
    with social.connect() as db:
        db.execute("""UPDATE social_deliveries SET ig_link_due=NULL,ig_permalink=?
                     WHERE clip=? AND account=? AND remote=?""",(url,clip,key,receipt))


@router.post('/{clip}/{account}/publish-instagram')
def publish(clip:str,account:str):
    """Only this foreground route can publish. No queue or retry calls it."""
    import social
    with social.exclusive():
        with social.connect() as db:
            item,row=checked(db,clip,account)
            if item['ig_publish_pending'] or item['state']!='ig_ready' or not item['ig_container'] or item['ig_expires']<=time.time():
                raise HTTPException(409,'Check the upload status and expiry before publishing.')
            group=groups.require(db,item['group_id'])['name']
        try:
            reviewed=social.check_path(dict(item,id=clip))
            if social.file_hash(reviewed)!=json.loads(item['files'])['.mp4']:
                raise ValueError
        except (OSError,ValueError,KeyError):
            raise HTTPException(409,'The local export has changed or is missing. Publication blocked.') from None
        caption=json.loads(item['posts'])['instagram']['caption']
        token,username=verify(row)
        social.confirm('Publish Reel publicly',f"Publish this Reel now to @{username} (Instagram ID {row['ig_id']}) in {group}?\n\n{caption[:450]}\n\nThis is a public post.")
        with social.lock,social.connect() as db:
            current,current_account=checked(db,clip,account)
            if (binding(current_account)!=binding(row) or current_account['username']!=username
                    or current['state']!='ig_ready' or current['ig_container']!=item['ig_container']
                    or current['posts']!=item['posts'] or current['ig_expires']<=time.time()):
                raise HTTPException(409,'Upload changed. Review it again.')
            social.update(db,clip,account,'ig_publishing','Submitting your confirmed post.')
        try:
            code=status(token,item['ig_container'],method(row))
            if code!='FINISHED':
                with social.lock,social.connect() as db:
                    finish_check(db,item,code)
                return {'published':False}
            with social.lock,social.connect() as db:
                if not db.execute("""UPDATE social_deliveries SET ig_publish_pending=1 WHERE clip=? AND account=?
                     AND state='ig_publishing' AND ig_publish_pending=0 AND remote IS NULL""",(clip,account)).rowcount:
                    raise HTTPException(409,'A publication was already attempted.')
            receipt=number(api(token,number(row['ig_id'])+'/media_publish',method=method(row),form={'creation_id':item['ig_container']}).get('id'))
        except Exception:
            with social.lock,social.connect() as db:
                social.update(db,clip,account,'failed','Publication unconfirmed. Check status before another action. No automatic repost.')
            raise HTTPException(409,'Check the Instagram account and upload status. No post will be retried automatically.') from None
        with social.lock,social.connect() as db:
            social.update(db,clip,account,'confirmed','Meta returned a publication receipt. Verify the post on Instagram before confirming posting.',remote=receipt)
            db.execute('UPDATE social_deliveries SET ig_link_due=? WHERE clip=? AND account=?',(time.time()+60,clip,account))
        sync_link(clip,account,token)
    return {'published':True}
