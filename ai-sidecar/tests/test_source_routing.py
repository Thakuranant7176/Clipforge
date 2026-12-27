"""Source-aware model routing and interruption, with isolated settings."""
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import expert_profile
import inference
import model_library as lib
import model_setup as catalog
import server

BASE='ClipForge-Qwen-v0'
GIB=2**30


class SourceRoutes(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(catalog,'cache',root/'hub'))
        self.enterContext(patch.object(server,'MODEL_ID',catalog.repo(inference.large)))
        self.enterContext(patch('model_lab.selected',return_value=BASE))
        self.hw=dict(gpu='test',gpu_budget=12*GIB,ram=16*GIB,memory={'warning':False},ssd=True)
        self.enterContext(patch.object(inference,'hardware',return_value=self.hw))
        self.measured=dict(recorded_compatible=True,compatible=False,rate=1.7)
        self.enterContext(patch.object(expert_profile,'read',return_value=self.measured))

    def test_auto_recovers_manual_modes_after_restart(self):
        config={'modes':{'Maximum Quality':dict(reason=inference.large,vision=inference.large),
                         'Balanced':dict(audio='levels',reason=inference.small)}}
        lib.save(config)
        for mode in inference.MODES:
            for source in ('local','video','live'):
                job=dict(source_kind=source,processing_mode=mode)
                spec=inference.resolve(job,inference.large,self.hw,BASE)
                self.assertEqual(spec['scan'],inference.large)
                self.assertEqual(spec['reason'],inference.large if source=='live' else catalog.expert)
                self.assertEqual(spec['ssd_experts'],source!='live')
                if mode=='Balanced':self.assertIsNone(spec['audio'])
                if mode=='Maximum Quality':self.assertEqual(spec['vision'],inference.large)
                self.assertNotIn('fallbacks',job)
        self.assertEqual(lib.config(),config)
        app=FastAPI()
        app.include_router(lib.router)
        client=TestClient(app)
        with patch.object(lib,'idle'):
            routes=client.get('/library').json()['routes']
            self.assertEqual((routes['live'],routes['recording']),(inference.large,catalog.expert))
            data=client.post('/library/routing',json={'auto_route':False}).json()
            self.assertFalse(data['auto_route'])
            self.assertFalse(lib.auto_route())
            job={'source_kind':'local','processing_mode':'Balanced'}
            self.assertEqual(inference.resolve(job,inference.large,self.hw,BASE)['reason'],inference.small)
            self.assertTrue(client.post('/library/routing',json={'auto_route':True}).json()['auto_route'])
            self.assertEqual(lib.config()['modes'],config['modes'])

    def test_pressure_low_memory_unqualified_and_adapter(self):
        def pick(hw,adapter=BASE):
            job=dict(source_kind='video')
            spec=inference.resolve(job,inference.large,hw,adapter)
            self.assertTrue(job['fallbacks'])
            return spec['reason']
        self.assertEqual(pick(self.hw,'adapter-1'),inference.large)
        self.assertEqual(pick(self.hw|dict(memory={'warning':True})),inference.large)
        self.assertEqual(pick(self.hw|dict(ram=8*GIB)),inference.small)
        self.measured.clear()
        self.assertEqual(pick(self.hw),inference.large)

    def test_missing_weights_have_explicit_fallback_and_never_use_35b_for_vision(self):
        for failed in (catalog.expert,catalog.vision):
            def ensure(name):
                if name==failed:raise OSError('unavailable')
            with patch.object(catalog,'ensure',side_effect=ensure):
                job=dict(source_kind='video',processing_mode='Maximum Quality',stop=threading.Event())
                inference.configure(job)
                self.assertEqual(job['models']['vision'],inference.large if failed==catalog.vision else catalog.vision)
                self.assertTrue(any(failed in note for note in job['fallbacks']))
                self.assertEqual(job['models']['reason'],inference.large if failed==catalog.expert else catalog.expert)
                self.assertEqual(job['models']['ssd_experts'],failed!=catalog.expert)

    def test_worker_switches_between_scan_review_and_live(self):
        local=inference.resolve({'source_kind':'local'},inference.large,self.hw,BASE)
        live=inference.resolve({'source_kind':'live'},inference.large,self.hw,BASE)
        with patch.object(inference,'switch') as switch:
            inference.stage({'models':local},'scan')
            inference.stage({'models':local},'reason')
            inference.stage({'models':live},'reason')
            self.assertEqual([call.args[0] for call in switch.call_args_list],
                             [inference.large,catalog.expert,inference.large])

    def test_paused_editorial_review_reloads_expert_after_live_and_caches_only_success(self):
        import passage_review
        import source_index as ix
        job=dict(source_kind='video',scratch=self.enterContext(tempfile.TemporaryDirectory()),stop=threading.Event())
        job['models']=inference.resolve(job,inference.large,self.hw,BASE)
        live=dict(source_kind='live')
        live['models']=inference.resolve(live,inference.large,self.hw,BASE)
        def ask(role,schema,payload):
            self.assertEqual(role,'Editorial review')
            self.assertIs(inference.current_job.get(),job)
            self.assertEqual(switch.call_args.args[0],catalog.expert)
            if call.call_count==1:
                job['pause_requested']=True
                raise InterruptedError()
            response=schema(decisions=[dict(clip_id=0,decision='keep',reason='Complete story.')])
            return response,response.model_dump_json()
        rows=[dict(score=91,evidence_check={'setup':[0,'Did you catch the train?']})]
        with patch.object(inference,'switch') as switch,patch.object(ix.directors,'ask',side_effect=ask) as call:
            inference.stage(job,'reason')
            with self.assertRaises(ix.Paused):
                passage_review.editorial_review(job,rows,False)
            self.assertTrue(job['paused_at_checkpoint'])
            self.assertFalse(list((ix.folder(job)/'calls').glob('*.json')))
            self.assertIsNone(inference.current_job.get())
            inference.stage(live,'reason')
            self.assertEqual(switch.call_args.args[0],inference.large)
            job.update(pause_requested=False,paused_at_checkpoint=False)
            job['models']=inference.resolve(job,inference.large,self.hw,BASE)
            inference.stage(job,'reason')
            for _ in range(2):passage_review.editorial_review(job,rows,False)
            self.assertEqual(call.call_count,2)
            self.assertEqual(rows[0]['editorial']['decision'],'keep')
            self.assertEqual(len(list((ix.folder(job)/'calls').glob('*.json'))),1)

    def test_pause_inside_worker_clears_callback_and_context(self):
        store=SimpleNamespace(cancel=None)
        layer=SimpleNamespace(mlp=SimpleNamespace(switch_mlp=SimpleNamespace(store=store)))
        model=SimpleNamespace(language_model=SimpleNamespace(model=SimpleNamespace(layers=[layer])))
        proc=SimpleNamespace(apply_chat_template=lambda *a,**kw:'prompt')
        job=dict(stop=threading.Event())
        def generate(*args,**kwargs):
            self.assertEqual(kwargs['prefill_step_size'],1024)
            self.assertFalse(store.cancel())
            job['pause_requested']=True
            self.assertTrue(store.cancel())
            raise InterruptedError()
        with patch.object(inference,'resident',catalog.expert),patch.object(server,'model',model), \
                patch.object(server,'processor',proc),patch.object(server,'generate',generate), \
                patch('model_lab.active',return_value=False):
            with self.assertRaises(InterruptedError),inference.watch(job):
                server.generate_reply('prompt',100)
            self.assertIsNone(inference.current_job.get())
            self.assertIsNone(store.cancel)

    def test_dense_prefill_matches_sparse_routing(self):
        import mlx.core as mx
        import expert_stream
        from test_expert_stream import fixture
        with tempfile.TemporaryDirectory() as root:
            fixture(root,dtype=mx.bfloat16)
            store=expert_stream.ExpertStore(root,2**20)
            layer=expert_stream.StreamGLU(store,'layer.switch_mlp')
            x=mx.random.normal((1,81,128),dtype=mx.bfloat16)
            ids=mx.array([[[1,4],[5,1],[3,4]]*27],dtype=mx.uint32)
            full=layer(x,ids)
            self.assertEqual(store.bytes,0)
            sparse=mx.concatenate([layer(x[:,i:i+9],ids[:,i:i+9]) for i in range(0,81,9)],axis=1)
            self.assertTrue(mx.allclose(full,sparse,atol=.001).item())
            store.cancel=lambda:True
            with self.assertRaises(InterruptedError):layer(x,ids)


if __name__=='__main__':unittest.main()
