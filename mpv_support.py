"""Transport-independent bounded MPV status collection (no Qt/Win32 imports)."""
import json
import os
import time
from music_support import SingleFlight

_STREAM_ENDPOINT_NAMES = frozenset((
    'stream', 'stream.view', 'download', 'download.view',
    'transcode', 'play', 'audio', 'hls', 'index',
))
_STREAM_QUERY_MARKERS = ('id=', 'u=', 't=', 's=', 'v=', 'c=', 'token=', 'apikey=', 'key=')


def sanitize_mpv_title(meta, media_title, path='') -> str:
    """Return a clean track title and never leak raw Subsonic/HTTP stream URLs or tokens."""
    if isinstance(meta, dict):
        t = meta.get('title') or meta.get('Title')
        if isinstance(t, str) and t.strip():
            return t.strip()
    mt = str(media_title or '').strip()
    if mt:
        mtl = mt.lower()
        reject = mtl.startswith(('http://', 'https://')) or mtl in _STREAM_ENDPOINT_NAMES
        if not reject and '?' in mt:
            before_q, query = mt.split('?', 1)
            base_q = os.path.basename(before_q).lower()
            ql = query.lower()
            if base_q in _STREAM_ENDPOINT_NAMES or any(m in ql for m in _STREAM_QUERY_MARKERS):
                reject = True
        if not reject:
            return mt
    raw_path = str(path or '').strip()
    if raw_path:
        base = os.path.basename(raw_path.split('?', 1)[0])
        stem = os.path.splitext(base)[0]
        if raw_path.lower().startswith(('http://', 'https://')) and (
            base.lower() in _STREAM_ENDPOINT_NAMES or stem.lower() in _STREAM_ENDPOINT_NAMES
        ):
            return ''
        return stem
    return ''

MAX_IPC_BYTES = 256 * 1024
PROPERTIES = ('metadata', 'media-title', 'pause', 'time-pos', 'duration',
              'loop-file', 'loop-playlist', 'volume', 'mute', 'speed', 'audio-pitch-correction')


class ReplyReader:
    """Ignore unsolicited events and other replies; retain partial JSON lines."""
    def __init__(self, request_id, limit=MAX_IPC_BYTES):
        self.request_id = request_id
        self.limit = limit
        self.total = 0
        self.buf = bytearray()

    def feed(self, data):
        self.total += len(data)
        if self.total > self.limit:
            raise ValueError('MPV reply exceeds bound')
        self.buf.extend(data)
        while b'\n' in self.buf:
            line, _, rest = self.buf.partition(b'\n')
            self.buf = bytearray(rest)
            try:
                reply = json.loads(line)
            except (UnicodeError, ValueError):
                continue
            if isinstance(reply, dict) and type(reply.get('request_id')) is int and reply.get('request_id') == self.request_id:
                return reply
        return None


class BatchReplyReader:
    """Bounded JSON-lines replies for a single read-only batch. Order is irrelevant."""
    def __init__(self, ids, limit=MAX_IPC_BYTES):
        self.ids=frozenset(ids);self.limit=limit;self.total=0;self.buf=bytearray();self.replies={}
    def feed(self,data):
        self.total+=len(data)
        if self.total>self.limit:raise ValueError('MPV batch exceeds bound')
        self.buf.extend(data)
        while b'\n' in self.buf:
            line,_,rest=self.buf.partition(b'\n');self.buf=bytearray(rest)
            try:reply=json.loads(line)
            except (UnicodeError,ValueError):continue
            if not isinstance(reply,dict):continue
            rid=reply.get('request_id')
            if type(rid) is int and rid in self.ids and rid not in self.replies:
                self.replies[rid]=reply.get('data') if reply.get('error')=='success' else None
        return len(self.replies)==len(self.ids)


