"""Inference for PANNs CNN6, using only pinned SafeTensors and the bundled CPU runtime."""
from functools import lru_cache
import subprocess
import numpy as np
import threading

lock=threading.Lock()
# AudioSet label indices in the original 527-way training vocabulary.
GROUPS={'speech':(0,),'shout':tuple(range(8,15)),'laughter':tuple(range(16,22)),
        'gasp':(44,),'applause':(63,67),'cheering':(66,),'crowd':(69,),
        'music':(137,),'impact':(426,469)}

@lru_cache(maxsize=1)
def weights(path,mtime):
    from safetensors.torch import load_file
    return {k.removeprefix('backbone.'):w for k,w in load_file(str(path),device='cpu').items()}

def predict(samples,path):
    import torch
    import torch.nn.functional as f
    with lock,torch.inference_mode():
        if torch.get_num_threads()>2:torch.set_num_threads(2)
        w=weights(path,path.stat().st_mtime_ns)
        def bn(x,key):
            return f.batch_norm(x,w[key+'.running_mean'],w[key+'.running_var'],w[key+'.weight'],w[key+'.bias'])
        # Match the training front end (32 kHz, centered 1024 Hann, 10 ms hop).
        x=torch.stft(torch.from_numpy(samples),1024,320,window=torch.hann_window(1024),return_complex=True)
        mel=x.abs().square().transpose(1,2)@w['logmel_extractor.melW']
        x=bn((10*mel.clamp_min(1e-10).log10()).unsqueeze(1).transpose(1,3),'bn0').transpose(1,3)
        for i in range(1,5):
            key=f'conv_block{i}.'
            x=f.avg_pool2d(f.relu(bn(f.conv2d(x,w[key+'conv1.weight'],padding=2),key+'bn1')),2)
        x=x.mean(3)
        x=f.relu(f.linear(x.amax(2)+x.mean(2),w['fc1.weight'],w['fc1.bias']))
        return f.linear(x,w['fc_audioset.weight'],w['fc_audioset.bias']).sigmoid().numpy()

def classify(media,model):
    import live_capture
    pcm=subprocess.run([live_capture.FFMPEG,'-nostdin','-v','error','-i',str(media),'-vn','-ac','1',
        '-ar','32000','-f','f32le','pipe:1'],timeout=150,capture_output=True,check=True).stdout
    data=np.frombuffer(pcm,dtype='<f4')
    step=3*32000
    size=2*step
    starts=list(range(0,max(1,len(data)-step),step))
    rows=[]
    for i in range(0,len(starts),4):
        chunk=starts[i:i+4]
        batch=np.stack([np.pad(data[s:s+size],(0,max(0,s+size-len(data)))) for s in chunk])
        for s,prob in zip(chunk,predict(batch,model)):
            scores={name:round(float(max(prob[k] for k in indices)),4) for name,indices in GROUPS.items()}
            if not all(0<=v<=1 for v in scores.values()):raise ValueError('Non-finite audio prediction')
            rows.append({'time':round((s+min(s+size,len(data)))/64000,3),'scores':scores})
    return rows

def events(rows,threshold):
    ranked=[]
    for item in rows:
        for name,confidence in item['scores'].items():
            if name not in ('speech','music') and confidence>=threshold:
                ranked.append(dict(time=item['time'],event=name,confidence=confidence))
    hits=[]
    for item in sorted(ranked,key=lambda x:-x['confidence']):
        if not any(h['event']==item['event'] and abs(h['time']-item['time'])<6 for h in hits):
            hits.append(item)
    return hits[:12]
