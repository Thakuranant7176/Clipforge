"""One ASS track for live sources, quick checks, queued previews and final renders."""
from functools import lru_cache
from pathlib import Path
import math
import shutil
from typing import Literal
import unicodedata
from PIL import ImageFont

CaptionStyle = Literal['clean','boxed','bold','podcast','highlight','karaoke','pop','entrance']

def font_dir():
    packaged = Path(__file__).parent / 'fonts'
    return packaged if packaged.is_dir() else Path(__file__).parent.parent / 'desktop/src/assets/fonts'

def prepare_fonts(work):
    fonts = Path(work) / 'fonts'
    fonts.mkdir(exist_ok=True)
    for font in font_dir().glob('*.ttf'):
        shutil.copyfile(font, fonts / font.name)

# CoreText sometimes chooses a reserved PingFangUI face that libass cannot open.
# Choose accessible outline fonts explicitly. Never copy system fonts into a build.
_SYSTEM = Path('/System/Library/Fonts')
_FILES = {
    'Arial': 'Supplemental/Arial.ttf',
    'Times New Roman': 'Supplemental/Times New Roman.ttf',
    'Helvetica': 'Helvetica.ttc',
    'DM Sans': 'DM-Sans.ttf',
    'Noto Emoji': 'Noto-Emoji.ttf',
    'Arial Unicode MS': 'Supplemental/Arial Unicode.ttf',
    'Hiragino Sans GB': 'Hiragino Sans GB.ttc',
    'Kohinoor Devanagari': 'Kohinoor.ttc',
    'Apple SD Gothic Neo': 'AppleSDGothicNeo.ttc',
    'Geeza Pro': 'GeezaPro.ttc',
    'Apple Symbols': 'Apple Symbols.ttf',
}

@lru_cache(maxsize=24)
def _face(name, bold=False):
    path = (font_dir() if name in ('DM Sans','Noto Emoji') else _SYSTEM) / _FILES[name]
    if bold and name in ('Arial','Times New Roman'):
        path = path.with_name(path.stem+' Bold.ttf')
    try:
        return ImageFont.truetype(str(path), 64)
    except OSError:
        return None

@lru_cache(maxsize=4096)
def _covers(name, char):
    font = _face(name)
    if font is None:
        return False
    return bytes(font.getmask(char)) != bytes(font.getmask('\U0010ffff'))

@lru_cache(maxsize=4096)
def _fallback(char, primary):
    code = ord(char)
    if char.isascii() and char.isprintable():
        return primary
    if code == 0xfffd or unicodedata.category(char) in ('Cc','Cs'):
        raise ValueError(f'Review the transcript at U+{code:04X} before exporting captions.')
    preferred = []
    if 0x1f000<=code<=0x1faff or 0x2600<=code<=0x27ff:
        preferred.append('Noto Emoji')
    if 0x900<=code<=0x97f:
        preferred.append('Kohinoor Devanagari')
    if 0x600<=code<=0x6ff:
        preferred.append('Geeza Pro')
    if 0xac00<=code<=0xd7af:
        preferred.append('Apple SD Gothic Neo')
    for name in (*preferred,primary,'Arial Unicode MS','Hiragino Sans GB','Apple Symbols','Noto Emoji'):
        if _covers(name, char):
            return name
    raise ValueError(f'No caption font covers U+{code:04X}. Review the word in Clip Editor or turn captions off. The transcript was kept.')

def _runs(text, primary):
    runs = []
    for char in text:
        # Joiners / presentation selectors must stay in the same shaping run.
        if char in '\ufe0e\ufe0f\u200c\u200d' and runs:
            runs[-1][1] += char
            continue
        face = _fallback(char, primary)
        if runs and runs[-1][0]==face:
            runs[-1][1] += char
        else:
            runs.append([face,char])
    return runs

def _literal(text):
    # Keep literal slashes, braces and ASS-like text from becoming control tags.
    return text.replace('\\','\\\u2060').replace('{',r'\{').replace('}',r'\}')

def _word(text, options, bold):
    parts = []
    units = 0.
    for font,fragment in _runs(text, options.font):
        face = _face(font,bold)
        units += face.getlength(fragment)/64 if face else len(fragment)
        value = _literal(fragment)
        if font != options.font:
            value = r'{\fn'+font+'}'+value+r'{\fn'+options.font+'}'
        parts.append(value)
    return ''.join(parts), units

