import json,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
import features,model_lab,system_api,quality_store as store
from quality import Quality
from training_worker import metrics

class Production(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'CLIPFORGE_DB':self.tmp.name+'/db.sqlite','CLIPFORGE_MODEL_LAB':self.tmp.name+'/lab','CLIPFORGE_MAINTENANCE':self.tmp.name+'/maintenance'});self.env.start()
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def test_chat_delay_spam_and_no_identity_retention(self):
  p=Path(self.tmp.name)/'chat.jsonl';rows=[{'time':12,'author':'person','text':'LOL'}]*100+[{'time':12,'author':'other','text':'wow'}]
  p.write_text('\n'.join(json.dumps(r) for r in rows));result=features.chat_features(p,offset=0,delay=3)
  self.assertEqual(result,[{'time':0,'messages':2,'reaction_messages':2,'unique_senders':2}]);self.assertNotIn('person',json.dumps(result))
 def test_gate_requires_observed_evidence(self):
  q=Quality();self.assertFalse(q.stage_one_gate);self.assertFalse(features.shortlist_evidence([],{},q)['promising'])
  self.assertTrue(features.shortlist_evidence([{'text':'wow'}],{},q)['promising'])
  self.assertFalse(features.shortlist_evidence([],{'audio':[{'above_baseline_db':20,'silent':True}]},q)['promising'])
 def test_no_training_without_real_rights_and_heldout_data(self):
  overview=model_lab.overview();self.assertEqual(overview['active'],'ClipForge-Qwen-v0');self.assertFalse(overview['compatibility']['verified']);self.assertTrue(overview['readiness']['highlight_detection']['blockers'])
  with patch.object(model_lab,'idle'):
   with self.assertRaises(HTTPException):model_lab.train(model_lab.TrainConfig())
 def test_evaluation_metrics_and_missing_human_labels(self):
  m=metrics([({'highlight':True},{'highlight':True}),({'highlight':False},{'highlight':True}),({'highlight':True},{'highlight':False})]);self.assertEqual(m['precision'],.5);self.assertEqual(m['recall'],.5);self.assertEqual(m['f1'],.5);self.assertIsNone(m['clip_acceptance'])
  b=metrics([({'start':10,'end':20},{'start':12,'end':18})]);self.assertEqual(b['temporal_iou'],.6);self.assertEqual(b['start_error_seconds'],2)
  self.assertEqual(metrics([({'start':1,'end':2},{'start':3,'end':2})])['structured_validity'],0)
 def test_backup_restore_preserves_media_and_safety_backup(self):
  store.save_settings('global',Quality(minimum_score=81).model_dump());backup=system_api.backup();store.save_settings('global',Quality(minimum_score=62).model_dump());media=Path(self.tmp.name)/'original.mp4';media.write_bytes(b'preserve')
  with patch.object(system_api,'idle'):
   with self.assertRaises(HTTPException):system_api.restore(system_api.Restore(path=backup['path']))
   result=system_api.restore(system_api.Restore(path=backup['path'],confirmation='RESTORE'))
  self.assertTrue(Path(result['safety_backup']).is_file());system_api.restore_on_start();self.assertEqual(store.settings().minimum_score,81);self.assertEqual(media.read_bytes(),b'preserve')
 def test_cleanup_protects_originals_and_requires_preview_confirmation(self):
  folder=Path(self.tmp.name)/'review';folder.mkdir();asset=folder/'window.mp4';asset.write_bytes(b'original');preview=folder/'previews';preview.mkdir();temp=preview/'preview.mp4';temp.write_bytes(b'temp');os.utime(temp,(1,1));store.add_candidate({'session_id':'s','start':1,'end':2},'approved',str(asset))
  with patch.object(system_api,'idle'):
   plan=system_api.cleanup_preview(system_api.Retention(days=1));self.assertEqual(len(plan['files']),1)
   self.assertEqual(system_api.cleanup(system_api.Cleanup(token=plan['token'],confirmation='DELETE PREVIEWS'))['removed'],1)
  self.assertTrue(asset.exists());self.assertFalse(temp.exists())
 def test_restore_refuses_external_file(self):
  with patch.object(system_api,'idle'):
   with self.assertRaises(HTTPException):system_api.restore(system_api.Restore(path=self.tmp.name+'/db.sqlite',confirmation='RESTORE'))
 def test_legacy_checkpoint_null_gaps(self):
  from quality import Boundary,validate_boundary
  b=Boundary(start=0,end=20,climax=10,payoff_end=18,reaction_end=19,complete=True,context_score=90,reason='Complete event')
  self.assertIsInstance(validate_boundary(b,60,Quality(),None,0),tuple)
 def test_model_not_approved_without_evaluation(self):
  model_lab.put({'id':'experiment','status':'complete','adapter':'unused','approved':False})
  with self.assertRaises(HTTPException):model_lab.approve(model_lab.Selection(model_id='experiment'))
  with patch.object(model_lab,'idle'):
   with self.assertRaises(HTTPException):model_lab.deploy(model_lab.Selection(model_id='experiment'))
 def test_memory_and_disk_resource_failure_protect_sources(self):
  import render_engine,threading
  from editing import EditDecision
  from collections import namedtuple
  source=Path(self.tmp.name)/'media';source.write_bytes(b'original')
  payload={'asset':str(source),'start':0,'end':20,'candidate_id':'test','record':{'available_start':0,'available_end':30,'source_origin':0,'transcript':[]},'edit':EditDecision(output_folder=self.tmp.name).model_dump()}
  streams=[{'codec_type':'video','width':1920,'height':1080}]
  Usage=namedtuple('Usage','total used free')
  with patch('smart_capture.media_info',return_value=(30,streams)),patch('render_engine.shutil.disk_usage',return_value=Usage(100,99,1)):
   with self.assertRaisesRegex(ValueError,'1 GB'):render_engine.render(payload,threading.Event(),lambda x:None)
  self.assertEqual(source.read_bytes(),b'original')
 def test_high_memory_pressure_blocks_model_work(self):
  with patch.object(model_lab,'active',return_value=False),patch('smart_capture.jobs',{}),patch('live_capture._sessions',{}),patch('system_api.memory',return_value={'warning':True}):
   with self.assertRaisesRegex(HTTPException,'Memory pressure'):model_lab.idle()
 def test_missing_dependency_health_is_explicit(self):
  import importlib.metadata
  self.assertTrue(callable(system_api.memory))
  # The inventory must report a missing dependency instead of crashing the dashboard.
  import sys,types
  with patch.dict(sys.modules,{'server':types.SimpleNamespace(health=lambda:{'status':'fixture'})}),patch('importlib.metadata.version',side_effect=importlib.metadata.PackageNotFoundError('fixture')):
   h=system_api.health();self.assertEqual(h['dependencies']['mlx'],'Missing')
