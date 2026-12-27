"""One speculative window shared by all sources. MLX stays on its serial worker."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, subprocess, threading, re, shutil

pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='clipforge-lookahead')
slot=threading.BoundedSemaphore(1)

def capacity(folder):
    from system_api import memory
    m=memory()
    cpu=os.cpu_count() or 1
    if cpu<4 or os.getloadavg()[0]>cpu*1.5 or m.get('warning') or shutil.disk_usage(folder).free<5*1024**3:return False
    if m.get('reclaimable_estimate_bytes',0)<2*1024**3:return False
    try:
        import mlx.core as mx
        budget=mx.device_info().get('max_recommended_working_set_size',0)
        if not budget or mx.get_active_memory()>budget*.84:return False
        report=subprocess.check_output(['/usr/bin/pmset','-g','therm'],timeout=2,text=True)
        if any(int(x)<90 for x in re.findall(r'CPU_(?:Speed_Limit|Scheduler_Limit)\s*=\s*(\d+)',report)):return False
    except (AttributeError,ImportError,OSError,subprocess.SubprocessError):return False
    return True

def prepare(job,path):
    from quality import Quality
    import inference
    # Prefetch CPU features while the MLX worker owns the current segment.
    if not job['stop'].is_set():
        inference.evidence(job,path,Quality.model_validate(job['quality']),ahead=True)
    return path

def ahead(job,load):
    if job['stop'].is_set() or not capacity(job['scratch']) or not slot.acquire(False):return None
    job['parallel']=True
    def run():
        try:return prepare(job,load())
        finally:slot.release()
    return pool.submit(run)

def recorded(job,duration,offset,step,download,analyze,checkpoint,guard):
    pending=None
    # AAC padding and container rounding may add less than a frame at the end.
    # Let the last real segment own that tail, including on checkpoint recovery.
    def final_segment(start):
        return duration-(start+step)<=.10
    def fetch(index):
        start=offset+index*step
        part=download(dict(job,next_index=index),start,duration if final_segment(start) else start+step)
        for stale in Path(job['scratch']).glob('download.*'):
            if stale.is_file():stale.unlink()
        return part
    try:
        while offset+job['next_index']*step<duration and not job['stop'].is_set():
            if job.get('batch_id'):
                from overnight import checkpoint_pause
                if checkpoint_pause(job):
                    job['paused_at_checkpoint']=True
                    break
            index=job['next_index']
            start=offset+index*step
            if index and duration-start<=.10:
                if job.get('carry_duration') and not job.get('finalized_tail'):
                    with guard:analyze(job,None,job['carry_start'],final=True)
                    checkpoint(job)
                break
            job['phase']='Preparing segment '+str(index+1)
            part=pending.result() if pending else fetch(index)
            pending=None
            if job['stop'].is_set():break
            last=final_segment(start)
            if not last:
                pending=ahead(job,lambda i=index+1:fetch(i))
            job['phase']='Waiting for analysis'
            with guard:
                if job.get('pause_requested'):
                    job['paused_at_checkpoint']=True
                    break
                analyze(job,part,start,final=last)
            checkpoint(job)
            if last:break
    finally:
        if pending:
            try:pending.result()
            except Exception:
                import logging
                logging.getLogger('clipforge').warning('Lookahead stopped. Retained the next input for retry.')

