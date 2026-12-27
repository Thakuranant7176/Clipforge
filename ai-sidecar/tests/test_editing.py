import unittest,tempfile,os,threading,time
from pathlib import Path
from unittest.mock import patch
from editing import *
import quality_store as store
import job_queue as queue
class EditingChecks(unittest.TestCase):
 def test_climax_and_reaction_protected(self):
  record={'available_start':0,'available_end':100,'source_origin':0,'director':{'climax':50,'payoff_end':60,'reaction_end':70}}
  with self.assertRaises(ValueError):validate_plan(EditDecision(cuts=[Span(start=65,end=75)]),10,90,record)
  kept=validate_plan(EditDecision(cuts=[Span(start=15,end=20)]),10,90,record)
  self.assertEqual(kept,[(10,15),(20,90)])
 def test_caption_remap_after_jump_cut(self):
  result=remap_words([{'start':12,'end':13,'text':'before'},{'start':16,'end':17,'text':'removed'},{'start':25,'end':26,'text':'after'}],100,[(110,115),(120,130)])
  self.assertEqual([w['text'] for w in result],['before','after']);self.assertEqual(result[1]['start'],10)
 def test_schema_rejects_commands_invalid_crop_and_nan(self):
  for raw in ({'facecam':{'x':.8,'width':.5}},{'bitrate_mbps':float('nan')},{'layout':'split'},{'captions':{'font':'Arial;rm -rf'}},{'command':'anything'}):
   with self.assertRaises(ValueError):EditDecision.model_validate(raw)
 def test_subtitle_text_does_not_execute_ass_tags(self):
  text=subtitle_text([{'start':0,'end':1,'text':r'{\pos(0,0)}hello'}],Captions(style='clean'),1080,1920)
  self.assertNotIn(r'{\pos(0,0)}',text);self.assertIn('hello',text)
 def test_presets_all_valid(self):
  for p in presets().values():EditDecision.model_validate(p)
class QueueChecks(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'CLIPFORGE_DB':self.tmp.name+'/db'});self.env.start();queue.handlers['test']=lambda p,c,u:{'value':p['value']}
 def tearDown(self):queue.stop();self.env.stop();self.tmp.cleanup()
 def test_duplicate_and_restart_recovery(self):
  a=queue.enqueue('test',{'value':1});b=queue.enqueue('test',{'value':1});self.assertEqual(a['id'],b['id'])
  queue.update(a['id'],state='running');queue.start();self.assertEqual(queue.jobs()[0]['state'],'interrupted')
  queue.retry(a['id'])
  for _ in range(100):
   if queue.jobs()[0]['state']=='complete':break
   time.sleep(.01)
  self.assertEqual(queue.jobs()[0]['result'],{'value':1})
 def test_queued_cancellation(self):
  a=queue.enqueue('test',{'value':1});queue.cancel(a['id']);self.assertEqual(queue.jobs()[0]['state'],'cancelled')
 def test_quitting_during_render_preserves_retryable_job(self):
  started=threading.Event()
  def render(payload,cancel,progress):
   started.set()
   cancel.wait(2)
   raise ValueError('Render interrupted')
  with patch.dict(queue.handlers,render=render):
   queue.enqueue('render',{'candidate_id':'fixture'})
   queue.start()
   self.assertTrue(started.wait(2))
   queue.stop()
  self.assertEqual(queue.jobs()[0]['state'],'interrupted')
 def test_pending_live_export_goes_before_pending_recording(self):
  import pipeline,smart_capture
  finished=threading.Event()
  order=[]
  def render(payload,cancel,progress):
   order.append(payload['record']['session_id'])
   if len(order)==2:finished.set()
  with patch.dict(queue.handlers,render=render), patch.dict(smart_capture.jobs,clear=True),patch('editing.default_edit',return_value=EditDecision()):
   for kind in ('video','live'):
    smart_capture.jobs[kind]={'source_kind':kind}
    key=store.add_candidate(dict(start=1,end=30,transcript=[],session_id=kind),'validated')
    pipeline.submit(key,'fixture')
   queue.start()
   self.assertTrue(finished.wait(2))
   queue.stop()
  self.assertEqual(order,['live','video'])

class DownloadQualityChecks(unittest.TestCase):
 def test_normalized_download_keeps_pixels_without_second_encode(self):
  from smart_capture import normalized_download
  streams=[{'codec_type':'video','codec_name':'h264','avg_frame_rate':'30/1','start_time':'0'}, {'codec_type':'audio','codec_name':'aac','sample_rate':'48000','start_time':'0.02'}]
  self.assertTrue(normalized_download(240.02,streams,240))
  for change in ({'avg_frame_rate':'60/1'},{'start_time':'1.5'},{'codec_name':'vp9'},{'avg_frame_rate':'0/0'}):
   self.assertFalse(normalized_download(240,[streams[0]|change,streams[1]],240))
  self.assertFalse(normalized_download(242,streams,240))
 def test_soft_panels_limit_enlargement_with_emphasis(self):
  from render_engine import filter_graph
  e=EditDecision(layout='split',facecam=Crop(x=0,y=0,width=.1,height=.1),zooms=[Zoom(start=1,end=3,factor=1.25)])
  graph=filter_graph(e,[(0,5)],0,1080,1920,True,[])
  self.assertIn('iw*1.6',graph);self.assertIn('boxblur',graph);self.assertNotIn('pad=',graph)
