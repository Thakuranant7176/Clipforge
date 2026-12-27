"""Controlled ASR and local model replies, real scheduler, timeline, checkpoints and SQLite."""
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import context_ai
import directors
import inference
import job_queue
import passage_review as review
import pipeline
import quality_api
import quality_store
import recorded_analysis as analysis
import scheduler
import smart_capture as smart
import source_index as ix
from quality import Candidate, Detection, Quality


class FullVideo(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(tmp)
        self.enterContext(patch.dict(os.environ, CLIPFORGE_DB=tmp+'/test.db', CLIPFORGE_MODEL_LAB=tmp+'/lab'))
        self.enterContext(patch.dict(job_queue.handlers, render=lambda *a: None))
        self.enterContext(patch.object(scheduler, 'capacity', return_value=False))
        self.enterContext(patch.object(inference, 'stage'))
        self.enterContext(patch.object(context_ai, 'peaks', return_value=[]))
        self.enterContext(patch.object(context_ai, 'describe', return_value={'type':'podcast','time':96.0}))
        self.enterContext(patch.object(analysis.shutil, 'disk_usage')).return_value.free=20*1024**3
        self.enterContext(patch.object(smart,'download_part',side_effect=self.fetch))
        self.enterContext(patch.object(smart,'check_part',side_effect=self.validate))
        self.enterContext(patch.object(inference, 'evidence', side_effect=self.speech))
        self.model = self.enterContext(patch.object(directors, 'ask', side_effect=self.answer))
        self.source=self.root/'recording.mp4'
        self.source.write_bytes(b'original')
        self.q=Quality(automatic_editing=False)
        self.job=dict(id='fixture', source_kind='local', output_mode='highlights', preferred_minutes=5,
            scratch=tmp+'/work', storage_root=tmp, url=str(self.source), title='Interview',
            archive={'folder':tmp+'/out','creator':'Speaker'}, framing_mode='gameplay',
            start_seconds=10, total_seconds=242, source_raw=True, next_index=0, analyzed_seconds=0,
            intervals=[], ready_files=[], reclaimed_bytes=0, fallbacks=[], gaps=[], stop=threading.Event(),
            models={'context':8192,'reason':'fixture'}, state='processing',detail='')
        self.read=[]
        self.calls=[]
        self.fail_at=None
        self.keep=True

    @staticmethod
    def editorial(payload,decision='keep'):
        return review.EditorialReview(decisions=[review.Verdict(
            clip_id=r['clip_id'],decision=decision,reason='Evidence from the supplied dialogue.')
            for r in payload['clips']]),'fixture'

    def fetch(self,job,start,end):
        path=Path(job['scratch'])/f"part-{job['next_index']:05d}.mp4"
        path.parent.mkdir(exist_ok=True)
        if path.parent.name.startswith('excerpt-'):
            self.assertTrue((ix.folder(self.job)/'reviewed.json').exists())
        path.write_text(str(end-start))
        return path

    @staticmethod
    def validate(path,expected,**kwargs):
        if path.read_text()=='bad':raise smart.MediaTimingError('broken seek')
        duration=float(path.read_text())
        assert abs(expected-duration)<.0001
        return duration,[dict(codec_type='video',duration=duration)]

    def speech(self,job,path,q):
        i=job['next_index']
        self.read.append(i)
        if i==self.fail_at:raise ValueError('bad clock')
        lines=[[(104,108,'What changed?')],[(8,11,'We tried a different approach.'),
            (18,22,'That solved the puzzle.')],[(0,1.8,'It worked for everyone.')]]
        return dict(words=[dict(start=a,end=b,text=t) for a,b,t in lines[i]],cues=dict(
            visual=[dict(time=1,mean_pixel_change=20)],audio=[dict(time=1,silent=False,above_baseline_db=8)]))

    def answer(self,role,schema,payload):
        self.calls.append(role)
        if schema is Detection:
            # Broad proposal and a repeated observation referring to the same discussion.
            candidates=[]
            if 'different' in payload['transcript'][0]['text']:
                for k in ('a','b'):
                    candidates.append(Candidate(start=1,end=105,title='The solution',event_key=k,
                        evidence='Explanation and outcome',scores={'hook':97},supported=True))
            return Detection(candidates=candidates),'controlled detector'
        if schema is review.EditorialReview:
            return self.editorial(payload)
        self.assertEqual(role,'Passage review')
        self.assertEqual(len(payload['whole_source_outline']),3)
        self.assertEqual(payload['whole_source_outline'][-1][1],252)
        self.assertEqual(payload['lines'][0][1],114)
        self.assertEqual(payload['lines'][-1][2],251.8)
        self.assertFalse(job_queue.jobs())
        self.assertGreaterEqual(len(self.read),3)
        long=self.job['output_mode']=='highlights'
        self.assertEqual(payload['preferred_minutes'],5 if long else None)
        return review.Review(keep=self.keep,complete=self.keep,coherent=True,setup=0,core=1,
            payoff=3 if long else 2,context_score=92,audience_value=97,
            title='The solution',reason='Complete answer' if self.keep else 'Missing the conclusion.'),'controlled review'

    def process(self):
        analysis.recorded(self.job,252,10,120,self.q)

    def reload(self):
        self.job=smart._load_checkpoint(self.root/'work/progress.json')
        self.job['state']='processing'

    def test_first_pass_interrupt_and_retry_before_last_partial_then_no_duplicate(self):
        self.fail_at=1
        with self.assertRaisesRegex(ValueError,'bad clock'):self.process()
        self.assertEqual(self.read,[0,1])
        self.assertEqual(job_queue.jobs(),[])
        self.assertFalse((ix.folder(self.job)/'reviewed.json').exists())
        self.reload()
        self.fail_at=None
        self.process()
        self.assertEqual(self.read,[0,1,1,2])
        self.assertEqual(self.calls[:3],['Highlight Detector']*3)
        self.assertEqual(len(job_queue.jobs()),1)
        candidate,=quality_store.selections('fixture')
        p=candidate['original']
        self.assertLessEqual(p['start'],114)
        self.assertGreaterEqual(p['end'],251.8)
        self.assertEqual(p['source_citations']['payoff']['end'],251.8)
        self.assertAlmostEqual(p['transcript'][-1]['end']+p['source_origin'],251.8)
        self.assertEqual(p['settings']['shape'],'landscape')
        self.assertEqual(p['source_detector']['start'],131)
        self.assertEqual(p['model_revisions'],{})
        self.assertEqual(quality_api.gallery()[0]['output_mode'],'highlights')
        calls=self.model.call_count
        self.reload()
        self.job['intervals']=[]  # Simulate termination after submit but before cursor write.
        self.process()
        self.assertEqual(self.model.call_count,calls)
        self.assertEqual(len(job_queue.jobs()),1)
        self.assertEqual(len(quality_store.selections('fixture')),1)
        self.assertEqual(self.source.read_bytes(),b'original')

    def test_short_reuses_review_after_queue_failure_and_bounds_excerpt_clock(self):
        self.job['output_mode']='short'
        with patch.object(pipeline,'submit',side_effect=RuntimeError('interrupted')):
            with self.assertRaisesRegex(RuntimeError,'interrupted'):self.process()
        self.assertEqual(job_queue.jobs(),[])
        self.reload()
        self.model.reset_mock()
        self.process()
        self.model.assert_not_called()
        candidate,=quality_store.selections('fixture')
        p=candidate['original']
        self.assertEqual(len(job_queue.jobs()),1)
        self.assertLess(p['start'],130)
        self.assertGreater(p['end'],152)
        self.assertLess(p['end'],160)
        self.assertNotIn('time',p['scene'])
        self.assertEqual(p['source_scene']['time'],226)
        self.assertLessEqual(p['detector']['end'],p['available_end']-p['available_start'])
        self.assertEqual(p['source_detector']['end'],235)
        self.assertTrue(p['captions_enabled'])

    def test_review_refuses_incomplete_passage(self):
        self.keep=False
        self.process()
        self.assertIn('No coherent continuous',self.job['selection_reason'])
        self.assertIn('Missing the conclusion',self.job['selection_reason'])
        self.assertEqual(quality_store.selections('fixture'),[])
        self.assertEqual(job_queue.jobs(),[])

    def test_editor_can_reject_every_high_scoring_candidate_without_leaking_detector_scores(self):
        self.job['output_mode']='short'
        def choose(role,schema,payload):
            if schema is review.EditorialReview:
                clip,=payload['clips']
                self.assertNotIn('score',clip)
                self.assertNotIn('title',clip)
                self.assertEqual(clip['setup'][1],'What changed?')
                self.assertEqual(clip['payoff'][1],'That solved the puzzle.')
                self.assertNotIn('just_after',clip)
                self.assertNotIn('just_before',clip)
                self.assertNotIn('It worked for everyone.',str(payload['clips']))
                return self.editorial(payload,'unfinished')
            return self.answer(role,schema,payload)
        self.model.side_effect=choose
        self.process()
        result=json.loads((ix.folder(self.job)/'reviewed.json').read_text())
        self.assertEqual(result['editorial_version'],ix.EDITORIAL_VERSION)
        audit,=[d['evidence_check'] for d in result['decisions'] if 'evidence_check' in d]
        self.assertEqual(audit['just_after'][1],'It worked for everyone.')
        self.assertEqual(result['selected'],[])
        self.assertIn('Editorial review',self.job['selection_reason'])
        self.assertFalse(job_queue.jobs())
        self.assertTrue(self.job['analysis_complete'])
        self.assertEqual(self.calls.count('Passage review'),1)

    def test_low_value_cannot_be_rescued_by_high_detector_and_context(self):
        def choose(role,schema,payload):
            data,raw=self.answer(role,schema,payload)
            if role=='Passage review':
                data=data.model_copy(update={'audience_value':80})
            return data,raw
        self.model.side_effect=choose
        self.process()
        self.assertFalse(job_queue.jobs())
        self.assertIn('strong standalone payoff',self.job['selection_reason'])
        self.assertEqual(self.job['analysis_settings']['minimum_score'],85)
        self.assertEqual(analysis.policy({'source_kind':'live'},self.q).minimum_score,75)
        self.assertEqual(analysis.policy({'source_kind':'local'},Quality(minimum_score=67)).minimum_score,67)
        self.assertEqual(analysis.policy({'source_kind':'local'},Quality(preset='Custom')).minimum_score,75)

    def test_editor_invalid_votes_are_not_committed_and_retry_reuses_evidence(self):
        def invalid(role,schema,payload):
            if schema is review.EditorialReview:
                return self.editorial(dict(clips=[{'clip_id':0},{'clip_id':0}]))
            return self.answer(role,schema,payload)
        self.model.side_effect=invalid
        with self.assertRaisesRegex(ValueError,'Editorial review returned an invalid answer twice'):
            self.process()
        self.assertFalse((ix.folder(self.job)/'reviewed.json').exists())
        self.assertFalse(job_queue.jobs())
        self.reload()
        self.model.reset_mock()
        self.model.side_effect=self.answer
        self.process()
        self.assertEqual(self.model.call_count,1)
        self.assertEqual(self.model.call_args.args[0],'Editorial review')
        self.assertEqual(len(job_queue.jobs()),1)
        self.assertEqual(quality_store.selections('fixture')[0]['original']['editorial']['decision'],'keep')

    def test_pause_after_successful_review_preserves_answer_and_yields_the_worker(self):
        def preempt(role,schema,payload):
            if role=='Passage review':self.job['pause_requested']=True
            return self.answer(role,schema,payload)
        self.model.side_effect=preempt
        self.process()
        self.assertTrue(self.job['paused_at_checkpoint'])
        self.assertFalse(smart.analysis_lock.locked())
        self.assertFalse(job_queue.jobs())
        self.assertIsNone(inference.current_job.get())
        self.reload()
        self.process()
        self.assertEqual(self.calls.count('Passage review'),1)
        self.assertEqual(self.calls.count('Editorial review'),1)
        self.assertEqual(len(job_queue.jobs()),1)

    def test_preempt_mid_generation_then_continue_the_same_review(self):
        self.job['models'].update(scan='scanner',reason='reviewer')
        self.job['source_kind']='video'
        self.job['output_mode']='short'
        self.job['video_info']={'duration':252}
        self.enterContext(patch.object(smart,'media_info',
            return_value=(2,[{'codec_type':'video','duration':2}])))
        def interrupt(role,schema,payload):
            self.assertIs(inference.current_job.get(),self.job)
            if role=='Passage review':
                self.job['pause_requested']=True
                raise InterruptedError('preempted')
            return self.answer(role,schema,payload)
        self.model.side_effect=interrupt
        self.process()
        self.assertTrue(self.job['paused_at_checkpoint'])
        self.assertEqual(self.job['next_index'],3)
        self.assertEqual([c.args[1] for c in inference.stage.call_args_list if c.args[1]!='vision'],
                         ['scan','scan','scan','reason'])
        self.assertFalse(job_queue.jobs())
        self.reload()
        self.model.side_effect=self.answer
        self.process()
        self.assertEqual(self.read,[0,1,2])
        self.assertEqual(len(job_queue.jobs()),1)
        self.assertFalse(smart.analysis_lock.locked())

    def test_unrelated_interruption_is_an_error(self):
        self.model.side_effect=InterruptedError('device unavailable')
        with self.assertRaisesRegex(InterruptedError,'device unavailable'):self.process()
        self.assertFalse(self.job.get('paused_at_checkpoint'))
        self.assertFalse(job_queue.jobs())

    def test_pause_between_publications_and_resume_without_repeats(self):
        # Construct a second independent, committed candidate without scoring
        # invented footage. The enqueue callback doubles as the pause request.
        self.job['output_mode']='short'
        with patch.object(analysis,'publish_plan'):
            self.process()
        path=ix.folder(self.job)/'reviewed.json'
        plan=json.loads(path.read_text())
        first=plan['selected'][0]
        second=dict(first,start=170,end=210,core=178,payoff=207,
                    evidence=dict(first['evidence'],start=172,end=199))
        plan['selected'].append(second)
        ix.save(path,plan)
        submit=pipeline.submit
        def pause_after(key,asset):
            result=submit(key,asset)
            self.job['pause_requested']=True
            return result
        with patch.object(pipeline,'submit',side_effect=pause_after):
            self.process()
        self.assertTrue(self.job['paused_at_checkpoint'])
        self.assertEqual(len(job_queue.jobs()),1)
        self.reload()
        self.process()
        self.assertEqual(len(job_queue.jobs()),2)
        self.assertEqual(len(quality_store.selections('fixture')),2)

    def test_duplicate_footage_with_different_titles_keeps_only_stronger_passage(self):
        setup={'text':'My friend bet everything on this result.'}
        payoff={'text':'Nobody in the room expected this outcome.'}
        def item(score,start):
            return dict(score=score,start=start,end=start+20,title=str(score),
                        editorial={'decision':'keep'},evidence={'detector':{'event_key':str(start)}},
                        citations={'setup':setup,'payoff':payoff})
        best,repeat=item(95,160),item(90,12)
        self.assertEqual(review.rank([repeat,best],[],self.q,False),[best])
        self.assertIn('Repeated setup',repeat['reject'])

    def test_review_never_queues_without_auto_export_and_repairs_incomplete_asset(self):
        self.job.update(manual_review=True,highlight_captions=True)
        self.process()
        candidate,=quality_store.selections('fixture')
        self.assertTrue(candidate['original']['captions_enabled'])
        self.assertEqual(candidate['state'],'ready for review')
        self.assertFalse(job_queue.jobs())
        plan=json.loads((ix.folder(self.job)/'reviewed.json').read_text())
        asset=Path(candidate['asset'])
        asset.write_text('bad')
        recovered,a,b=analysis.retain(self.job,plan['selected'][0],review.load_chapters(self.job,0,3))
        self.assertEqual(recovered,asset)
        self.assertAlmostEqual(float(asset.read_text()),b-a)
        self.assertEqual(next(asset.parent.glob('*.incomplete-*.mp4')).read_text(),'bad')

    def test_seven_existing_ranges_survive_later_failure_and_resume(self):
        self.job['intervals']=[[i*15,i*15+10] for i in range(7)]
        for i,(a,b) in enumerate(self.job['intervals']):
            output=self.root/f'{i}.mp4'
            output.write_bytes(b'keep')
            key=quality_store.add_candidate(dict(session_id='fixture',start=a,end=b),'exported')
            quality_store.update_candidate(key,'exported',output=str(output))
        self.fail_at=2
        with self.assertRaises(ValueError):self.process()
        self.reload()
        self.assertEqual(len(self.job['intervals']),7)
        self.fail_at=None
        self.process()
        self.assertEqual(len(self.job['intervals']),8)
        self.assertEqual(len(job_queue.jobs()),1)
        for i in range(7):self.assertEqual((self.root/f'{i}.mp4').read_bytes(),b'keep')

    def test_malformed_review_has_bounded_compact_recovery_and_cached_calls_survive(self):
        original=self.answer
        def fail(role,schema,payload):
            if schema is review.Review:raise ValueError('malformed')
            return original(role,schema,payload)
        self.model.side_effect=fail
        with self.assertRaisesRegex(ix.InvalidReply,'Could not verify 1 of 1'):self.process()
        self.assertEqual(self.model.call_count,6)
        self.assertFalse((ix.folder(self.job)/'reviewed.json').exists())
        self.assertFalse(job_queue.jobs())
        self.reload()
        self.model.side_effect=original
        self.process()
        self.assertEqual(self.read,[0,1,2])
        self.assertEqual(len(job_queue.jobs()),1)

    def test_overview_references_end_of_large_source(self):
        outline=review.overview([dict(start=i*120,end=(i+1)*120,summary=f'topic {i}') for i in range(721)],8)
        self.assertEqual(outline[0][0],0)
        self.assertEqual(outline[-1][1],721*120)
        self.assertLessEqual(len(outline),8)

    def test_long_discussion_uses_bounded_outlines_then_exact_dialogue_and_distinct_passages(self):
        self.job.update(models={'reason':'fixture','context':4096})
        # 120 timed lines across six two-minute parts. Two separate topics have
        # resolutions beyond the windows containing their questions.
        for index in range(6):
            start=120*index
            words=[dict(start=t,end=t+4,text=f'Complete statement {t}.',speaker=t//6%2)
                   for t in range(start,start+120,6)]
            proposals=[]
            if index in (1,4):
                proposals.append(dict(start=start+24,end=start+55,content_type='podcast',
                    title=f'Turning point {index}',evidence='A supported question and answer.',
                    score=94,detector={'event_key':str(index)},supported=True))
            ix.store(self.job,index,start,start+120,words,{'visual':[]},proposals,{},self.q)
        roles=[]
        def choose(role,schema,payload):
            roles.append(role)
            if schema is review.EditorialReview:
                self.assertEqual(len(payload['clips']),2)
                return self.editorial(payload)
            self.assertLessEqual(len(payload['lines']),24)
            self.assertEqual(payload['whole_source_outline'][-1][1],720)
            lines=payload['lines']
            center=payload['candidate'][0]
            anchors=[center-84,center,center+96]
            ids=[next(i for i,a,b,text in lines if a<=t<=b) for t in anchors]
            if role=='Passage review':
                self.assertTrue(all(lines[i][3]==f'Complete statement {int(t)}.' for i,t in zip(ids,anchors)))
            return review.Review(keep=True,complete=True,coherent=True,setup=ids[0],core=ids[1],
                payoff=ids[2],context_score=90,audience_value=90,title=f'Discussion {center}',
                reason='Question and answer cover the same topic.'),'fixture'
        self.model.side_effect=choose
        plan=review.plan(self.job,self.q,0,6,True,'reviewed')
        self.assertEqual(roles,['Topic review','Passage review']*2+['Editorial review'])
        first,second=sorted(plan['selected'],key=lambda c:c['start'])
        self.assertLess(first['end'],second['start'])
        for choice in (first,second):
            self.assertTrue(120<=choice['end']-choice['start']<=900)
            self.assertLess(choice['start'],choice['core'])
            self.assertLess(choice['core'],choice['payoff'])
            self.assertLessEqual(choice['payoff'],choice['end'])
        self.assertFalse(job_queue.jobs())

    def test_malformed_outline_uses_direct_dialogue_after_two_attempts(self):
        self.job.update(models={'reason':'fixture','context':4096})
        words=[dict(start=i,end=i+1,text=f'Line {i}.') for i in range(0,120,2)]
        proposal=dict(start=48,end=64,content_type='podcast',title='A question',
                      evidence='A dialogue',score=94,detector={'event_key':'talk'},supported=True)
        ix.store(self.job,0,0,120,words,{'visual':[]},[proposal],{},self.q)
        calls=[]
        def answer(role,schema,payload):
            calls.append(role)
            if role=='Topic review':raise ValueError('truncated response')
            self.assertIn('Direct excerpt',payload['granularity'])
            return review.Review(keep=False,complete=False,coherent=False,setup=0,core=0,payoff=0,
                context_score=0,audience_value=0,title='Review',reason='No complete answer.'),'fixture'
        self.model.side_effect=answer
        result=review.passage(self.job,self.q,review.load_chapters(self.job,0,1),[],proposal,False,True)
        self.assertEqual(result['reject'],'No complete answer.')
        self.assertEqual(calls,['Topic review','Topic review','Passage review'])
        self.assertTrue(any('directly' in x for x in self.job['fallbacks']))

    def test_compact_passage_retry_keeps_line_ids_and_is_reusable(self):
        attempts=[]
        def answer(role,schema,payload):
            if role=='Passage review':
                attempts.append(payload)
                if len(attempts)<3:raise ValueError('malformed')
                self.assertNotIn('whole_source_outline',payload)
                self.assertEqual(payload['lines'],attempts[0]['lines'])
                return self.answer(role,schema,attempts[0])
            return self.answer(role,schema,payload)
        self.model.side_effect=answer
        self.process()
        self.assertEqual(len(attempts),3)
        self.assertEqual(len(job_queue.jobs()),1)
        self.reload()
        self.process()
        self.assertEqual(len(attempts),3)
        self.assertEqual(len(job_queue.jobs()),1)

    def test_bad_candidate_cannot_block_independently_verified_clip(self):
        original=review.load_chapters
        def extra(*args):
            chapters=original(*args)
            chapters[0]['proposals']=[dict(start=25,end=41,title='Bad',score=99,content_type='podcast',
                evidence='Unverifiable.',supported=True,detector={'event_key':'a'})]
            return chapters
        def answer(role,schema,payload):
            if role=='Passage review' and payload['candidate'][-1]=='Bad':raise ValueError('bad candidate')
            return self.answer(role,schema,payload)
        self.model.side_effect=answer
        with patch.object(review,'load_chapters',side_effect=extra):self.process()
        plan=json.loads((ix.folder(self.job)/'reviewed.json').read_text())
        self.assertEqual(plan['unverified'],1)
        self.assertEqual(len(plan['selected']),1)
        self.assertEqual(len(job_queue.jobs()),1)
        self.assertTrue(any('Reduced coverage' in note for note in self.job['fallbacks']))

    def test_unverifiable_optional_trim_keeps_valid_original(self):
        result=self.timed_choice(43,alternative='invalid')
        self.assertEqual(result['payoff'],43)
        self.assertTrue(any('shorter opening' in note for note in self.job['fallbacks']))

    def test_one_minute_highlight_is_eligible(self):
        req=smart.Request(url=str(self.source),storage_root=str(self.root),source_kind='local',output_mode='highlights',preferred_minutes=1)
        self.assertEqual(req.shape,'landscape')
        result=self.timed_choice(60,long=True)
        self.assertEqual((result['start'],result['payoff']),(0,60))
        self.assertLess(result['end'],61)

    def timed_choice(self,end,*,long=False,value=93,alternative=None):
        words=[dict(start=0,end=1,text='Background.'),dict(start=end*.52,end=end*.56,text='Question?'),
               dict(start=end*.65,end=end*.7,text='Event.'),dict(start=end-1,end=end,text='Punchline.')]
        p=dict(start=end*.65,end=end*.7,content_type='podcast',title='Answer',score=95,
               evidence='Timed speech',supported=True,detector={'event_key':'answer'})
        ix.store(self.job,0,0,120,words,{'visual':[]},[p],{},self.q)
        answer=review.Review(keep=True,complete=True,coherent=True,setup=0,core=2,payoff=3,
            context_score=98,audience_value=value,title='Answer',reason='Complete.')
        def choose(job,role,schema,payload,**kw):
            if not long:self.assertIn('30–40 seconds',payload['instruction'])
            if 'revision' in payload and alternative=='invalid':raise ix.InvalidReply('invalid')
            if 'revision' in payload and alternative:return answer.model_copy(update=alternative)
            return answer
        with patch.object(ix,'query',side_effect=choose):
            return review.passage(self.job,self.q,review.load_chapters(self.job,0,1),[],p,long,True)

    def test_short_punchlines_and_exceptional_longer_shorts(self):
        for seconds in (10,15,30,40,60,64,70):
            with self.subTest(seconds=seconds):
                answer=self.timed_choice(seconds)
                self.assertEqual(answer['payoff'],seconds)
                self.assertGreaterEqual(answer['end'],seconds)
                self.assertLessEqual(answer['end'],60 if seconds<=60 else 70)
        self.assertIn('reject',self.timed_choice(63,value=80))
        self.assertIn('reject',self.timed_choice(70.01))
        self.assertIn('reject',self.timed_choice(9.99))

    def test_take_shorter_setup_only_if_core_and_payoff_survive(self):
        tighter=self.timed_choice(78,alternative={'setup':1})
        self.assertGreater(tighter['start'],40)
        self.assertLess(tighter['end']-tighter['start'],40)
        self.assertEqual(tighter['payoff'],78)
        for bad in ({'setup':1,'payoff':2},{'setup':1,'context_score':12},{'setup':1,'complete':False}):
            self.assertIn('reject',self.timed_choice(78,alternative=bad))

    def test_long_passage_outside_bounds_cannot_be_padded_or_cut_to_length(self):
        for end in (59.9,905):
            with self.subTest(duration=end):
                words=[dict(start=0,end=1,text='Beginning?'),dict(start=25,end=27,text='Answer.'),
                       dict(start=end-1,end=end,text='Conclusion.')]
                proposal=dict(start=25,end=27,content_type='podcast',title='Answer',
                    evidence='Timed speech',score=94,detector={'event_key':'test'},supported=True)
                ix.store(self.job,0,0,910,words,{'visual':[]},[proposal],{},self.q)
                answer=review.Review(keep=True,complete=True,coherent=True,setup=0,core=1,payoff=2,
                    context_score=98,audience_value=95,title='Answer',reason='Complete.')
                with patch.object(ix,'query',return_value=answer):
                    plan=review.plan(self.job,self.q,0,1,True,'reviewed')
                self.assertEqual(plan['selected'],[])
                self.assertIn('1–15 minute',plan['decisions'][0]['reject'])

    def test_rounded_platform_end_keeps_the_decoded_clock_on_restart(self):
        self.job.update(source_kind='video',video_info={'duration':252})
        def fetch(job,start,end):
            if start==250 and end==252:end=251.75
            return self.fetch(job,start,end)
        tracks=[dict(codec_type='video',duration=1.75),dict(codec_type='audio',duration=1.745)]
        with patch.object(smart,'download_part',side_effect=fetch), patch.object(smart,'media_info',return_value=(1.75,tracks)):
            self.model.side_effect=lambda *args:(Detection(candidates=[]),'no event')
            self.process()
            self.assertEqual(ix.read(self.job,2)['end'],251.75)
            self.assertEqual(ix.read(self.job,2)['words'][-1]['end'],251.75)
            self.assertEqual(self.job['analyzed_seconds'],241.75)
            self.reload()
            self.job['video_info']={'duration':252}
            self.process()
            self.assertEqual(self.read,[0,1,2])
            self.assertEqual(self.job['measured_end'],251.75)
            self.assertEqual(smart.view(self.job)['total_seconds'],241.75)
