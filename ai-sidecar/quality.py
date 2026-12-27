"""Versioned quality policy; pure validation/scoring shared by API and workers."""
from typing import Literal
from caption_track import CaptionStyle
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator
from difflib import SequenceMatcher
import math

PIPELINE_VERSION='3.2.0'
PROMPT_VERSION='director-10'
SCHEMA_VERSION=2
MODEL_VERSION='mlx-community/Qwen3.5-9B-4bit'
ContentType = Literal['gaming','podcast','education','entertainment','reaction','vlog',
                      'talking_head','general','movie','standup','sports','music','speech']
ContentChoice = Literal['auto'] | ContentType

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)

class ExplainedDecision(Strict):
    """Bound only the display explanation. The response cache stores the full model reply."""
    @field_validator('reason',mode='before',check_fields=False)
    @classmethod
    def bounded_explanation(cls,value):
        if not isinstance(value,str):
            return value  # Let normal schema validation reject null/objects.
        value=value.strip()
        limit=next(m.max_length for m in cls.model_fields['reason'].metadata
                   if getattr(m,'max_length',None) is not None)
        if len(value)<=limit:
            return value
        head=value[:limit-1]
        split=head.rfind(' ')
        if split>=limit*0.8:
            head=head[:split]
        return head.rstrip()+'…'


class Weights(Strict):
    hook: float=Field(10,ge=0,le=100)
    emotional_impact: float=Field(10,ge=0,le=100)
    information: float=Field(15,ge=0,le=100)
    completeness: float=Field(15,ge=0,le=100)
    entertainment: float=Field(20,ge=0,le=100)
    reaction: float=Field(10,ge=0,le=100)
    chat: float=Field(5,ge=0,le=100)
    event: float=Field(10,ge=0,le=100)
    humor: float=Field(15,ge=0,le=100)
    context: float=Field(10,ge=0,le=100)
    payoff: float=Field(15,ge=0,le=100)
    watchability: float=Field(10,ge=0,le=100)
    potential: float=Field(5,ge=0,le=100)

class RecoverySettings(Strict):
    enabled: bool=True
    attempts: int=Field(5,ge=1,le=10)
    interval: int=Field(30,ge=5,le=120)
    deadline: int=Field(300,ge=30,le=600)
    notifications: bool=True

class FramingPolicy(Strict):
    face_confidence: float=Field(.78,ge=.6,le=.98)
    samples_per_second: int=Field(6,ge=3,le=10)
    mouth_change: float=Field(2.4,ge=.1,le=40)
    dominance: float=Field(1.32,ge=1,le=4)
    handoff_dominance: float=Field(2.,ge=1,le=5)
    shot_change: float=Field(31,ge=5,le=100)
    max_track_gap: float=Field(.55,ge=.15,le=1.5)
    turn_pause: float=Field(.85,ge=.2,le=2)
    brief_return: float=Field(1.2,ge=0,le=2)
    minimum_words: int=Field(3,ge=3,le=8)
    pan_distance: float=Field(.055,ge=.02,le=.25)
    action_change: int=Field(24,ge=5,le=100)

