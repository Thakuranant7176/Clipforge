"""Regression cases from the 0.4 upgrade. All state is temporary and isolated."""
import json, os, threading, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
import smart_capture as smart
import pipeline, scheduler, job_queue, quality_store as store, quality_api, feedback
import auto_framing, context_ai, directors, editing, render_engine, export_checks, server
from quality import Quality, media_words, validate_words, Boundary, Detection


class UpgradeChecks(unittest.TestCase):
    def setUp(self):
        home=tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.root=Path(home.name)
        self.asset=self.root/'video.mp4'
        self.asset.write_bytes(b'unit-test')
        env=patch.dict(os.environ,CLIPFORGE_DB=str(self.root/'db'))
        env.start()
        self.addCleanup(env.stop)
        handlers=patch.dict(job_queue.handlers,render=Mock())
        handlers.start()
        self.addCleanup(handlers.stop)
        self.job=dict(id='job',state='complete',url=str(self.asset),scratch=str(self.root),storage_root=str(self.root),
                      stop=threading.Event(),next_index=0,ready_files=[],analyzed_seconds=0,reclaimed_bytes=0)
        self.p=dict(session_id='job',source_origin=0,start=1,end=20,available_start=0,available_end=24,
                    settings=Quality().model_dump(),features={},content_type='gaming',model='fixture',
                    pipeline_version='test',prompt_version='test',schema_version=2,
                    transcript=[dict(start=3,end=4,text='Only')])
    def add(self):
        return store.add_candidate(self.p,'validated',str(self.asset))

    def test_on_disk_truth_across_crash_and_move(self):
        key=self.add()
        path=self.root/(key+'-0123456789abcdef_captioned.mp4')
        store.stage_export(key,path)
        store.recover_exports()
        self.assertFalse(quality_api.gallery()[0]['output_exists'])
        path.write_bytes(b'unit-test')
        store.recover_exports()
        self.assertEqual(smart.view(self.job)['captioned'],1)
        self.assertEqual(smart.view(self.job)['status'],'completed')
        moved=self.root/'moved';moved.mkdir();target=moved/path.name
        path.rename(target)
        self.assertFalse(quality_api.gallery()[0]['output_exists'])
        self.assertEqual(smart.view(self.job)['captioned'],0)
        self.assertEqual(smart.view(self.job)['status'],'failed')
        self.assertEqual(quality_api.relink(quality_api.SearchFolder(folder=str(moved)))['linked'],1)
        self.assertEqual(smart.view(self.job)['ready_files'][0]['path'],str(target))

    def test_progress_deduplication_failure_and_review(self):
        key=self.add()
        pipeline.submit(key,self.asset);pipeline.submit(key,self.asset)
        self.assertEqual(len(job_queue.jobs()),1)
        self.assertEqual(smart.view(self.job)['status'],'queued')
        jid=job_queue.jobs()[0]['id']
        job_queue.update(jid,state='running',progress=.5)
        self.assertEqual(smart.view(self.job)['status'],'rendering')
        self.assertEqual(smart.view(self.job)['review_pending'],0)
        job_queue.update(jid,state='failed',error='Check audio')
        outcome=smart.view(self.job)
        self.assertEqual(outcome['status'],'failed')
        self.assertEqual(outcome['caption_errors'],['Check audio'])
        self.assertEqual(outcome['review_pending'],1)

    def test_rejection_and_analysis(self):
        self.job.update(selection_reason='Missing conclusion')
        self.assertEqual(smart.view(self.job)['detail'],'Missing conclusion')
        self.assertEqual(smart.view(self.job)['status'],'rejected')
        self.job.update(state='processing',phase='Transcribing speech')
        self.assertEqual(smart.view(self.job)['status'],'analyzing')

    def test_live_restarts_restore_only_owned_rows(self):
        folder=self.root/'.sessions'/'job'/'Recordings'
        rows=[[str(folder/'part-00000.mp4'),0,120,0],[str(folder/'reconnect-1'/'part-00000.mp4'),132,252,1]]
        self.job.update(state='processing',archive={'folder':str(self.root)},scratch=str(folder),gaps=[[120,132]],segments=rows,captured_segments=[])
        smart.checkpoint(self.job)
        pipeline.segment_ledger(self.job)
        loaded=smart._load_checkpoint(folder/'progress.json')
        self.assertEqual(loaded['phase'],'Interrupted')
        self.assertEqual(loaded['captured_segments'],rows)
        rows.append([str(self.root/'outside.mp4'),252,372,1])
        pipeline.segment_ledger(self.job)
        self.assertEqual(smart._load_checkpoint(folder/'progress.json')['captured_segments'],[])

    def test_fractional_tail_is_in_real_segment(self):
        ranges=[]
        def download(j,a,b):
            ranges.append((a,b));return self.asset
        def analyze(job,path,start,final):
            self.assertEqual(final,len(ranges)==2)
            job['next_index']+=1
        with patch.object(scheduler,'capacity',return_value=False):
            scheduler.recorded(self.job,240.000021,0,120,download,analyze,lambda j:None,threading.Lock())
        self.assertEqual(ranges,[(0,120),(120,240.000021)])

    def test_asr_padding_is_not_user_timestamp_permission(self):
        words=[dict(start=119,end=120.48,text='A'),dict(start=120.62,end=120.88,text='B')]
        self.assertEqual(media_words(words,120),[dict(start=119,end=120,text='A')])
        with self.assertRaises(ValueError):validate_words(words,120)
        with self.assertRaises(ValueError):media_words([dict(start=0,end=124,text='bad')],120)

    def test_model_extra_dimension_and_bad_neighbor(self):
        good=dict(start=0,end=2,title='x',event_key='t',evidence='actual speech',supported=True,scores={'payoff':86,'unknown':9})
        output=json.dumps({'candidates':[good,good|{'end':-1}],'content_type':'podcast'})
        with patch.object(server,'start_qwen'),patch.object(server,'model_future',None),patch.object(server,'generate_reply',return_value=Mock(text=output)):
            result,_=directors.ask('test',Detection,{'content_type':'podcast'})
        self.assertEqual(len(result.candidates),1)
        self.assertEqual(result.candidates[0].scores,{'payoff':86})

    def test_dynamic_and_no_camera(self):
        face=[(.03,.31,.055,.12)]
        result=auto_framing.track([face]*5+[[]]*5,8,28,16/9,{'type':'gaming'})
        self.assertEqual(result['mode'],'dynamic')
        self.assertEqual(len(result['timeline']),2)
        self.assertIsNone(result['timeline'][-1]['regions'])
        boxes=result['timeline'][0]['regions']
        self.assertFalse(export_checks.overlap(*(editing.Crop(**v) for v in boxes.values())))
        self.assertIsNone(auto_framing.track([face]*8,0,12,16/9,{'type':'podcast'})['regions'])

    def test_bad_box_and_speech_strategy(self):
        scene=context_ai.parse('{"type":"education","facecam":[-10,0,9,0],"shared_screen":[0,50,900,990]}')
        self.assertEqual(set(scene['boxes']),{'shared_screen'})
        self.assertTrue(editing.default_edit(self.p|{'content_type':'education'}).audio.voice_enhance)
        self.assertEqual(context_ai.fallback('Welcome back to the show'),'podcast')

    def test_extend_to_utterance(self):
        b=Boundary(start=2,end=3,climax=2.3,payoff_end=2.8,context_score=90,complete=True,reason='test')
        words=[dict(start=i,end=i+.9,text=t) for i,t in enumerate(['Intro.','It','was','funny.','Next.'])]
        result=context_ai.align(b,words,8,Quality())
        self.assertLess(result.start,1)
        self.assertGreater(result.end,3.9)
        self.assertLess(result.end,5)

    def test_one_software_retry_only(self):
        with patch.object(render_engine,'_render',side_effect=export_checks.EncodingError('bad stream')) as run:
            with self.assertRaises(export_checks.EncodingError):
                render_engine.render({},threading.Event(),lambda n:None)
            self.assertEqual(run.call_count,2)
            self.assertTrue(run.call_args.kwargs['software'])

    def test_corrected_content_and_regeneration_are_consent_gated(self):
        key=self.add()
        change=feedback.Feedback(status='approved',start=1,end=20,corrected_content='podcast',edit_decision=editing.default_edit(self.p))
        feedback.save(key,change)
        self.assertEqual(feedback.dataset_rows()[0],[])
        for _ in range(2):
            row=job_queue.enqueue('render',dict(candidate_id=key,preview=False))
            job_queue.update(row['id'],state='complete')
        feedback.save(key,change.model_copy(update={'training_authorized':True}))
        rows,_=feedback.dataset_rows()
        self.assertTrue(all(r['schema_version']==2 and r['regenerations']==1 for r in rows))
        self.assertEqual(next(r['output'] for r in rows if r['task']=='content_classification'),{'content_type':'podcast'})
        self.assertNotIn('posting',next(r['output'] for r in rows if r['task']=='editing'))

    def test_local_origin_only(self):
        client=TestClient(server.app)
        self.assertEqual(client.get('/browser/status',headers={'Origin':'tauri://localhost'}).status_code,200)
        self.assertEqual(client.get('/browser/status',headers={'Origin':'https://example.org'}).status_code,403)
        self.assertEqual(client.get('/browser/status',headers={'Host':'example.org'}).status_code,400)


    def test_draft_only_no_account_secrets(self):
        from browser_session import LocalDraft, posting_document, DistributionTarget
        draft=LocalDraft.model_validate_json(posting_document(editing.PostingDraft(title='Review me'),'clip','rev'))
        self.assertEqual(draft.targets,[])
        self.assertEqual(draft.state,'draft')
        with self.assertRaises(ValueError):
            DistributionTarget(provider='youtube',account_id='local-123',password='forbidden')

    def test_compatible_fractional_rate(self):
        streams=[dict(codec_type='video',codec_name='h264',avg_frame_rate='30000/1001',start_time=0)]
        self.assertTrue(smart.normalized_download(120,streams,120,source_fps=True))

    def test_zero_length_output_is_not_ready(self):
        key=self.add();path=self.root/'empty.mp4';path.touch()
        store.update_candidate(key,'exported',output=str(path))
        self.assertFalse(quality_api.gallery()[0]['output_exists'])
        self.assertEqual(smart.view(self.job)['captioned'],0)

    def test_digital_silence_does_not_create_words(self):
        from evidence_cache import evidence
        speak=Mock(return_value=[dict(start=0,end=1,text='you')])
        result=evidence(self.root,self.asset,Quality(),None,speak,lambda *a:{'audio':[{'rms':0}]},'test')
        self.assertEqual(result['words'],[])
        speak.assert_not_called()

    def test_context_anchor_does_not_accumulate_container_padding(self):
        for i in range(1,750):
            self.job['carry_start']=120*i-30+.021*i
            self.assertEqual(smart.window_origin(self.job,self.asset,120*i,30),120*i-30)
        self.assertEqual(smart.window_origin(self.job,None,1,30),self.job['carry_start'])

    def test_full_compatible_recording_is_copied_without_encoding(self):
        self.job.update(local_normalized=True,source_kind='local',video_info={'duration':30})
        with patch.object(smart,'ffmpeg') as encode:
            result=smart.download_part(self.job,0,30)
        encode.assert_not_called()
        self.assertNotEqual(result,self.asset)
        self.assertEqual(result.read_bytes(),self.asset.read_bytes())

    def test_interrupted_connection_and_unclosed_fragment(self):
        folder=self.root/'.sessions'/'job'/'Recordings'
        self.job.update(state='processing',archive={'folder':str(self.root)},source_kind='live',
                        scratch=str(folder),connection={'status':'Connected'},captured_segments=[])
        smart.checkpoint(self.job)
        fragment=folder/'part-00000.mp4'
        def box(tag,content=b''):
            return (8+len(content)).to_bytes(4,'big')+tag+content
        good=box(b'ftyp')+box(b'moov')+box(b'moof')+box(b'mdat',b'test')
        fragment.write_bytes(good+box(b'moof')+box(b'mdat',b'incomplete')[:-3])
        job=smart._load_checkpoint(folder/'progress.json')
        self.assertEqual(job['connection']['status'],'Capture interrupted')
        self.assertTrue(job['interrupted_tail'])
        with patch.object(smart,'media_info',return_value=(3,[dict(codec_type='video'),dict(codec_type='audio')])):
            pipeline.recover_tail(job)
            pipeline.recover_tail(job)
        self.assertEqual(len(job['captured_segments']),1)
        self.assertEqual(Path(job['captured_segments'][0][0]).read_bytes(),good)
        self.assertGreater(fragment.stat().st_size,len(good))
