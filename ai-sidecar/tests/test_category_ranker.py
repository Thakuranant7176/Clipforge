"""Regression checks for category preferences, without network or model weights."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import category_ranker as ranker
import directors
import passage_review as review
import preferences
from quality import Quality
import recorded_analysis
import source_index as ix
from training.fit_moments import train, PATH


class CategoryRanking(unittest.TestCase):
    def test_reproducible_source_split(self):
        model=train()
        self.assertEqual(model,ranker.load())
        self.assertEqual((model['train_pairs'],model['train_sources'],model['test_sources']),(24,12,4))
        self.assertTrue(all(r['passed'] for r in model['validation'].values()))
        with TemporaryDirectory() as root:
            path=Path(root)/'leak.csv'
            path.write_text(PATH.read_text().replace('BNEUYpkpbqM','XB1jsrrPPWQ'))
            with self.assertRaisesRegex(ValueError,'Separate reference'):
                train(path)
        self.assertNotEqual(ranker.guide('podcast'),ranker.guide('gaming'))
        self.assertNotIn('XB1jsrrPPWQ',json.dumps(model))

    def test_no_leak_from_holdout(self):
        with TemporaryDirectory() as root:
            data=PATH.read_text().splitlines()
            for i,line in enumerate(data):
                if line.startswith('test,'):
                    fields=line.split(',')
                    fields[-2],fields[-1]=fields[-1],fields[-2]
                    data[i]=','.join(fields)
            p=Path(root)/'swapped.csv'
            p.write_text('\n'.join(data))
            flipped=train(p)
        self.assertFalse(any(r['passed'] for r in flipped['validation'].values()))
        for key in ('centers','weights','examples'):
            self.assertEqual(flipped[key],ranker.load()[key])

    def test_critic_does_not_see_future_dialogue_or_detector_score(self):
        def ask(job,role,schema,payload,check):
            self.assertNotIn('outside the edit',str(payload))
            self.assertNotIn('title',payload['clips'][0])
            self.assertNotIn('score',payload['clips'][0])
            self.assertIn('criteria',payload)
            answer=schema(decisions=[
                dict(clip_id=0,decision='keep',reason='Repeated point',story=dict(
                    opening='direct',turn='routine',ending='echo',pacing='tight')),
                dict(clip_id=1,decision='keep',reason='Tactic changes the outcome',story=dict(
                    opening='question',turn='insight',ending='answer',pacing='tight')),
                dict(clip_id=2,decision='unfinished',reason='Missing result')])
            check(answer)
            return answer
        rows=[dict(score=n,evidence_check=dict(content_type='podcast',just_before=[-3,'outside the edit'],
            just_after=[20,'outside the edit'],first_three_seconds='Question')) for n in (94,92,91)]
        with patch.object(ix,'query',side_effect=ask):
            review.editorial_review(dict(source_kind='video',models={'context':8192}),rows,False,Quality())
        self.assertIn('reject',rows[0])
        self.assertLess(rows[0]['score'],94)
        self.assertGreater(rows[1]['score'],92)
        self.assertLessEqual(rows[1]['score'],97)
        self.assertEqual(rows[1]['editorial']['ranking']['version'],ranker.VERSION)
        self.assertIn('just_after',rows[1]['evidence_check'])
        self.assertIn('reject',rows[2])
        self.assertEqual(rows[2]['score'],91)

    def test_no_silent_completion_or_forced_approval(self):
        for defect in [dict(opening='dependent'),dict(ending='open')]:
            row={'editorial':{},'evidence_check':{'content_type':'standup'},'score':98}
            tags=dict(opening='question',turn='punchline',ending='reaction',pacing='tight')
            ranker.apply(row,ranker.Story(**(tags|defect)),Quality())
            self.assertIn('reject',row)
        row={'editorial':{},'evidence_check':{'content_type':'gaming'},'score':91}
        with patch.object(ranker,'load',side_effect=FileNotFoundError):
            ranker.apply(row,ranker.Story(**tags),Quality())
            self.assertTrue(row['editorial']['ranking_unavailable'])
            self.assertEqual(row['score'],91)
        invalid=review.Verdict(clip_id=1,decision='unfinished',story={'ending':'fake'},reason='Incomplete')
        self.assertIsNone(invalid.story)
        self.assertEqual(invalid.decision,'unfinished')

    def test_legacy_checkpoint_and_opt_out(self):
        old=Quality().model_dump()
        del old['story_weight']
        self.assertEqual(recorded_analysis.policy({'analysis_settings':old,'source_kind':'video'},Quality()).story_weight,0)
        job=dict(source_kind='local')
        self.assertEqual(recorded_analysis.policy(job,Quality(story_weight=3)).story_weight,3)
        self.assertEqual(recorded_analysis.policy(job,Quality()).story_weight,3)
        for long,weight in [(True,5),(False,0)]:
            results=[dict(score=88,evidence_check=dict(just_after=[12,'Next question']))]
            def ask(job,role,schema,payload,check):
                self.assertNotIn('criteria',payload)
                self.assertIn('just_after',payload['clips'][0])
                return schema(decisions=[dict(clip_id=0,decision='keep',reason='A full answer')])
            with patch.object(ix,'query',side_effect=ask):
                review.editorial_review(dict(source_kind='video',models={}),results,long,Quality(story_weight=weight))
            self.assertEqual(results[0]['score'],88)
            self.assertNotIn('ranking',results[0]['editorial'])

    def test_exact_context_supports_any_overlapping_short(self):
        rows=[dict(start=i,end=i+1,text='Line.') for i in range(0,401,3)]
        p={'start':180,'end':210}
        chosen=review.short_context(rows,p,48)
        self.assertGreater(len(chosen),48)
        self.assertEqual(chosen,rows[rows.index(chosen[0]):rows.index(chosen[-1])+1])
        self.assertLessEqual(chosen[0]['start'],110)
        self.assertGreaterEqual(chosen[-1]['end'],280)
        self.assertIsNone(review.short_context(rows,p,24))
        rows[65]['text']='क'*350
        self.assertIsNone(review.short_context(rows,p,48))

    def test_direct_reviews_skip_weak_trim(self):
        with TemporaryDirectory() as tmp:
            job=dict(id='test',source_kind='video',scratch=tmp,models={'context':8192})
            p=dict(start=90,end=108,title='Test',evidence='Dialogue',content_type='podcast',score=95)
            words=[dict(start=i,end=i+1,text='Line.') for i in range(0,220,3)]
            q=Quality()
            ix.store(job,0,0,220,words,{'visual':[]},[p],{},q)
            def ask(job,role,schema,payload,**kwargs):
                self.assertEqual(role,'Passage review')
                self.assertIn('story_guide',payload)
                self.assertIn('JSON',directors.build_prompt(role,schema,payload))
                return schema(keep=True,complete=True,coherent=True,setup=8,core=24,payoff=30,
                              context_score=90,audience_value=32,title='Routine',reason='Recap')
            with patch.object(ix,'query',side_effect=ask) as model:
                result=review.passage(job,q,review.load_chapters(job,0,1),[],p,False,True)
            self.assertEqual(model.call_count,1)
            self.assertIn('strong standalone payoff',result['reject'])

    def test_drafts_cannot_activate_and_do_not_cross_groups(self):
        def rating(k,v,group):
            detector=dict(scores={'hook':v*10})
            return dict(category='Podcast',session_id='2',source_group='2',group_id=group,
                        rating_id=k,rating=v,detector=detector,vector=preferences.vector(detector))
        rows=[rating(1,9,'A'),rating(2,2,'A'),rating(3,5,'B')]
        out=preferences.evaluate(rows)
        self.assertEqual(out['profiles'],{})
        self.assertEqual(list(out['drafts']),[preferences.scope('A','Podcast')])
        self.assertTrue(out['report'][0]['trained'])
        self.assertEqual(out['report'][0]['sources'],1)
        self.assertFalse(out['report'][0]['ranking'])
        self.assertNotIn('trained',out['report'][1])
