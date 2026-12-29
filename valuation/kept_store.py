"""Where keep.py's saved results lie: many results in one bundle, each readable under the name it always had.

    python3 valuation/kept_store.py count                 files and folders in the project folder against the platform's limit
    python3 valuation/kept_store.py pack [--apply] [--checked BUNDLE ...]
                                                          removes what a bundle from ANOTHER machine holds, then bundles the other single files older than SETTLED and small
                                                          bundles (dry run without --apply). --checked: bundles `pack` made on this machine that `check` read whole on another one
    python3 valuation/kept_store.py check BUNDLE ...      every file in these bundles is read whole against the zip's own checksum (not against the originals)
    python3 valuation/kept_store.py get NAME [TO]         one saved file out of its bundle, under its old name (usage/kept/..., usage/once/... or usage/linked_lists/...)

Why (2026-12-29): keep.py wrote two files for each step, 26,000 in two days, and the project folder reached the platform's limit of 50,000 files and folders, so that
no thread could save a new file. Now a run writes into a folder of its own on the local disk (the spool) and once.py puts it into one zip under usage/kept/bundles/
while the run goes on, every FLUSH_S, and at its end. NOTHING IS THROWN AWAY (Kilian 2026-12-25): a single file or a smaller bundle goes only when a bundle in the project
folder holds the same bytes under the same name, and that bundle was read whole on a machine that did not write it: a machine reads its own writes from memory (400 MB in 0.7 s,
2026-12-29), and a write refused for lack of room can look saved there. So a night's bundles are written by one run and the originals go in the next. A result over BIG stays a file of its own.
Tests: python3 valuation/test_kept_store.py"""
import collections, concurrent.futures as cf, contextlib, glob, hashlib, io, json, os, pickle, shutil, sys, tempfile, threading, time, zipfile

LIVE = '/mnt/project-files'


def _machine():
    with open('/proc/sys/kernel/random/boot_id') as f: return f.read()[:8]


STORE = os.environ.get('KEEP_STORE') or f'{LIVE}/usage/kept'
BIG = 10_000_000        # bytes; source: 65 of the 26,352 results of 2026-12-29 are larger and hold most of the room, so they gain nothing from a bundle
FULL = 200_000_000      # bytes in a bundle before the next one is begun: 5 GB make about 30 bundles; speed only
FLUSH_S = 60            # source: keep.py SLOW_S, the project's line for a long step. A run's results reach the project folder at least this often, so that a lost machine loses no more
SETTLED = 15 * FLUSH_S  # source: many times the two waits here, FLUSH_S and AFTER_WRITE_S; safety only. Seconds without a change before a single file is packed: its writer is done with it
AFTER_WRITE_S = 12      # source: the platform's rule for the shared folder, read a file again about ten seconds after writing it
PACKED = b'packed from single files'   # in a bundle that pack() made
STORE_NAME = '.store'   # in a run's own folder: the store it belongs to
MACHINE = _machine()    # part of each bundle's name: who wrote it
READERS = 32            # source: once.py states(), the same count for this network folder, speed only
LIMIT = 50_000          # source: the platform's own limit on files in a project folder; folders count too (47,191 files and 2,599 folders stood at 49,870 on 2026-12-29)
WARN_LEFT = 10_000      # the warning starts here, where thread-guard's room_guard.py (RESERVE) begins to hold the rest for ordinary saves


def bundles_dir(store): return os.path.join(store, 'bundles')


