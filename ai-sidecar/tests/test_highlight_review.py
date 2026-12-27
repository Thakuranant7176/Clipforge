import unittest
from highlight_review import Evidence,Review,verdict
class GroundingTests(unittest.TestCase):
 def setUp(self):
  self.words=[{'start':i,'end':i+.9,'text':w} for i,w in enumerate('I bet I can win oh no I lost again'.split())]
  self.review=Review(decision='keep',kind='humour',setup=Evidence(start=0,end=5,quote='I bet I can win'),payoff=Evidence(start=5,end=11,quote='oh no I lost again'),reason='Expectation followed by failure')
 def test_supported_event_passes(self):self.assertEqual(verdict(self.review,self.words,12,True)[0],'keep')
 def test_verbose_explanation_does_not_abort_otherwise_valid_review(self):
  data=self.review.model_dump();data['reason']='Supported event. '*100
  r=Review.model_validate(data)
  self.assertEqual(len(r.reason),800);self.assertEqual(verdict(r,self.words,12,True)[0],'keep')
 def test_hallucinated_payoff_rejected(self):
  r=self.review.model_copy(deep=True);r.payoff.quote='I won the tournament';self.assertEqual(verdict(r,self.words,12,True)[0],'reject')
 def test_wrong_timestamp_rejected(self):
  r=self.review.model_copy(deep=True);r.payoff.start=0;r.payoff.end=2;self.assertEqual(verdict(r,self.words,12,True)[0],'reject')
 def test_cannot_borrow_another_events_payoff(self):self.assertEqual(verdict(self.review,self.words,12,True,0,6)[0],'reject')
 def test_unfinished_event_deferred_only_before_end(self):
  r=self.review.model_copy(update={'decision':'defer','payoff':None});self.assertEqual(verdict(r,self.words,12,False)[0],'defer');self.assertEqual(verdict(r,self.words,12,True)[0],'reject')
 def test_routine_and_promotional_content_rejected(self):
  for kind in ('promotion','routine','unclear'):self.assertEqual(verdict(self.review.model_copy(update={'kind':kind}),self.words,12,True)[0],'reject')
