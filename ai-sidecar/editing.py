"""Versioned, declarative edits. No model-generated shell commands or filter strings."""
from typing import Literal
from pydantic import Field,model_validator
from quality import Strict
from caption_track import CaptionStyle, subtitle_text

class Crop(Strict):
 x:float=Field(0,ge=0,le=1)
 y:float=Field(0,ge=0,le=1)
 width:float=Field(1,gt=.01,le=1)
 height:float=Field(1,gt=.01,le=1)
 @model_validator(mode='after')
 def bounds(self):
  if self.x+self.width>1.000001 or self.y+self.height>1.000001:raise ValueError('Crop must stay inside the source frame')
  return self
class Span(Strict):
 start:float=Field(ge=0)
 end:float=Field(gt=0)
 @model_validator(mode='after')
 def interval(self):
  if self.end<=self.start:raise ValueError('End must follow start')
  return self
class Zoom(Span):
 factor:float=Field(1.15,ge=1,le=1.5)
class Word(Span):
 text:str=Field(min_length=1,max_length=200)
class Captions(Strict):
 enabled:bool=True
 style:CaptionStyle='highlight'
 font:Literal['Arial','DM Sans','Helvetica','Times New Roman']='Arial'
 size:int=Field(64,ge=24,le=120)
 color:str=Field('#FFFFFF',pattern=r'^#[0-9a-fA-F]{6}$')
 highlight:str=Field('#FFD84D',pattern=r'^#[0-9a-fA-F]{6}$')
 stroke:float=Field(3,ge=0,le=8)
 shadow:float=Field(1,ge=0,le=6)
 x:float=Field(50,ge=10,le=90)
 y:float=Field(76,ge=10,le=85)
class Audio(Strict):
 normalize:bool=True
 target_lufs:float=Field(-16,ge=-24,le=-12)
 peak_limit:float=Field(-1.5,ge=-6,le=-.5)
 gain_db:float=Field(0,ge=-20,le=10)
 voice_enhance:bool=False
 denoise:bool=False
 fade_seconds:float=Field(.08,ge=0,le=2)
class PostingDraft(Strict):
 title:str=Field('',max_length=180)
 description:str=Field('',max_length=2000)
 hashtags:str=Field('#shorts',max_length=500)
class CameraView(Strict):
 zoom:float=Field(1,ge=1,le=2)
 x:float=Field(.5,ge=0,le=1)
 y:float=Field(.33,ge=0,le=1)

class MusicEdit(Strict):
 mode:Literal['inherit','auto','off','manual']='inherit'
 track:str|None=Field(None,pattern=r'^[a-f0-9]{64}$')
 intensity:int|None=Field(None,ge=0,le=100)
 offset:float=Field(0,ge=-10,le=10)
 context:str=Field('',max_length=60)

class EditDecision(Strict):
 music:MusicEdit=Field(default_factory=MusicEdit)
 version:Literal[1]=1
 posting:PostingDraft=Field(default_factory=PostingDraft)
 preset:Literal['Clean Gaming','Viral Gaming','Reaction Focused','Minimal Editing','Cinematic Gaming','Custom']='Clean Gaming'
 layout:Literal['fit','gameplay','reaction','split','source','follow']='fit'
 focus_overrides:dict[int,Crop|None]=Field(default_factory=dict,max_length=2400)
 gameplay:Crop=Field(default_factory=Crop)
 facecam:Crop|None=None
 camera:CameraView=Field(default_factory=CameraView)
 split_ratio:float=Field(.35,ge=.2,le=.6)
 resolution:Literal['1080x1920','720x1280','1280x720','1920x1080','720x720','1080x1080','source']='1080x1920'
 fps:Literal['source']|float='source'
 export_preset:Literal['Fast','Balanced','High Quality']='Balanced'
 bitrate_mbps:int=Field(18,ge=4,le=30)
 max_upscale:float=Field(2,ge=1,le=4)
 captions:Captions=Field(default_factory=Captions)
 audio:Audio=Field(default_factory=Audio)
 zooms:list[Zoom]=Field(default_factory=list,max_length=8)
 cuts:list[Span]=Field(default_factory=list,max_length=20)
 edge_fade:float=Field(0,ge=0,le=1)
 output_folder:str|None=None
 @model_validator(mode='after')
 def compatible(self):
  if self.fps!='source' and not 1<=self.fps<=60:raise ValueError('Choose a frame rate up to 60 fps')
  if self.layout in ('split','reaction') and self.facecam is None:raise ValueError('Select a facecam crop for this layout')
  if self.resolution=='source' and self.layout!='source':raise ValueError('Source resolution requires Source layout')
  ordered=sorted(self.cuts,key=lambda s:s.start)
  if any(b.start<a.end for a,b in zip(ordered,ordered[1:])):raise ValueError('Removed intervals cannot overlap')
  return self