def sha(b): return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- reading
class Shelf:
    """The bundles of one store, and what each holds. A bundle never changes once it is there, so its list is read once per machine."""
    def __init__(s, store): s.store, s.lists, s.at, s.dirs, s.lock = store, {}, {}, {}, threading.RLock()

    def _list(s, n):
        p = os.path.join(bundles_dir(s.store), n)
        try: size = os.path.getsize(p)
        except OSError: return None
        c = os.path.join(tempfile.gettempdir(), f'kept_lists_{os.getuid()}', sha(f'{p} {size}'.encode())[:24])
        try:
            with open(c) as f: return json.load(f)
        except (OSError, ValueError): pass
        try:
            with zipfile.ZipFile(p) as z: names = z.namelist()
        except (OSError, zipfile.BadZipFile): return None   # being replaced, or not a bundle: looked at again next time
        try:
            os.makedirs(os.path.dirname(c), mode=0o700, exist_ok=True); t = f'{c}.{os.getpid()}_{threading.get_ident()}'
            with open(t, 'w') as f: json.dump(names, f)
            os.replace(t, c)
        except OSError: pass
        return names

    def look(s):
        """Reads the lists of bundles not seen yet, and forgets bundles that are gone."""
        with s.lock:
            try: now = {n for n in os.listdir(bundles_dir(s.store)) if n.endswith('.zip')}
            except OSError: now = set()
            new = sorted(now - s.lists.keys())
            if now >= s.lists.keys() and not new: return
            try:
                if len(new) < 2: raise RuntimeError
                with cf.ThreadPoolExecutor(READERS) as ex: got = list(ex.map(s._list, new))
            except RuntimeError: got = [s._list(n) for n in new]   # one, or the script is ending: Python starts no more threads then
            s.lists = {n: l for n, l in s.lists.items() if n in now} | {n: l for n, l in zip(new, got) if l is not None}
            s.at = {m: n for n, l in s.lists.items() for m in l}; s.dirs = {}
            for m in s.at: s.dirs.setdefault(os.path.dirname(m), []).append(m)

    def read(s, rel):
        for again in (False, True):
            if again: s.look()   # the bundle it was in may have gone into a larger one
            n = s.at.get(rel)
            if n is None: continue
            try:
                with zipfile.ZipFile(os.path.join(bundles_dir(s.store), n)) as z: return z.read(rel)
            except (OSError, KeyError, zipfile.BadZipFile): s.lists.pop(n, None)
        raise FileNotFoundError(os.path.join(s.store, rel))


_shelves = {}


def shelf(store=None):
    store = store or STORE
    if store not in _shelves: _shelves[store] = Shelf(store); _shelves[store].look()
    return _shelves[store]


def spool(): return os.environ.get('KEEP_SPOOL')


def folders():
    """The names of all functions that have something saved, with what left/ holds as 'left/NAME'."""
    out = set()
    for d in filter(None, (STORE, spool())):
        try: out |= {n for n in os.listdir(d) if n != 'bundles'}
        except OSError: pass
        try: out |= {'left/' + n for n in os.listdir(os.path.join(d, 'left'))}
        except OSError: pass
    for m in shelf().at: a, _, b = m.partition('/'); out.add(m if a == 'left' else a)
    return out


def records(rel):
    """The names (under the store) of the labels that begin with this, newest first."""
    d, b = os.path.split(rel); out = set()
    for top in filter(None, (STORE, spool())):
        try: out |= {f'{d}/{n}' for n in os.listdir(os.path.join(top, d)) if n.startswith(b + '_') and n.endswith('.json')}
        except OSError: pass
    out |= {m for m in shelf().dirs.get(d, ()) if m.startswith(rel + '_') and m.endswith('.json')}
    return sorted(out, reverse=True)


def open_(rel):
    """A saved file to read, by its name under the store, wherever it lies now."""
    for top in filter(None, (spool(), STORE)):
        try: return open(os.path.join(top, rel), 'rb')
        except OSError: pass
    return io.BytesIO(shelf().read(rel))


def rel_of(path):
    """The name under the store of a path that keep.py gave out, on either name of the project folder."""
    for top in filter(None, (STORE, os.path.realpath(STORE), spool())):
        if path.startswith(top + '/'): return path[len(top) + 1:]
    return None


# ---------------------------------------------------------------- writing
def _single(src, dst):
    """Copies one file into the store whole: under another name first, compared, then renamed."""
    os.makedirs(os.path.dirname(dst), exist_ok=True); t = f'{dst}.{os.getpid()}.tmp'; shutil.copyfile(src, t)
    if os.path.getsize(t) != os.path.getsize(src): os.remove(t); raise OSError(f'{dst} was not kept whole')
    os.replace(t, dst)