def collect_batch_snapshot(get_many, *, navigation_identity=False):
    """A read-only request group bracketed by track identity; no partial samples."""
    props=('path','playlist-pos',*PROPERTIES,'path','playlist-pos')
    values=get_many(props)
    if values is None or len(values)!=len(props):return {}
    path,before=values[:2]
    if not isinstance(path,str) or not path or (path,before)!=tuple(values[-2:]):return {}
    data=dict(zip(PROPERTIES,values[2:-2]));data['path']=path
    meta=data.get('metadata');meta=meta if isinstance(meta,dict) else {};data['metadata']=meta
    data['lyrics']=meta.get('lyrics') or meta.get('LYRICS') or ''
    if navigation_identity and type(before) is int and before>=0:
        proof=get_many(('path','playlist-pos','playlist-count',f'playlist/{before}/id',f'playlist/{before}/playing','path','playlist-pos'))
        if proof and len(proof)==7 and tuple(proof[:2])==tuple(proof[-2:])==(path,before):
            count,entry,playing=proof[2:5]
            if type(count) is int and 2<=count<=10000 and before<count and type(entry) is int and entry>=0 and playing is True:
                data.update(_playlist_entry_id=entry,_playlist_count=count,_playlist_pos=before)
    return data


def select_pipe(pipes, configured=''):
    choices = list(dict.fromkeys(pipes))
    if configured:
        return configured if configured in choices else None
    return choices[0] if len(choices) == 1 else None


def collect_snapshot(get, *, navigation_identity=False):
    """One target, coherent track identity; discard a sample spanning a track change."""
    path = get('path')
    if not isinstance(path, str) or not path:
        return {}
    before = get('playlist-pos')
    data = {prop: get(prop) for prop in PROPERTIES}
    metadata = data.get('metadata')
    if not isinstance(metadata, dict):
        metadata = {}
    data['metadata'] = metadata
    if not (metadata.get('lyrics') or metadata.get('LYRICS')):
        data['lyrics'] = (get('metadata/by-key/lyrics') or get('metadata/by-key/LYRICS') or get('lyrics') or '')
    else:
        data['lyrics'] = metadata.get('lyrics') or metadata.get('LYRICS')
    if path != get('path') or before != get('playlist-pos'):
        return {}
    data['path'] = path
    if navigation_identity and type(before) is int and before >= 0:
        # Fetch only this playlist entry, never an unbounded playlist in a
        # high-frequency status poll. Fail closed if MPV cannot prove identity.
        count = get('playlist-count')
        if type(count) is int and 2 <= count <= 10000 and before < count:
            entry_id = get(f'playlist/{before}/id')
            playing = get(f'playlist/{before}/playing')
            if (type(entry_id) is int and entry_id >= 0 and playing is True and
                    path == get('path') and before == get('playlist-pos')):
                data['_playlist_entry_id'] = entry_id
                data['_playlist_count'] = count
                data['_playlist_pos'] = before
    return data


class SnapshotPoller:
    """Single background poll; old results expire and cannot cross source generations."""
    def __init__(self, fetch, max_age=2.0, clock=time.monotonic):
        self.fetch = fetch
        self.max_age = max_age
        self.clock = clock
        self.job = SingleFlight()
        self.generation = 0
        self.snapshot = {}
        self.updated_at = None
        self.next_poll=0.
        self.retry_delay=.25

    def reset(self):
        self.generation += 1
        self.snapshot = {}
        self.updated_at = None
        self.next_poll=0.
        self.retry_delay=.25

    def close(self):
        self.reset()
        self.job.close()

    def _fetch(self):
        started = self.clock()
        return started, self.fetch()

    def tick(self):
        result = self.job.take()
        if result is not None:
            generation, value = result
            if generation == self.generation and value is not None:
                started, data = value
                self.snapshot = data if isinstance(data, dict) else {}
                self.updated_at = started
                if self.snapshot:
                    self.retry_delay=.25;self.next_poll=0.
                else:
                    self.next_poll=self.clock()+self.retry_delay
                    self.retry_delay=min(2.,self.retry_delay*2)
        if self.clock()>=self.next_poll:self.job.submit(self.generation, self._fetch)
        return self.current()

    def current(self):
        if self.updated_at is None or self.clock() - self.updated_at > self.max_age:
            return {}
        return dict(self.snapshot)
