"""Local Instagram credential import and fixed-origin Meta Graph transport."""
import ctypes as c
import http.client
import json
import os
import re
import ssl
from urllib.parse import urlencode

import certifi
import upload_progress
from fastapi import HTTPException

VERSION = 'v27.0'
IG = 'instagram'
UNIFIED = 'unified'
FB = 'facebook'
METHODS = {IG, UNIFIED, FB}


class MetaError(HTTPException):
    def __init__(self, message, *, code=None, status=409):
        self.code = code
        super().__init__(status, message)


def credential(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.~+/=-]{32,}', value.strip()):
        raise HTTPException(422, 'Enter only the access token from Meta in the secure Mac prompt.')
    return value.strip()


def named_password(username):
    """Read exactly one generic password by service AND account, without a subprocess."""
    if not re.fullmatch(r'[A-Za-z0-9_.]{1,30}', username):
        raise HTTPException(422, 'Invalid Instagram username.')
    service = ('ClipForge - Instagram - ' + username).encode('ascii')
    account = username.encode('ascii')
    sec = c.CDLL('/System/Library/Frameworks/Security.framework/Security')
    length, data = c.c_uint32(), c.c_void_p()
    # Some entries were created by pasting a Markdown list item including "- ".
    # Never broaden the lookup to other services or different accounts.
    for name in (service, b'- ' + service):
        code = sec.SecKeychainFindGenericPassword(
            None, len(name), name, len(account), account, c.byref(length), c.byref(data), None)
        if code != -25300:
            break
    try:
        if code == -25300:
            raise HTTPException(404, 'No matching Instagram password item. Check its name or use secure entry.')
        if code or not data.value:
            raise HTTPException(409, 'Keychain did not allow access. Choose Allow on your Mac or use secure entry.')
        try:
            return credential(c.string_at(data, length.value).decode('ascii'))
        except UnicodeError:
            raise HTTPException(422, 'Keychain item is not a Meta access token.') from None
    finally:
        if data.value:
            sec.SecKeychainItemFreeContent(None, data)


def graph(token, resource, *, method=FB, query=None, form=None, video=None, refresh=False):
    """Never forward credentials on redirects or expose raw API/connection errors."""
    if method not in METHODS or (method == IG and video is not None):
        raise HTTPException(409, 'This login method cannot use that upload route.')
    if not re.fullmatch(r'[A-Za-z0-9_/]+',resource):
        raise HTTPException(409,'Invalid Graph resource.')
    token = credential(token)
    host = 'graph.instagram.com' if method == IG else 'graph.facebook.com'
    path = '/' + VERSION + '/' + resource
    headers = {'Authorization':'Bearer ' + token}
    body = None
    if refresh:
        if method != IG or resource != 'refresh_access_token' or form or query:
            raise HTTPException(409,'Refresh is available only for Instagram Login.')
        # Meta requires a GET with these parameters. No redirects, request logging
        # or raw exception details. This URL never goes to a browser or WebView.
        path = '/refresh_access_token?' + urlencode(dict(grant_type='ig_refresh_token',access_token=token))
        headers = {}
    elif query:
        path += '?' + urlencode(query)
    if video is not None:
        host = 'rupload.facebook.com'
        path = '/ig-api-upload/' + VERSION + '/' + resource
        size = str(os.fstat(video.fileno()).st_size)
        headers = {'Authorization':'OAuth '+token,'Content-Length':size,'offset':'0',
                   'file_size':size,'Content-Type':'video/mp4'}
        body = upload_progress.body(video)
    elif form is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
        body = urlencode(form).encode()
    conn = http.client.HTTPSConnection(host,timeout=120 if video is not None else 25,
                                      context=ssl.create_default_context(cafile=certifi.where()))
    conn.set_debuglevel(0)
    try:
        conn.request('POST' if body is not None else 'GET', path, body, headers)
        reply = conn.getresponse()
        data = json.loads(reply.read(1024*1024))
        if not isinstance(data,dict):
            raise ValueError
        if not 200 <= reply.status < 300 or 'error' in data:
            error = data.get('error')
            code = error.get('code') if isinstance(error,dict) else None
            if code in (102,190) or reply.status == 401:
                msg = 'Meta authorization expired or was revoked. Reconnect the same account.'
                code = 190
            elif code in (10,200,294) or reply.status == 403:
                msg = 'Meta denied access. Check the login method, account assignment and publishing permissions.'
            elif code in (4,17,32,613) or reply.status == 429:
                msg = 'Meta rate limit reached. Try again later.'
            else:
                msg = 'Meta rejected the request. Check the login method, account and permissions.'
            if type(code) is int:
                msg += f' Meta error {code}.'
            raise MetaError(msg, code=code)
        return data
    except (OSError,ValueError,http.client.HTTPException):
        raise MetaError('Could not confirm the Meta response. Check your connection.', status=503) from None
    finally:
        conn.close()