def _bundle(items, store, comment=b''):
    """One bundle of [(name, function giving its bytes)] in the store; returns (its path, {name: hash}). Made on the local disk, so the store never shows half of one."""
    os.makedirs(bundles_dir(store), exist_ok=True); fd, t = tempfile.mkstemp(prefix='kept_bundle_'); os.close(fd); hashes = {}
    try:
        with zipfile.ZipFile(t, 'w', zipfile.ZIP_STORED, allowZip64=True) as z:
            z.comment = comment
            for rel, get in items: b = get(); hashes[rel] = sha(b); z.writestr(zipfile.ZipInfo(rel, time.gmtime()[:6]), b)
        dst = os.path.join(bundles_dir(store), f'{time.strftime("%Y-%m-%d", time.gmtime())}_{time.time_ns()}_{os.getpid()}_{MACHINE}.zip'); _single(t, dst)
        return dst, hashes
    finally: os.remove(t)


def _read(p):
    with open(p, 'rb') as f: return f.read()


class Spool:
    """A run's own folder for what it saves; its content goes into the store every FLUSH_S and at the end."""
    def __init__(s, store, quiet=contextlib.nullcontext):
        """quiet: what the flushing runs inside, for a script whose own reads and writes are recorded."""
        s.store, s.quiet, s.dir, s.done, s.parts, s.lock, s.over = store, quiet, tempfile.mkdtemp(prefix=f'keep_spool_{os.getpid()}_'), set(), [], threading.Lock(), threading.Event()
        with open(os.path.join(s.dir, STORE_NAME), 'w') as f: f.write(store)
        s._adopt()
        s.thread = threading.Thread(target=s._go, daemon=True); s.thread.start()

    def _adopt(s):
        """The folder of a run on this machine that was killed outright: what it had saved goes into the store with this run's."""
        for d in glob.glob(os.path.join(tempfile.gettempdir(), 'keep_spool_*_*')):
            try:
                pid = int(os.path.basename(d).split('_')[2]); alive = os.path.exists(f'/proc/{pid}')
                if alive or _read(os.path.join(d, STORE_NAME)).decode() != s.store: continue
                mine = os.path.join(s.dir, '.adopted_' + os.path.basename(d)); os.rename(d, mine)   # one run gets it
            except (OSError, ValueError, IndexError): continue
            for a, _, fs in os.walk(mine):
                for f in fs:
                    to = os.path.join(s.dir, os.path.relpath(a, mine), f)
                    if f != STORE_NAME and not f.endswith('.tmp') and not os.path.exists(to): os.makedirs(os.path.dirname(to), exist_ok=True); os.rename(os.path.join(a, f), to)
            shutil.rmtree(mine, ignore_errors=True)

    def _all(s): return [os.path.relpath(os.path.join(d, f), s.dir) for d, _, fs in os.walk(s.dir) for f in fs if not f.endswith('.tmp') and f != STORE_NAME]

    def _go(s):
        while not s.over.wait(FLUSH_S):
            try:
                with s.quiet(): s.flush()
            except OSError as e: print(f'kept_store.py: saved results could not reach the project folder yet ({e}); tried again in {FLUSH_S} s', file=sys.stderr)

    def _new(s):
        found = s._all()
        have = set(found); labelled = lambda r: r.endswith('.json') or r.removesuffix('.pkl') + '.json' in have   # the label is written last: a result without one is not finished
        return sorted(r for r in found if r not in s.done and labelled(r))

    def flush(s, last=False):
        with s.lock:
            new = [r for r in (s._all() if last else s._new()) if r not in s.done]; big = {r for r in new if os.path.getsize(os.path.join(s.dir, r)) > BIG}
            for r in big: _single(os.path.join(s.dir, r), os.path.join(s.store, r)); s.done.add(r)
            small = sorted(set(new) - big)
            if small: s.parts.append(_bundle([(r, lambda r=r: _read(os.path.join(s.dir, r))) for r in small], s.store)[0]); s.done |= set(small)

    def close(s):
        """Everything reaches the store, or the spool stays where it is and its place is said."""
        s.over.set(); s.thread.join()
        try:
            with s.quiet(): s.flush(last=True)
        except Exception as e: print(f'kept_store.py: SAVED RESULTS ARE ONLY ON THIS MACHINE, in {s.dir}: they could not reach the project folder ({type(e).__name__}: {e})', file=sys.stderr); return False
        shutil.rmtree(s.dir, ignore_errors=True); return True


