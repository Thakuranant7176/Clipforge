"""Regression for long 35B editorial explanations at retained checkpoints."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pydantic import ValidationError

import directors
import passage_review as review
from quality import Boundary, Edit
import source_index as ix

class Explanations(unittest.TestCase):
    def setUp(self):
        self.reason='The setup and the final reaction belong to one exchange. '*40
        self.data=dict(keep=True,complete=True,coherent=True,setup=0,core=1,payoff=2,
                       context_score=91,audience_value=95,title='What changed?',reason=self.reason)
        self.job=dict(source_kind='video',models={'reason':'reviewer'},
                      scratch=self.enterContext(tempfile.TemporaryDirectory()))
        self.lines=dict(lines=[[i,i*5,i*5+4,'example'] for i in range(3)])
        self.enterContext(patch.object(ix,'versions',return_value={}))
    def test_long_passage_and_trim_accept_one_valid_reply_and_cache_raw(self):
        import server
        with patch.object(server,'start_qwen'),patch.object(server,'model_future',None),patch.object(
                server,'generate_reply') as model:
            model.return_value.text=json.dumps(self.data)
            for payload in (self.lines,dict(self.lines,revision='Keep the same core and payoff.')):
                for _ in range(2):
                    answer=review.review_lines(self.job,'Passage review',payload)
                    self.assertEqual(answer.model_dump(exclude={'reason'}),{k:v for k,v in self.data.items() if k!='reason'})
                    self.assertLessEqual(len(answer.reason),500)
                    self.assertTrue(answer.reason.endswith('…'))
            self.assertEqual(model.call_count,2)
        files=list((ix.folder(self.job)/'calls').glob('*.json'))
        self.assertEqual(len(files),2)
        for path in files:
            self.assertEqual(json.loads(json.loads(path.read_text())['raw'])['reason'],self.reason)
    def test_rejection_and_other_explanations(self):
        self.assertFalse(review.Review(**dict(self.data,keep=False)).keep)
        decision=review.EditorialReview(decisions=[dict(clip_id=0,decision='routine',reason=self.reason)])
        self.assertEqual(decision.decisions[0].decision,'routine')
        self.assertLessEqual(len(decision.decisions[0].reason),300)
        self.assertLessEqual(len(Edit(caption_style='highlight',reason=self.reason).reason),600)
        boundary=Boundary(start=0,end=40,climax=20,payoff_end=39,complete=True,context_score=95,reason=self.reason)
        self.assertEqual(boundary.payoff_end,39)
        self.assertLessEqual(len(boundary.reason),1200)
    def test_invalid_fields_still_fail(self):
        for bad in (dict(reason=None),dict(reason='  '),dict(reason=['text']),dict(context_score=123),
                    dict(setup=-1),dict(core=0.2),dict(title='x'*181),dict(extra=True)):
            with self.assertRaises(ValidationError):review.Review(**dict(self.data,**bad))
        invalid=review.Review(**dict(self.data,payoff=9))
        with patch.object(directors,'ask',return_value=(invalid,'invalid')):
            with self.assertRaises(review.BadLineReference):
                review.review_lines(self.job,'Passage review',self.lines)
        self.assertFalse(list((ix.folder(self.job)/'calls').glob('*.json')))
