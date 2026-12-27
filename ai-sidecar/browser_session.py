"""Provider capabilities. System browser profiles and sign-in state stay browser-owned."""
from fastapi import APIRouter,HTTPException
import time
from typing import Literal
from pydantic import Field, AwareDatetime
from quality import Strict
from editing import PostingDraft

class DistributionTarget(Strict):
    # References are local identifiers only. An account adapter would resolve them.
    provider: Literal['youtube','twitch','instagram','tiktok']
    account_id: str=Field(pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    scheduled_at: AwareDatetime|None=None

class LocalDraft(PostingDraft):
    schema_version: Literal[1]=1
    group_id:str|None=None
    clip_id:str
    revision:str
    targets:list[DistributionTarget]=Field(default_factory=list)
    state:Literal['draft']='draft'

def posting_document(draft,key,revision,group_id=None):
    return LocalDraft(**draft.model_dump(),clip_id=key,revision=revision,group_id=group_id).model_dump_json(indent=2)

router=APIRouter(prefix='/browser')

def apply(request):
    # Ignore legacy flags in requests and checkpoints from pre-0.4 versions.
    request.use_brave_session=False
    request.brave_profile=None
    return request

@router.get('/status')
def status():
    import live_capture
    return {'mode':'system','providers':[
        {'id':'youtube','login':'system','public_links':True,'publish':False,
         'retry_after':max(0,int(live_capture._youtube_retry_at-time.monotonic()))},
        {'id':'twitch','login':'system','public_links':True,'publish':False,'retry_after':0}]}

@router.post('/connect')
def obsolete():
    raise HTTPException(410,'Browser import was retired. Open the platform in your browser or select a local recording.')

