import tempfile,unittest
from pathlib import Path
import mlx.core as mx
import mlx.nn as nn
from expert_stream import ExpertStore,StreamGLU

def fixture(root,dim=128,hidden=64,count=6,dtype=mx.float16):
    weights={}
    for name,shape in [('gate_proj',(count,hidden,dim)),('up_proj',(count,hidden,dim)),('down_proj',(count,dim,hidden))]:
        w=mx.random.normal(shape,dtype=dtype)*.05
        for suffix,value in zip(('weight','scales','biases'),mx.quantize(w,group_size=64,bits=4)):
            weights['layer.switch_mlp.'+name+'.'+suffix]=value
    mx.save_safetensors(str(Path(root)/'test.safetensors'),weights)
    return weights

class Streaming(unittest.TestCase):
    def test_bfloat16_scales_are_read_as_original_bits(self):
        with tempfile.TemporaryDirectory() as root:
            weights=fixture(root,dtype=mx.bfloat16)
            store=ExpertStore(root,2**20)
            key='layer.switch_mlp.gate_proj.scales'
            values=store.row(key,2)
            self.assertEqual(values.dtype,mx.bfloat16)
            self.assertTrue(mx.array_equal(values,weights[key][2:3]).item())
            y=StreamGLU(store,'layer.switch_mlp')(mx.ones((1,1,128),dtype=mx.bfloat16),mx.array([[[1,3]]]))
            self.assertTrue(mx.all(mx.isfinite(y)).item())

    def test_slice_routing_matches_dense_and_is_bounded(self):
        with tempfile.TemporaryDirectory() as root:
            weights=fixture(root)
            store=ExpertStore(root,2**20)
            layer=StreamGLU(store,'layer.switch_mlp')
            x=mx.random.normal((1,10,128),dtype=mx.float16)
            ids=mx.array([[[1,4],[5,1]]*5],dtype=mx.uint32)
            result=layer(x,ids)
            def dense(name,x):
                w=[weights['layer.switch_mlp.'+name+'.'+suffix] for suffix in ('weight','scales','biases')]
                return mx.gather_qmm(x,*w,rhs_indices=ids,transpose=True,group_size=64,bits=4)
            v=x[:,:,None,None,:]
            expected=dense('down_proj',nn.silu(dense('gate_proj',v))*dense('up_proj',v))
            self.assertTrue(mx.allclose(result,expected.squeeze(-2),atol=.001).item())
            self.assertEqual(store.reads,27)
            self.assertGreater(store.hits,0)
            store=ExpertStore(root,6000)
            StreamGLU(store,'layer.switch_mlp')(x,ids)
            self.assertLessEqual(store.bytes,6000)
            with self.assertRaises(ValueError):store.row('layer.switch_mlp.up_proj.weight',6)
