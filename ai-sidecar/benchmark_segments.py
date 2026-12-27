"""Opt-in, local speech and feature throughput comparison on two 120s files."""
import json,threading,sys,time,tempfile,resource
from pathlib import Path
from quality import Quality
import scheduler,server,inference,model_setup,audio_events
import mlx.core as mx

def main(files):
    if len(files)!=2:raise ValueError('Supply two 120 second segments')
    model_setup.ensure(model_setup.audio)
    model_setup.ensure(model_setup.turbo)
    spec={'speech':model_setup.turbo,'audio':model_setup.audio}
    with tempfile.TemporaryDirectory() as root:
        inference.evidence(dict(models=spec,scratch=root),files[0],Quality())
    for concurrent in (False,True):
        with tempfile.TemporaryDirectory() as scratch:
            mx.reset_peak_memory()
            job=dict(models=spec,quality=Quality().model_dump(),scratch=scratch,stop=threading.Event())
            before=time.monotonic()
            ahead=scheduler.ahead(job,lambda:files[1]) if concurrent else None
            first=inference.evidence(job,files[0],Quality())
            if ahead:ahead.result()
            second=inference.evidence(job,files[1],Quality())
            if job.get('fallbacks'):raise RuntimeError(str(job['fallbacks']))
            assert all(r['cues'].get('panns') for r in (first,second))
            print(json.dumps(dict(parallel=bool(ahead),elapsed=time.monotonic()-before,
                peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/2**20,
                peak_mlx_mib=mx.get_peak_memory()/2**20)),flush=True)
if __name__=='__main__':main([Path(p) for p in sys.argv[1:]])
