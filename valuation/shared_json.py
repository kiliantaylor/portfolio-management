"""Load and save a JSON record that more than one thread changes, without losing anyone's change.

Why (2026-12-22): name_updates.json was read as damaged after two saves overlapped. Measured between two containers the same day
(thread-guard/overlap_saves_1222/probe.py, FIX.md): no lock works on this mount (both machines win an O_EXCL create, a mkdir and a
flock), a rewrite is seen elsewhere 2 to 11 s later, and after two machines write one file at once each can go on reading its own
version. A file written once, under a name nobody else uses, was never lost.

    R = shared_json.load(PATH)          # a dict; change it as usual
    shared_json.save(R)                 # only what this caller changed is saved; returns the entries not saved (see below)
    shared_json.save(R, strict=True)    # for a single command: nothing is written and it exits if an entry was changed meanwhile
    shared_json.update(load, change)    # change(record) saved whole; done again on the newer record when somebody else saved in between

Beside PATH, PATH.d/ holds changes (what one save changed) and snapshots (the whole record, plus which changes it includes and what is
known of earlier values), each written once and never rewritten. The record is the newest snapshot with every later change on top, in
time order. PATH itself is a copy for code that reads it directly.
An ENTRY is the value at the depth given in DEPTH, always kept whole. A list at or above that depth is kept row by row.
  Somebody else changed an entry between load and save: theirs stays, ours is not saved, and it is named.
  Two machines changed one entry before either could see the other: the later change stays, and loading names the entry.
  PATH edited by hand or by other code: an entry no save here has changed is taken up at once. On an entry a save here has changed, an
  old view of the file and a real edit can look alike, so the difference is HELD: named on every load, PATH left as it is, until `take`
  or `discard` answers it. Better: change these records through load and save.
  A save whose change file is late looks the same (2026-12-22: the mount gave a save's new bytes with the file's old time, and Abbott's
  own save was held), so a difference is held only after this machine has seen the same content for SETTLE; and a held item goes by
  itself once a later change or snapshot lists the bytes it was read from among those a save made (`made`; `wrote` also has bytes only read).
  PATH put back to exactly an earlier version is read as an old view and not noticed: put old values back through load and save.
fold() (nightly.py, beside shared_log) makes a new snapshot and removes the changes an earlier day's snapshot already includes.

  python3 shared_json.py status PATH               changes kept, snapshots, held items, entries two machines changed at once
  python3 shared_json.py take PATH [CODE ...]      the held edit was meant: it is saved. Without a code: the list
  python3 shared_json.py discard PATH [CODE ...]   it was not (an old copy): the record keeps its value
Tests: python3 valuation/test_shared_json.py"""
import copy, datetime as dt, difflib, glob, hashlib, json, os, sys, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
try: import fscache; fscache.wide_glob()   # and with it every script that reads a shared file: round folders searched side by side (2026-12-24)
except ImportError: pass   # a test's copy of this file alone
ROOT = os.path.dirname(HERE)
DEPTH = {  # file name -> how many keys down an entry is
    'name_updates.json': 2, 'model_sheets.json': 2, 'earnings_reruns.json': 2, 'driver_news.json': 2, 'shared_inputs.json': 4,
    'driver_sensitivity.json': 2, 'multiple_remark.json': 2, 'preprint_log.json': 2, 'guide_call_log.json': 2, 'eps_bridge.json': 1,
    'eps_tieout.json': 1, 'zacks_basis.json': 1, 'deal_filings.json': 2, 'deal_targets.json': 1, 'company_print_dates.json': 1,
    'event_post.json': 1, 'review_errors.json': 2, 'bench.json': 1, 'tape_hold.json': 2, 'trades.json': 1,
    'review_settings.json': 2}
ROW_ID = {'trades.json': ('fill_id',)}  # list rows that say which event they are: the same id is the same row, corrected
ABSENT = '-'
SETTLE = 45  # source: runlock.py SETTLE, the wait this project already uses for files to reach every machine (11.4 s was the longest of 15 measured 2026-12-22)
_SAID = set()
PLAIN = sys.platform == 'emscripten' or os.path.exists(os.path.join(ROOT, 'slice.json'))  # True: read and write only the plain file: the live page
# job's copy and the page's own Python (one process owns the files there), and last_step.head_reads, which shows a check the committed files
_CACHE = {}  # write-once files already read by this process


