"""Opt-in YouTube desktop grants. No upload path here accepts a privacy setting."""
import ctypes as c
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from fastapi import HTTPException
import creator_browser
import distribution

MARKER = creator_browser.SUPPORT / 'ClipForge/google-desktop-configured'
SERVICE = b'com.clipforge.desktop.youtube'


def _keychain(name, action, value, *, instagram=False):
    """Only access this application's own generic password items. No secrets in argv."""
    if name not in ('desktop-client','public-research') and not re.fullmatch('grant-[a-f0-9]{32}', name):
        raise ValueError('Invalid ClipForge grant name')
    service = b'com.clipforge.desktop.instagram' if instagram else SERVICE
    platform = 'Instagram' if instagram else 'YouTube'
    key = name.encode()
    sec = c.CDLL('/System/Library/Frameworks/Security.framework/Security')
    cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    params = (None, len(service), service, len(key), key)
    length, data, item = c.c_uint32(), c.c_void_p(), c.c_void_p()
    status = sec.SecKeychainFindGenericPassword(*params, c.byref(length), c.byref(data), c.byref(item))
    try:
        if status not in (0, -25300):
            raise HTTPException(409, f'Allow ClipForge access to its {platform} items in macOS Keychain.')
        if action == 'read':
            if status:
                raise HTTPException(409, f'{platform} authorization is missing. Connect again in Social.')
            return json.loads(c.string_at(data, length.value))
        if action == 'delete':
            status = sec.SecKeychainItemDelete(item) if not status else 0
        elif action == 'write':
            raw = json.dumps(value).encode()
            if status:
                status = sec.SecKeychainAddGenericPassword(*params, len(raw), raw, None)
            else:
                status = sec.SecKeychainItemModifyAttributesAndData(item, None, len(raw), raw)
        else:
            raise ValueError('Invalid authorization action')
        if status:
            raise HTTPException(409, f'ClipForge could not update its {platform} item in Keychain.')
    finally:
        if data.value:
            sec.SecKeychainItemFreeContent(None, data)
        if item.value:
            cf.CFRelease(item)


def vault(name, action='read', value=None):
    return _keychain(name,action,value)


def configured():
    return bool(distribution.client or MARKER.is_file())