def presets():
 base=EditDecision()
 result={base.preset:base.model_dump()}
 for name,changes in {
  'Viral Gaming':{'captions':Captions(style='pop',size=76,stroke=4).model_dump()},
  'Reaction Focused':{'captions':Captions(style='bold',size=76).model_dump(),'audio':Audio(voice_enhance=True).model_dump()},
  'Minimal Editing':{'captions':Captions(style='clean',size=54).model_dump(),'audio':Audio(normalize=False,fade_seconds=0).model_dump()},
  'Cinematic Gaming':{'captions':Captions(style='clean',size=50).model_dump(),'edge_fade':.3,'audio':Audio(target_lufs=-18,fade_seconds=.3).model_dump()},
  'Custom':{},
 }.items():result[name]=EditDecision.model_validate(base.model_dump()|changes|{'preset':name}).model_dump()
 return result

def validate_plan(edit,start,end,record):
 if record.get('output_mode')=='highlights':
  if edit.cuts:raise ValueError('A highlight is one continuous passage. Trim its start or end instead of cutting inside it.')
  if end-start>920:raise ValueError('Choose one highlight of about 15 minutes or less.')
 if edit.layout=='follow' and not (record.get('auto_framing') or {}).get('timeline'):
  raise ValueError('No tracking data for this clip. Choose Fit or Main view.')
 if edit.layout=='follow' and any(i<0 or i>=len(record['auto_framing']['timeline']) for i in edit.focus_overrides):
  raise ValueError('Select a valid shot for this clip.')
 if not record['available_start']<=start<end<=record['available_end']:raise ValueError('Clip exceeds available footage')
 if any(start<b and end>a for a,b in (record.get('gaps') or [])):raise ValueError('Clip crosses missing footage')
 b=record.get('director');origin=record['source_origin']
 protected=None
 if b:
  protected=(origin+b['climax'],origin+max(b['payoff_end'],b.get('reaction_end') or b['payoff_end']))
  if not start<=protected[0]<=protected[1]<=end:raise ValueError('Clip would remove its identified climax or reaction')
 for span in [*edit.cuts,*edit.zooms]:
  if not start<=span.start<span.end<=end:raise ValueError('Editing interval exceeds selected clip')
 for cut in edit.cuts:
  if protected and cut.start<=protected[1] and cut.end>=protected[0]:raise ValueError('A cut would remove the climax, payoff or reaction')
 if sum(c.end-c.start for c in edit.cuts)>=end-start-.25:raise ValueError('Cuts remove the whole clip')
 return retained_intervals(start,end,edit.cuts)

def retained_intervals(start,end,cuts):
 result=[];cursor=start
 for cut in sorted(cuts,key=lambda c:c.start):
  if cut.start>cursor:result.append((cursor,cut.start))
  cursor=cut.end
 if cursor<end:result.append((cursor,end))
 return result

def remap_words(words,origin,intervals):
 result=[];elapsed=0
 for a,b in intervals:
  for w in words:
   x=max(a,origin+w['start']);y=min(b,origin+w['end'])
   if y>x:result.append({'start':elapsed+x-a,'end':elapsed+y-a,'text':w['text']})
  elapsed+=b-a
 return sorted(result,key=lambda w:w['start'])

