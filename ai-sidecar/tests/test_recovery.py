import unittest,tempfile,threading,time
from pathlib import Path
from recovery import supervise
class Clock:
 def __init__(self):self.now=0
 def __call__(self):return self.now
 def wait(self,n):self.now+=n;time.sleep(.0001);return False
class SupervisorChecks(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.clock=Clock();self.s={'id':'test','folder':self.tmp.name,'stop':threading.Event(),'state':'starting'}
 def tearDown(self):self.tmp.cleanup()
 def run_capture(self,rec):supervise(self.s,rec,clock=self.clock,wait=self.clock.wait)
 def test_queue_watches_for_eight_minutes_and_restores_after_seven(self):
  for recover in (False,True):
   self.clock=Clock()
   self.s.update(batch_id='queued',stop=threading.Event())
   calls=[]
   def outage(a):
    calls.append(self.clock())
    a['failure_kind']='ended' if recover and self.clock()>=420 else 'transient'
   self.run_capture(outage)
   self.assertEqual(self.s['connection']['status'],'Stream ended' if recover else 'Recovery failed')
   self.assertTrue(all(b-a>=30 for a,b in zip(calls,calls[1:])))
   self.assertGreaterEqual(calls[-1],420)
   self.assertLessEqual(self.clock(),480.5)
 def test_outage_five_retries_and_no_parallel_sessions(self):
  calls=[];active=[]
  def fail(a):
   self.assertFalse(active);active.append(1);calls.append(self.clock());a['failure_kind']='transient';active.pop()
  self.run_capture(fail);self.assertEqual(len(calls),6);self.assertTrue(all(b-a>=30 for a,b in zip(calls,calls[1:])));self.assertEqual(self.s['state'],'disconnected');self.assertLess(self.clock(),301)
 def test_multiple_retries_restore_preserve_queue_and_gap(self):
  calls=[];old=str(Path(self.tmp.name)/'old.mp4');self.s['segments']=[[old,0,20,0]];self.s['processed_count']=1
  def rec(a):
   calls.append(1)
   if len(calls)<3:a['failure_kind']='transient';return
   folder=Path(self.tmp.name)/'generation-2';folder.mkdir();a['folder']=str(folder);(folder/'segments.csv').write_text('part-0.mp4,0,10\n');a['failure_kind']='ended'
  self.run_capture(rec);self.assertEqual(len(calls),3);self.assertEqual(self.s['segments'][0][0],old);self.assertEqual(len(self.s['segments']),2);self.assertGreater(self.s['segments'][1][1],20);self.assertEqual(len(self.s['gaps']),1);self.assertEqual(self.s['connection']['status'],'Stream ended')
 def test_ended_and_permanent_no_retry(self):
  for kind in ('ended','permanent'):
   calls=[]
   def rec(a):calls.append(1);a['failure_kind']=kind
   self.run_capture(rec);self.assertEqual(len(calls),1)
 def test_manual_cancellation_during_wait(self):
  calls=[]
  def fail(a):calls.append(1)
  def wait(n):self.clock.now+=n;self.s['stop'].set();return True
  supervise(self.s,fail,clock=self.clock,wait=wait);self.assertEqual(len(calls),1);self.assertEqual(self.s['state'],'stopped')
 def test_deadline_bounds_attempt(self):
  self.s['recovery']={'attempts':10,'interval':120,'deadline':300};calls=[]
  def rec(a):calls.append((self.clock(),a['resolve_timeout']));a['failure_kind']='transient'
  self.run_capture(rec);self.assertEqual(len(calls),3);self.assertLessEqual(self.clock(),300.5)
 def test_independent_outages(self):
  other={'id':'other','folder':self.tmp.name,'stop':threading.Event(),'recovery':{'enabled':False}}
  supervise(other,lambda a:None,clock=self.clock,wait=self.clock.wait);self.assertFalse(self.s['stop'].is_set());self.assertEqual(self.s['state'],'starting')
 def test_partial_csv_is_not_queued(self):
  from recovery import closed_rows
  p=Path(self.tmp.name)/'segments.csv';p.write_text('part-0.mp4,0,10\npart-1.mp4,10,')
  self.assertEqual(len(closed_rows(p)),1)
 def test_queue_bound_preserves_closed_files(self):
  self.s['maximum_pending_windows']=1
  def rec(a):
   p=Path(self.tmp.name)/'bounded';p.mkdir();a['folder']=str(p);(p/'part-0.mp4').write_bytes(b'video');(p/'segments.csv').write_text('part-0.mp4,0,10\n');a['stop'].wait(2)
  self.run_capture(rec);self.assertEqual(self.s['state'],'disconnected');self.assertEqual(len(self.s['segments']),1);self.assertTrue(Path(self.s['segments'][0][0]).is_file())
 def test_hanging_reconnect_deadline(self):
  calls=[]
  def rec(a):
   calls.append(self.clock())
   if len(calls)>1:a['stop'].wait(2)
  self.run_capture(rec);self.assertEqual(len(calls),2);self.assertEqual(self.s['state'],'disconnected');self.assertLessEqual(self.clock(),300.5)
 def test_stable_capture_resets_retry_budget(self):
  calls=[]
  self.s['recovery']={'attempts':1}
  def rec(a):
   calls.append(self.clock())
   if len(calls)==2:
    p=Path(self.tmp.name)/'stable';p.mkdir();a['folder']=str(p);(p/'part-0.mp4').write_bytes(b'x'*70000);a['state']='recording';until=self.clock()+32
    while self.clock()<until:time.sleep(.0001)
   if len(calls)==3:a['failure_kind']='ended'
  self.run_capture(rec);self.assertEqual(len(calls),3);self.assertEqual(self.s['connection']['status'],'Stream ended')