def pick_client():
    # A native picker avoids sending Google project configuration through the webview.
    script = 'POSIX path of (choose file with prompt "Select your Google Desktop OAuth client JSON for ClipForge" of type {"public.json"})'
    try:
        result = subprocess.run(['/usr/bin/osascript', '-e', script], capture_output=True,
                                text=True, timeout=180)
        if result.returncode:
            raise HTTPException(409, 'Google client selection cancelled.')
        path = Path(result.stdout.rstrip('\n'))
        if not path.is_file() or path.stat().st_size > 65536:
            raise ValueError
        info = json.loads(path.read_text())['installed']
        if not re.fullmatch(r'[\w-]+\.apps\.googleusercontent\.com', info['client_id']):
            raise ValueError
        client = {'client_id': info['client_id']}
        if 'client_secret' in info:
            if not isinstance(info['client_secret'], str) or not info['client_secret'].strip():
                raise ValueError
            client['client_secret'] = info['client_secret']
    except (KeyError, OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        raise HTTPException(422, 'Choose the JSON downloaded for a Google Desktop app client.') from None
    return client


def app():
    if distribution.client:
        config = {'client_id': distribution.client}
        if os.getenv('CLIPFORGE_YOUTUBE_CLIENT_SECRET'):
            config['client_secret'] = os.environ['CLIPFORGE_YOUTUBE_CLIENT_SECRET']
        return config
    if not configured():
        raise HTTPException(409, 'Set up a YouTube desktop client first.')
    return vault('desktop-client')


def api(resource, token, **query):
    req = Request('https://youtube.googleapis.com/youtube/v3/' + resource + '?' + urlencode(query),
                  headers={'Authorization': 'Bearer ' + token})
    with build_opener(distribution.NoRedirect()).open(req, timeout=25) as response:
        return json.load(response)['items']


def channel(token):
    try:
        matches = api('channels', token, part='id,snippet', mine='true', maxResults=2)
    except HTTPError as exc:
        if exc.code == 403:
            raise HTTPException(403,'YouTube could not verify the channel. Check YouTube Data API v3, quota and read access for this Google client.') from None
        if exc.code == 401:
            raise HTTPException(409,'YouTube rejected the sign-in. Reconnect the channel and grant read and upload access.') from None
        raise
    if len(matches) != 1 or not re.fullmatch(r'UC[\w-]{22}', matches[0]['id']):
        raise HTTPException(409, 'Choose one YouTube channel during sign-in and try again.')
    return matches[0]['id'], matches[0]['snippet']['title']


def grant_client(grant):
    # Legacy Keychain entries contain only client_id and refresh_token.
    # A changed default must never receive another client's refresh token.
    config = grant['desktop'] if 'desktop' in grant else app()
    if not isinstance(config, dict) or not grant.get('client_id') or config.get('client_id') != grant['client_id']:
        raise HTTPException(409, 'Google client changed. Reconnect this channel with its Desktop JSON.')
    return {k:config[k] for k in ('client_id','client_secret') if k in config}


def oauth_error(exc):
    # Never pass the response body or request headers through to logs or UI.
    if exc.code not in (400,401,403):
        raise exc
    try:
        payload = json.loads(exc.read(16384))
        code = payload.get('error') if isinstance(payload,dict) else None
    except (OSError, ValueError):
        code = None
    if code == 'deleted_client':
        raise HTTPException(409, distribution.DELETED_CLIENT) from None
    if code in ('invalid_client','disabled_client','unauthorized_client'):
        raise HTTPException(409, 'Google rejected this OAuth client. Check Google Cloud and reconnect this channel with a valid Desktop JSON.') from None
    if code == 'access_denied':
        raise HTTPException(403, distribution.ACCESS_DENIED) from None
    if code == 'invalid_grant':
        raise HTTPException(409, 'Google access expired or was revoked. Reconnect this channel in Social.') from None
    raise HTTPException(409, 'Google could not authorize this channel. Check the OAuth client and reconnect in Social.') from None


def authorize(route, source='default', account_id=None):
    if source == 'file':
        config = pick_client()
    elif source == 'saved':
        if not account_id:
            raise HTTPException(422,'Choose the channel to reconnect.')
        config = grant_client(vault('grant-' + account_id))
    else:
        config = app()
    try:
        grant = distribution.authorize(config, route)
    except HTTPError as exc:
        oauth_error(exc)
    if not grant.get('refresh_token'):
        raise HTTPException(409, 'Google did not grant offline access. Reconnect the channel.')
    ident, name = channel(grant['access_token'])
    # Store only after the server has checked the group and expected channel ID.
    # Each Keychain write is atomic and removal deletes the entire credential.
    return ident, name, dict(client_id=config['client_id'], desktop=config,
                             refresh_token=grant['refresh_token'], channel=ident)


def token(account):
    grant = vault('grant-' + account['id'])
    if grant.get('channel', account['channel']) != account['channel']:
        raise HTTPException(409, 'YouTube channel mismatch. Reconnect the original channel.')
    config = grant_client(grant)
    fields = dict(config, refresh_token=grant['refresh_token'], grant_type='refresh_token')
    request = Request('https://oauth2.googleapis.com/token', data=urlencode(fields).encode())
    try:
        with build_opener(distribution.NoRedirect()).open(request, timeout=25) as response:
            access = json.load(response)['access_token']
    except HTTPError as exc:
        oauth_error(exc)
    channel_id, title = channel(access)
    if channel_id != account['channel']:
        raise HTTPException(409, 'YouTube channel mismatch. Reconnect the original channel.')
    if isinstance(title,str) and title.strip() and title != account['name']:
        import social
        with social.lock, social.connect() as db:
            current = social.accounts(db, [account['id']])[0]
            social.check_youtube_account(db, current, account['group_id'])
            if current['channel'] != channel_id or current['route'] != account['route']:
                raise HTTPException(409, 'The YouTube connection changed. Check it again in Social.')
            db.execute('UPDATE social_accounts SET name=? WHERE id=? AND name=?',
                       (title, account['id'], account['name']))
    return access


def send(stream, post, access):
    if (not post['title'] or len(post['title']) > 100 or len(post['description'].encode()) > 5000
            or any(char in post['title'] + post['description'] for char in '<>')):
        raise HTTPException(422, 'Review the YouTube title and description.')
    body = {'snippet': {'title': post['title'], 'description': post['description']},
            'status': {'privacyStatus': 'private'}}
    video = distribution.upload_video(stream, body, access)
    if not isinstance(video, str) or not re.fullmatch(r'[\w-]{11}', video):
        raise ValueError('Missing YouTube receipt.')
    return video


def verified(remote, account, access):
    rows = api('videos', access, part='snippet,status,processingDetails', id=remote)
    if not rows:
        return False
    row = rows[0]
    status = row['status']
    if (row.get('id') != remote or row['snippet']['channelId'] != account['channel']
            or status.get('privacyStatus') != 'private' or status.get('publishAt')):
        raise HTTPException(409, 'The channel or private status could not be confirmed. Check Studio.')
    state = row.get('processingDetails', {}).get('processingStatus')
    if status.get('uploadStatus') in ('failed', 'rejected', 'deleted') or state in ('failed', 'terminated'):
        raise HTTPException(409, 'YouTube could not process this video. Check Studio.')
    return state == 'succeeded' and status.get('uploadStatus') == 'processed'
