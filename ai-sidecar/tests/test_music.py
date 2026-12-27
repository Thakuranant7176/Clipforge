import csv,json,os,tempfile,time,threading,unittest,subprocess,wave
from pathlib import Path
from unittest.mock import patch
import numpy as np
import editing,music_api as api,music_library as lib,music_match as match,music_mix,render_engine
import live_capture as live
import test_export05

def clicks(file):
    a=np.zeros(48000,dtype='<i2')
    a.reshape(-1,4000)[:,800:900]=np.random.default_rng(1).integers(-15000,15000,100)
    with wave.open(str(file),'wb') as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(8000);out.writeframes(a.tobytes())

class Music(unittest.TestCase):
    def setUp(self):
        test_export05.OriginalExports.setUp(self)
        self.file=self.root/'clicks.wav'
        clicks(self.file)
        self.item=lib.Import(path=str(self.file),rights='owned',confirmed=True,title='Test clicks',genre='test',mood='playful',credit='Test credit')
        self.id=lib.register(self.item)
        api.save(lib.Options(enabled=True,learning=True))
        self.edit=editing.EditDecision()
        self.r=dict(source_origin=17,content_type='standup',director={'climax':6},title='A joke')
    def test_library(self):
        self.assertEqual(len(lib.catalog()),120)
        with patch.object(lib,'analyze',side_effect=AssertionError):self.assertEqual(lib.register(self.item),self.id)
        t=api.settings()['library'][0]
        self.assertEqual(t['features']['tempo'],120)
        self.assertEqual(lib.resolve(t),self.file.resolve())
        self.file.write_bytes(b'bad')
        with self.assertRaises(ValueError):lib.resolve(t)
        api.allow(api.Allowed(id=self.id,allowed=False))
        self.assertEqual(match.recommend(self.r,self.edit,[(18,25)],[])['selected'],None)
    def test_cues(self):
        mix,extra=music_mix.plan(self.r,self.edit,[(18,20),(22,28)],[])
        self.assertTrue(extra)
        self.assertEqual(mix['scene']['cue'],3)
        self.assertIn('sidechaincompress',music_mix.graph(mix,self.edit,True))
        self.assertAlmostEqual(mix['trim'],.1)
        self.r['features']={'panns':[dict(time=5,scores=dict(music=.8))]}
        self.assertIsNone(match.recommend(self.r,self.edit,[(18,25)],[])['selected'])
        self.edit.music.mode='manual';self.edit.music.track=self.id
        self.assertIsNotNone(match.recommend(self.r,self.edit,[(18,25)],[])['selected'])
        self.assertIsNone(match.recommend(dict(self.r,title='deadpan sarcasm'),editing.EditDecision(),[(18,22)],[])['selected'])
    def test_render_feedback(self):
        test_export05.OriginalExports.make(self,True)
        self.record.update(title='Funny reaction',director={'climax':2,'payoff_end':2.5},content_type='gaming')
        edit=editing.default_edit(self.record)
        draft=api.Submission(start=1.25,end=4.75,edit=edit)
        payload=dict(record=self.record,candidate_id=self.key,asset=str(self.asset),automatic=True,start=1.25,end=4.75,edit=edit.model_dump())
        def run(preview=False):
            return render_engine.render(dict(payload,preview=preview),threading.Event(),lambda _:None)
        preview=run(True)
        final=run()
        p=Path(final['path'])
        self.assertEqual(final['music'],'Test clicks')
        self.assertEqual(preview['music'],final['music'])
        self.assertIn('Test credit',p.with_suffix('.posting.json').read_text())
        self.assertEqual(p.with_suffix('.social.txt').read_text().count('Test credit'),3)
        decision=json.loads(p.with_suffix('.edit.json').read_text())
        self.assertEqual(decision['music_mix']['scene']['cue'],1.75)
        self.assertTrue(decision['music_mix']['beat_aligned'])
        api.feedback(self.key,api.Feedback(draft=draft,action='approve'))
        self.assertEqual(api.settings()['feedback'],1)
        with self.assertLogs('clipforge-music'),patch.object(lib,'resolve',return_value=self.root/'absent.wav'):
            fallback=run()
        self.assertIn('unavailable',fallback['music'])
        self.assertTrue(p.exists())
        with patch.object(music_mix,'graph',return_value='[1:a]unknown_audio_effect[mixed]'):
            broken=run()
        self.assertIn('Music encode failed',broken['music'])
        self.assertTrue(p.exists())
    def test_retrain(self):
        with lib.connect() as db:
            for i in range(25):
                for j in [0,1]:
                    d=dict(rating=j,baseline=.5,vector=[1,j])
                    db.execute('INSERT INTO music_feedback VALUES(NULL,?,?,?,?,?,?,?)',('group',str(i),str(i),str(j),'approve',json.dumps(d),time.time()))
            result=match.train(db,'group')
            print('Synthetic ranker check',result)
            self.assertIn('Applied locally',result)
            self.assertIsNone(lib.read(db,'rank:other'))
            self.assertIn('No change',match.train(db,'group'))
        self.assertEqual(api.reset()['models'],0)

    def test_duck_loop_and_gap(self):
        # Noise bed, with a non-musical 440 Hz test signal as the sidechain.
        # Compare out-of-band power before, during, and after the signal.
        bed=self.root/'noise.wav'
        with wave.open(str(bed),'wb') as out:
            out.setnchannels(1);out.setsampwidth(2);out.setframerate(8000)
            out.writeframes(np.random.default_rng(2).integers(-4000,4000,8_000*5,dtype=np.int16).tobytes())
        key=lib.register(self.item.model_copy(update={'path':str(bed)}))
        self.edit.music.mode='manual';self.edit.music.track=key
        self.r['director']['climax']=7
        mix,extra=music_mix.plan(self.r,self.edit,[(17,26)],[])
        graph='[0:a]aformat=channel_layouts=stereo[aout];'+music_mix.graph(mix,self.edit,True)
        signal="aevalsrc='if(between(t,2,4),0.6*sin(2*PI*440*t),0)':s=48000:d=9"
        data=subprocess.check_output([live.FFMPEG,'-v','error','-f','lavfi','-i',signal,*extra,
            '-filter_complex',graph,'-map','[mixed]','-ac','2','-f','f32le','pipe:1'],timeout=12)
        a=np.frombuffer(data,dtype='<f4').reshape(-1,2)[:,0]
        def power(t):
            block=a[int(t*48000):int(t*48000)+9600]
            return float(np.linalg.norm(np.fft.rfft(block*np.hanning(len(block)))[220:650]))
        self.assertLessEqual(np.abs(a).max(),.85)
        self.assertAlmostEqual(len(a)/48000,9,places=2)
        self.assertLess(power(3),power(1)*.5)
        self.assertLess(power(6.7),power(1)*.05)
        self.assertGreater(power(7.5),power(1)*.7)
        print('Ducking ratio',round(power(3)/power(1),3),'gap',round(power(6.7)/power(1),4),'post-loop',round(power(7.5)/power(1),3),'sample peak',float(np.max(np.abs(a))))

    def test_reference_data(self):
        with (lib.ROOT/'music-research.csv').open() as f:rows=list(csv.DictReader(f))
        self.assertGreaterEqual(len(set(r['url'] for r in rows)),300)
        self.assertTrue(all(r['confidence'] and not r['bpm'] for r in rows))
        for t in lib.catalog().values():
            self.assertIn('CC BY 4.0',t['credit'])
            self.assertTrue(t['download'].startswith('https://incompetech.com/'))
            self.assertIn(t['mood'],lib.MOODS)
            self.assertGreater(int(t['bpm']),0)

    def test_automatic_queue(self):
        import job_queue,pipeline,quality_store,quality_api
        test_export05.OriginalExports.make(self,True)
        self.record.update(session_id='music-queue',title='Funny reaction',start=1.35,content_type='gaming',director={'climax':2,'payoff_end':2.5})
        self.key=quality_store.add_candidate(self.record,'validated',str(self.asset))
        with patch.dict(job_queue.handlers,{'render':render_engine.render}):
            pipeline.submit(self.key,self.asset)
            job_queue.start()
            try:
                for _ in range(180):
                    job=job_queue.jobs()[0]
                    if job['state'] not in ('queued','running'):break
                    time.sleep(.1)
            finally:job_queue.stop()
            job=job_queue.jobs()[0]
            self.assertEqual(job['state'],'complete',job['error'])
            self.assertEqual(job['result']['music'],'Test clicks')
            output=Path(quality_store.candidate(self.key)['output'])
            self.assertTrue(output.is_file())
            self.assertTrue(next(r for r in quality_api.gallery() if r['id']==self.key)['output_exists'])
            pipeline.submit(self.key,self.asset)
            self.assertEqual(len(job_queue.jobs()),1)
