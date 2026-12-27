"""Qualify only pinned checkpoints, in a separate, time and memory bounded process."""
import hashlib,json,os,subprocess,sys,time
from importlib.metadata import version
from pathlib import Path
import model_setup as models

GiB=1024**3

def budget(hw):
    return min(6*GiB,max(512*1024**2,(hw['gpu_budget']-6*GiB)//4))

def fingerprint(hw):
    key=[models.manifest[models.expert]['revision'],version('mlx-vlm'),version('mlx'),hw['gpu'],hw['ram'],budget(hw),
        hashlib.sha256(Path(__file__).with_name('expert_stream.py').read_bytes()).hexdigest()]
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()

def filename(hw):
    return models.cache.parent/('expert-profile-'+fingerprint(hw)[:20]+'.json')

def read(hw):
    if not hw.get('ssd') or hw['ram']<15*GiB or hw['gpu_budget']<9*GiB:return {}
    try:
        result=json.loads(filename(hw).read_text())
        if result.get('fingerprint')!=fingerprint(hw):return {}
        if (result.get('recorded_compatible') or result.get('compatible')) and any(models.missing(models.expert)):return {}
        return result
    except (ValueError,OSError,TypeError,AttributeError):return {}

def sample(hw):
    from system_api import memory
    if not hw.get('ssd') or hw['ram']<15*GiB or hw['gpu_budget']<9*GiB:
        return {'compatible':False,'error':'Insufficient local memory or no verified SSD.'}
    if hw['memory'].get('warning'):raise RuntimeError('Wait for more memory before checking offload.')
    path=models.ensure(models.expert)
    exe=Path(__file__).with_name('expert_stream.py')
    limit=min(hw['gpu_budget']*.75,hw['ram']*.55)
    proc=subprocess.Popen([sys.executable,'-u',str(exe),str(path),str(budget(hw))],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=dict(os.environ,HF_HUB_OFFLINE='1'))
    reason=None
    end=time.monotonic()+100
    try:
        while proc.poll() is None:
            if time.monotonic()>end:
                reason='The local generation check exceeded 100 seconds.'
                break
            try:
                rss=int(subprocess.check_output(['/bin/ps','-o','rss=','-p',str(proc.pid)],timeout=2)) * 1024
                if rss>limit or memory().get('reclaimable_estimate_bytes',GiB)<512*1024**2:
                    reason='The local memory reserve was reached.'
                    break
            except (ValueError,subprocess.SubprocessError):pass
            time.sleep(.3)
    finally:
        if proc.poll() is None:proc.kill()
        stdout,_=proc.communicate()
    if os.getenv('CLIPFORGE_PROFILE_DEBUG'):print(stdout[-1700:])
    try:
        if reason or proc.returncode:raise ValueError()
        result=json.loads(stdout.splitlines()[-1])
        # Remove the speed gate only for offline review. Retain generation,
        # memory, SSD and timeout checks, including for very slow machines.
        result['recorded_compatible']=bool(result.get('recorded_compatible') and result['tokens']>=10
            and 0<result['peak']<limit and 0<result['rss']<limit and result['rate']>0)
        result['compatible']=bool(result['recorded_compatible'] and result['rate']>=8)
        if not result['recorded_compatible']:
            result['error']='The local generation check exceeded the memory or time budget.'
        elif not result['compatible']:
            result['error']='Qualified for recorded review only. Live processing keeps a smaller model.'
    except (ValueError,IndexError,KeyError):
        result={'compatible':False,'error':reason or 'This runtime could not safely generate with streamed experts.'}
    result['fingerprint']=fingerprint(hw)
    target=filename(hw)
    temp=target.with_suffix('.tmp')
    temp.write_text(json.dumps(result,allow_nan=False))
    temp.replace(target)
    return result
