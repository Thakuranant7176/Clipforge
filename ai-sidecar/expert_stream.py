"""Read routed rows of affine 4-bit MLX SwitchGLU checkpoints.
No swap file, no model conversion, no caching of customer data.
"""
from collections import OrderedDict
from pathlib import Path
import json,time,struct,math
import numpy as np
import mlx.core as mx
import mlx.nn as nn
from safetensors import safe_open

class BrainFloatRows:
    # NumPy does not know BF16 on the bundled interpreter. Map the original
    # little-endian bits and reinterpret on MLX, without widening the shard.
    def __init__(self,part,start,meta,expected):
        self.shape=tuple(expected)
        a,b=meta['data_offsets']
        if b-a!=math.prod(self.shape)*2 or start+b>part.stat().st_size or len(self.shape)!=3:
            raise ValueError('Bad expert tensor shape')
        self.data=np.memmap(part,mode='r',dtype='<u2',offset=start+a,shape=self.shape)
    def get_shape(self):return self.shape
    def __getitem__(self,key):return mx.array(np.asarray(self.data[key])).view(mx.bfloat16)

class ExpertStore:
    def __init__(self,path,budget):
        self.budget=budget
        self.bytes=0
        self.hits=self.reads=0
        self.cancel=None
        self.cache=OrderedDict()
        self.files={}
        self.index={}
        path=Path(path)
        for part in path.glob('*.safetensors'):
            reader=safe_open(part,framework='mlx')
            # safe_open validates offsets and bounds before any view is created.
            with part.open('rb') as stream:
                size=struct.unpack('<Q',stream.read(8))[0]
                if size>100_000_000:raise ValueError('Oversized safetensors header')
                meta=json.loads(stream.read(size))
            for key in reader.keys():
                if '.switch_mlp.' not in key:continue
                if key in self.index:raise ValueError('Duplicate expert weight')
                tensor=reader.get_slice(key)
                self.index[key]=(BrainFloatRows(part,8+size,meta[key],tensor.get_shape())
                                 if meta[key]['dtype']=='BF16' else tensor)
            self.files[part]=reader
        if not self.index:raise ValueError('No routed weights')

    def row(self,key,i):
        tag=(key,i)
        if tag in self.cache:
            self.hits+=1
            self.cache.move_to_end(tag)
            return self.cache[tag]
        source=self.index[key]
        if not 0<=i<source.get_shape()[0]:raise ValueError('Router index out of range')
        value=source[i:i+1]
        self.reads+=1
        if value.nbytes<=self.budget:
            while self.bytes+value.nbytes>self.budget:
                self.bytes-=self.cache.popitem(last=False)[1].nbytes
            self.cache[tag]=value
            self.bytes+=value.nbytes
        return value

class StreamGLU(nn.Module):
    def __init__(self,store,prefix,group=64):
        super().__init__()
        self.store=store
        self.prefix=prefix
        self.group=group

    def __call__(self,x,indices):
        # A long prompt touches almost every expert. Stage each layer just
        # once per prefill step, bypassing the decode LRU. For this pinned
        # 35B checkpoint all three projections for one layer total 432 MiB.
        flat=x.reshape(-1,x.shape[-1])
        routes=indices.reshape(flat.shape[0],-1)
        results=[]
        step=1024 if len(flat)>=64 else 8
        for start in range(0,len(flat),step):
            if self.store.cancel and self.store.cancel():
                raise InterruptedError('Source paused during local review.')
            selected=routes[start:start+step]
            dense=len(selected)>=64
            if dense:
                remapped=selected.astype(mx.uint32)
            else:
                ids=selected.flatten().tolist()
                distinct=list(dict.fromkeys(ids))
                pos={i:n for n,i in enumerate(distinct)}
                remapped=mx.array([pos[i] for i in ids],dtype=mx.uint32).reshape(selected.shape)
            def project(name,values):
                def gather(suffix):
                    key=self.prefix+'.'+name+'.'+suffix
                    if dense:return self.store.index[key][:]
                    return mx.concatenate([self.store.row(key,i) for i in distinct])
                return mx.gather_qmm(values,gather('weight'),gather('scales'),gather('biases'),
                    rhs_indices=remapped,transpose=True,group_size=self.group,bits=4)
            values=flat[start:start+step,None,None,:]
            gate=project('gate_proj',values)
            y=project('down_proj',nn.silu(gate)*project('up_proj',values))
            mx.eval(y)
            results.append(y)
        return mx.concatenate(results).reshape(*indices.shape,x.shape[-1])

def load(path,budget):
    from mlx_vlm import load as open_model
    config=json.loads((Path(path)/'config.json').read_text())
    q=config['quantization']
    if config['model_type']!='qwen3_5_moe' or q['bits']!=4 or q.get('mode')!='affine' or any('switch_mlp' in k for k in q):
        raise ValueError('Incompatible expert quantization')
    store=ExpertStore(path,budget)
    # Strip the lazy expert arrays before evaluating the shared attention, embedding and gate weights.
    model,processor=open_model(str(path),lazy=True)
    for n,layer in enumerate(model.language_model.model.layers):
        prefix=f'language_model.model.layers.{n}.mlp.switch_mlp'
        for proj in ('gate_proj','up_proj','down_proj'):
            for suffix in ('weight','scales','biases'):
                key=prefix+'.'+proj+'.'+suffix
                if store.index[key].get_shape()[0]!=config['text_config']['num_experts']:
                    raise ValueError('Expert dimension mismatch')
        layer.mlp.switch_mlp=StreamGLU(store,prefix,q['group_size'])
    mx.eval(model.parameters())
    return model,processor

def qualify(model,processor):
    """Require a real short generation on this device before serving any source."""
    from mlx_vlm import generate
    prompt=processor.apply_chat_template([{'role':'user','content':'List the numbers from 1 to 50 in order.'}],
        tokenize=False,add_generation_prompt=True,enable_thinking=False)
    start=time.monotonic()
    sample=generate(model,processor,prompt,max_tokens=16,verbose=False)
    elapsed=time.monotonic()-start
    rate=float(sample.generation_tps)
    if sample.generation_tokens<10 or '1' not in sample.text or rate<=0:
        raise ValueError('Invalid generation in expert benchmark')
    return dict(rate=rate,seconds=elapsed,tokens=sample.generation_tokens,
        peak=mx.get_peak_memory(),compatible=rate>=8,recorded_compatible=True)


def probe(folder,budget):
    import resource
    mx.set_cache_limit(384*1024**2)
    mx.reset_peak_memory()
    t=time.monotonic()
    model,processor=load(Path(folder),budget)
    print('Shared layers loaded',round(time.monotonic()-t,2),mx.get_active_memory(),flush=True)
    metrics=qualify(model,processor)
    store=model.language_model.model.layers[0].mlp.switch_mlp.store
    metrics.update(reads=store.reads,hits=store.hits,cache=store.bytes,rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    print(json.dumps(metrics,allow_nan=False),flush=True)

if __name__=='__main__':
    import sys
    probe(sys.argv[1],int(sys.argv[2]))