# ---------------------------------------------------------------- packing what is there
def check(p):
    """(how many files the bundle holds, the names whose bytes are not what they were packed as)"""
    with zipfile.ZipFile(p) as z:
        bad = []
        for i in z.infolist():
            try: z.read(i)
            except (zipfile.BadZipFile, OSError): bad.append(i.filename)
        return len(z.infolist()), bad


def _hashes(p):
    """{name: hash} of a bundle read whole, or None if any part of it does not read back."""
    try:
        with zipfile.ZipFile(p) as z: return {n: sha(z.read(n)) for n in z.namelist()}
    except (OSError, zipfile.BadZipFile): return None


def _elsewhere(p, checked=()):
    """Was the bundle written on another machine, or read whole on one?"""
    _day, _ns, _pid, *by = os.path.basename(p).removesuffix('.zip').split('_'); return os.path.basename(p) in checked or bool(by) and by[0] != MACHINE


def _bundles(store):
    d = bundles_dir(store)
    try: return [f'{d}/{n}' for n in sorted(os.listdir(d), key=_when) if n.endswith('.zip')]
    except OSError: return []


def _when(n): return int(os.path.basename(n).split('_')[1])   # when a bundle was written, from its name


def _files(store):
    """[(name, size, time of the last change)] of the single files of a store."""
    def one(d): return [(e.path, e.is_dir(follow_symlinks=False)) for e in os.scandir(d)]
    out, level = [], [store]
    with cf.ThreadPoolExecutor(READERS) as ex:
        while level:
            nxt = []
            for got in ex.map(one, level):
                for p, isdir in got:
                    if not isdir: out.append(p)
                    elif os.path.basename(p) != 'bundles' or os.path.dirname(p) != store: nxt.append(p)
            level = nxt
        def st(p):
            try: t = os.stat(p); return os.path.relpath(p, store), t.st_size, t.st_mtime
            except OSError: return None
        return [x for x in ex.map(st, out) if x]


def settle(store, apply=False, checked=(), say=print):
    """Removes the originals that a bundle written on another machine holds: single files, and older bundles all of whose files are in it."""
    seen = {r: (z, t) for r, z, t in _files(store)}; single = set(seen); gone, all_ = 0, _bundles(store); shelf(store).look(); lists = {n: set(l) for n, l in shelf(store).lists.items()}
    for p in [p for p in all_ if _elsewhere(p, checked)]:
        if not os.path.exists(p): continue
        names = lists.get(os.path.basename(p), set())
        mine = sorted(names & single); older = [q for q in all_ if _when(q) < _when(p) and os.path.exists(q) and lists.get(os.path.basename(q), {None}) <= names]   # only an older one goes for a newer one, so two machines can never remove each other's copy
        if not mine and not older: continue
        if not apply: say(f'{os.path.basename(p)} holds {len(mine)} single files and {len(older)} older bundles that can go'); gone += len(mine) + len(older); continue
        hashes = _hashes(p)
        with zipfile.ZipFile(p) as z: packed = z.comment == PACKED or os.path.basename(p) in checked; sizes = {i.filename: i.file_size for i in z.infolist()}
        if hashes is None: say(f'{p} does not read back whole: nothing was removed for it'); continue

        def drop(r):
            q = os.path.join(store, r)
            try:   # pack() read the bytes from this very file, so one of the same size not touched since holds them: reading 20,000 again would take about 10 minutes (300 took 9 s, 2026-12-29). Any other is read
                size, at = seen[r]; same = packed and size == sizes[r] and at < _when(p) / 1e9 - SETTLED
                if not same and sha(_read(q)) != hashes[r]: return 0   # another content: it stays
                os.remove(q); return 1
            except FileNotFoundError: return 0
        with cf.ThreadPoolExecutor(READERS) as ex: k = sum(ex.map(drop, mine))
        for q in older:
            h = _hashes(q)
            if h is not None and all(hashes[n] == v for n, v in h.items()): os.remove(q); k += 1
        for d in {os.path.dirname(r) for r in mine} - {'', 'left'}:
            try: os.rmdir(os.path.join(store, d))   # only an empty folder goes
            except OSError: pass
        single -= set(mine); gone += k; say(f'{os.path.basename(p)}: {len(hashes)} files read back whole; {k} originals removed')
    return gone


