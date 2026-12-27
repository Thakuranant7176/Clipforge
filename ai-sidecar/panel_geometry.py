"""Pixel crops shared by the interactive editor and FFmpeg's portrait compositor."""
from math import floor, ceil
from export_checks import overlap


def camera_share(camera, source_aspect=16/9):
    # Preserve the measured camera's shape while leaving the majority to gameplay.
    if not camera:
        return .32
    ratio=9/16 * camera['height']/(camera['width']*source_aspect)
    return round(min(.45,max(.24,ratio)),3)


def inside(region, source_size):
    # Inward rounding keeps neighboring chroma samples out of the other panel.
    width,height=source_size
    x,y=ceil(region.x*width/2-1e-6)*2,ceil(region.y*height/2-1e-6)*2
    w=floor((region.x+region.width)*width/2+1e-6)*2-x
    h=floor((region.y+region.height)*height/2+1e-6)*2-y
    if min(w,h)<2:
        raise ValueError('The selected crop is too small for this recording.')
    return x,y,w,h


def cover(region, source_size, target, camera=None):
    """Largest inset of the requested aspect. Never sample outside the source crop."""
    x,y,w,h=inside(region,source_size)
    sw,sh=source_size
    tw,th=target
    scale=max(tw/w,th/h)*(camera.zoom if camera else 1)
    take_w=min(w,max(2,round(tw/scale/2)*2))
    take_h=min(h,max(2,round(th/scale/2)*2))
    if camera:
        left,top=x+(w-take_w)*camera.x,y+(h-take_h)*camera.y
    else:
        # Center on the original action, not the center of the leftover rectangle.
        left,top=(sw-take_w)/2,(sh-take_h)/2
    left=min(x+w-take_w,max(x,round(left/2)*2))
    top=min(y+h-take_h,max(y,round(top/2)*2))
    return [left,top,take_w,take_h]


def split_panels(edit,face,play,source_size,width,height):
    if overlap(face,play):
        raise ValueError('The facecam and main frame overlap. Separate the crops or choose Fit.')
    top=round(height*edit.split_ratio/2)*2
    return [
        dict(source=cover(face,source_size,(width,top),edit.camera),target=[0,0,width,top]),
        dict(source=cover(play,source_size,(width,height-top)),target=[0,top,width,height-top])
    ]


def frame_geometry(edit,record,position,source_size):
    """A preview of panel framing at an absolute source time, before edit effects."""
    from editing import Crop
    sw,sh=source_size
    w,h=(sw,sh) if edit.resolution=='source' else map(int,edit.resolution.split('x'))
    region=None
    pair=None
    if edit.layout=='follow':
        for index,run in enumerate((record.get('auto_framing') or {}).get('timeline',[])):
            if run['start']<=position-record['start']<run['end']:
                if index in edit.focus_overrides:
                    region=edit.focus_overrides[index]
                elif run.get('regions'):
                    pair=tuple(Crop.model_validate(run['regions'][k]) for k in ('facecam','gameplay'))
                elif run.get('crop'):
                    region=Crop.model_validate(run['crop'])
                break
    elif edit.layout=='split':
        pair=(edit.facecam,edit.gameplay)
    elif edit.layout=='gameplay':
        region=edit.gameplay
    elif edit.layout=='reaction':
        return dict(width=w,height=h,panels=[dict(source=cover(edit.facecam,source_size,(w,h),edit.camera),target=[0,0,w,h])])
    if pair and not (edit.layout=='follow' and overlap(*pair)):
        return dict(width=w,height=h,panels=split_panels(edit,*pair,source_size,w,h))
    rect=inside(region,source_size) if region else (0,0,sw,sh)
    scale=min(w/rect[2],h/rect[3],edit.max_upscale/max([1]+[z.factor for z in edit.zooms]))
    rw,rh=rect[2]*scale,rect[3]*scale
    return dict(width=w,height=h,panels=[dict(source=rect,target=[(w-rw)/2,(h-rh)/2,rw,rh],fit=True)])