def _stamp(t):
    cs = round(t*100)
    return f'{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}'

def _color(rgb):
    return '&H00'+rgb[5:7]+rgb[3:5]+rgb[1:3]

def _groups(words, options, width, height, size, bold):
    group, units = [], 0.
    for w in words:
        value = ' '.join(w['text'].split())
        if not value or w['end']<=w['start']:
            continue
        text, advance = _word(value, options, bold)
        if group and (options.style=='pop' or len(group)>=(8 if width>height else 4)
                      or w['start']-group[-1]['end']>.55 or (units+.34+advance)*size>width*.80):
            yield group,units
            group,units = [],0.
        units += (.34 if group else 0)+advance
        group.append(dict(w,rendered=text))
    if group:
        yield group,units

def subtitle_text(words, options, width, height):
    """Source-local words must already be mapped to the edited output timeline."""
    style = options.style
    plain = style in ('clean','podcast')
    boxed = style=='boxed'
    scale = height / (1320 if width>height else 1920)
    base = options.size * scale * (.91 if style=='podcast' else 1.)
    size = max(1, round(base))
    outline = (options.stroke + (1 if style=='bold' else 0)) * scale
    if plain:
        outline = min(outline,.6*scale)
    if boxed:
        outline = 7*scale
    shadow = (0 if boxed else options.shadow*(1.7 if plain else 1))*scale
    primary, active = _color(options.color), _color(options.highlight)
    lines = ['[Script Info]', 'ScriptType: v4.00+', 'ScaledBorderAndShadow: yes', 'WrapStyle: 2',
             f'PlayResX: {width}',f'PlayResY: {height}','[V4+ Styles]',
             'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
             f'Style: Default,{options.font},{size},{active if style=="karaoke" else primary},{primary},{"&H60101010" if boxed else "&H00101010"},&H60000000,{0 if plain else -1},0,0,0,100,100,0,0,{3 if boxed else 1},{outline:.2f},{shadow:.2f},5,0,0,0,1',
             '[Events]','Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    if not options.enabled:
        return '\n'.join(lines)
    groups = list(_groups(words,options,width,height,size,not plain))
    for i,(group,units) in enumerate(groups):
        # Conservative glyph-width budget. An unbroken token shrinks instead of
        # being truncated. Keep its outline and shadow inside the safe area.
        pad = outline+shadow+1
        fs = max(1,min(size,math.floor((width*.88-2*pad)/max(.01,units*1.09))))
        margin = min(width/2,width*.05 + units*fs*.545+pad)
        x = round(max(margin,min(width-margin,width*options.x/100)))
        ypad = min(height/2,height*.05+fs*.69+pad)
        y = round(max(ypad,min(height-ypad,height*options.y/100)))
        pos = r'{\an5\pos('+str(x)+','+str(y)+r')\fs'+str(fs)+'}'
        stop = min(group[-1]['end'],groups[i+1][0][0]['start']) if i+1<len(groups) else group[-1]['end']
        def event(start,end,value):
            if round(end*100)>round(start*100):
                lines.append(f'Dialogue: 0,{_stamp(start)},{_stamp(end)},Default,,0,0,0,,{pos}{value}')
        if style in ('highlight','pop'):
            for j,w in enumerate(group):
                end = group[j+1]['start'] if j+1<len(group) else stop
                if style=='pop':
                    value = r'{\fscx90\fscy90\t(0,110,\fscx100\fscy100)}'+w['rendered']
                else:
                    value = ' '.join(r'{\c'+(active if j==k else primary)+'&}'+v['rendered'] for k,v in enumerate(group))
                event(w['start'],end,value)
        else:
            parts = []
            for j,w in enumerate(group):
                tag = ''
                if style=='karaoke':
                    end = group[j+1]['start'] if j+1<len(group) else stop
                    tag = r'{\kf'+str(max(0,round(end*100)-round(w['start']*100)))+'}'
                parts.append(tag+w['rendered'])
            prefix = r'{\fad(140,70)\fscx97\fscy97\t(0,140,\fscx100\fscy100)}' if style=='entrance' else ''
            event(group[0]['start'],stop,prefix+' '.join(parts))
    return '\n'.join(lines)