class Quality(Strict):
    framing: FramingPolicy=Field(default_factory=FramingPolicy)
    version: Literal[1]=1
    preset: Literal['Maximum Quality','Balanced','High Volume','Custom']='Balanced'
    minimum_score: float=Field(75,ge=0,le=100,description='Minimum weighted quality, not a guarantee of popularity.')
    sensitivity: float=Field(50,ge=0,le=100,description='Higher values shortlist more candidates for refinement.')
    clips_per_hour: int=Field(12,ge=1,le=60)
    weights: Weights=Field(default_factory=Weights)
    duplicate_sensitivity: float=Field(.75,ge=.3,le=1)
    minimum_duration: float=Field(10,ge=1,le=120)
    maximum_duration: float=Field(90,ge=10,le=300,description='Preferred length; never truncates an essential payoff.')
    window: int=Field(120,ge=120,le=600)
    overlap: int=Field(30,ge=15,le=180)
    pre_context: float=Field(15,ge=0,le=60)
    post_context: float=Field(30,ge=0,le=120)
    auto_extend: bool=True
    minimum_context: float=Field(70,ge=0,le=100)
    climax_protection: bool=True
    reject_incomplete: bool=True
    preserve_reaction: bool=True
    automatic_editing: bool=True
    caption_style: CaptionStyle='highlight'
    caption_x: float=Field(50,ge=10,le=90)
    caption_y: float=Field(76,ge=10,le=90)
    layout: Literal['saved_regions','full_frame']='saved_regions'
    export_preset: Literal['Fast','Balanced','High Quality']='Balanced'
    shape: Literal['vertical','landscape','square']='vertical'
    content_type: ContentChoice='auto'
    manual_review: bool=Field(False,description='Wait for review instead of making final MP4s automatically. Also selectable when starting a source. Uncertain context still requires review.')
    processing: Literal['quality','balanced','speed']='balanced'
    concurrent_jobs: int=Field(1,ge=1,le=1,description='One AI job on 16 GB; capture remains independent (up to three sources).')
    maximum_pending_windows: int=Field(6,ge=1,le=12,description="Stop capture safely when this many windows await analysis; preserve queued footage.")
    grounded_review: bool=Field(False,description='Experimental strict transcript-only veto. Can reject entertaining gameplay and conversational reactions; off by default. Score, boundary and duplicate checks still apply when disabled.')
    # Zero retains the pre-reference selector. Persist with each new analysis.
    story_weight: float=Field(5,ge=0,le=10,description="Maximum category adjustment for recorded shorts, in points. Zero disables category review.")
    second_pass: bool=True
    detailed: bool=True
    stage_one_gate: bool=False
    minimum_gate_signals: int=Field(1,ge=1,le=3,description='Experimental gate; higher values skip more windows and may miss quiet highlights.')
    event_confidence: float=Field(.24,ge=.05,le=1)
    audio_spike_db: float=Field(6,ge=1,le=30)
    silence_db: float=Field(-45,ge=-70,le=-20)
    visual_change_threshold: float=Field(12,ge=1,le=100)
    frame_interval: int=Field(2,ge=1,le=5)
    chat_delay_seconds: float=Field(2,ge=0,le=30)
    chat_spike_multiplier: float=Field(3,ge=1,le=10)
    reject_duplicates: bool=True
    dead_air_penalty: float=Field(10,ge=0,le=30)
    excessive_duration_penalty: float=Field(10,ge=0,le=30)
    recovery: RecoverySettings=Field(default_factory=RecoverySettings)

    @model_validator(mode='after')
    def valid(self):
        if self.overlap>=self.window or self.minimum_duration>self.maximum_duration:
            raise ValueError('Overlap must be shorter than the window; minimum duration must not exceed maximum.')
        if sum(self.weights.model_dump().values())<=0: raise ValueError('At least one scoring weight is required.')
        return self


def preset(name):
    q=Quality(preset=name)
    if name=='Maximum Quality': q=q.model_copy(update={'minimum_score':85,'minimum_context':85,'clips_per_hour':6,'processing':'quality'})
    if name=='High Volume': q=q.model_copy(update={'minimum_score':60,'sensitivity':80,'clips_per_hour':24,'processing':'speed','second_pass':False})
    return q

class Candidate(Strict):
    start: float=Field(ge=0)
    end: float=Field(gt=0)
    title: str=Field(min_length=1,max_length=180)
    evidence: str=Field(min_length=1,max_length=1200)
    event_key: str=Field(min_length=1,max_length=200)
    scores: dict[str,float|None]
    supported: bool
    @model_validator(mode='after')
    def valid(self):
        if self.start>=self.end: raise ValueError('Invalid candidate interval.')
        if set(self.scores)-set(Weights.model_fields): raise ValueError('Unknown score dimension.')
        if any(v is not None and (not math.isfinite(v) or not 0<=v<=100) for v in self.scores.values()): raise ValueError('Scores must be 0–100 or null.')
        return self

class Detection(Strict):
    candidates: list[Candidate]=Field(max_length=12)

class Boundary(ExplainedDecision):
    start: float=Field(ge=0)
    end: float=Field(gt=0)
    climax: float=Field(ge=0)
    payoff_end: float=Field(ge=0)
    reaction_end: float|None=None
    complete: bool=Field(description='Whether this selected event includes its outcome and immediate reaction. It can be complete at the end of the available recording; later unrelated dialogue is not required.')
    context_score: float=Field(ge=0,le=100,description='Clarity of the necessary setup within the selected interval, not novelty, entertainment, or footage length. High when a new viewer can understand the event; low only when essential context is missing.')
    reason: str=Field(min_length=1,max_length=1200)

class Edit(ExplainedDecision):
    post_titles: list[str] = Field(default_factory=list,max_length=5)
    post_description: str = ''
    post_hashtags: str = ''
    emphasis_start: float|None=Field(None,ge=0)
    emphasis_end: float|None=Field(None,ge=0)
    emphasis_factor: float=Field(1.12,ge=1,le=1.3)
    caption_style: CaptionStyle
    reason: str=Field(min_length=1,max_length=600)


