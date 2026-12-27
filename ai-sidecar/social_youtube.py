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


def vault(name, action='read', value=None):
    """Only access this application's own generic password items. No secrets in argv."""
    if name not in ('desktop-client','public-research') and not re.fullmatch('grant-[a-f0-9]{32}', name):
        raise ValueError('Invalid ClipForge grant name')
    key = name.encode()
    sec = c.CDLL('/System/Library/Frameworks/Security.framework/Security')
    cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    params = (None, len(SERVICE), SERVICE, len(key), key)
    length, data, item = c.c_uint32(), c.c_void_p(), c.c_void_p()
    status = sec.SecKeychainFindGenericPassword(*params, c.byref(length), c.byref(data), c.byref(item))
    try:
        if status not in (0, -25300):
            raise HTTPException(409, 'Allow ClipForge access to its YouTube items in macOS Keychain.')
        if action == 'read':
            if status:
                raise HTTPException(409, 'YouTube authorization is missing. Connect again in Social.')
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
            raise HTTPException(409, 'ClipForge could not update its YouTube item in Keychain.')
    finally:
        if data.value:
            sec.SecKeychainItemFreeContent(None, data)
        if item.value:
            cf.CFRelease(item)


def configured():
    return bool(distribution.client or MARKER.is_file())


def configure():
    # A native picker avoids sending Google project configuration through the webview.
    script = 'POSIX path of (choose file with prompt "Select your Google Desktop OAuth client JSON for ClipForge" of type {"public.json"})'
    try:
        result = subprocess.run(['/usr/bin/osascript', '-e', script], capture_output=True,
                                text=True, timeout=180)
        if result.returncode:
            raise HTTPException(409, 'Google client selection cancelled.')
        path = Path(result.stdout.rstrip('\n'))
        if path.stat().st_size > 65536:
            raise ValueError
        info = json.loads(path.read_text())['installed']
        if not re.fullmatch(r'[\w-]+\.apps\.googleusercontent\.com', info['client_id']):
            raise ValueError
        client = {'client_id': info['client_id']}
        if info.get('client_secret'):
            client['client_secret'] = info['client_secret']
    except (KeyError, OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        raise HTTPException(422, 'Choose the JSON downloaded for a Google Desktop app client.') from None
    vault('desktop-client', 'write', client)
    MARKER.parent.mkdir(parents=True, exist_ok=True)
    MARKER.touch(mode=0o600)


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
    matches = api('channels', token, part='id,snippet', mine='true', maxResults=2)
    if len(matches) != 1 or not re.fullmatch(r'UC[\w-]{22}', matches[0]['id']):
        raise HTTPException(409, 'Choose one YouTube channel during sign-in and try again.')
    return matches[0]['id'], matches[0]['snippet']['title']


def authorize(route):
    config = app()
    grant = distribution.authorize(config, route)
    if not grant.get('refresh_token'):
        raise HTTPException(409, 'Google did not grant offline access. Reconnect the channel.')
    ident, name = channel(grant['access_token'])
    return ident, name, dict(client_id=config['client_id'], refresh_token=grant['refresh_token'])


def token(account):
    config = app()
    grant = vault('grant-' + account['id'])
    if config['client_id'] != grant['client_id']:
        raise HTTPException(409, 'Google client changed. Reconnect the channel.')
    fields = dict(config, refresh_token=grant['refresh_token'], grant_type='refresh_token')
    request = Request('https://oauth2.googleapis.com/token', data=urlencode(fields).encode())
    try:
        with build_opener(distribution.NoRedirect()).open(request, timeout=25) as response:
            access = json.load(response)['access_token']
    except HTTPError as exc:
        if exc.code in (400,401,403):
            raise HTTPException(409,'Google access expired or was revoked. Reconnect this channel in Social.') from None
        raise
    if channel(access)[0] != account['channel']:
        raise HTTPException(409, 'YouTube channel mismatch. Reconnect the original channel.')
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
