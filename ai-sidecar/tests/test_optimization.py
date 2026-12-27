import unittest,tempfile,json,os
from pathlib import Path
from unittest.mock import Mock,patch
from quality import Quality
from evidence_cache import evidence
import quality_store as store,feedback
class CacheChecks(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.source=self.root/'video';self.source.write_bytes(b'fixture');self.asr=Mock(return_value=[{'start':0,'end':1,'text':'Hello'}]);self.features=Mock(return_value={'audio':[{'time':0,'rms':.1}]})
 def tearDown(self):self.tmp.cleanup()
 def run_cache(self,q=None,regions=None,version='asr1'):
  return evidence(self.root/'cache',self.source,q or Quality(),regions,self.asr,self.features,version)
 def test_scoring_caption_and_boundary_changes_reuse_evidence(self):
  first=self.run_cache();changed=Quality(minimum_score=90,caption_style='pop',post_context=40,visual_change_threshold=25)
  self.assertEqual(first,self.run_cache(changed));self.assertEqual(self.asr.call_count,1);self.assertEqual(self.features.call_count,1)
 def test_feature_setting_invalidates_only_features(self):
  self.run_cache();self.run_cache(Quality(silence_db=-50));self.assertEqual(self.asr.call_count,1);self.assertEqual(self.features.call_count,2)
 def test_model_version_invalidates_only_speech(self):
  self.run_cache();self.run_cache(version='asr2');self.assertEqual(self.asr.call_count,2);self.assertEqual(self.features.call_count,1)
 def test_source_replacement_invalidates_both(self):
  self.run_cache();p=self.root/'replacement';p.write_bytes(b'changed');p.replace(self.source);self.run_cache();self.assertEqual(self.asr.call_count,2);self.assertEqual(self.features.call_count,2)
 def test_corrupt_cache_recomputed_and_failed_compute_not_saved(self):
  self.run_cache();p=next((self.root/'cache').glob('speech-*.json'));p.write_text('{')
  self.assertEqual(self.run_cache()['words'],self.asr.return_value);self.assertEqual(self.asr.call_count,2)
  self.asr.side_effect=RuntimeError('failure')
  with self.assertRaises(RuntimeError):self.run_cache(version='fail')
  self.assertFalse(list((self.root/'cache').glob('*.tmp')))
 def test_targeted_candidate_and_latest_feedback_snapshot(self):
  with patch.dict(os.environ,{'CLIPFORGE_DB':str(self.root/'db')}):
   key=store.add_candidate({'session_id':'s','start':1,'end':2},'ready for review')
   self.assertEqual(store.candidate(key),store.candidates()[0]);self.assertIsNone(store.candidate('missing'))
   with feedback.connect() as db:
    db.executemany('INSERT INTO quality_feedback(candidate_id,body,created) VALUES(?,?,?)',[(key,json.dumps({'status':'approved'}),1),(key,json.dumps({'status':'rejected'}),2)])
   self.assertEqual(feedback.latest_feedback_map()[key],feedback.latest_feedback(key));self.assertEqual(feedback.latest_feedback_map()[key]['status'],'rejected')
 def test_chat_sender_cap_resets_for_each_time_bucket(self):
  from features import chat_features
  p=self.root/'chat.jsonl';p.write_text('\n'.join(json.dumps({'time':t,'text':str(i),'author':'fixture'}) for t in (12,22) for i in range(8)))
  result=chat_features(p);self.assertEqual([r['messages'] for r in result],[5,5]);self.assertEqual([r['unique_senders'] for r in result],[1,1])