def default_edit(record):
 q=record['settings']
 mode=q.get('export_preset','Balanced')
 highlight=record.get('output_mode')=='highlights'
 shape='landscape' if highlight else q.get('shape','vertical')
 resolution={'vertical':['720x1280','1080x1920'],'landscape':['1280x720','1920x1080'],'square':['720x720','1080x1080']}[shape][int(mode!='Fast')]
 edit=EditDecision(resolution=resolution,export_preset=mode,max_upscale=1,bitrate_mbps={'Fast':7,'Balanced':16,'High Quality':26}[mode])
 if shape=='vertical' and record.get('source_raw'):
  from panel_geometry import camera_share
  plan=record.get('auto_framing') or {}
  pair=record.get('source_regions') or next((r['regions'] for r in plan.get('timeline',[]) if r.get('regions')),None)
  if pair:edit.split_ratio=camera_share(pair['facecam'],plan.get('aspect',16/9))
 edit.posting=PostingDraft(title=record.get('title','')[:180],description=record.get('text','')[:500])
 edit.captions.style=q['caption_style']
 if record.get('preferred_style') and q['caption_style']=='highlight' and q.get('automatic_editing',True):
  edit.captions.style=record['preferred_style']
 if record.get('nonverbal'):edit.captions.enabled=False
 edit.captions.x=q['caption_x'];edit.captions.y=min(85,q['caption_y'])
 category=record.get('content_type')
 if category in ('education','podcast','talking_head','speech','standup'):
  edit.preset='Minimal Editing'
  edit.audio.voice_enhance=True
 source_subs=(record.get('scene') or {}).get('boxes',{}).get('subtitles')
 if q['caption_y']==76:
  if category=='podcast' and shape=='vertical':edit.captions.y=62
  elif source_subs and source_subs['y']>.58:edit.captions.y=22
  elif category=='education' and shape=='vertical':edit.captions.y=75
 if highlight:
  edit.posting.hashtags=''
  edit.captions.enabled=bool(record.get('captions_enabled',False)) and not record.get('nonverbal')
  edit.captions.style='podcast'
  if q['caption_y']==76 and edit.captions.y==76:edit.captions.y=80
  edit.layout='fit'
  edit.fps='source'
  return edit
 regions=record.get('source_regions')
 if regions and record.get('source_raw') and shape=='vertical':
  edit=EditDecision.model_validate(edit.model_dump()|{'layout':'split','facecam':regions['facecam'],'gameplay':regions['gameplay']})
  if category=='gaming' and q['caption_y']==76:
   edit.captions.y=round(100*edit.split_ratio,1)
 plan=record.get('auto_framing') or {}
 if plan.get('timeline') and plan.get('mode') in ('follow','dynamic') and shape=='vertical' and record.get('source_raw'):
  edit.layout='follow'
  if plan['mode']=='follow':
   # A portrait cut from a 720p two-shot can be only ~275 pixels wide.
   # Allow that crop to fill the canvas, while keeping a ceiling for tiny faces.
   edit.max_upscale=4 if category in ('podcast','standup','talking_head') else 2
   edit.gameplay=Crop.model_validate(next((r['crop'] for r in plan['timeline'] if r.get('crop')),{}))
 suggestion=record.get('edit') or {}
 a,b=suggestion.get('emphasis_start'),suggestion.get('emphasis_end')
 if edit.max_upscale>1 and a is not None and b is not None and record['start']<=record['source_origin']+a<record['source_origin']+b<=record['end']:
  edit.zooms=[Zoom(start=record['source_origin']+a,end=record['source_origin']+b,factor=suggestion.get('emphasis_factor',1.12))]
 if (edit.captions.enabled and edit.captions.style=='highlight' and not record.get('preferred_style')
     and q.get('automatic_editing',True) and {'start','end','source_origin'}<=record.keys()):
  # Adapt only new default drafts, never an editor submission or a restored revision.
  try:
   import creative,music_library,music_match
   with music_library.connect() as db:
    if creative.config(db).apply:
     spans=[(record['start'],record['end'])]
     words=remap_words(record.get('transcript',[]),record['source_origin'],spans)
     idea=creative.safe_choice(db,music_match.scene(record,edit,spans,words),record)
     if idea:edit.captions.style=idea['caption']
  except Exception:
   import logging
   logging.getLogger('clipforge').warning('Creative reference unavailable. Kept caption defaults.')
 return edit
