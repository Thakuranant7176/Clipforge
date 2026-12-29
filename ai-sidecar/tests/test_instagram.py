"""Offline Reel delivery tests. No account, Keychain, browser, network or user files."""
from unittest import TestCase
from contextlib import contextmanager
from unittest.mock import patch
import json
import time
from fastapi import HTTPException,FastAPI
from fastapi.testclient import TestClient
import social, social_instagram as ig, content_groups as groups
import test_groups as fixtures


class Reels(TestCase):
    setUp=fixtures.Groups.setUp
    manual=fixtures.Groups.manual
    profile=fixtures.Groups.profile
    request=fixtures.Groups.request
    stage=fixtures.Groups.stage

    def grant(self):
        self.secrets={}
        def vault(k,action='read',value=None):
            if action=='write':self.secrets[k]=value
            elif action=='delete':self.secrets.pop(k,None)
            else:return self.secrets[k]
        self.uploads=[]
        self.published=[]
        self.creations=[]
        self.status='FINISHED'
        self.role='CREATE_CONTENT'
        self.handle='gamer'
        self.owner='20'
        self.page='1'
        def api(token,resource,**kw):
            self.assertEqual(token,'fake-integration-test-grant')
            if resource=='me/permissions':
                return {'data':[{'permission':p,'status':'granted'} for p in ig.SCOPES]}
            if resource=='me/accounts':
                return {'data':[{'id':self.page,'tasks':[self.role],'instagram_business_account':{'id':self.owner,'username':self.handle}}]}
            if resource=='20/media':
                self.creations.append(kw['form'])
                return {'id':'121'}
            if resource=='121':
                if 'video' in kw:
                    self.uploads.append(kw['video'].read())
                    return {'success':True}
                return {'status_code':self.status}
            if resource=='20/media_publish':
                self.published.append(kw['form']['creation_id'])
                return {'id':'990'}
            raise AssertionError(resource)
        @contextmanager
        def prepared(path,expected):
            if social.file_hash(path)!=expected:
                raise HTTPException(409,'Changed export')
            with path.open('rb') as f:yield f
        for mock in [patch.object(ig.reels,'prepare',side_effect=prepared),patch.object(ig,'api',side_effect=api),patch.object(ig,'vault',side_effect=vault),
                     patch.object(ig,'read_grant',return_value='fake-integration-test-grant')]:
            mock.start()
            self.addCleanup(mock.stop)
        self.key=self.manual(self.a,'gamer')
        return self.key

    def connect(self):
        key=self.grant()
        ig.connect_account(key)
        ig.automatic(key,ig.Automatic(enabled=True))
        return key

    def due(self):
        with social.connect() as db:
            db.execute('UPDATE social_deliveries SET due=0')
        social.tick()

    def test_private_queue_and_explicit_post(self):
        k=self.connect()
        clip,path=self.stage([k])
        self.assertEqual(social.overview()[0]['state'],'ig_queued')
        social.tick()
        self.assertEqual(self.uploads,[b'test'])
        self.assertEqual(self.creations,[dict(media_type='REELS',caption=self.bundle['posts']['instagram']['caption'],upload_type='resumable')])
        self.assertEqual(social.overview()[0]['state'],'ig_processing')
        self.due()
        self.assertEqual(social.overview()[0]['state'],'ig_ready')
        self.assertEqual(self.published,[])
        self.assertTrue(path.exists())
        with self.assertRaises(HTTPException):social.manual(clip,k)
        with patch.object(social,'confirm',side_effect=HTTPException(409,'cancelled')):
            with self.assertRaises(HTTPException):ig.publish(clip,k)
        self.assertEqual(self.published,[])
        ig.publish(clip,k)
        self.assertEqual(self.published,['121'])
        with self.assertRaises(HTTPException):ig.publish(clip,k)
        self.assertEqual(social.overview()[0]['remote'],'990')
        self.assertIsNone(social.overview()[0]['posted'])
        self.assertNotIn(b'fake-integration-test-grant',(self.root/'qa.db').read_bytes())
        self.assertTrue(path.exists())

    def test_no_retroactive_upload(self):
        k=self.grant()
        self.stage([k])
        ig.connect_account(k)
        self.assertEqual(social.overview()[0]['state'],'manual')
        social.tick()
        self.assertEqual(self.uploads,[])

    def test_switch_and_wrong_group_blocked(self):
        k=self.connect()
        with self.assertRaises(HTTPException):social.plan_source(self.request(self.b,[k]),'cross-group')
        self.stage([k])
        self.owner='21' # Same handle on a different Instagram account.
        social.tick()
        self.assertEqual(social.overview()[0]['state'],'failed')
        self.assertFalse(self.uploads or self.creations)
        with self.assertRaises(HTTPException):ig.check(k)
        with self.assertRaises(HTTPException):ig.connect_account(k)
        self.owner='20'
        self.page='9'
        with self.assertRaises(HTTPException):ig.check(k)
        with self.assertRaises(HTTPException):ig.connect_account(k)
        self.assertEqual(social.list_accounts()['accounts'][0]['ig_id'],'20')

    def test_rename_updates_handle_and_keeps_custom_label_and_old_grant(self):
        k=self.connect()
        self.assertNotIn('gamer',self.secrets[k]['binding'])
        self.secrets[k]['binding'].insert(1,'gamer')  # 0.15.2
        self.handle='new.name'
        self.assertEqual(ig.check(k),dict(username='new.name',id='20'))
        self.assertEqual(ig.check(k)['username'],'new.name')
        current=social.list_accounts()['accounts'][0]
        self.assertEqual((current['username'],current['name']),('new.name','Label gamer'))
        self.handle='again'
        self.assertEqual(ig.connect_account(k)['username'],'again')
        self.assertIn('@again',social.confirm.call_args.args[1])
        self.assertEqual(len(self.secrets[k]['binding']),4)
        self.secrets[k]['binding'][0]=self.b
        with self.assertRaises(HTTPException):ig.check(k)

    def test_reused_handle_does_not_win_over_id_on_next_page(self):
        k=self.connect()
        self.handle='right'
        original=ig.api.side_effect
        def paged(token,resource,**kw):
            if resource=='me/accounts' and 'after' not in kw['query']:
                return {'data':[{'id':'2','tasks':['MANAGE'],'instagram_business_account':
                        {'id':'222','username':'gamer'}}], 'paging':{'next':'ignored','cursors':{'after':'next'}}}
            return original(token,resource,**kw)
        ig.api.side_effect=paged
        self.assertEqual(ig.check(k),dict(username='right',id='20'))
        self.handle='bad handle'
        with self.assertRaises(HTTPException):ig.check(k)
        self.assertEqual(social.list_accounts()['accounts'][0]['username'],'right')

    def test_first_link_requires_matching_handle_then_rename_follows_the_id(self):
        k=self.grant()
        self.handle='other'
        with self.assertRaises(HTTPException):ig.connect_account(k)
        self.assertFalse(self.secrets)
        self.handle='gamer'
        with social.connect() as db:
            db.execute('UPDATE social_accounts SET name=username WHERE id=?',(k,))
        ig.connect_account(k)
        ig.automatic(k,ig.Automatic(enabled=True))
        clip,path=self.stage([k])
        self.handle='renamed'
        social.tick()
        self.assertEqual(self.uploads,[b'test'])
        self.assertEqual(social.overview()[0]['name'],'renamed')
        self.handle='renamed_again'
        self.due()
        self.assertEqual(social.overview()[0]['username'],'renamed_again')
        self.handle='before_review'
        with patch.object(social,'confirm',side_effect=HTTPException(409,'cancelled')) as confirm:
            with self.assertRaises(HTTPException):ig.publish(clip,k)
            self.assertIn('@before_review',confirm.call_args.args[1])
            self.assertIn('Instagram ID 20',confirm.call_args.args[1])
        self.assertFalse(self.published)
        self.assertTrue(path.exists())

    def test_manual_rename_requires_confirmation_and_cannot_edit_linked_ids(self):
        k=self.grant()
        self.manual(self.b,'taken')
        app=FastAPI()
        app.include_router(social.router)
        web=self.enterContext(TestClient(app))
        url='/social/accounts/'+k+'/instagram/username'
        body=dict(group_id=self.a,previous='gamer',verified=True,username='new_gamer')
        for invalid in [dict(group_id=self.b),dict(previous='wrong'),dict(verified=False),dict(username='TAKEN')]:
            self.assertEqual(web.post(url,json=body|invalid).status_code,409)
        self.assertEqual(web.post(url,json=body).status_code,200)
        self.assertEqual(web.post(url,json=body).status_code,409)
        self.assertFalse(self.secrets)
        self.handle='new_gamer'
        ig.connect_account(k)
        self.assertEqual(web.post(url,json=body|dict(previous='new_gamer',username='newer')).status_code,409)
        self.assertEqual(ig.check(k)['username'],'new_gamer')

    def test_wrong_role_and_changed_destination_do_not_update_handle(self):
        k=self.connect()
        self.handle='renamed'
        self.role='ANALYZE'
        with self.assertRaises(HTTPException):ig.check(k)
        self.role='MANAGE'
        with social.connect() as db:
            stale=ig.destination(db,k)
            db.execute("UPDATE social_accounts SET ig_page='2' WHERE id=?",(k,))
        with self.assertRaises(HTTPException):ig.verify(stale)
        self.assertEqual(social.list_accounts()['accounts'][0]['username'],'gamer')

    def test_invalid_grant_and_duplicate_owner(self):
        k=self.grant()
        self.role='ANALYZE'
        with self.assertRaises(HTTPException):ig.connect_account(k)
        self.assertFalse(self.secrets)
        self.role='MANAGE'
        ig.connect_account(k)
        self.handle='alternate'
        other=self.manual(self.b,'alternate')
        with self.assertRaises(HTTPException):ig.connect_account(other)
        self.assertNotIn(other,self.secrets)
        social.remove(k)
        self.assertNotIn(k,self.secrets)

    def test_expiry_retry_group_retirement(self):
        k=self.connect()
        clip,path=self.stage([k])
        social.tick()
        self.due()
        with social.connect() as db:
            db.execute('UPDATE social_deliveries SET ig_expires=?',(time.time()-10,))
        social.tick()
        self.assertEqual(social.overview()[0]['state'],'ig_expired')
        with self.assertRaises(HTTPException):ig.publish(clip,k)
        self.assertEqual(self.uploads,[b'test'])
        social.retry(clip,k)
        social.tick()
        self.assertEqual(len(self.uploads),2)
        groups.retire(self.a,True,True)
        self.assertNotIn(k,self.secrets)
        self.assertTrue(path.exists())

    def test_interrupted_send_and_processing_do_not_resend(self):
        k=self.connect()
        self.stage([k])
        social.tick()
        with social.connect() as db:
            db.execute("UPDATE social_deliveries SET state='ig_sending'")
        with patch.object(social.threading,'Thread'):
            social.start()
        self.assertEqual(social.overview()[0]['state'],'ig_processing')
        self.status='IN_PROGRESS'
        for _ in range(5):self.due()
        row=social.overview()[0]
        self.assertEqual(row['state'],'failed')
        self.status='FINISHED'
        social.retry(row['id'],k)
        self.due()
        self.assertEqual(self.uploads,[b'test'])
        self.assertEqual(self.published,[])
        self.assertEqual(social.overview()[0]['state'],'ig_ready')

    def test_changed_export_and_wrong_receipt(self):
        k=self.connect()
        clip,path=self.stage([k])
        path.write_bytes(b'changed')
        social.tick()
        self.assertFalse(self.creations)
        self.assertEqual(social.overview()[0]['state'],'failed')
        with social.connect() as db:
            db.execute("UPDATE social_deliveries SET ig_owner='999'")
        with self.assertRaises(HTTPException):social.retry(clip,k)
        self.assertFalse(self.uploads)

    def test_local_routes_and_no_secret_in_directory(self):
        k=self.grant()
        app=FastAPI()
        app.include_router(social.router)
        web=TestClient(app)
        path='/social/accounts/'+k
        self.assertEqual(web.post(path+'/instagram').status_code,200)
        self.assertEqual(web.post(path+'/instagram/check').status_code,200)
        directory=web.get('/social/accounts').json()
        self.assertNotIn('fake-integration-test-grant',json.dumps(directory))
        self.assertEqual(directory['accounts'][0]['ig_id'],'20')
        self.assertEqual(web.post(path+'/meta/invalid').status_code,422)

    def test_changed_local_review_copy_blocks_publishing(self):
        k=self.connect()
        clip,path=self.stage([k])
        social.tick()
        self.due()
        path.write_bytes(b'changed after uploading')
        with self.assertRaises(HTTPException):ig.publish(clip,k)
        self.assertEqual(self.published,[])

    def test_upload_transport_uses_only_meta_and_does_not_follow_redirects(self):
        with patch.object(ig.auth.http.client,'HTTPSConnection') as transport:
            conn=transport.return_value
            response=conn.getresponse.return_value
            response.status=200
            response.read.return_value=b'{"success":true}'
            with self.path.open('rb') as stream:
                ig.api('redacted'*4,'1234',video=stream)
                method,path,body,headers=conn.request.call_args.args
                self.assertEqual((method,path),('POST',f'/ig-api-upload/{ig.VERSION}/1234'))
                self.assertEqual(transport.call_args.args[0],'rupload.facebook.com')
                self.assertEqual(headers['file_size'],str(self.path.stat().st_size))
                self.assertEqual(headers['offset'],'0')
                self.assertIs(body,stream)
            response.status=302
            response.read.return_value=b'{"error":{"message":"secret-value"}}'
            with self.assertRaises(HTTPException) as failure:ig.api('redacted'*4,'me/accounts')
            self.assertNotIn('secret-value',failure.exception.detail)
            self.assertEqual(transport.call_args.args[0],'graph.facebook.com')
            self.assertNotIn('redacted',conn.request.call_args.args[1])
            self.assertEqual(conn.request.call_count,2)
