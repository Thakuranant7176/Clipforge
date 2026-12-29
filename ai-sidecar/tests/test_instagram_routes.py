"""Provider, credential and failure simulations. No live tokens, uploads or Keychain writes."""
import json
import time
from unittest import TestCase
from unittest.mock import patch
from fastapi import HTTPException
import social
import social_instagram as ig
import instagram_auth as auth
import instagram_reels as reels
import test_groups as fixtures
import test_instagram as meta

class Login(TestCase):
    setUp=fixtures.Groups.setUp
    manual=fixtures.Groups.manual
    profile=fixtures.Groups.profile
    request=fixtures.Groups.request
    stage=fixtures.Groups.stage
    grant=meta.Reels.grant
    due=meta.Reels.due

    def setup_graph(self,method='unified'):
        k=self.grant()
        self.secret='fixture-only-secret-value'*3
        self.login=method
        self.business='888'
        self.scope=True
        self.calls=[]
        self.account='20'
        self.fail_path=None
        self.enterContext(patch.object(auth,'named_password',return_value=self.secret))
        def api(t,path,**kwargs):
            self.calls.append(path)
            self.assertEqual(kwargs.get('method'),method)
            if self.fail_path==path:raise auth.MetaError('unknown',status=503)
            if path=='me':
                if method=='instagram':
                    return dict(user_id=self.account,username=self.handle,id='999')
                return dict(client_business_id=self.business)
            if path=='me/permissions':
                return {'data':[dict(permission=p,status='granted') for p in
                        (['instagram_basic','instagram_content_publish'] if self.scope else ['instagram_basic'])]}
            if path=='me/assigned_instagram_accounts':
                return {'data':[dict(id='10',username='wrong'),dict(id=self.account,username=self.handle)]}
            if path=='20/content_publishing_limit':return dict(data=[dict(quota_usage=0)])
            if path=='refresh_access_token':
                return dict(access_token='renewal-test-value'*3,expires_in=5184000)
            if path=='20/media':
                self.creations.append(kwargs['form'])
                return {'id':'121'}
            if path=='121':
                if 'video' in kwargs:
                    self.uploads.append(kwargs['video'].read())
                    return dict(success=True)
                return dict(status_code='FINISHED')
            if path=='20/media_publish':
                self.published.append('121')
                return dict(id='299')
            if path=='299':return dict(id='299',permalink='https://www.instagram.com/reel/ABC123/')
            raise AssertionError(path)
        ig.api.side_effect=api
        self.choice=ig.Connect(method=method,source='keychain')
        return k

    def linked(self):
        k=self.setup_graph()
        ig.link(k,self.choice)
        ig.automatic(k,ig.Automatic(enabled=True))
        return k

    def test_unified_existing_assets_permissions_and_approved_identity(self):
        k=self.setup_graph()
        with social.connect() as db:
            name=ig.groups.require(db,self.a)['name']
        for expected in [(name,'gamer','10'),('wrong','gamer','20'),(name,'wrong','20')]:
            with self.assertRaises(HTTPException):ig.link(k,self.choice,approved=expected)
        self.scope=False
        with self.assertRaises(HTTPException):ig.link(k,self.choice)
        self.assertFalse(self.secrets)
        self.scope=True
        ig.link(k,self.choice,approved=(name,'gamer','20'))
        self.assertNotIn('me/accounts',self.calls)
        self.handle='newname'
        self.assertEqual(ig.check(k)['username'],'newname')
        self.business='991'
        with self.assertRaises(HTTPException):ig.check(k)
        self.business='888'
        self.account='21'
        with self.assertRaises(HTTPException):ig.check(k)
        self.assertFalse(self.creations)

    def test_manual_entry_and_disconnect_keep_owner_and_no_secret_in_db_or_ui(self):
        k=self.setup_graph()
        ig.read_grant.return_value=self.secret
        ig.connect_account(k,ig.Connect(method='unified',source='manual'))
        auth.named_password.assert_not_called()
        self.assertNotIn(self.secret,json.dumps(social.list_accounts()))
        self.assertNotIn(self.secret.encode(),(self.root/'qa.db').read_bytes())
        with self.assertRaises(HTTPException):social.plan_source(self.request(self.a,[k]),'off')
        ig.disconnect(k)
        self.assertFalse(self.secrets)
        row=social.list_accounts()['accounts'][0]
        self.assertEqual((row['ig_id'],row['ig_status'],row['ig_auto']),('20','disconnected',False))
        self.account='21'
        with self.assertRaises(HTTPException):ig.link(k,self.choice)

    def test_ig_login_no_fb_scopes_and_renew_and_expire(self):
        k=self.setup_graph('instagram')
        ig.link(k,self.choice)
        self.assertNotIn('me/accounts',self.calls)
        self.assertNotIn('me/permissions',self.calls)
        self.assertEqual(ig.check(k)['id'],'20')
        with self.assertRaises(HTTPException):ig.automatic(k,ig.Automatic(enabled=True))
        with social.connect() as db:
            db.execute('UPDATE social_accounts SET ig_next_check=0,ig_renew_after=0 WHERE id=?',(k,))
        ig.maintain()
        self.assertEqual(self.secrets[k]['token'],'renewal-test-value'*3)
        self.assertGreater(social.list_accounts()['accounts'][0]['ig_expires_at'],time.time())
        with social.connect() as db:
            db.execute('UPDATE social_accounts SET ig_expires_at=1 WHERE id=?',(k,))
        ig.maintain()
        with self.assertRaises(HTTPException):ig.check(k)
        self.assertEqual(social.list_accounts()['accounts'][0]['ig_status'],'expired')

    def test_revoked_credentials_stop_automatic_checks(self):
        k=self.linked()
        ig.api.side_effect=auth.MetaError('expired',code=190)
        with self.assertRaises(HTTPException):ig.check(k)
        self.assertEqual(social.list_accounts()['accounts'][0]['ig_status'],'expired')
        self.assertFalse(self.uploads)

    def test_temporary_then_confirm_and_recover_permalink_only(self):
        k=self.linked()
        clip,_=self.stage([k])
        social.tick()
        self.due()
        self.assertEqual(self.uploads,[b'test'])
        self.assertEqual(self.published,[])
        self.assertTrue(social.list_accounts()['accounts'][0]['ig_uploaded_at'])
        self.fail_path='299'
        self.assertTrue(ig.publish(clip,k)['published'])
        self.assertEqual(social.overview()[0]['remote'],'299')
        self.fail_path=None
        ig.sync_link(clip,k)
        self.assertEqual(social.overview()[0]['ig_permalink'],'https://www.instagram.com/reel/ABC123/')
        self.assertEqual(len(self.published),1)
        with self.assertRaises(HTTPException):ig.publish(clip,k)

    def test_lost_create_response_blocks_retry_and_preserves_export(self):
        k=self.linked()
        clip,path=self.stage([k])
        self.fail_path='20/media'
        social.tick()
        self.assertEqual(social.overview()[0]['state'],'failed')
        with self.assertRaises(HTTPException):social.retry(clip,k)
        self.assertEqual(self.calls.count('20/media'),1)
        self.assertTrue(path.is_file())

    def test_lost_publish_response_cannot_publish_twice(self):
        k=self.linked()
        clip,_=self.stage([k])
        social.tick()
        self.due()
        self.fail_path='20/media_publish'
        with self.assertRaises(HTTPException):ig.publish(clip,k)
        social.retry(clip,k)
        with self.assertRaises(HTTPException):ig.publish(clip,k)
        self.assertEqual(self.calls.count('20/media_publish'),1)

    def test_transport_hosts_and_redaction(self):
        secret='test-credential'*4
        with patch.object(auth.http.client,'HTTPSConnection') as conn:
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=b'{}'
            auth.graph(secret,'me',method=auth.IG)
            self.assertEqual(conn.call_args.args[0],'graph.instagram.com')
            self.assertNotIn(secret,conn.return_value.request.call_args.args[1])
            auth.graph(secret,'me',method=auth.UNIFIED)
            self.assertEqual(conn.call_args.args[0],'graph.facebook.com')
            with self.assertRaises(HTTPException):auth.graph(secret,'123',method=auth.IG,video=object())
            response.status=400
            response.read.return_value=json.dumps(dict(error=dict(message=secret,code=190))).encode()
            with self.assertRaises(HTTPException) as bad:auth.graph(secret,'me')
            self.assertNotIn(secret,bad.exception.detail)

    def test_reel_constraints(self):
        for text in ['x'*2201,'#tag '*31,'@name '*21]:
            with self.assertRaises(HTTPException):reels.caption(text)
        with self.assertRaises(HTTPException):reels.probe(self.path)