class Unreadable(ValueError):
    """The record is there but does not parse, and there is no snapshot to use instead."""


class Doc(dict):
    """The loaded record, with what it looked like when loaded."""
    path = was = depth = None


def _dumps(v): return json.dumps(v, sort_keys=True, default=str)
def _h(v): return hashlib.md5(_dumps(v).encode()).hexdigest()[:16]
def _hb(b): return hashlib.md5(b).hexdigest()[:16]
def _k(p): return json.dumps(list(p))
def _say(m):
    if m not in _SAID: _SAID.add(m); print(f'shared_json: {m}', file=sys.stderr)  # once per run
def _stamp(t): return time.strftime('%Y%m%dT%H%M%S', time.gmtime(t)) + f'.{int(t * 1e6) % 1000000:06d}'
def _name(t=None): return f'{_stamp(t or time.time())}-{os.getpid()}-{uuid.uuid4().hex[:10]}'
def _today(): return dt.datetime.now(dt.timezone.utc).date().isoformat()


# ------------------------------------------------------------------ entries
def flat(d, depth, at=()):
    """{path: value} for every entry; an empty dict above the depth is an entry of its own."""
    out = {}
    for k, v in d.items():
        if depth > 1 and isinstance(v, dict) and v: out.update(flat(v, depth - 1, at + (k,)))
        else: out[at + (k,)] = v
    return out


def _at(d, p):
    for k in p:
        if not isinstance(d, dict) or k not in d: return ABSENT, False
        d = d[k]
    return d, True


def _put(d, p, v):
    for k in p[:-1]:
        if not isinstance(d.get(k), dict): d[k] = {}
        d = d[k]
    if v == {} and isinstance(d.get(p[-1]), dict): return  # "empty" means its entries went, each by its own removal
    d[p[-1]] = copy.deepcopy(v)


def _drop(d, p):
    for k in p[:-1]:
        d = d.get(k)
        if not isinstance(d, dict): return
    d.pop(p[-1], None)


def _vh(d, p):
    v, ok = _at(d, p)
    return _h(v) if ok else ABSENT


def _row_ops(a, b):
    """Rows removed, edited in place and added that turn list a into b, or None when rows repeat or only moved."""
    A, B = [_h(x) for x in a], [_h(x) for x in b]
    if len(set(A)) != len(A) or len(set(B)) != len(B): return None
    ops = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if tag == 'equal': continue
        n = min(i2 - i1, j2 - j1)  # a row that stands where another went is that row edited
        ops += [dict(edit=A[i1 + i], row=b[j1 + i]) for i in range(n)]
        ops += [dict(cut=A[i]) for i in range(i1 + n, i2)]
        ops += [dict(row=b[j], after='end' if j2 == len(b) else B[j - 1] if j else 'start') for j in range(j1 + n, j2)]
    return ops if _rows(a, ops) == b else None


def _row_sets(a, b):
    """As _row_ops for two versions whose rows may also stand in another order: only which rows went and which came."""
    A, B = [_h(x) for x in a], [_h(x) for x in b]
    if len(set(A)) != len(A) or len(set(B)) != len(B): return None
    return [dict(cut=x) for x in A if x not in B] + [dict(row=r, after='end') for x, r in zip(B, b) if x not in A]


def _rows(a, ops):
    out = list(a); H = [_h(x) for x in out]
    for o in ops:
        if 'cut' in o or 'edit' in o:
            old = o.get('cut') or o['edit']; new = _h(o['row']) if 'edit' in o else None
            if old in H:
                i = H.index(old)
                if new is None or new in H: del out[i], H[i]
                else: out[i], H[i] = copy.deepcopy(o['row']), new
            continue
        h = _h(o['row'])
        if h in H: continue
        i = 0 if o['after'] == 'start' else H.index(o['after']) + 1 if o['after'] in H else len(H)
        out.insert(i, copy.deepcopy(o['row'])); H.insert(i, h)
    return out