def _groups(sized):
    """Names with their sizes, in groups of about FULL."""
    out, n = [[]], 0
    for r, z in sized:
        if n + z > FULL and out[-1]: out.append([]); n = 0
        out[-1].append(r); n += z
    return [g for g in out if g]


def pack(store, apply=False, only=None, checked=(), say=print):
    """settle(), then one more bundle for what is in none yet. Returns the places freed."""
    gone = settle(store, apply, checked, say); held = {n for l in (shelf(store).look(), shelf(store).lists)[1].values() for n in l}; now = time.time()
    todo = sorted(x[:2] for x in _files(store) if x[0] not in held and x[1] <= BIG and now - x[2] > SETTLED and not x[0].endswith('.tmp') and (not only or only(x[0])))
    groups = _groups(todo); say(f'{store}: {len(todo)} single files, {sum(z for _, z in todo) / 1e6:,.0f} MB, go into {len(groups)} new bundle(s)' + ('' if apply else ' (dry run)'))
    with cf.ThreadPoolExecutor(READERS) as ex:
        for g in groups if apply else ():
            data = dict(zip(g, ex.map(lambda r: _read(os.path.join(store, r)), g))); p, _ = _bundle([(r, lambda r=r: data[r]) for r in g], store, PACKED); say(f'{os.path.basename(p)}: {len(g)} files bundled; the originals go once another machine reads it whole')
    small = [(p, os.path.getsize(p)) for p in _bundles(store) if os.path.getsize(p) < FULL / 2 and time.time() - os.path.getmtime(p) > SETTLED]
    for g in _groups(small):
        if len(g) < 2: continue
        if not apply: say(f'{len(g)} small bundles go into one'); continue
        data = {}
        for q in g:
            with zipfile.ZipFile(q) as z:
                got = {n: z.read(n) for n in z.namelist()}
            if any(data.get(n, b) != b for n, b in got.items()): say(f'{q} has another content under a name an older one has: it stays by itself'); continue
            data |= got
        p, _ = _bundle([(n, lambda n=n: data[n]) for n in sorted(data)], store); say(f'{os.path.basename(p)}: made of {len(g)} small bundles, which go once another machine reads it whole')
    return gone


def tally(root=LIVE):
    """{folder of the project folder, two levels deep: files and folders in it}; '' holds what lies at the top."""
    out = collections.Counter(); kinds = [0, 0]
    def one(d):
        try: return d, [(e.name, e.is_dir(follow_symlinks=False)) for e in os.scandir(os.path.join(root, d))]
        except OSError: return d, []
    with cf.ThreadPoolExecutor(96) as ex:   # speed only: the network answers one folder at a time, 74 s level by level with 64 at once, 28 s this way (2026-12-29)
        open_ = {ex.submit(one, '')}
        while open_:
            done, open_ = cf.wait(open_, return_when=cf.FIRST_COMPLETED)
            for x in done:
                d, got = x.result(); out['/'.join(d.split('/')[:2])] += len(got)
                for n, isdir in got:
                    kinds[isdir] += 1
                    if isdir: open_.add(ex.submit(one, os.path.join(d, n)))
    return kinds, out


