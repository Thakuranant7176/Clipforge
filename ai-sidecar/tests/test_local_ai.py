import hashlib,json,os,tempfile,time,threading,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch,Mock
from fastapi import HTTPException
import audio_events,auto_framing,context_ai,directors,distribution,editing,inference,model_setup as m
import overnight as night,quality_store as store,scheduler,smart_capture as smart
from quality import Quality,Candidate,Detection,Boundary,score
import server

class LocalAutomation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        env=patch.dict(os.environ,{'CLIPFORGE_DB':str(self.root/'db'),'CLIPFORGE_MODEL_LAB':str(self.root/'lab')})
        env.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(env.stop)
        self.media=self.root/'probe.mp4'
        self.media.write_bytes(b'probe')
        self.request=smart.Request(source_kind='local',url=str(self.media),storage_root=self.tmp.name)
        self.job=dict(scratch=self.tmp.name,id='batch',processing_mode='Maximum Quality',url=str(self.media),
            stop=threading.Event(),source_raw=True,framing_mode='gameplay')
        self.hw=dict(gpu='test-device',gpu_budget=12*2**30,ram=16*2**30,memory={'warning':False},ssd=True,free_disk=30*2**30)

    def test_hardware_and_mode_defaults(self):
        self.assertEqual(self.request.processing_mode,'Balanced')
        for mode,speech,reason,vision in [('Fast',m.voice,inference.small,inference.small),
            ('Balanced',m.turbo,inference.large,inference.large),('Maximum Quality',m.turbo,inference.large,m.vision)]:
            p=inference.plan(mode,inference.large,self.hw)
            self.assertEqual((p['speech'],p['reason'],p['vision']),(speech,reason,vision))
        self.assertEqual(inference.plan('Maximum Quality',inference.large,self.hw|dict(ram=8*2**30))['reason'],inference.small)
        self.assertFalse(inference.policy(dict(processing_mode='Fast'),Quality()).second_pass)
        self.assertTrue(inference.policy(self.job,Quality(second_pass=False)).second_pass)

    def test_mode_overview_matches_jobs_without_downloading(self):
        with patch.object(server,'MODEL_ID',m.repo(inference.large)),patch.object(inference,'hardware',return_value=self.hw), \
             patch.object(m,'missing',return_value=[('test',12,'id')]),patch.object(m,'ensure') as ensure, \
             patch('expert_profile.read',return_value={'compatible':False,'error':'Below speed target.'}):
            plans=m.mode_plans()
            ensure.assert_not_called()
            self.assertEqual([p['mode'] for p in plans],list(inference.MODES))
            self.assertEqual([p['download_bytes'] for p in plans],[36,36,48])
            self.assertIn('Below speed target.',plans[2]['notes'][0])
            for plan in plans:
                job=dict(self.job,processing_mode=plan['mode'])
                inference.configure(job)
                self.assertEqual(job['models'],{k:plan[k] for k in job['models']})

    def test_mode_overview_honors_streaming_and_memory_pressure(self):
        with patch.object(server,'MODEL_ID',m.repo(inference.small)),patch.object(inference,'hardware',return_value=self.hw), \
             patch('expert_profile.read',return_value={'compatible':True}),patch.object(m,'missing',return_value=[]):
            fast,balanced,maximum=m.mode_plans()
            self.assertEqual(balanced['reason'],inference.small)
            self.assertEqual(maximum['reason'],m.expert)
            self.assertTrue(maximum['ssd_experts'])
            self.hw['memory']['warning']=True
            self.assertEqual(m.mode_plans()[2]['reason'],inference.large)
            self.hw['ram']=8*2**30
            self.assertEqual(m.mode_plans()[2]['reason'],inference.small)

    def test_same_size_corruption(self):
        digest=hashlib.sha256(b'probe').hexdigest()
        self.assertTrue(m.valid(self.media,5,digest))
        self.media.write_bytes(b'other')
        self.assertFalse(m.valid(self.media,5,digest))

    def test_auto_download_fallback_and_report(self):
        def fail(name):
            if name in (m.turbo,m.vision,m.audio):raise OSError('Offline')
        with patch.object(server,'MODEL_ID',m.repo(inference.large)),patch.object(inference,'hardware',return_value=self.hw),patch.object(m,'ensure',side_effect=fail):
            inference.configure(self.job)
        self.assertEqual(self.job['models']['speech'],m.voice)
        self.assertIsNone(self.job['models']['audio'])
        self.assertEqual(self.job['models']['vision'],inference.large)
        self.assertGreaterEqual(len(self.job['fallbacks']),3)

    def test_panns_timeline_and_no_duplicate_peak(self):
        hits=audio_events.events([dict(time=1,scores={'speech':.8,'laughter':.6}),
            dict(time=4,scores={'laughter':.9}),dict(time=14,scores={'shout':.7})],.5)
        self.assertEqual([h['time'] for h in hits],[4,14])
        self.assertEqual(context_ai.peaks({'events':hits},Quality()),[4,14])

    def test_scores_honor_preference_and_missing_dimensions(self):
        c=Candidate(start=0,end=15,title='t',event_key='demo',evidence='video',supported=True,
            scores={'information':90,'completeness':70,'hook':None})
        self.assertEqual(score(c,Quality(),{'information','completeness'}),80)
        self.assertEqual(score(c,Quality(),{'information'}),90)

    def test_unwrapped_empty_prediction_is_rejection_only_when_valid(self):
        with patch.object(server,'start_qwen'),patch.object(server,'model_future',None),patch.object(server,'generate_reply') as reply:
            reply.return_value=Mock(text='[]')
            self.assertEqual(directors.ask('detector',Detection,{} )[0].candidates,[])
            reply.return_value=Mock(text='[{"start":3')
            with self.assertRaises(ValueError):directors.ask('detector',Detection,{})

    def test_no_dialogue_must_have_timed_support(self):
        def call(role,model,payload):
            if model is Detection:
                self.assertEqual(payload['observations'][0]['time'],12)
                return Detection(candidates=[Candidate(start=0,end=20,title='Outcome',event_key='win',evidence='visible result',
                    scores={'hook':96,'completeness':92},supported=True),Candidate(start=24,end=35,title='Unsupported',
                    event_key='other',evidence='unknown',scores={'hook':97},supported=True)]),''
            self.assertIs(model,Boundary)
            return Boundary(start=0,end=20,climax=12,payoff_end=19,complete=True,context_score=99,reason='Visible result'),""
        with patch.object(directors,'ask',side_effect=call):
            v=directors.run([],40,True,Quality(),{'observations':[{'time':12,'event':'result'}]},self.job|{'no_audio':True},0)
        self.assertEqual(len(v['moments']),1)
        record=store.candidate(v['moments'][0]['candidate_id'])['original']
        self.assertTrue(record['nonverbal'])
        self.assertFalse(editing.default_edit(record).captions.enabled)

    def test_night_identity_and_limit(self):
        night.add(self.request)
        with self.assertRaises(HTTPException):night.add(self.request)
        state=night.begin(night.Limit(hours=1))
        self.assertTrue(state['active'])
        key=state['items'][0]['id']
        with patch.object(night,'resources',return_value=''):
            self.assertFalse(night.checkpoint_pause({'batch_id':key,'storage_root':self.tmp.name}))
        night.control('Expired',time.time()-1)
        self.assertTrue(night.checkpoint_pause({'batch_id':key}))
        with patch.object(smart,'begin_source') as start,patch.object(smart,'recover_jobs'):
            night.tick()
            start.assert_not_called()
        self.assertFalse(night.summary()['active'])
        self.assertFalse(night.remove(key)['items'])

    def test_protected_links_never_queued(self):
        for url,kind in [('https://foo:bar@www.youtube.com/watch?v=name','video'),('http://localhost/','video')]:
            with self.assertRaises(HTTPException):night.add(smart.Request(url=url,source_kind=kind,storage_root=self.tmp.name))

    def test_retries_persist_and_are_limited(self):
        key=night.add(self.request)['items'][0]['id']
        for i in range(3):
            night.retry_or_finish(night.summary()['items'][0],'Invalid model response.')
            self.assertEqual(night.summary()['items'][0]['state'],'failed' if i==2 else 'waiting')
        self.assertEqual(night.summary()['failed'],1)
        self.assertEqual(night.summary()['items'][0]['id'],key)

    def test_checkpoint_null_recovery(self):
        smart.checkpoint(self.job|{'state':'processing','source_kind':'local','storage_root':self.tmp.name})
        obj=smart._load_checkpoint(self.root/'progress.json')
        self.assertEqual(obj['phase'],'Interrupted')
        self.assertEqual(obj['fallbacks'],[])
        inference.note(obj,'Offline')
        self.assertEqual(obj['fallbacks'],['Offline'])

    def test_dispatch_consent_and_revision(self):
        key=store.add_candidate(dict(session_id='s',title='Demo'),'exported')
        store.update_candidate(key,'exported',output=str(self.media))
        data=distribution.review(key)
        draft=distribution.Review(provider='youtube',revision=data['revision'],draft=data['draft'])
        self.assertEqual(distribution.metadata(draft)['status'],{'privacyStatus':'private'})
        distribution.save(key,draft)
        approval=distribution.Approval(revision=data['revision'],action='upload private')
        with patch.object(distribution,'client','registered'),patch.object(distribution,'authorize') as auth,patch.object(distribution.subprocess,'run',return_value=Mock(returncode=1)):
            with self.assertRaises(HTTPException):distribution.upload(key,approval)
            auth.assert_not_called()
        self.media.write_bytes(b'changed')
        with self.assertRaises(HTTPException):distribution.save(key,draft)
        self.assertFalse(distribution.review(key)['saved'])

    def test_explicit_schedule_and_no_second_upload(self):
        key=store.add_candidate(dict(session_id='s',title='Demo'),'exported')
        store.update_candidate(key,'exported',output=str(self.media))
        data=distribution.review(key)
        draft=distribution.Review(provider='youtube',revision=data['revision'],draft=data['draft'],publish_at=datetime.now(timezone.utc)+timedelta(days=1))
        distribution.save(key,draft)
        self.assertIn('publishAt',distribution.metadata(draft)['status'])
        with patch.object(distribution,'client','registered'),patch.object(distribution,'authorize',return_value='test'),patch.object(distribution.subprocess,'run',return_value=Mock(returncode=0)),patch.object(distribution,'youtube',return_value='example') as send:
            with self.assertRaises(HTTPException):distribution.upload(key,distribution.Approval(revision=data['revision'],action='upload private'))
            approval=distribution.Approval(revision=data['revision'],action='schedule publication')
            distribution.upload(key,approval)
            with self.assertRaises(HTTPException):distribution.upload(key,approval)
            send.assert_called_once()
