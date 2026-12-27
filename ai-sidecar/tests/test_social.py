"""Only generated files, isolated SQLite, and simulated provider calls."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from pydantic import ValidationError

import preferences,performance
import creator_browser
import distribution
import editing
import job_queue
import overnight
import pipeline
import quality_api
import quality_store as store
import smart_capture
import social
import social_text
import social_youtube as youtube


class Destinations(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.original = self.root/'recording.mp4'
        self.original.write_bytes(b'original')
        self.source = dict(source_kind='local',url=str(self.original),storage_root=str(self.root))
        for stub in [patch.dict(os.environ,{'CLIPFORGE_DB':str(self.root/'db')}),
                     patch.object(creator_browser,'PREFERENCE',self.root/'browser.json'),
                     patch.object(youtube,'vault'),patch.object(social,'confirm'),
                     patch.object(youtube,'token',return_value='test'),
                     patch.object(youtube,'send',return_value='demo_receip'),
                     patch.object(youtube,'verified',return_value=True)]:
            stub.start()
            self.addCleanup(stub.stop)
        with job_queue.connect():pass
        self.session='session'
        self.record={'session_id':self.session,'title':'The impossible comeback','content_type':'gaming',
                     'source':str(self.original),'text':'No way we survived that.'}
        self.clip=store.add_candidate(self.record,'validated',str(self.root/'window.mp4'))
        self.path=self.root/(self.clip+'-0123456789abcdef_captioned.mp4')
        self.plan_args=dict(self.source,cleanup_uploaded=True)
        self.posts=social_text.drafts(self.record,editing.PostingDraft(),[])[1]
        self.before=social.stop.is_set()
        social.stop.clear()
        if self.before:self.addCleanup(social.stop.set)

    def manual(self,provider='instagram',name='First'):
        return social.add(social.Account(name=name,provider=provider,folder='system'))['id']

    def channel(self,n='x'):
        with patch.object(youtube,'authorize',return_value=('UC'+n*22,'Channel '+n,{'refresh_token':'private-test-grant'})):
            return social.link(social.SignIn(folder='system'))['id']

    def stage(self,ids,cleanup=True,commit=True):
        req=smart_capture.Request(**self.source,social_accounts=ids,cleanup_uploaded=cleanup)
        social.plan_source(req,self.session)
        files={}
        for ext in ['.mp4','.ass','.social.txt','.edit.json','.posting.json']:
            path=self.path.with_suffix(ext)
            path.write_bytes(b'content')
            files[ext]=social.file_hash(path)
        self.bundle=dict(files=files,posts=self.posts)
        store.stage_export(self.clip,self.path,self.bundle)
        if commit:store.commit_export(self.clip,self.path)

    def state(self,account):
        return next(row['state'] for row in social.overview() if row['account']==account)

    def test_multiple_same_provider_and_no_grant_in_db(self):
        first=self.channel()
        self.assertEqual(first,self.channel())
        second=self.channel('y')
        self.assertNotEqual(first,second)
        for provider in ('youtube','instagram','twitch'):
            self.manual(provider)
            self.manual(provider,'other')
            with self.assertRaises(HTTPException):self.manual(provider,'@first')
        self.assertEqual(len(social.list_accounts()['accounts']),8)
        self.assertNotIn(b'private-test-grant',(self.root/'db').read_bytes())

    def test_per_profile_does_not_change_global(self):
        profiles=self.root/'profiles'
        (profiles/'Profile 1').mkdir(parents=True)
        with patch.object(creator_browser,'PROFILES',profiles),patch.object(creator_browser,'_installed',return_value=True):
            account=social.add(social.Account(name='streamer',provider='twitch',folder='Profile 1'))['id']
            with patch.object(creator_browser,'_launch') as launch:
                social.visit(account)
                self.assertEqual(launch.call_args.kwargs['route']['selected'],'Profile 1')
                self.assertEqual(launch.call_args.args[0],'https://dashboard.twitch.tv/u/streamer/content/video-producer')
            self.assertEqual(creator_browser.current()['selected'],'system')

    def test_plan_must_be_explicit_and_stable(self):
        first=self.channel()
        for ids in ([],[first,first],['bad']):
            with self.assertRaises(ValidationError):smart_capture.Request(**self.plan_args,social_accounts=ids)
        req=smart_capture.Request(**self.plan_args,social_accounts=[first])
        key=overnight.add(req)['items'][0]['id']
        social.plan_source(req,key,resume=True)
        social.confirm.assert_called_once()
        req.url+='-changed'
        with self.assertRaises(HTTPException):social.plan_source(req,key,resume=True)
        with self.assertRaises(HTTPException):social.plan_source(req,'invalid',resume=True)

    def test_manual_and_two_private_wait_for_every_account(self):
        a,b,c=self.channel(),self.channel('y'),self.manual()
        self.stage([a,b,c],commit=False)
        self.assertEqual(social.overview(),[])
        self.assertFalse(social.tick())
        store.recover_exports()
        social.process(self.clip,a)
        youtube.verified.return_value=False
        social.process(self.clip,b)
        self.assertEqual(self.state(a),'verified')
        self.assertEqual(self.state(b),'checking')
        social.cleanup(self.clip)
        self.assertTrue(self.path.exists())
        youtube.verified.return_value=True
        social.process(self.clip,b)
        self.assertEqual(youtube.send.call_count,2)
        social.cleanup(self.clip)
        self.assertTrue(self.path.exists())
        social.confirm.side_effect=HTTPException(409,'cancelled')
        with self.assertRaises(HTTPException):social.manual(self.clip,c)
        self.assertEqual(self.state(c),'manual')
        social.confirm.side_effect=None
        social.manual(self.clip,c)
        social.tick()
        self.assertTrue(self.path.exists())
        preferences.review(self.clip,preferences.Review(rating=8,rendition=str(self.path)))
        performance.posted(self.clip,c)
        for account in (a,b):
            with social.connect() as db:channel=social.accounts(db,[account])[0]['channel']
            fixture=dict(id='demo_receip',snippet=dict(channelId=channel),status=dict(privacyStatus='public',uploadStatus='processed'))
            with patch.object(youtube,'api',return_value=[fixture]):performance.sync(self.clip,account)
            if account==a:
                social.tick()
                self.assertTrue(self.path.exists())
        social.tick()
        for ext in self.bundle['files']:self.assertFalse(self.path.with_suffix(ext).exists())
        self.assertEqual(self.original.read_bytes(),b'original')
        self.assertTrue(all(r['path'] is None for r in social.overview()))
        self.assertEqual(quality_api.gallery(),[])
        rows=store.selections(self.session)
        self.assertEqual(rows[0]['state'],'uploaded')
        outcome=pipeline.outcome({'id':self.session,'state':'complete'},rows,{})
        self.assertEqual(outcome['archived'],1)
        self.assertEqual(outcome['status'],'completed')
        self.assertNotIn('missing',outcome['detail'].lower())
        with patch.object(creator_browser,'_launch') as launch:
            social.review(self.clip,a)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0],'https://studio.youtube.com/video/demo_receip/edit')

    def test_partial_failure_never_removes_or_reposts(self):
        a,b=self.channel(),self.channel('y')
        self.stage([a,b])
        social.process(self.clip,a)
        youtube.token.side_effect=HTTPException(409,'Reconnect')
        social.process(self.clip,b)
        social.tick()
        self.assertEqual(self.state(b),'failed')
        self.assertTrue(self.path.exists())
        store.stage_export(self.clip,self.path,self.bundle)
        store.commit_export(self.clip,self.path)
        self.assertEqual(len(social.overview()),2)
        self.assertFalse(social.tick())
        youtube.send.assert_called_once()

    def test_ambiguous_transfer_and_relaunch(self):
        a,b=self.channel(),self.channel('y')
        self.stage([a,b])
        youtube.send.side_effect=TimeoutError
        social.process(self.clip,a)
        self.assertEqual(self.state(a),'uncertain')
        with social.connect() as db:social.update(db,self.clip,b,'sending')
        with patch.object(social.threading,'Thread') as th,patch.object(social,'worker',None):
            social.start()
            th.return_value.start.assert_called_once()
        self.assertEqual(self.state(b),'uncertain')
        self.assertFalse(social.tick())
        youtube.send.assert_called_once()
        self.assertTrue(self.path.exists())

    def test_changed_file_prevents_upload(self):
        a=self.channel()
        self.stage([a])
        self.path.write_bytes(b'unrelated')
        social.tick()
        self.assertEqual(self.state(a),'failed')
        youtube.send.assert_not_called()
        self.assertTrue(self.path.exists())

    def test_changed_companion_protects_entire_bundle(self):
        a=self.manual()
        self.stage([a])
        self.path.with_suffix('.social.txt').write_text('user edits')
        social.manual(self.clip,a)
        preferences.review(self.clip,preferences.Review(rating=9,rendition=str(self.path)))
        performance.posted(self.clip,a)
        social.tick()
        self.assertEqual(social.overview()[0]['export_state'],'retained')
        self.assertTrue(all(self.path.with_suffix(ext).exists() for ext in self.bundle['files']))

    def test_symlink_to_original_never_followed(self):
        a=self.manual()
        self.stage([a])
        side=self.path.with_suffix('.edit.json')
        side.unlink()
        side.symlink_to(self.original)
        social.manual(self.clip,a)
        preferences.review(self.clip,preferences.Review(rating=9,rendition=str(self.path)))
        performance.posted(self.clip,a)
        social.tick()
        self.assertTrue(self.path.exists() and side.is_symlink() and self.original.exists())

    def test_no_cleanup_and_account_disconnect(self):
        a,b=self.channel(),self.manual()
        self.stage([a,b],cleanup=False)
        social.remove(a)
        self.assertEqual(self.state(a),'paused')
        self.assertFalse(social.tick())
        youtube.send.assert_not_called()
        social.manual(self.clip,b)
        social.manual(self.clip,a)
        social.tick()
        self.assertTrue(self.path.exists())

    def test_source_mismatch_never_dispatched(self):
        self.source['url']=str(self.root/'another.mp4')
        a=self.channel()
        self.stage([a])
        self.assertFalse(social.tick())
        self.assertEqual(self.state(a),'blocked')
        self.assertTrue(self.path.exists())
        youtube.send.assert_not_called()
        with self.assertRaises(HTTPException):social.retry(self.clip,a)
        with self.assertRaises(HTTPException):social.manual(self.clip,a)

    def test_local_only_no_plan(self):
        store.stage_export(self.clip,self.path,dict(files={},posts=self.posts))
        store.commit_export(self.clip,self.path)
        self.assertFalse(social.tick())
        self.assertEqual(social.overview(),[])


class PlatformCopy(unittest.TestCase):
    def test_limits_unicode_tags_and_copy(self):
        draft=editing.PostingDraft(title='今夜 <GTA> '+'🏆'*140,description='🔥'*1950,
                                  hashtags='#GTA #Gaming #GTA #FYP #Win #Way #Victory')
        _,posts=social_text.drafts({'content_type':'gaming'},draft,[])
        yt=posts['youtube']
        self.assertLessEqual(len(yt['title']),100)
        self.assertLessEqual(len(yt['description'].encode()),5000)
        self.assertNotIn('<',yt['title'])
        self.assertLessEqual(len(posts['instagram']['caption']),2200)
        self.assertLessEqual(posts['instagram']['caption'].count('#'),5)
        self.assertLessEqual(len(posts['twitch']['title']),100)
        self.assertLessEqual(len(posts['twitch']['description']),1000)
        self.assertNotIn('#FYP',social_text.as_text(posts))

    def test_director_copy_and_local_fallback(self):
        record={'title':'How a missing comma broke the build','content_type':'education',
                'edit':{'post_description':'Find the parser error.','post_hashtags':'#Debugging #Python'}}
        draft,posts=social_text.drafts(record,editing.PostingDraft(),[])
        self.assertIn('#Debugging',posts['youtube']['title'])
        self.assertIn('parser error',posts['instagram']['caption'])
        self.assertIn('#Python',draft.hashtags)
        words=[{'text':'Testing'},{'text':'today'}]
        self.assertEqual(social_text.drafts({},editing.PostingDraft(),words)[0].description,'Testing today')

    def test_private_only_and_processing_checks(self):
        with patch.object(distribution,'upload_video',return_value='demo_receip') as send:
            youtube.send(None,{'title':'Test','description':'Demo'},'dummy')
            self.assertEqual(send.call_args.args[1]['status'],{'privacyStatus':'private'})
        account={'channel':'original'}
        row=dict(id='vid',snippet={'channelId':'original'},status={'uploadStatus':'processed','privacyStatus':'private'},
                 processingDetails={'processingStatus':'succeeded'})
        with patch.object(youtube,'api',return_value=[row]):
            self.assertTrue(youtube.verified('vid',account,'dummy'))
            row['processingDetails']['processingStatus']='processing'
            self.assertFalse(youtube.verified('vid',account,'dummy'))
            row['status']['privacyStatus']='public'
            with self.assertRaises(HTTPException):youtube.verified('vid',account,'dummy')
            row['status']['privacyStatus']='private'
            row['snippet']['channelId']='other'
            with self.assertRaises(HTTPException):youtube.verified('vid',account,'dummy')


    def test_resumable_session_auth_and_host(self):
        from io import BytesIO
        from unittest.mock import MagicMock
        opener=MagicMock()
        meta=MagicMock()
        meta.__enter__.return_value.headers={'Location':'https://www.googleapis.com/upload/youtube/v3/videos?upload_id=dummy'}
        with patch.object(distribution,'build_opener',return_value=opener),tempfile.TemporaryFile() as stream:
            stream.write(b'video')
            stream.seek(0)
            opener.open.side_effect=[meta,BytesIO(b'{"id":"demo_receip"}')]
            youtube.send(stream,dict(title='Testing',description='Description'),'dummy')
            start,put=(c.args[0] for c in opener.open.call_args_list)
            self.assertEqual(json.loads(start.data)['status'],{'privacyStatus':'private'})
            self.assertIn('notifySubscribers=false',start.full_url)
            self.assertEqual(put.get_method(),'PUT')
            self.assertEqual(put.get_header('Authorization'),'Bearer dummy')
            self.assertEqual(put.data.read(),b'video')
            meta.__enter__.return_value.headers={'Location':'https://example.org/upload/youtube/v3/videos?upload_id=dummy'}
            opener.open.side_effect=[meta]
            with self.assertRaises(ValueError):youtube.send(stream,dict(title='Testing',description='Description'),'dummy')
            self.assertEqual(opener.open.call_count,3)

    def test_identity_before_transfer(self):
        from io import BytesIO
        with patch.object(youtube,'app',return_value={'client_id':'a'}), \
             patch.object(youtube,'vault',return_value={'client_id':'a','refresh_token':'dummy'}), \
             patch.object(youtube,'build_opener') as opener,patch.object(youtube,'channel',return_value=('other','Name')):
            opener.return_value.open.return_value=BytesIO(b'{"access_token":"dummy"}')
            with self.assertRaisesRegex(HTTPException,'channel mismatch'):
                youtube.token({'id':'key','channel':'desired'})
