"""Offline Google fixtures. No credentials, external requests or real profiles."""
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import content_groups as groups
import creator_browser as browser
import distribution
import social
import social_youtube as yt

class ClientPicker(TestCase):
    def test_desktop_only_and_no_import_side_effects(self):
        with tempfile.TemporaryDirectory() as root, patch.object(yt,'vault') as vault, patch.object(yt.subprocess,'run') as picker:
            path=Path(root)/'fixture.json'
            picker.return_value.stdout=str(path)
            picker.return_value.returncode=0
            config=dict(client_id='desktop.apps.googleusercontent.com',client_secret='mock-secret')
            for invalid in [{'web':config},{'installed':dict(config,client_id='unrelated')},
                            {'installed':dict(config,client_secret=123)}]:
                path.write_text(json.dumps(invalid))
                with self.assertRaises(HTTPException):
                    yt.pick_client()
            path.write_text(json.dumps({'installed':dict(config,token_uri='https://example.invalid')}))
            self.assertEqual(yt.pick_client(),config)
            vault.assert_not_called()


class ChannelClients(TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = root/'workspace.db'
        self.enterContext(patch.dict(os.environ, CLIPFORGE_DB=str(self.db)))
        self.enterContext(patch.object(browser,'PREFERENCE',root/'prefs'))
        (root/'safari-work.json').write_text('["games","talk"]')
        self.enterContext(patch.object(yt,'MARKER',root/'marker'))
        self.enterContext(patch.object(distribution,'client',''))
        self.entries = {}
        def vault(key,action='read',value=None):
            if action=='write':
                self.entries[key]=deepcopy(value)
            elif action=='delete':
                self.entries.pop(key,None)
            else:
                return deepcopy(self.entries[key])
        self.enterContext(patch.object(yt,'vault',side_effect=vault))
        self.picker=self.enterContext(patch.object(yt,'pick_client'))
        self.auth=self.enterContext(patch.object(distribution,'authorize'))
        self.identity=self.enterContext(patch.object(yt,'channel'))
        self.opener=self.enterContext(patch.object(yt,'build_opener')).return_value
        self.send=self.enterContext(patch.object(yt,'send'))
        self.groups={}
        for name in ('games','talk'):
            key=groups.create(groups.Group(name=name))['id']
            self.groups[name]=key
            groups.bind(key,groups.Profile(folder='Safari:'+name,identity='Safari:'+name))
        app=FastAPI()
        app.include_router(social.router)
        self.api=self.enterContext(TestClient(app))

    def connect(self, group, channel, client, target=None, status=200):
        self.picker.return_value=dict(client_id=client,client_secret='fixture-secret-'+client)
        self.auth.return_value=dict(access_token='transient',refresh_token='fixture-refresh-'+channel)
        self.identity.return_value=('UC'+channel*22,'Channel '+channel)
        response=self.api.post('/social/youtube/connect',json=dict(
            group_id=self.groups[group],client_source='file',reconnect_id=target))
        self.assertEqual(response.status_code,status,response.text)
        self.assertNotIn('fixture-',response.text)
        return response.json().get('id')

    def check(self, key, channel, client):
        self.opener.open.return_value=BytesIO(b'{"access_token":"short-lived"}')
        self.identity.return_value=('UC'+channel*22,'Channel '+channel)
        result=self.api.post('/social/accounts/'+key+'/youtube/check')
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['channel'],'UC'+channel*22)
        fields=parse_qs(self.opener.open.call_args.args[0].data.decode())
        self.assertEqual(fields['client_id'],[client])
        self.assertEqual(fields['client_secret'],['fixture-secret-'+client])
        self.assertEqual(fields['refresh_token'],['fixture-refresh-'+channel])
        self.send.assert_not_called()

    def test_independent_clients_and_shared_client_keep_distinct_grants(self):
        a=self.connect('games','a','one')
        b=self.connect('talk','b','two')
        c=self.connect('games','c','one')
        self.assertEqual(self.auth.call_args.args[1]['selected'],'Safari:games')
        self.assertNotIn('desktop-client',self.entries)
        with patch.object(yt,'app',side_effect=AssertionError('global client lookup')):
            self.check(a,'a','one')
            self.check(b,'b','two')
            self.check(c,'c','one')
        self.assertNotIn(b'fixture-',self.db.read_bytes())
        self.assertNotIn('fixture-',self.api.get('/social/accounts').text)
        social.remove(a)
        self.assertNotIn('grant-'+a,self.entries)
        self.check(c,'c','one')

    def test_name_refresh_requires_same_channel_id(self):
        key=self.connect('games','a','one')
        url='/social/accounts/'+key+'/youtube/check'
        self.opener.open.return_value=BytesIO(b'{"access_token":"short-lived"}')
        self.identity.return_value=('UC'+'a'*22,'New name')
        self.assertEqual(self.api.post(url).json()['name'],'New name')
        self.opener.open.return_value=BytesIO(b'{"access_token":"short-lived"}')
        self.identity.return_value=('UC'+'b'*22,'Wrong channel')
        self.assertEqual(self.api.post(url).status_code,409)
        self.assertEqual(self.api.get('/social/accounts').json()['accounts'][0]['name'],'New name')
        self.send.assert_not_called()

    def test_reconnect_only_expected_channel_and_group(self):
        a=self.connect('games','a','one')
        b=self.connect('talk','b','two')
        prior=deepcopy(self.entries)
        self.connect('games','b','wrong',a,409)
        self.connect('talk','a','wrong',a,409)
        self.connect('games','a','wrong',status=409)
        self.assertEqual(self.entries,prior)
        self.assertEqual(self.connect('games','a','new',a),a)
        self.check(a,'a','new')
        self.check(b,'b','two')
        self.assertEqual(self.entries['grant-'+b],prior['grant-'+b])

    def test_saved_client_and_cancelled_or_failed_repair(self):
        a=self.connect('games','a','first')
        prior=deepcopy(self.entries)
        self.picker.side_effect=HTTPException(409,'Cancelled')
        self.connect('games','a','next',a,409)
        self.picker.side_effect=None
        self.auth.side_effect=HTTPException(403,'Denied')
        self.connect('games','a','next',a,403)
        self.assertEqual(self.entries,prior)
        self.auth.side_effect=None
        self.picker.reset_mock()
        social.link(social.SignIn(group_id=self.groups['games'],client_source='saved',reconnect_id=a))
        self.picker.assert_not_called()
        self.assertEqual(self.auth.call_args.args[0]['client_id'],'first')

    def test_legacy_requires_same_client_before_network(self):
        a=self.connect('games','a','one')
        original=self.entries['grant-'+a].pop('desktop')
        with patch.object(yt,'app',return_value={'client_id':'other'}):
            self.assertEqual(self.api.post('/social/accounts/'+a+'/youtube/check').status_code,409)
            self.opener.open.assert_not_called()
        with patch.object(yt,'app',return_value=original):
            self.check(a,'a','one')

    def test_missing_profile_and_swapped_keychain_entry_fail_closed(self):
        a=self.connect('games','a','one')
        b=self.connect('talk','b','two')
        self.entries['grant-'+a]=deepcopy(self.entries['grant-'+b])
        self.assertEqual(self.api.post('/social/accounts/'+a+'/youtube/check').status_code,409)
        browser.PREFERENCE.with_name('safari-work.json').write_text('[]')
        self.assertEqual(self.api.post('/social/accounts/'+b+'/youtube/check').status_code,409)
        self.opener.open.assert_not_called()

    def test_deleted_client_is_distinct_and_error_bodies_stay_private(self):
        a=self.connect('games','a','one')
        before=deepcopy(self.entries)
        for code,expected in [('deleted_client','deleted_client'),('invalid_grant','revoked'),('invalid_client','rejected')]:
            body=json.dumps({'error':code,'error_description':'private detail'}).encode()
            self.opener.open.side_effect=HTTPError('fixture',401,'',{},BytesIO(body))
            response=self.api.post('/social/accounts/'+a+'/youtube/check')
            self.assertEqual(response.status_code,409)
            self.assertIn(expected,response.text)
            self.assertNotIn('private detail',response.text)
        self.assertEqual(self.entries,before)
        self.send.assert_not_called()
