"""Local, platform-specific copy. The highlight editor supplies the subject and hook."""
from collections import Counter
import re
import unicodedata

from editing import PostingDraft

NAMES = {'youtube': 'YouTube', 'instagram': 'Instagram', 'twitch': 'Twitch'}
TOPICS = {'education': 'LearnSomethingNew', 'gaming': 'Gaming', 'reaction': 'Reaction',
          'movie':'Film', 'standup':'Comedy', 'sports':'Sports', 'music':'LiveMusic', 'speech':'Speech',
          'podcast': 'Podcast', 'vlog': 'Vlog', 'talking_head': 'Insights', 'entertainment': 'Entertainment'}
STOP = set("""the and for this that what when where goes without with into here which your you
they she his her these those from about our their how more just have had does using make
one there will can are was were not why who after then but now clip highlights highlight
video today moment watch viewers shows finally gets unexpected something never ever very
shorts best like first really yeah right would being another whole should went only full""".split())


def clean(value):
    return ' '.join(unicodedata.normalize('NFC', str(value or '')).replace('<', '').replace('>', '').split())


def fit(text, limit, byte_limit=False):
    size = lambda s: len(s.encode('utf-8')) if byte_limit else len(s)
    if size(text) <= limit:
        return text
    part = (text.encode()[:limit-3].decode('utf-8', 'ignore') if byte_limit else text[:limit-1])
    cut = part.rfind(' ')
    if cut > len(part) * .6:
        part = part[:cut]
    return part.rstrip(' ,.:;!-') + '…'


def tags_for(title, description, hints, category, signals=()):
    ordered = {}
    def add(word):
        key = word.casefold()
        if (2 <= len(word) <= 32 and key not in STOP and key not in ordered
                and not word.isnumeric() and re.fullmatch(r'\w+', word)):
            ordered[key] = '#' + word[:1].upper() + word[1:]
    for hit in signals[:2]:
        add(hit['tag'].lstrip('#'))
    for word in re.findall(r'#(\w+)', hints):
        if word.casefold() not in ('shorts','reels','viral','fyp','trending'):
            add(word)
    # Prefer named phrases, acronyms and repeated subjects to arbitrary verbs.
    for name in re.findall(r'\b[A-Z][a-z]+(?: [A-Z][a-z]+){1,2}\b',title+' '+description):
        if not any(w.lower() in STOP for w in name.split()):add(name.replace(' ',''))
    keywords = Counter()
    for text, boost in ((title, 1), (description, 1)):
        for word in re.findall(r'\b[^\W_]+\b', text):
            if len(word) >= 4 or (word.isupper() and len(word) >= 2):
                keywords[word] += boost
    for word, frequency in keywords.most_common():
        if frequency>=2 or word.isupper() or any(c.isdigit() for c in word) or any(c.isupper() for c in word[1:]):
            add(word)
    tags = list(ordered.values())[:4]
    if len(tags)<2 and category in TOPICS and TOPICS[category].casefold() not in {t[1:].casefold() for t in tags}:
        tags.append('#' + TOPICS[category])
    return tags or ['#Highlights']


def drafts(record, posting, words, *, signals=(), manual=None):
    """Use edited fields first, then the director's copy and only in-range dialogue."""
    manual=manual or {}
    suggested = record.get('edit') or {}
    spoken = clean(' '.join(word['text'] for word in words))
    title = clean(posting.title or record.get('title')) or fit(spoken,85) or 'A moment from the video'
    description = clean(posting.description)
    if 'description' not in manual and (not description or description == clean((record.get('text') or '')[:500])):
        description = clean(suggested.get('post_description')) or spoken or clean(
            (record.get('detector') or {}).get('evidence')) or title
        if len(description) > 330:
            sentences = re.split(r'(?<=[.!?。！？])\s+', description)
            description = fit(' '.join(sentences[:2]), 330)
    hints = posting.hashtags
    if hints.strip().lower() in ('', '#shorts'):
        hints = suggested.get('post_hashtags') or ''
    # Count explicit inline hashtags too, including ones supplied by the editor.
    inline = re.findall(r'#(\w+)',title+' '+description)
    if 'title' not in manual:title = re.sub(r'#(?=\w)', '', title)
    if 'description' not in manual:description = re.sub(r'#(?=\w)', '', description)
    tags = tags_for(title, description, hints+' '+ ' '.join('#'+word for word in inline), record.get('content_type'),signals)
    if 'hashtags' in manual:
        tags = list(dict.fromkeys(re.findall(r'#\w+',manual['hashtags'])))[:5]
    brand=record.get('brand') or {}
    style='natural' if 'title' in manual else brand.get('style')
    if style=='punchy':
        title=fit(title,65).rstrip('.')
        if not title.endswith(('!','?','…')):title+='!'
    elif style=='editorial':
        title=fit(brand['name'],28)+' | '+title
        if 'hashtags' not in manual:tags=tags[:2]
    if brand.get('tags') and 'hashtags' not in manual:
        merged={}
        for tag in brand['tags'].split()+tags:merged.setdefault(tag.casefold(),tag)
        tags=list(merged.values())[:5]
    base = PostingDraft(title=fit(title, 180), description=fit(description, 2000),
                        hashtags=' '.join(tags))
    # Reserve room before adding hashtags. Store the exact final copy for each site.
    short_title = fit(title, 100)
    extra = [tag for tag in tags if tag.casefold() not in short_title.casefold()]
    if not manual and style!='editorial' and extra and len(short_title) + 1 + len(extra[0]) <= 100:
        short_title += ' ' + extra.pop(0)
    tail = '\n\n' + ' '.join(extra) if extra else ''
    youtube = fit(description, 5000-len(tail.encode()), True) + tail
    insta_title = fit(title, 150)
    tail = '\n\n' + ' '.join(tags[:5])
    caption = insta_title
    if description != title:
        caption += '\n\n' + fit(description, 2200-len(insta_title)-len(tail)-2)
    caption += tail
    twitch_tail = '\n\n' + ' '.join(tags[:3])
    return base, {
        'youtube': {'title': short_title, 'description': youtube},
        'instagram': {'caption': caption},
        'twitch': {'title': fit(title, 100), 'description': fit(description, 1000-len(twitch_tail)) + twitch_tail},
    }


def as_text(posts):
    sections = []
    for provider, fields in posts.items():
        sections.append(NAMES[provider] + '\n' + '\n\n'.join(
            field.capitalize() + '\n' + value for field, value in fields.items()))
    return '\n\n────────────────────────\n\n'.join(sections) + '\n'
