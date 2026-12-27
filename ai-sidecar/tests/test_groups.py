"""Local integration tests, no real logins or browser launches."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import content_groups as groups
import creator_browser as browser
import distribution
import editing
import job_queue
import overnight
import quality_store as store
import smart_capture as smart
import social
import social_text
import social_youtube as yt


class Groups(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.path=self.root/'source.mp4'
        self.path.write_bytes(b'original')
        for stub in (patch.dict(os.environ,{'CLIPFORGE_DB':str(self.root/'qa.db')}),
                     patch.object(browser,'PREFERENCE',self.root/'prefs'),
                     patch.object(browser,'PROFILES',self.root),patch.object(browser,'_installed',return_value=True),
                     patch.object(browser,'_launch'),patch.object(yt,'vault'),
                     patch.object(yt,'token',return_value='test'),patch.object(yt,'send',return_value='demo_receip'),
                     patch.object(yt,'verified',return_value=True),patch.object(social,'confirm')):
            stub.start()
            self.addCleanup(stub.stop)
        self.a,self.b=[groups.create(groups.Group(name=n,tags='#'+n,style='editorial'))['id'] for n in ('Gaming','Podcast')]
        for key,folder in [(self.a,'Default'),(self.b,'Profile 101')]:
            (self.root/folder).mkdir()
            groups.bind(key,self.profile(folder))
        with job_queue.connect():pass
        self.prev=social.stop.is_set()
        social.stop.clear()
        if self.prev:self.addCleanup(social.stop.set)

    def test_safari_dashboard_uses_group_even_if_global_selection_differs(self):
        browser.PREFERENCE.with_name('safari-work.json').write_text('["gaming","podcast"]')
        browser.select('Safari:podcast')
        with self.assertRaises(HTTPException):
            groups.dashboard(self.a,'youtube')
        groups.bind(self.a,groups.Profile(folder='Safari:gaming',identity='Safari:gaming',repair=True))
        groups.dashboard(self.a,'twitch')
        self.assertEqual(browser._launch.call_args.kwargs['route']['selected'],'Safari:gaming')
        self.assertEqual(browser.current()['selected'],'Safari:podcast')

    def profile(self,folder):
        return groups.Profile(folder=folder,identity=browser._identity(folder),alias='Studio '+folder)

    def channel(self,gid,x):
        with patch.object(yt,'authorize',return_value=('UC'+x*22,'Channel '+x,{'refresh_token':'test-only-secret'})):
            return social.link(social.SignIn(group_id=gid))['id']

    def manual(self,gid,name):
        return social.add(social.Account(group_id=gid,provider='instagram',username=name,name='Label '+name,verified=True))['id']

    def request(self,gid,ids):
        return smart.Request(group_id=gid,social_accounts=ids,source_kind='local',url=str(self.path),
                             storage_root=str(self.root),cleanup_uploaded=bool(ids))

    def stage(self,ids):
        brand=social.plan_source(self.request(self.a,ids),'session')
        record=dict(group_id=self.a,brand=brand,session_id='session',title='Title',source=str(self.path))
        clip=store.add_candidate(record,'validated',str(self.path))
        path=groups.root_for(self.root,brand)/'2026-12-17'/'streamer'/(clip+'-0123456789abcdef_captioned.mp4')
        path.parent.mkdir(parents=True)
        files={}
        for ext in ('.mp4','.social.txt','.posting.json','.edit.json'):
            sibling=path.with_suffix(ext)
            sibling.write_bytes(b'test')
            files[ext]=social.file_hash(sibling)
        self.bundle=dict(files=files,group_id=self.a,posts=social_text.drafts(record,editing.PostingDraft(),[])[1])
        store.stage_export(clip,path,self.bundle)
        store.commit_export(clip,path)
        return clip,path

    def test_routes_profiles_and_identity_change(self):
        app=FastAPI()
        app.include_router(social.router)
        client=TestClient(app)
        self.assertEqual(len(client.get('/social/groups').json()),2)
        self.assertIn('Profile 101',[i['id'] for i in client.get('/social/profiles').json()['choices']])
        old=self.profile('Default')
        self.assertEqual(client.post('/social/profiles/test',json=old.model_dump()).status_code,200)
        self.assertEqual(browser._launch.call_args.kwargs['route']['selected'],'Default')
        with self.assertRaises(HTTPException):groups.bind(self.b,old)
        (self.root/'Default').rename(self.root/'previous')
        (self.root/'Default').mkdir()
        with self.assertRaises(HTTPException):groups.bind(self.a,old)
        self.assertTrue(groups.listing()[0]['problem'])

    def test_group_scope_and_same_provider(self):
        x,y,z=self.channel(self.a,'x'),self.channel(self.a,'y'),self.channel(self.b,'z')
        self.assertEqual(self.channel(self.a,'x'),x)
        with self.assertRaises(HTTPException):self.channel(self.b,'x')
        for gid,ids in [(self.a,[x,z]),(None,[x]),(self.b,[x])]:
            with self.assertRaises(HTTPException):social.plan_source(self.request(gid,ids),'invalid')
        clip,path=self.stage([x,y])
        with self.assertRaises(HTTPException):distribution.review(clip)
        social.tick()
        yt.token.side_effect=HTTPException(409,'Reconnect channel')
        social.tick()
        self.assertEqual({r['state'] for r in social.overview()},{'failed','verified'})
        self.assertTrue(all(r['group_id']==self.a for r in social.overview()))
        with self.assertRaises(HTTPException):social.manual(clip,y)
        self.assertTrue(path.exists())
        yt.token.side_effect=None
        social.retry(clip,y)
        social.tick()
        self.assertTrue(path.exists())
        import performance,preferences
        preferences.review(clip,preferences.Review(rating=8,rendition=str(path)))
        for key in (x,y):
            with social.connect() as db:
                item,user=performance.owner(db,clip,key)
            fixture=dict(id=item['remote'],snippet=dict(channelId=user['channel']),status=dict(privacyStatus='public',uploadStatus='processed'))
            with patch.object(yt,'api',return_value=[fixture]):performance.sync(clip,key)
        social.tick()
        social.tick()
        self.assertFalse(path.exists())
        self.assertTrue(self.path.exists())
        self.assertEqual(yt.send.call_count,2)
        self.assertNotIn(b'test-only-secret',(self.root/'qa.db').read_bytes())

    def test_checkpoint_and_overnight_snapshot(self):
        req=self.request(self.b,[self.manual(self.b,'podcast')])
        sid=overnight.add(req)['items'][0]['id']
        groups.edit(self.b,groups.Group(name='Renamed'))
        brand=social.plan_source(req,sid,resume=True)
        self.assertEqual(brand['name'],'Podcast')
        self.assertEqual(brand['folder'],groups.listing()[1]['folder'])
        root=groups.root_for(self.root,brand)
        smart.checkpoint(dict(id=sid,url=str(self.path),group_id=self.b,brand=brand,state='complete',
                              storage_root=str(root),scratch=str(root/'.smart-work'/sid)))
        with patch.object(smart,'jobs',{}),patch.object(smart,'_recovered_roots',set()),patch.object(Path,'home',return_value=self.root):
            smart.recover_jobs(self.root)
            self.assertEqual(smart.jobs[sid]['group_id'],self.b)
        with self.assertRaises(HTTPException):social.plan_source(self.request(self.a,[]),sid,resume=True)

    def test_profiles_and_manual_handoff_open_once(self):
        a,b=self.manual(self.a,'alpha'),self.manual(self.a,'beta')
        with self.assertRaises(HTTPException):self.manual(self.b,'alpha')
        with self.assertRaises(HTTPException):social.add(social.Account(group_id=self.a,provider='instagram',name='unverified'))
        clip,path=self.stage([a,b])
        social.tick()
        social.tick()
        store.stage_export(clip,path,self.bundle)
        store.commit_export(clip,path)
        self.assertFalse(social.tick())
        self.assertEqual(browser._launch.call_count,2)
        for call in browser._launch.call_args_list:self.assertEqual(call.kwargs['route']['selected'],'Default')
        social.manual(clip,a)
        social.tick()
        self.assertTrue(path.exists())
        social.manual(clip,b)
        import performance,preferences
        performance.posted(clip,a)
        performance.posted(clip,b)
        preferences.review(clip,preferences.Review(rating=7,rendition=str(path)))
        social.tick()
        self.assertFalse(path.exists())
        yt.send.assert_not_called()

    def test_archive_delete_and_missing_profile(self):
        x=self.channel(self.a,'x')
        clip,path=self.stage([x])
        groups.archive(self.a)
        self.assertFalse(social.tick())
        with self.assertRaises(HTTPException):social.retry(clip,x)
        groups.archive(self.a,False)
        social.retry(clip,x)
        (self.root/'Default').rmdir()
        social.tick()
        self.assertEqual(social.overview()[0]['state'],'paused')
        groups.delete(self.a)
        self.assertFalse(any(g['id']==self.a for g in groups.listing()))
        self.assertTrue(path.exists())
        yt.vault.assert_called_with('grant-'+x,'delete')
        yt.send.assert_not_called()

    def test_revalidate_before_dispatch(self):
        account=self.channel(self.a,'x')
        clip,path=self.stage([account])
        with social.connect() as db:
            db.execute("UPDATE social_accounts SET group_id=? WHERE id=?",(self.b,account))
        social.process(clip,account)
        self.assertEqual(social.overview(),[])
        with social.connect() as db:self.assertEqual(social.delivery(db,clip,account)['state'],'paused')
        yt.send.assert_not_called()
        self.assertTrue(path.exists())


    def test_starts_local_and_link_with_separate_storage(self):
        import model_lab,system_api
        with patch.object(model_lab,'active',return_value=False),patch.object(system_api,'memory',return_value={}), \
             patch.object(smart,'jobs',{}),patch.object(smart,'recover_jobs'),patch.object(smart.threading,'Thread'):
            first=smart.begin_source.__wrapped__(self.request(self.a,[]))
            second=smart.begin_source.__wrapped__(smart.Request(group_id=self.b,storage_root=str(self.root),
                    url='https://www.youtube.com/watch?v=demo_receip',source_kind='auto'))
            self.assertEqual(first['group_id'],self.a)
            self.assertEqual(second['group_id'],self.b)
            roots=[Path(job['storage_root']) for job in smart.jobs.values()]
            self.assertNotEqual(*roots)
            for view in (first,second):
                job=smart.jobs[view['id']]
                saved=json.loads((Path(job['scratch'])/'progress.json').read_text())
                self.assertEqual(saved['group_id'],view['group_id'])
                self.assertEqual(Path(job['storage_root']).name,view['brand']['folder'])
            self.assertEqual(len(smart.jobs),2)

    def test_archive_stops_prepared_export_and_does_not_delete(self):
        user=self.manual(self.a,'gamer')
        clip,path=self.stage([user])
        groups.archive(self.a)
        social.tick()
        browser._launch.assert_not_called()
        self.assertTrue(path.exists())
        with self.assertRaises(HTTPException):social.manual(clip,user)

    def test_06_migration_preserves_legacy_accounts(self):
        with patch.dict(os.environ,{'CLIPFORGE_DB':str(self.root/'old.db')}):
            import sqlite3
            db=sqlite3.connect(os.environ['CLIPFORGE_DB'])
            db.executescript(social.SCHEMA)
            db.execute("INSERT INTO social_accounts VALUES('old','twitch','Studio',NULL,?,1,0)",
                       (json.dumps(dict(selected='system',aliases={})),))
            db.commit()
            db.close()
            self.assertEqual(groups.listing(),[])
            self.assertIsNone(social.list_accounts()['accounts'][0]['group_id'])
            new=groups.create(groups.Group(name='New'))['id']
            with social.connect() as db:
                with self.assertRaises(HTTPException):groups.check_account(db,social.accounts(db,['old'])[0],new)


    def test_repair_preserves_youtube_channel_and_group(self):
        key=self.channel(self.a,'x')
        (self.root/'Profile 2').mkdir()
        new=self.profile('Profile 2')
        new.repair=True
        with self.assertRaises(HTTPException):groups.bind(self.a,new)
        (self.root/'Default').rmdir()
        with self.assertRaises(HTTPException):groups.bind(self.a,self.profile('Profile 2'))
        with self.assertRaises(HTTPException):groups.bind(self.a,self.profile('Profile 101').model_copy(update={'repair':True}))
        groups.bind(self.a,new)
        with social.connect() as db:
            row=social.accounts(db,[key])[0]
            groups.check_account(db,row,self.a)
            self.assertEqual(row['channel'],'UC'+'x'*22)
            self.assertEqual(json.loads(row['route'])['selected'],'Profile 2')
        yt.send.assert_not_called()

    def test_manual_accounts_require_fresh_confirmation(self):
        self.manual(self.a,'gamer')
        (self.root/'Default').rmdir()
        (self.root/'Profile 2').mkdir()
        with self.assertRaisesRegex(HTTPException,'manual accounts'):
            groups.bind(self.a,self.profile('Profile 2').model_copy(update={'repair':True}))