def diff(old, new, depth):
    """The changes that turn old into new, one per entry."""
    A, B = flat(old, depth), flat(new, depth); out = []
    for p, v in A.items():
        if p not in B and not (v == {} and isinstance(_at(new, p)[0], dict)): out.append(dict(p=list(p), was=_h(v), gone=True))
    for p, v in B.items():
        if p in A and _dumps(A[p]) == _dumps(v): continue
        w = A.get(p)
        if v == {} and p not in A and isinstance(_at(old, p)[0], dict): continue  # its entries went, each listed above
        r = _row_ops(w, v) if isinstance(w, list) and isinstance(v, list) else None
        if r is not None: out.append(dict(p=list(p), rows=r))
        else: out.append(dict(p=list(p), was=_h(w) if p in A else ABSENT, now=v))
    return out


# ------------------------------------------------------------------ the kept files
def kept(path): return path + '.d'


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = f'{path}.{os.getpid()}-{uuid.uuid4().hex[:8]}.tmp'
    with open(tmp, 'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def _open(path):
    """The file as it is on the disk now: fscache.py hands an open with an opener through instead of answering from memory."""
    return open(path, 'rb', opener=lambda p, flags: os.open(p, flags))


def _list(d):
    F = sys.modules.get('fscache')
    if F: F.forget_listing(d)  # another thread may have saved since this run first looked
    return os.listdir(d)


def _once(d, n):
    p = os.path.join(d, n)
    if p not in _CACHE:
        for i in range(3):
            try:
                with _open(p) as f: _CACHE[p] = json.loads(f.read())
                break
            except FileNotFoundError: return None  # folded away since the folder was listed
            except (OSError, ValueError) as e:
                if i == 2: _say(f'{p} cannot be read yet ({type(e).__name__}); it is left for the next reader'); return None
                time.sleep(.5)
    return _CACHE[p]


def _side(f, xs, n=32):
    """[f(x) for x in xs], n side by side: the shared folder takes 0.085 s for each file nobody here has read (2026-12-28). source: 32 as fscache.py; speed only"""
    if len(xs) < 2: return [f(x) for x in xs]  # source: one file has nothing to run beside
    jobs = []
    try:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(min(n, len(xs))) as ex:
            for x in xs: jobs.append(ex.submit(f, x))
    except RuntimeError: pass  # the program is ending: Python starts no more threads then, and a save at that point was lost (2026-12-28). The rest is done here, one by one
    return [j.result() for j in jobs] + [f(x) for x in xs[len(jobs):]]


def _names(d):
    try: n = _list(d)
    except FileNotFoundError: return [], []
    return sorted(x for x in n if x.startswith('change-') and x.endswith('.json')), sorted(x for x in n if x.startswith('snapshot-') and x.endswith('.json'))


def _disk(path):
    """(bytes, when that same copy was written), or (None, None)."""
    try:
        with _open(path) as f:
            try: at = os.fstat(f.fileno()).st_mtime
            except OSError: at = os.path.getmtime(path)  # last_step.head_reads hands over the saved version, with no file behind it
            return f.read(), at
    except FileNotFoundError: return None, None


def _change(d, x):
    """Lays one change on d."""
    p = tuple(x['p'])
    if 'rows' in x: v = _at(d, p)[0]; _put(d, p, _rows(v if isinstance(v, list) else [], x['rows']))
    elif x.get('gone'): _drop(d, p)
    else: _put(d, p, x['now'])


def _now(x): return ABSENT if x.get('gone') else _h(x['now'])


class _State:
    """The record as this machine can know it now."""
    def __init__(self, path, depth, waited=None):
        self.path, self.depth = path, depth
        raw, self.at = _disk(path)  # before the change files are listed: a save writes its change first, so one landing in between is explained
        d = kept(path); changes, snaps = ([], []) if PLAIN else _names(d); S = None
        for self.snap in reversed(snaps):
            S = _once(d, self.snap)
            if S: break
        else: self.snap = None
        S = copy.deepcopy(S) if S else dict(doc={}, holds=[], wrote=[], past={}, last={}, added={}, cut={}, settled=[])
        self.names = set(changes)
        self.doc, self.wrote, self.made, self.settled = S['doc'], set(S['wrote']), set(S.get('made', ())), set(S['settled'])
        self.past = {k: set(v) for k, v in S['past'].items()}  # entry -> values it had before
        self.last, self.added, self.cut = S['last'], S['added'], S['cut']  # entry -> time of its last change; list -> {row: time added / cut}
        self.changes, self.overlaps, self.outside, self.fresh, self.held = [], [], [], [], {}
        self.raw = raw; bad = own = None
        if raw is not None:
            try: own = json.loads(raw)
            except ValueError as e: bad = e
            if bad is None and not isinstance(own, dict): raise Unreadable(f'{path} is not a record of named entries')
        if self.snap is None:
            if bad: raise Unreadable(f'{path} does not parse ({str(bad)[:120]}) and has no snapshot; left as it is')
            self.doc = copy.deepcopy(own) if own is not None else {}
        self.exists = raw is not None or self.snap is not None or bool(changes)
        _side(lambda n: _once(d, n), [n for n in changes if n not in S['holds'] and os.path.join(d, n) not in _CACHE])  # read into _CACHE for the loop below
        for n in changes:
            if n in S['holds']: self.changes.append(n); continue
            c = _once(d, n)
            if not c: continue
            self.changes.append(n); self.fresh.append(n); self.wrote |= set(c['wrote']); self.made |= set(c.get('made', ())); self.settled |= set(c['settles'])
            for x in c['changes']: self.apply(x, n[len('change-'):], c.get('outside'))
        self.unknown = self.snap is not None and own is not None and _hb(raw) not in self.wrote
        if self.snap and bad: _say(f'{path} does not parse ({str(bad)[:80]}); its snapshot and kept changes are used')
        if self.snap and not PLAIN:
            for n in _list(d):  # held items found by any machine, whatever has happened to the plain file since
                i = n.removeprefix('held-').removesuffix('.json')
                if n == f'held-{i}.json' and i not in self.settled: self.held[i] = _once(d, n)
        self.young = self.unknown and time.time() - self.at < SETTLE and _hb(raw) != waited  # see _state: judged only once it has had time to be explained
        self.judged = raw is not None and _hb(raw) == waited
        late = {i for i, x in self.held.items() if x and x.get('file') in self.made}  # a save here made those very bytes: no edit by hand
        self.settled |= late; self.held = {i: x for i, x in self.held.items() if i not in late}
        if self.unknown and not self.young: self.take_up(own)
        self.held = {i: x for i, x in self.held.items() if x and i not in self.settled and not self.done(x)}

    def apply(self, x, when, outside=False):
        p = tuple(x['p']); k = _k(p)
        if 'rows' in x:
            A, C = self.added.setdefault(k, {}), self.cut.setdefault(k, {})
            for o in x['rows']:
                if 'cut' in o or 'edit' in o: C[o.get('cut') or o['edit']] = when
                if 'row' in o: A[_h(o['row'])] = when
            _change(self.doc, x); return
        if when < self.last.get(k, ''): return  # older than what the snapshot already holds for this entry
        cur, now, past = _vh(self.doc, p), _now(x), self.past.setdefault(k, set()); past |= {cur, x['was']}; past.discard(now)
        if cur not in (x['was'], now) and not outside: self.overlaps.append(dict(entry=' / '.join(p), when=when, replaced=_at(self.doc, p)[0], kept=x.get('now', ABSENT)))
        _change(self.doc, x); self.last[k] = when

    def done(self, x):
        """The record already is as this held item would make it."""
        p = tuple(x['p'])
        if 'rows' not in x: return _vh(self.doc, p) == _now(x)
        v = _at(self.doc, p)[0]; H = {_h(r) for r in v} if isinstance(v, list) else set(); o = x['rows'][0]
        return (o.get('cut') or o.get('edit')) not in H and ('row' not in o or _h(o['row']) in H)

    def take_up(self, own):
        """Sorts what the plain file has otherwise than the record: taken up, an old view, or held (see the top)."""
        when = _stamp(self.at)
        for x in diff(self.doc, own, self.depth):
            p = tuple(x['p']); k = _k(p); A, C = self.added.get(k, {}), self.cut.get(k, {}); cur = _at(self.doc, p)[0]; hold = []
            if 'rows' not in x and isinstance(cur, list) and isinstance(x.get('now'), list):  # the same rows in another order
                r = _row_sets(cur, x['now'])
                if r is not None: x = dict(p=x['p'], rows=r)
            if 'rows' in x:
                ops = []; sure = []; ids = ROW_ID.get(os.path.basename(self.path), ()); R = {_h(r): r for r in cur} if isinstance(cur, list) else {}
                for o in x['rows']:
                    old = o.get('cut') or o.get('edit')
                    if old and A.get(old, '') > when:  # added here after the file was written: the file can't have it
                        if 'cut' in o: continue
                        o = dict(row=o['row'], after='end'); old = None
                    if not old and C.get(_h(o['row']), '') > when: continue  # removed here after the file was written
                    new = _h(o['row']) if 'edit' in o else None
                    if new and new not in A and new not in C and (old not in A or any(o['row'].get(i) and o['row'].get(i) == R[old].get(i) for i in ids)): sure.append(o)
                    else: ops.append(o)  # above: a content the record never had, for a row every copy has or with the same id: no old copy makes that
                if sure: y = dict(x, rows=sure); self.outside.append((y, when)); self.apply(y, when, True)
                if not ops: continue
                if not A and not C or all('cut' not in o and 'edit' not in o and _h(o['row']) not in C for o in ops): x = dict(x, rows=ops)
                else: hold = [dict(p=x['p'], rows=[o]) for o in ops]
            elif k in self.last:
                if _now(x) in self.past.get(k, ()) and self.last[k] > when: continue
                hold = [x]
            if not hold: self.outside.append((x, when)); self.apply(x, when, True); continue
            for y in hold:
                y = {a: b for a, b in y.items() if a != 'was'}; same = [i for i, z in self.held.items() if {a: b for a, b in (z or {}).items() if a not in ('when', 'file')} == y]
                i = _h([y, when]); y.update(when=when, file=_hb(self.raw))
                if i in self.settled or same: continue
                if not self.judged: self.young = True; continue  # see _state: a late save looks the same, whatever the file's time says
                self.held[i] = y
                try: _write(os.path.join(kept(self.path), f'held-{i}.json'), json.dumps(y).encode())  # so that the edit outlives this copy of the file
                except OSError as e: _say(f'{self.path}: held item not kept ({e})')

    def items(self):
        """{code: (id, text)} of what is held. The code covers both values, so it never answers for a value nobody was shown."""
        out = {}; cut_ = lambda v: (t := json.dumps(v, default=str))[:120] + ('...' if len(t) > 120 else '')  # source: step_ok.py cuts a quoted text at 120; only what is shown, the code covers the whole value
        for i, x in self.held.items():
            v = _at(self.doc, tuple(x['p']))[0]; at = ' / '.join(x['p'])
            if 'rows' in x:
                o = x['rows'][0]; old = o.get('cut') or o.get('edit'); v = next((r for r in v if _h(r) == old), ABSENT) if isinstance(v, list) and old else ABSENT
                t = f"{at}: row {'removed' if 'cut' in o else 'edited' if 'edit' in o else 'added'} by hand; record {cut_(v)}; file {cut_(o['row']) if 'row' in o else 'no such row'}"
            else: t = f"{at}: record {cut_(v)}; file {'has no such entry' if x.get('gone') else cut_(x['now'])}"
            out[_h([i, v])[:6]] = (i, t)
        return out

    def snapshot(self, wrote=()):
        if self.raw is not None and not self.held: self.wrote.add(_hb(self.raw))
        S = dict(doc=self.doc, holds=self.changes, wrote=sorted(self.wrote | set(wrote)), made=sorted(self.made | set(wrote)), past={k: sorted(v) for k, v in self.past.items() if v}, last=self.last, added=self.added, cut=self.cut,
                 settled=sorted(self.settled), day=_today())
        _write(os.path.join(kept(self.path), f'snapshot-{_name()}.json'), json.dumps(S).encode())

    def commit(self, changes, settles=(), order=None):
        """Keeps an outside edit that was taken up, then these changes, then writes the plain file (not while anything is held)."""
        d = kept(self.path); n = _name()
        if not PLAIN and self.snap is None: self.snapshot()
        if self.outside:
            _write(os.path.join(d, f'change-{_name(self.at)}.json'), json.dumps(dict(changes=[x for x, _ in self.outside], wrote=[], settles=[], outside=True)).encode())
        for x in changes: self.apply(x, n)
        self.settled |= set(settles); self.held = {i: x for i, x in self.held.items() if i not in self.settled and not self.done(x)}
        out = None if self.held else _layout(self.raw, order(self.doc) if order else self.doc)
        wrote = [_hb(b) for b in (out, self.raw) if b is not None] if out is not None else []
        self.names.add(f'change-{n}.json')
        if not PLAIN: _write(os.path.join(d, f'change-{n}.json'), json.dumps(dict(changes=changes, wrote=wrote, made=[h for h in wrote[:1] if self.raw is None or h != _hb(self.raw)], settles=sorted(settles))).encode())
        if out is not None: _write(self.path, out)


def _state(path, depth):
    """_State, but a plain file written moments ago that no kept change accounts for may be another machine's save whose change file
    is still on its way: wait for that until the file is SETTLE old before reading it as edited by hand. The mount can give new bytes with
    an old time, so what would be held also waits until the same content has been seen here for SETTLE."""
    first = {}; waited = None  # a file dated ahead of this clock never gets old: the same copy seen for SETTLE is judged too
    while True:
        s = _State(path, depth, waited)
        if not s.young: return s
        h = _hb(s.raw); t = first.setdefault(h, time.monotonic())
        if time.monotonic() - t >= SETTLE: waited = h; continue
        time.sleep(1)


def _layout(raw, doc):
    """doc as bytes, in the layout the file has (indent, plain or escaped letters, final newline); indent 1 for a new file."""
    lines = (raw or b'{\n "').split(b'\n', 2)
    ind = len(lines[1]) - len(lines[1].lstrip(b' ')) if len(lines) > 1 and lines[1].strip() else None if raw else 1
    t = json.dumps(doc, indent=ind, ensure_ascii=not (raw and any(c > 127 for c in raw)), default=str)  # source: ASCII ends at 127 (RFC 20)
    return (t + ('\n' if raw and raw.endswith(b'\n') else '')).encode()


def _depth(path, depth): return depth or DEPTH[os.path.basename(path)]


# ------------------------------------------------------------------ load, save
def _tell(s):
    for o in s.overlaps: _say(f"{s.path}: two threads changed {o['entry']} at the same moment; the later change is kept")
    for c, (_, t) in s.items().items(): _say(f"{s.path} was edited by hand where saves have changed it, HELD {c}: {t}. Meant: python3 {__file__} take {s.path} {c}   An old copy: discard instead of take")


def load(path, default=None, depth=None):
    """The record, or a copy of default when there is none. Raises Unreadable on a damaged file with no snapshot."""
    depth = _depth(path, depth); s = _state(path, depth); D = Doc(s.doc if s.exists else copy.deepcopy(default or {})); _tell(s); D.held = {c: t for c, (_, t) in s.items().items()}
    D.path, D.depth, D.was = path, depth, copy.deepcopy(s.doc)
    return D


def save(doc, strict=False, order=None, whole=False):
    """Saves what changed since load. Returns the entries NOT saved because somebody else changed them meanwhile (also printed);
    strict: writes nothing and exits instead. whole: writes nothing and returns them. order(dict) -> dict sets the key order of the plain file."""
    path = doc.path; now = json.loads(json.dumps(doc, default=str)); mine = diff(doc.was, now, doc.depth)
    if not mine: return []
    s = _state(path, doc.depth); lost = []; keep = []
    for x in mine:
        p = tuple(x['p'])
        if 'rows' in x:
            v = _at(s.doc, p)[0]; H = {_h(r) for r in v} if isinstance(v, list) else set()
            gone = [o for o in x['rows'] if 'edit' in o and o['edit'] not in H and _h(o['row']) not in H]
            if gone: lost.append(' / '.join(p)); x = dict(x, rows=[o for o in x['rows'] if o not in gone])
            if x['rows']: keep.append(x)
        elif _vh(s.doc, p) in (x['was'], _now(x)): keep.append(x)
        else: lost.append(' / '.join(p))
    if lost and whole and not strict: return lost
    if lost:
        m = f"{path}: {', '.join(lost)} changed by another thread since it was read; that change stays and this one is not saved"
        if strict: sys.exit(m + '. Nothing was written: run the command again.')
        _say(m)
    if keep: s.commit(keep, order=order)
    while keep and not PLAIN and set(_names(kept(path))[0]) - s.names:  # somebody saved during this save: the plain file may lack theirs
        s = _state(path, doc.depth)
        if s.held or s.raw is None or _dumps(json.loads(s.raw)) == _dumps(s.doc): break
        s.commit([], order=order)
    doc.was = now
    return lost


def update(read, change, order=None):
    """Loads with read(), applies change(record) and saves it, all or nothing; when somebody else changed one of its entries in between, again on the newer
    record, until it is saved. Returns what change returned. change must work everything out from the record it is given; raising or exiting saves nothing."""
    while True:
        doc = read(); r = change(doc)
        if not save(doc, order=order, whole=True): return r


def settle(path, codes, meant, depth=None):
    """Answers held items: meant saves the edit, otherwise the record keeps its value. Returns what is still held."""
    s = _state(path, _depth(path, depth)); I = s.items(); bad = [c for c in codes if c not in I]
    if bad: raise SystemExit(f"{path}: nothing held under {', '.join(bad)} (a code changes when the record's value does); held now: {json.dumps({c: t for c, (_, t) in I.items()}, indent=1)}")
    ids = [I[c][0] for c in codes]; ch = []
    for i in ids if meant else ():
        x = {k: v for k, v in s.held[i].items() if k not in ('when', 'file')}
        ch.append(x if 'rows' in x else dict(x, was=_vh(s.doc, tuple(x['p']))))
    if ids: s.commit(ch, ids)
    return {c: t for c, (_, t) in s.items().items()}


# ------------------------------------------------------------------ housekeeping
def fold(path, depth=None):
    """A new snapshot when there is anything new, the plain file brought up to it (not while anything is held), and changes an earlier
    day's snapshot includes removed. Returns {folded, removed, overlaps, outside, held}."""
    depth = _depth(path, depth); d = kept(path); s = _state(path, depth)
    if s.snap is None and not s.changes: return None
    outside = [' / '.join(x['p']) for x, _ in s.outside]
    if s.outside: s.commit([]); s = _state(path, depth)
    try: same = s.raw is not None and _dumps(json.loads(s.raw)) == _dumps(s.doc)
    except ValueError: same = False
    out = None
    if not same and not s.held:
        try: import keep_order; doc = keep_order.ordered(path, s.doc)
        except Exception: doc = s.doc
        out = _layout(s.raw, doc)
    if s.fresh or out: s.snapshot([_hb(out)] if out else [])
    if out: _write(path, out)
    old = [n for n in _names(d)[1] if (_once(d, n) or {}).get('day', _today()) < _today()]; gone = []
    if old:
        O = _once(d, old[-1]); gone = [n for n in O['holds'] + [f'held-{i}.json' for i in O['settled']] if os.path.exists(os.path.join(d, n))] + old[:-1]
        def drop(n):
            try: os.remove(os.path.join(d, n))
            except FileNotFoundError: pass
        _side(drop, gone)
    return dict(folded=len(s.fresh), removed=len(gone), overlaps=s.overlaps, outside=outside, held={c: t for c, (_, t) in s.items().items()})


def fold_all(root=None):
    """nightly.py: every record in DEPTH that has kept changes. Returns {file: result}."""
    root = root or ROOT
    D = [d for d in sorted(glob.glob(f'{root}/valuation/data/*.json.d') + glob.glob(f'{root}/valuation/driver_models/*.json.d') + glob.glob(f'{root}/valuation/runs/*/multiple_remark.json.d')) if os.path.basename(d)[:-2] in DEPTH]
    return dict(zip([os.path.relpath(d[:-2], root) for d in D], _side(lambda d: fold(d[:-2]), D, 8)))  # each record has its own files; source: 8, speed only


if __name__ == '__main__':
    sys.path.insert(0, HERE); import cli_words; cli_words.only('status PATH', 'take PATH [TEXT ...]', 'discard PATH [TEXT ...]')
    c, p = sys.argv[1:3]
    if c != 'status': print(json.dumps(dict(still_held=settle(p, sys.argv[3:], c == 'take')), indent=1))
    else:
        s = _state(p, _depth(p, None)); print(json.dumps(dict(changes=len(s.changes), not_in_a_snapshot=len(s.fresh), snapshot=s.snap, held={k: t for k, (_, t) in s.items().items()},
                                                              changed_at_once=s.overlaps), indent=1, default=str))