def count(root=LIVE):
    """(files, folders) of the project folder. The answer is kept in usage/room.json, where thread-guard's room_guard.py, which stops a program that floods the folder, reads what is free."""
    (f, d), by = tally(root); p = os.path.join(root, 'usage', 'room.json')
    try:
        with open(p) as h: old = json.load(h)
    except (OSError, ValueError): old = {}
    day = time.strftime('%Y-%m-%d', time.gmtime()); first = old.get('first', {}) if old.get('day') == day else old.get('folders', {})   # the last count of the day before: what a folder gained since
    rec = dict(at=int(time.time()), left=LIMIT - f - d, files=f, dirs=d, day=day, folders=dict(by), first=first)
    try:
        if os.path.isdir(os.path.dirname(p)):
            t = f'{p}.{MACHINE}_{os.getpid()}'
            with open(t, 'w') as h: json.dump(rec, h)
            os.replace(t, p)
    except OSError as e: print(f'kept_store.py: the count could not be kept ({e})', file=sys.stderr)
    return f, d


def grew(root=LIVE, most=3):
    """The folders that gained the most places since the day before, by the last count: 'usage/kept (+15,164)'."""
    try:
        with open(os.path.join(root, 'usage', 'room.json')) as h: r = json.load(h)
    except (OSError, ValueError): return []
    if not r.get('first'): return []
    up = sorted(((n - r['first'].get(k, 0), k) for k, n in r['folders'].items()), reverse=True)
    return [f'{k or "the top folder"} (+{n:,})' for n, k in up[:most] if n > 0]


def main(a):
    if a[:1] == ['count']:
        f, d = count(); left = LIMIT - f - d
        print(f'{f:,} files and {d:,} folders: {left:,} of {LIMIT:,} places free')
        up = grew()
        if up: print('grew most since the day before: ' + ', '.join(up))
        if left < WARN_LEFT: print(f'WARNING: once no place is free, no thread can save a new file. python3 {os.path.abspath(__file__)} pack --apply bundles saved results'); return 3
    elif a[:1] == ['pack'] and set(a[1:2]) <= {'--apply', '--checked'}:
        checked = {os.path.basename(p) for p in a[a.index('--checked') + 1:]} if '--checked' in a else set()
        ap, n, use = '--apply' in a, 0, os.path.dirname(STORE); day = time.time() - 86400; before = time.strftime('%Y-%m-%d', time.gmtime(day))   # source: seconds in a day
        # once.py asks only for records of the same day and a linked list is named only to the thread that asked for it, so older ones are kept but no longer opened by their path (get gives them back)
        for d, only in ((STORE, None), (f'{use}/once', lambda r: r[:10] < before), (f'{use}/linked_lists', lambda r: os.path.getmtime(f'{use}/linked_lists/{r}') < day)):
            if os.path.isdir(d): n += pack(d, ap, only, checked)
        if ap: print(f'{n:,} places freed'); count()   # so that the guard knows at once what is free now
    elif a[:1] == ['check'] and a[1:]:
        bad = 0
        for p in a[1:]: n, b = check(p); bad += len(b); print(f'{os.path.basename(p)}: {n} files, {len(b)} that do not read back')
        return bool(bad)
    elif a[:1] == ['get'] and a[1:] and not a[3:]:
        to = a[2:]; p = a[1] if a[1].startswith('/') else os.path.join(LIVE, a[1]); store = next(s for s in (STORE, *(os.path.join(os.path.dirname(STORE), k) for k in ('once', 'linked_lists'))) if p.startswith(s + '/')); r = p[len(store) + 1:]
        b = _read(p) if os.path.exists(p) else shelf(store).read(r)
        with (open(to[0], 'wb') if to else sys.stdout.buffer) as f: f.write(b)
    else: raise SystemExit(__doc__)
    return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
