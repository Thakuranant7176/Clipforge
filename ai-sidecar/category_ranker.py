"""Small, frozen pairwise ranking model for the independent short-clip critic.

Only structured editorial characteristics enter this model. No creator name,
URL, transcript, language, popularity counter, channel or rating is a feature.
"""
from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Literal
from quality import Strict

VERSION = 'story-pairs-1'
MODEL = Path(__file__).parent/'models'/'category_ranker.json'

class Story(Strict):
    opening: Literal['stakes','question','oddity','direct','dependent','idle']
    turn: Literal['skill','reversal','insight','punchline','reveal','routine']
    ending: Literal['consequence','answer','reaction','proof','echo','open']
    pacing: Literal['tight','build','drags']

GUIDES = {
    'gaming': 'Show what could be lost, the decisive action and the changed result. '
              'A risky save or costly mistake beats menus, routine progress and screaming without the play.',
    'podcast': 'Find the strongest specific answer, confession, contradiction or story turn. '
               'Include the question only if needed. A commonplace opinion, name-drop or news recap needs a new insight or consequence.',
    'standup': 'Preserve the premise or audience detail, the unexpected reinterpretation and the immediate response. '
               'Drop introductions and follow-up chatter. Applause alone cannot establish a joke.',
    'general': 'Start with a concrete problem or curiosity and show the proof, discovery or transformation. '
               'A promise, disconnected reaction or ordinary process without a result is weak.'
}

def family(kind):
    return kind if kind in GUIDES else 'general'

def features(category, story):
    shared = [f'{key}={value}' for key,value in story.model_dump().items()]
    return shared + [family(category)+'/'+name for name in shared]

@lru_cache(maxsize=1)
def load():
    data=json.loads(MODEL.read_text(encoding='utf-8'))
    if data['version']!=VERSION or not all(math.isfinite(v) for v in data['weights'].values()):
        raise ValueError('Invalid local category model')
    return data

def margin(data,kind,story):
    return sum(data['weights'].get(k,0.) for k in features(kind,story))-data['centers'][family(kind)]

def guide(kind):
    category=family(kind)
    brief=GUIDES[category]
    if kind not in GUIDES:
        return brief
    try:
        data=load()
        if data['validation'][category]['passed']:
            examples=[' → '.join(tags) for tags in data['examples'][category]]
            brief+=' Possible arcs: '+' or '.join(examples)+'. Never invent a beat to fit.'
    except (OSError,TypeError,KeyError,ValueError):
        pass
    return brief


def apply(row, story, quality):
    """A bounded adjustment only after the independent editor has approved.
    A category model cannot rescue rejected, overlapping or incomplete clips.
    """
    kind=family(row['evidence_check']['content_type'])
    base=row['score']
    try:
        data=load()
        if not data['validation'][kind]['passed']:
            return
        change=quality.story_weight*math.tanh(margin(data,kind,story))
    except (OSError,TypeError,KeyError,ValueError):
        row['editorial']['ranking_unavailable']=True
        return
    row['score']=min(100.,max(0.,base+change))
    row['editorial']['ranking']=dict(version=VERSION,category=kind,base=base,adjustment=change,
                                     weight=quality.story_weight,story=story.model_dump())
    if story.ending=='open':
        row['reject']='Editorial review: the ending is unresolved.'
    elif story.opening=='dependent':
        row['reject']='Editorial review: the opening relies on context outside the clip.'
    elif story.turn=='routine' and story.ending=='echo':
        row['reject']='Editorial review: the ending repeats the premise without a change.'
    elif row['score']<quality.minimum_score:
        row['reject']='Below the selection threshold after category review.'