def score(candidate,q,available):
    weights=q.weights.model_dump()
    values={k:v for k,v in candidate.scores.items() if v is not None and k in available and weights.get(k,0)>0}
    total=sum(weights[k] for k in values)
    return sum(values[k]*weights[k]/total for k in values) if total else 0


SHORT_BRIEF = (
    'Aim for 30–40 seconds. A complete 10–15 second punchline is excellent. Never pad it. '
    'Start on the latest natural setup and finish right after the payoff and reaction. '
    'Keep under 60 seconds unless an exceptional payoff needs up to 70. '
    'Never cut an ending or omit essential context to meet a length target. ')


def short_rejection(length, context, value, payoff):
    """Only automatic short selections. Leave retained edits and Highlights alone."""
    if length>70.00001:
        return 'The complete moment needs more than 70 seconds. Try Highlights.'
    if length>60.00001 and (min(context,value)<preset('Maximum Quality').minimum_score or payoff<=60):
        return 'Only a strong payoff or reaction requiring the extra time qualifies above one minute.'
    return ''


def validate_boundary(b,duration,q,gaps=(),origin=0):
    if not 0<=b.start<b.end<=duration: return 'rejected','Timestamps outside available footage'
    if not b.start<=b.climax<=b.payoff_end<=b.end: return 'rejected','Climax or payoff is not included'
    if q.preserve_reaction and b.reaction_end is not None and not b.payoff_end<=b.reaction_end<=b.end: return 'rejected','Reaction is cut off or invalid'
    if any(origin+b.start<end and origin+b.end>start for start,end in (gaps or [])): return 'rejected','Missing footage intersects clip'
    if not b.complete: return ('rejected' if q.reject_incomplete else 'awaiting additional context'),'Event is incomplete'
    if b.context_score<q.minimum_context: return 'awaiting additional context','Insufficient buildup/context'
    if b.end-b.start<q.minimum_duration:return 'ready for review','Complete event is shorter than preferred length; review before export'
    if b.end-b.start>q.maximum_duration and not q.auto_extend: return 'ready for review','Complete event exceeds preferred length; not truncated'
    return 'validated','Complete event within available footage'


def duplicate(a,b,sensitivity):
    if a.get('session_id')!=b.get('session_id'): return False
    overlap=max(0,min(a['end'],b['end'])-max(a['start'],b['start']))
    ratio=overlap/max(.001,min(a['end']-a['start'],b['end']-b['start']))
    text=SequenceMatcher(None,a.get('text','').lower(),b.get('text','').lower()).ratio() if a.get('text') and b.get('text') else 0
    event=bool(a.get('event_key')) and a.get('event_key')==b.get('event_key')
    return ratio>=sensitivity or (overlap>0 and (text>=sensitivity or event))


def validate_words(words,duration):
    """Validate the ordered local clock. ASR can legitimately overlap adjacent words."""
    if not isinstance(words,(list,tuple)) or not math.isfinite(duration) or duration<=0:
        raise ValueError('Invalid transcript clock. Check the recording duration and retry.')
    previous=0
    for i,w in enumerate(words):
        if not isinstance(w,dict) or not all(type(w.get(k)) in (int,float) for k in ('start','end')):
            raise ValueError(f'Transcript word {i+1} has no usable timestamps.')
        a,b=w['start'],w['end']
        if not (0<=a<=b<=duration+.15) or a<previous:
            raise ValueError(f'Transcript word {i+1} has invalid timing or order in the {duration:.3f}s excerpt.')
        previous=a
    return True


def media_words(words,duration):
    """Remove only known end-of-window ASR padding. Never sort or clamp malformed input."""
    validate_words(words,duration+1.85)
    if any(not isinstance(w.get('text'),str) for w in words):
        raise ValueError('The transcript is missing word text. Retry transcription.')
    return [dict(w,end=min(duration,w['end'])) for w in words
            if w['start']<duration and w['end']>w['start'] and w['text'].strip()]


def excerpt_words(words,duration,audio_start=0.,audio_end=None):
    """Map decoded-audio seconds onto the common media clock, once per part."""
    if audio_end is None:audio_end=duration
    if not (0<=audio_start<duration and audio_start<audio_end<=duration+.15):
        raise ValueError('Audio timestamps do not match this recording segment. Retry this range.')
    local=media_words(words,min(duration,audio_end)-audio_start)
    result=[dict(w,start=w['start']+audio_start,end=w['end']+audio_start) for w in local]
    validate_words(result,duration)
    return result
