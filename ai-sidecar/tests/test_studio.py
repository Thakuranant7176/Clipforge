import hashlib,json,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from pydantic import ValidationError
import quality_store as store,quality_api,preferences as p,performance,social
import model_setup as m, model_library as lib, inference,live_capture
from test_social import Destinations as _Destinations
Fixture=_Destinations
del _Destinations

class Studio(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        for stub in (patch.dict(os.environ,{'CLIPFORGE_DB':str(self.root/'db')}),patch.object(m,'cache',self.root/'cache')):
            stub.start()
            self.addCleanup(stub.stop)

    def rate(self,i,rating):
        scores={'hook':rating*10}
        key=store.add_candidate(dict(session_id=str(i),source_group=str(i),detector=dict(scores=scores),edit=dict(caption_style='bold'),
          model='sample',inference={'speech':'speech'},start=5,end=24,score=80,title='A clip',content_type='gaming'),'exported')
        store.update_candidate(key,'exported',output=str(self.root/key))
        p.review(key,p.Review(rating=rating,note='test note',rendition=str(self.root/key)))
        return key

    def test_review_is_separate_and_reversible(self):
        key=self.rate(1,8.3)
        p.add_category(p.Category(name='Cooking',kind='education'))
        p.review(key,p.Review(category='Cooking'))
        with self.assertRaises(ValidationError):p.Review(rating=11)
        with self.assertRaises(HTTPException):p.review(key,p.Review(rating=7,rendition='wrong version'))
        with store.connect() as db:
            row=p.ratings(db)[0]
            self.assertEqual((row['category'],row['model'],row['rating'],row['start']),('Cooking','sample',8.3,5))
        self.assertEqual(quality_api.gallery()[0]['note'],'test note')
        self.assertEqual(store.candidate(key)['state'],'exported')
        self.assertFalse(p.learning()['enabled'])
        with self.assertRaises(HTTPException):p.fit()
        p.choose(p.Choice(enabled=True))
        empty=p.fit()['history'][0]
        with self.assertRaises(HTTPException):p.choose(p.Choice(enabled=True,version=empty['id']))
        self.assertIsNone(p.active(None,'Cooking'))

    def test_legacy_category_matches_review_and_can_be_corrected(self):
        key=store.add_candidate(dict(session_id='legacy',source_regions={'facecam':{'x':0},'gameplay':{'x':20}},
                                     start=2,end=29,title='Great moment'),'exported')
        store.update_candidate(key,'exported',output='legacy.mp4')
        self.assertEqual(quality_api.gallery()[0]['category'],'Gaming')
        p.review(key,p.Review(rating=9,rendition='legacy.mp4'))
        with store.connect() as db:self.assertEqual(p.ratings(db)[0]['category'],'Gaming')
        p.review(key,p.Review(category='Podcast'))
        self.assertEqual(quality_api.gallery()[0]['category'],'Podcast')
        self.assertEqual(p.category_for('general',True),'Anonymous')
        self.assertEqual(p.category_for(None,False,'Interview with our guest'),'Podcast')

    def test_evaluation_and_rollback(self):
        for i in range(72):self.rate(i,9 if i%2 else 2)
        p.choose(p.Choice(enabled=True))
        result=p.fit()['history'][0]
        score=result['report'][0]
        self.assertGreater(score['after'],score['before'])
        self.assertTrue(score['editing'])
        self.assertIsNone(p.active(None,'Gaming'))
        p.choose(p.Choice(enabled=True,version=result['id']))
        profile=p.active(None,'Gaming')
        self.assertEqual(profile['caption_style'],'bold')
        self.assertGreater(p.adjustment(profile,{'scores':{'hook':90}}),0)
        self.assertIsNone(p.active('another','Gaming'))
        p.choose(p.Choice(enabled=False))
        self.assertIsNone(p.active(None,'Gaming'))
        with store.connect() as db:rows=p.ratings(db)
        for r in rows:r['source_group']='same'
        self.assertEqual(p.evaluate(rows)['profiles'],{})

    def test_sources(self):
        from directors import source_group
        for alias in ('live','shorts','embed'):
            self.assertEqual(source_group('https://youtube.com/'+alias+'/abc123'),
                             source_group('https://youtube.com/watch?v=abc123'))
        for original,detail in [('Sign in to confirm your age','age verification'),('Sign in to confirm you’re not a bot','human verification'),
                                ('Private video','private'),('Members-only video','members'),('login required','sign-in')]:
            self.assertIn(detail,str(live_capture.access_error(Exception(original+' secret'))))
            self.assertNotIn('secret',str(live_capture.access_error(Exception(original+' secret'))))

            self.assertTrue(live_capture.access_issue(live_capture.access_error(Exception(original))))

    def test_link_check_is_read_only(self):
        import smart_capture as smart
        job=dict(url='https://www.youtube.com/watch?v=example1234',state='error',detail='older message')
        with patch.dict(smart.jobs,{'failed':job}),patch.object(smart.yt_dlp,'YoutubeDL') as ydl:
            extract=ydl.return_value.__enter__.return_value.extract_info
            extract.side_effect=Exception('Sign in to confirm your age.')
            self.assertIn('age verification',smart.check_link('failed')['detail'])
            extract.assert_called_once_with(job['url'],download=False)
            self.assertEqual(job['detail'],'older message')
            extract.side_effect=None
            extract.return_value={'formats':[{}]}
            self.assertTrue(smart.check_link('failed')['available'])
            job['url']='file:///tmp/no'
            with self.assertRaises(HTTPException):smart.check_link('failed')
            self.assertEqual(extract.call_count,2)

    def test_model_folder_lifecycle(self):
        name=m.turbo
        m.cache.mkdir()
        data=b'test'
        fixture=dict(files={'weights':(4,hashlib.sha256(data).hexdigest())},revision='v1')
        with patch.dict(m.manifest,{name:fixture}),patch.object(lib,'idle'),patch.object(lib,'selected',return_value={name}):
            source=self.root/'import'
            source.mkdir()
            (source/'weights').write_bytes(b'fail')
            target=m.snapshot(name)
            with self.assertRaises(ValueError):lib.copy_pinned(name,source,target)
            self.assertFalse(target.exists())
            (source/'weights').write_bytes(data)
            lib.copy_pinned(name,source,target)
            self.assertFalse(any(m.missing(name)))
            with self.assertRaises(HTTPException):lib.start(lib.Action(action='delete',name=name))
            new=self.root/'new'
            new.mkdir()
            lib.save({'root':str(new),'locations':{name:str(m.cache)}})
            lib.manage(lib.Action(action='move',name=name))
            self.assertFalse(lib.operation['error'])
            self.assertFalse(target.exists())
            self.assertEqual((m.snapshot(name)/'weights').read_bytes(),data)
            (m.snapshot(name)/'personal').write_bytes(data)
            lib.remove_snapshot(name,m.snapshot(name))
            self.assertTrue(any(m.missing(name)))
            self.assertTrue((m.snapshot(name)/'personal').exists())
            self.assertTrue((source/'weights').exists())

    def test_selected_by_another_mode_is_protected(self):
        lib.save({'modes':{'Maximum Quality':{'vision':m.vision}}})
        with patch.object(lib,'idle'):
            for action in ('move','delete','import'):
                with self.assertRaises(HTTPException) as err:
                    lib.start(lib.Action(action=action,name=m.vision))
                self.assertIn('active',err.exception.detail)

    def test_independent_roles(self):
        roles=dict(speech=m.voice,vision=m.vision,audio='levels',reason=inference.small)
        hw={'ram':16*inference.GiB,'gpu_budget':10*inference.GiB,'memory':{}}
        with patch.object(lib,'idle'),patch.object(inference,'hardware',return_value=hw),patch.object(lib,'library'),patch.object(m,'missing',return_value=[]):
            lib.mode(lib.Mode(mode='Balanced',choices=roles))
            with self.assertRaises(HTTPException):lib.mode(lib.Mode(mode='Balanced',choices={'speech':m.audio}))
        spec=inference.resolve({},inference.large,hw,'ClipForge-Qwen-v0')
        self.assertEqual((spec['vision'],spec['speech'],spec['reason'],spec['audio']),(m.vision,m.voice,inference.small,None))
        adapter=inference.resolve({},inference.large,hw,'custom')
        self.assertEqual((adapter['vision'],adapter['speech'],adapter['reason'],adapter['audio']),(inference.large,m.voice,inference.large,None))
        self.assertEqual(inference.resolve({'processing_mode':'Fast'},inference.large,hw,'ClipForge-Qwen-v0')['audio'],m.audio)
        self.assertEqual(inference.resolve({},inference.large,hw|{'ram':8*inference.GiB},'ClipForge-Qwen-v0')['vision'],inference.small)

class Tracking(unittest.TestCase):
    setUp=Fixture.setUp
    stage=Fixture.stage
    channel=Fixture.channel
    manual=Fixture.manual
    def test_metrics_startup_catches_up_once_then_refreshes_at_48_hours(self):
        a=self.channel()
        self.stage([a])
        social.process(self.clip,a)
        video={'id':'demo_receip','snippet':{'channelId':'UC'+'x'*22},'statistics':{'viewCount':'102'},
               'status':{'privacyStatus':'public','uploadStatus':'processed'}}
        now=time.time()
        with patch.object(performance.youtube,'api',return_value=[video]) as api, patch.object(social,'stop') as stop:
            stop.is_set.return_value=False
            stop.wait.return_value=True
            with patch.object(performance.time,'time',return_value=now):
                performance.loop()
            with patch.object(performance.time,'time',return_value=now+172799):
                performance.loop()
            api.assert_called_once()
            video['statistics']['viewCount']='128'
            with patch.object(performance.time,'time',return_value=now+172800):
                performance.loop()
            self.assertEqual(api.call_count,2)
        with social.connect() as db:
            self.assertEqual([json.loads(s[0])['views'] for s in db.execute('SELECT values_json FROM social_samples ORDER BY id')],[102,128])
        social.tick()
        self.assertTrue(self.path.exists(),'A posted but unrated clip must stay local.')
        self.assertEqual(social.overview()[0]['metrics']['views'],128)

    def test_metrics_and_storage(self):
        a=self.channel()
        self.stage([a])
        social.process(self.clip,a)
        p.review(self.clip,p.Review(rating=7,rendition=str(self.path)))
        social.tick()
        self.assertTrue(self.path.exists())
        video={'id':'demo_receip','snippet':{'channelId':'UC'+'x'*22},'statistics':{'viewCount':'0','likeCount':'8'},
               'status':{'privacyStatus':'private','uploadStatus':'processed'}}
        with patch.object(performance.youtube,'api',return_value=[video]) as api:
            performance.due()
            performance.due()
            api.assert_called_once()
            self.assertFalse(social.overview()[0]['posted'])
            with social.connect() as db:db.execute('UPDATE social_deliveries SET refresh_at=0')
            video['status']['privacyStatus']='public'
            video['snippet']['channelId']='different'
            performance.due()
            self.assertTrue(social.overview()[0]['metrics_error'])
            self.assertFalse(social.overview()[0]['posted'])
            video['snippet']['channelId']='UC'+'x'*22
            performance.refresh(self.clip,a)
            with social.connect() as db:
                self.assertAlmostEqual(db.execute('SELECT refresh_at-checked FROM social_deliveries').fetchone()[0],172800)
            verified=social.overview()[0]['posted']
            api.side_effect=TimeoutError()
            performance.refresh(self.clip,a)
            self.assertEqual(social.overview()[0]['posted'],verified)
            social.tick()
            self.assertTrue(self.path.exists())
            api.side_effect=None
            performance.refresh(self.clip,a)
            social.tick()
            self.assertFalse(self.path.exists())
            self.assertEqual(social.overview()[0]['metrics'],{'views':0,'likes':8})
            self.assertEqual(p.learning()['count'],1)

    def test_retention_same_verified_export_only(self):
        a=self.manual()
        self.stage([a])
        social.manual(self.clip,a)
        performance.keep(self.clip)
        performance.posted(self.clip,a)
        p.review(self.clip,p.Review(rating=5,rendition=str(self.path)))
        def example():
            with social.connect() as db:
                rows=p.ratings(db)
                p.add_performance(db,rows)
                return rows[0]
        performance.manual(self.clip,a,performance.Metrics(views=49,retention=80))
        self.assertNotIn('target',example())
        performance.manual(self.clip,a,performance.Metrics(views=150,retention=80))
        performance.manual(self.clip,a,performance.Metrics(likes=12))
        self.assertAlmostEqual(example()['target'],.7*5+.3*8.2)
        self.assertEqual(example()['rating'],5)
        with social.connect() as db:db.execute("UPDATE social_accounts SET group_id='other'")
        self.assertNotIn('target',example())

    def test_keep_and_manual_metrics(self):
        a=self.manual()
        self.stage([a])
        social.manual(self.clip,a)
        with self.assertRaises(HTTPException):performance.manual(self.clip,a,performance.Metrics(views=1))
        performance.keep(self.clip)
        performance.posted(self.clip,a)
        p.review(self.clip,p.Review(rating=5,rendition=str(self.path)))
        performance.manual(self.clip,a,performance.Metrics(views=12))
        social.tick()
        self.assertTrue(self.path.exists())
        self.assertEqual(social.overview()[0]['metrics'],{'views':12})
        with social.connect() as db:db.execute("UPDATE social_accounts SET group_id='mismatch'")
        with self.assertRaises(HTTPException):performance.manual(self.clip,a,performance.Metrics(views=9))
        self.assertEqual(social.overview(),[])

del Fixture
