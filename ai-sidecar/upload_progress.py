"""Observe ClipForge's outbound media streams without reading them a second time."""
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
import os
import threading
import time

_lock = threading.Lock()
_active = {}
_current = ContextVar('outbound_media', default=None)
_WINDOW = 5.0
_BLOCK = 128 * 1024


class Transfer:
    def __init__(self, stream):
        self.stream = stream
        self.total = os.fstat(stream.fileno()).st_size
        self.sent = 0
        self.samples = deque()

    def blocks(self):
        # http.client pulls the next block only after sendall returned for
        # the previous one. A failed socket write does not advance the meter.
        with _lock:
            self.samples.append((time.monotonic(), 0))
        while chunk := self.stream.read(_BLOCK):
            yield chunk
            with _lock:
                now = time.monotonic()
                self.sent += len(chunk)
                if now - self.samples[-1][0] >= .2:
                    self.samples.append((now, self.sent))
                self.trim(now)

    def trim(self, now):
        while len(self.samples)>1 and self.samples[1][0] <= now-_WINDOW:
            self.samples.popleft()

    def snapshot(self, now):
        if not self.samples:
            return None  # The provider is still creating the upload session.
        self.trim(now)
        first, offset = self.samples[0]
        elapsed = now-first
        rate = None
        if self.sent >= self.total or now-self.samples[-1][0] >= _WINDOW:
            rate = 0
        elif elapsed >= .5:
            rate = round((self.sent-offset)/elapsed)
        return dict(sent=self.sent,total=self.total,bytes_per_second=rate)


@contextmanager
def monitor(clip, account, stream):
    key = (clip, account)
    meter = Transfer(stream)
    with _lock:
        if key in _active:
            raise RuntimeError('Transfer already running')
        _active[key] = meter
    token = _current.set(meter)
    try:
        yield
    finally:
        _current.reset(token)
        with _lock:
            del _active[key]


def body(stream):
    """Preserve ordinary file bodies for callers outside the delivery queue."""
    meter = _current.get()
    return meter.blocks() if meter is not None and meter.stream is stream else stream


def snapshot(db):
    # Use the same owner joins and due/rowid order as the delivery worker.
    # Return no paths, account grants, raw responses or signed URLs.
    rows = db.execute("""
        SELECT d.clip,d.account,d.group_id,d.state,d.attempts,d.due,
               a.provider,a.name,g.name AS group_name,
               COALESCE(la.created,e.created) AS batch,
               COALESCE(NULLIF(json_extract(e.posts,'$.youtube.title'),''),
                        NULLIF(json_extract(c.original,'$.title'),''),
                        substr(json_extract(e.posts,'$.instagram.caption'),1,90),'Untitled clip') AS title
          FROM social_deliveries d
          JOIN social_exports e ON e.id=d.clip AND e.group_id IS d.group_id
          JOIN social_accounts a ON a.id=d.account AND a.group_id IS d.group_id
          LEFT JOIN content_groups g ON g.id=d.group_id
          LEFT JOIN quality_candidates c ON c.id=d.clip
          LEFT JOIN library_approvals la ON la.clip=d.clip AND la.account=d.account AND la.group_id IS d.group_id
         WHERE e.state!='prepared' ORDER BY d.due,d.rowid
    """).fetchall()
    with _lock:
        now = time.monotonic()
        meters = {k:v.snapshot(now) for k,v in _active.items()}
    results = []
    for row in rows:
        item = dict(row)
        meter = meters.get((item['clip'],item['account']))
        if meter and item['state'] in ('sending','ig_sending'):
            item['transfer'] = meter
        results.append(item)
    return results
