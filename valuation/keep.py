"""Save every result a script builds, label it, and load it by itself when the label matches.

Why (Kilian 2026-12-25, about a factor model built again because another setting changed: "I MEAN THE THING THAT STOPS YOU THROWING STUFF AWAY"; about a
60-second cutoff: "no"; about a line that had to be added before a saved result was loaded: "just clearly label shit").
In a script started through once.py every project function goes through here (once_site/usercustomize.py puts `__keep__` on each as it is loaded). Its result
is saved with a LABEL: when it was built and how long that took, its arguments, the settings (globals) and code it uses, the files it read, folders it listed,
git answers, environment settings, the date if it reads the clock, and the state of the random numbers if it draws any. A later call, in any run or thread,
whose label is the same loads it: what it printed is printed again, the globals it changed are changed again, the random numbers go on from the same place.
So a result that reads the clock is loaded on the same New York day only, and one with unseeded random numbers never.
NO CUTOFF. The one limit: a save is given up once it has taken longer than building the result did (from SLOW_S on it is always finished).
Built each time: a step that goes to the network, starts another program than Python or a reading git command, deletes files, changes its arguments in place,
returns nothing, or uses something that can't be saved. What it had built is saved by name, also when it fails or is stopped: keep.left(PATH) gives {name: value}.
    @keep.step above a function does the same in a script that is not started through once.py.
Not seen: a setting of a library changed inside a step. Saved in usage/kept/ of the project folder, many results in one bundle (kept_store.py);
nothing there is thrown away or overwritten. Tests: python3 valuation/test_keep.py"""
import time
_T0 = time.monotonic()
import ast, atexit, contextlib, dis, functools, glob, hashlib, importlib.util, inspect, io, itertools, json, os, pickle, random, reprlib, shutil, sys, tempfile, threading, types, zoneinfo
import datetime as dt
sys.path.insert(0, os.path.dirname(os.path.realpath(os.path.abspath(__file__))))
import kept_store, once

STORE = kept_store.STORE   # the name each result goes by; the run writes it into its own folder on this machine first, and once.py bundles that into the store
SLOW_S = float(os.environ.get('ONCE_STEP_S') or 60)  # source: thread-guard run_tests.py LONGEST_S. From here on a save may take longer than the building did; nothing is left out or deletable for being quicker
MOST = reprlib.aRepr.maxlist   # how many of a list a label spells out: Python's own number for shortened lists
NY = zoneinfo.ZoneInfo('America/New_York')


class CantKeep(Exception): pass
class TooLong(BaseException): pass   # not an Exception, so that no handler on the way takes it for something that can't be saved


_tl = threading.local()   # until: when the save or look now going on is given up; stack: the open calls; busy: keep.py itself is at work


def in_time():
    u = getattr(_tl, 'until', None)
    if u and time.monotonic() > u: raise TooLong


class within:
    def __init__(s, secs): s.secs = secs
    def __enter__(s): s.was = getattr(_tl, 'until', None); _tl.until = None if s.secs is None else time.monotonic() + s.secs
    def __exit__(s, *_): _tl.until = s.was


OWN = {os.path.realpath(p) for p in (__file__, once.__file__, kept_store.__file__, os.path.join(once.HERE, 'once_site', 'usercustomize.py'))}


@functools.lru_cache(None)
def ours(p): return bool(p) and p.endswith('.py') and os.path.isfile(p) and not once.SKIP.search(os.path.realpath(p)) and os.path.realpath(p) not in OWN


def bare(f):
    while hasattr(f, '__wrapped__'): f = f.__wrapped__
    return f


# ---------------------------------------------------------------- hashes
ATOMS = (str, bytes, int, float, complex, bool, type(None), tuple, frozenset, type, types.FunctionType, types.BuiltinFunctionType, types.ModuleType)


class Reader(pickle.Pickler):
    """Turns a value into bytes for its hash. The project functions and classes it meets go to `met`, since the bytes hold only their name."""
    def __init__(s, f, met):
        super().__init__(f, protocol=5); s.met = met
        s.fast = True   # equal values give equal bytes, whichever parts are one and the same object
    def reducer_override(s, o):
        if isinstance(o, (types.FunctionType, functools._lru_cache_wrapper)):
            g = bare(o)
            if isinstance(g, types.FunctionType) and ours(g.__code__.co_filename): s.met.append(o); return str, (f'{g.__module__}.{g.__qualname__}',)
        elif isinstance(o, Lazy): return str, (o.at,)
        elif isinstance(o, type) and ours(getattr(sys.modules.get(o.__module__), '__file__', None)):
            s.met.append(o)
            if '<locals>' in o.__qualname__: return str, (o.__qualname__,)
        return NotImplemented


class Counter(Reader):
    """Gives each object in a value its number, in the order they are met."""
    def __init__(s, number): super().__init__(Sink(len), []); s.number, s.k = number, 0
    def persistent_id(s, o):
        if not isinstance(o, ATOMS): s.k += 1; s.number(s.k, o)
        return None


class Sink:
    def __init__(s, to): s.to = to
    def write(s, b): in_time(); return s.to(b)


def value_hash(v, what, met=None):
    for fast in (True, False):
        h = hashlib.sha256(); r = Reader(Sink(h.update), [] if met is None else met); r.fast = fast
        try: r.dump(v); return h.hexdigest()
        except Exception as e:
            if not (fast and isinstance(e, ValueError) and 'cyclic' in str(e)): raise CantKeep(f'{what} can\'t be saved ({type(e).__name__}: {str(e)[:80]})')


@functools.lru_cache(None)
def code_text(c):
    """A function's compiled code as text, the same whatever its place, comments and decorators."""
    consts = [code_text(k) if isinstance(k, types.CodeType) else repr(sorted(map(repr, k))) if isinstance(k, frozenset) else repr(k) for k in c.co_consts]
    return repr((c.co_code.hex(), c.co_names, c.co_varnames, c.co_freevars, c.co_cellvars, c.co_exceptiontable.hex(), consts))


@functools.lru_cache(None)
def code_hash(c): return hashlib.sha256((sys.version + code_text(c)).encode()).hexdigest()


CLOCK = ('time', 'time_ns', 'localtime', 'gmtime', 'ctime', 'strftime')
CLOCKS = {id(getattr(time, n)) for n in CLOCK}


@functools.lru_cache(None)
def names_of(c):
    """(globals the code reads, globals it sets, modules it imports, attributes it looks up, does it look at the clock), with the functions written inside it."""
    reads, sets, mods, attrs, last = set(), set(), set(), set(c.co_names), None; clock = bool({'now', 'today'} & {k for k in c.co_consts if isinstance(k, str)})
    for i in dis.get_instructions(c):
        if i.opname in ('LOAD_GLOBAL', 'LOAD_NAME'): reads.add(i.argval)
        elif i.opname == 'STORE_GLOBAL': sets.add(i.argval)
        elif i.opname == 'IMPORT_NAME': mods.add(i.argval)
        elif i.opname in ('LOAD_ATTR', 'IMPORT_FROM') and (i.argval in ('now', 'utcnow', 'today') or i.argval in CLOCK and last in ('time', '_time')): clock = True
        last = i.argval
    for k in c.co_consts:
        if isinstance(k, types.CodeType): a, b, m, t, w = names_of(k); reads |= a; sets |= b; mods |= m; attrs |= t; clock = clock or w
    return reads, sets, mods, attrs, clock


@functools.lru_cache(None)
def set_later(path):
    """(names that functions of a file set in its globals, a hash of its lines outside functions, classes and imports): for a module whose first values are gone."""
    with open(path, encoding='utf-8', errors='replace') as f: tree = ast.parse(f.read())
    names = {n for x in ast.walk(tree) if isinstance(x, ast.Global) for n in x.names}
    return names, hashlib.sha256('\n'.join(ast.dump(x) for x in tree.body if not isinstance(x, (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom, ast.Expr))).encode()).hexdigest()


# ---------------------------------------------------------------- what a step depends on
DYNAMIC = {'getattr', 'vars', 'globals', 'eval', 'exec', '__import__', 'importlib'}


class Uses:
    """Everything a step's result depends on that is known before it runs: {what: hash}. sets: the globals it sets."""
    def __init__(s, fn, root):
        s.root = root; s.parts, s.where, s.absent, s.shown = {}, {}, {}, {}; s.sets, s.caches, s.vals = [], [], []; s.seen, s.clock = set(), False; s.function(fn, True)

    def hash(s, v, what):
        met = []; h = value_hash(once.short(v, s.root) if isinstance(v, str) else v, what, met); s.meet(met); return h   # a path in a copy of the project folder is the same path

    def meet(s, met):
        for o in met: s.klass(o) if isinstance(o, type) else s.function(o)

    def klass(s, k):
        for c in k.__mro__:
            p = getattr(sys.modules.get(c.__module__), '__file__', None)
            if c in s.seen or not ours(p): continue
            s.seen.add(c); s.parts[f'class {c.__module__}.{c.__qualname__}'] = once.state(p)
            for v in list(vars(c).values()):
                for g in (v.fget, v.fset) if isinstance(v, property) else (getattr(v, '__func__', v),):
                    if isinstance(bare(g), types.FunctionType) and ours(bare(g).__code__.co_filename): s.function(g)

    def function(s, f, top=False):
        while hasattr(f, '__wrapped__'):
            if hasattr(f, 'cache_clear'): s.caches.append(f)
            f = f.__wrapped__
        c = f.__code__
        if c in s.seen: return
        in_time(); s.seen.add(c); at = f'{f.__module__}.{f.__qualname__}'; s.parts['code ' + at] = code_hash(c)
        if not top and (f.__defaults__ or f.__kwdefaults__): s.parts['defaults ' + at] = s.hash((f.__defaults__, f.__kwdefaults__), f'a default of {f.__qualname__}')
        reads, sets, mods, attrs, clock = names_of(c); whole = bool(reads & DYNAMIC); live = f.__globals__
        s.clock = s.clock or clock or any(id(live.get(n)) in CLOCKS for n in reads)
        for n, cell in zip(c.co_freevars, f.__closure__ or ()):
            try: s.value(f'{at} {n}', cell.cell_contents, attrs, whole)
            except ValueError: pass
        s.sets += [(live, n) for n in sorted(sets) if not any(g is live and m == n for g, m in s.sets)]; path = getattr(sys.modules.get(f.__module__), '__file__', None)
        for n in sorted(reads | sets): s.held(f.__module__, live, n, attrs, whole, path)
        for m in sorted(mods): s.module(m, attrs, whole)

    def held(s, mod, live, n, attrs, whole, path):
        """A global as the step finds it."""
        if n == '__keep__': return
        if mod in FROM_FILE and ours(path):   # its first values may be gone: they come from its own lines and the files these read, which are both looked at
            names, top = set_later(path)
            if n in names or isinstance(live.get(n), (dict, list, set)): s.parts[f'value {mod} at its start'] = top; return
        if n in live: s.where[f'value {mod}.{n}'] = (mod, live, n); s.value(f'{mod}.{n}', live[n], attrs, whole)
        else: s.absent[f'value {mod}.{n}'] = (mod, live, n)

    def value(s, at, v, attrs, whole):
        if isinstance(v, types.ModuleType): s.module(v.__name__, attrs, whole)
        elif isinstance(v, Lazy): s.parts['value ' + at] = 'made by a step'
        elif isinstance(v, (types.FunctionType, functools._lru_cache_wrapper)):
            g = bare(v)
            if isinstance(g, types.FunctionType) and not once.SKIP.search(g.__code__.co_filename) and os.path.realpath(g.__code__.co_filename) not in OWN: s.function(v)
        elif isinstance(v, type): s.klass(v)
        elif not callable(v) or type(v).__module__ != 'builtins':
            s.parts['value ' + at] = s.hash(v, f'the global {at}'); s.vals.append(('value ' + at, v))
            if isinstance(v, (int, float, str, bool, tuple, dt.date)): s.shown[at] = brief(v)

    def module(s, name, attrs, whole):
        """A project module: only what the code looks up in it; all of it where the code looks things up by a name it makes."""
        if name not in sys.modules:
            try:
                sp = importlib.util.find_spec(name)
                if not sp or not ours(sp.origin): return
                b = recorder()[0]._busy; was, b.on = b.on, False   # what it reads is read for the step
                try:
                    with within(None): importlib.import_module(name)
                finally: b.on = was
                FROM_FILE.add(name)
            except (Exception, SystemExit): return   # the step will meet the same error
        m = sys.modules[name]; p = getattr(m, '__file__', None)
        if not ours(p): return
        if whole: s.parts['module ' + name] = once.state(p)
        for n in sorted(attrs):
            if n.startswith('__') or (name, n) in s.seen: continue
            s.seen.add((name, n)); s.held(name, vars(m), n, attrs, whole, p)


FROM_FILE = set()   # modules first loaded by the look at a step


def brief(v):
    if type(v) in (int, float, bool, type(None), str, list, dict, tuple, set): return reprlib.repr(v)
    if isinstance(v, Lazy): return v.at
    if isinstance(v, dt.date): return str(v)
    return type(v).__name__ + (f' {tuple(v.shape)}' if isinstance(getattr(v, 'shape', None), tuple) else '')


# ---------------------------------------------------------------- results as files
def numbered(args, uses, want=None, changed=()):
    """The objects a step was given: {id: (number, object)}, or {number: object} for the numbers wanted. A result that holds one of them holds the same object again when loaded.
    changed: the globals the step changed, of which only the store itself is the one it was given."""
    got = {}
    for i, (p, v) in enumerate([('', args)] + uses.vals):
        def number(k, o):
            if want is None:
                if k == 1 or p not in changed: got.setdefault(id(o), (f'{i}.{k}', o))   # the object too, so that its id stays its own
            elif f'{i}.{k}' in want: got[f'{i}.{k}'] = o
        c = Counter(number)
        try: c.dump(v)
        except ValueError: pass   # it holds itself: numbered as far as it goes
    return got


class Out(pickle.Pickler):
    def __init__(s, f, ids): super().__init__(Sink(f.write), protocol=5); s.ids, s.used = ids, {}   # used: {number: the object}
    def persistent_id(s, o):
        k = None if isinstance(o, ATOMS) else s.ids.get(id(o), (None,))[0]
        if k: s.used[k] = o
        return k


class Loads(pickle.Unpickler):
    """Reads a result back as a later run will: a function the step itself put in the globals is not there then."""
    def __init__(s, f, gone=(), objs=()): super().__init__(f); s.gone, s.objs = gone, objs
    def find_class(s, mod, n):
        if (mod, n) in s.gone: raise CantKeep(f'it holds {n}, a function the step itself defines')
        return super().find_class(mod, n)
    def persistent_load(s, k): return s.objs[k]


class Lazy:
    """Stands for a function that a loaded step had put in the globals and that can't be saved: the step runs only if someone uses it."""
    def __init__(s, at, g, n, build): s.at, s._g, s._n, s._build = at, g, n, build
    def _real(s):
        if s._g.get(s._n) is s: say(f'{s.at} is needed, so the step that makes it runs now'); s._build()
        return s._g[s._n]
    def __call__(s, *a, **k): return s._real()(*a, **k)
    def __getattr__(s, k):
        if k.startswith('__') or k in ('at', '_g', '_n', '_build'): raise AttributeError(k)
        return getattr(s._real(), k)


def recorder():
    """once.py's recorder of files read and written, started here when the script was not started through once.py."""
    if not os.environ.get('ONCE_TRACE'):
        if not kept_store.spool():
            s = kept_store.Spool(STORE, lambda: sys.modules['usercustomize'].quiet() if 'usercustomize' in sys.modules else contextlib.nullcontext()); os.environ['KEEP_SPOOL'] = s.dir; pid = os.getpid(); atexit.register(lambda: os.getpid() == pid and s.close())
        site = os.path.join(once.HERE, 'once_site'); os.environ['ONCE_TRACE'] = os.path.join(tempfile.mkdtemp(prefix='keep_'), 'trace')
        os.environ['PYTHONPATH'] = os.pathsep.join([site] + [x for x in [os.environ.get('PYTHONPATH')] if x])
        sp = importlib.util.spec_from_file_location('usercustomize', os.path.join(site, 'usercustomize.py')); sys.modules['usercustomize'] = m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return sys.modules['usercustomize'], os.environ['ONCE_TRACE']


def say(t): f = sys.stderr; f = f.to if type(f).__name__ == 'Tee' else f; print(f'keep.py: {t}', file=f, flush=True)


def bound(fn, a, k): b = inspect.signature(fn, follow_wrapped=False).bind(*a, **k); b.apply_defaults(); return dict(b.arguments)


def day(): return dt.datetime.now(NY).date().isoformat()


def stamp(): return dt.datetime.now(NY).isoformat(timespec='seconds')


def place(name, src, root): return hashlib.sha256(f'{once.short(src, root)} {name}'.encode()).hexdigest()[:12] + '_' + name.replace('<', '').replace('>', '')[:80]


def path_of(x):
    """Where the results for this code, these arguments and these setting values lie; files read are compared one by one, so that a change can be named."""
    return os.path.join(STORE, place(x.name, x.src, x.root), 'r_' + hashlib.sha256((x.args + json.dumps({p: h for p, h in x.uses.parts.items() if p.startswith(('value', 'defaults', 'code'))}, sort_keys=True)).encode()).hexdigest()[:20])


def rng():
    """The state of the random numbers of Python and numpy, as it can be put back; numpy's is None while numpy is not loaded."""
    np = sys.modules.get('numpy.random'); return random.getstate(), np.get_state() if np and hasattr(np, 'get_state') else None


def rng_hash(r): return [hashlib.sha256(repr(r[0]).encode()).hexdigest()[:16], None if r[1] is None else hashlib.sha256(r[1][1].tobytes() + repr(r[1][2:]).encode()).hexdigest()[:16]]


_text = {}


def facts(p):
    """(a library in this program that reads files by itself, the environment settings it reads)"""
    try: k = os.stat(p); k = (k.st_mtime_ns, k.st_size)
    except OSError: return None, set()
    if _text.get(p, (None,))[0] != k:
        with open(p, encoding='utf-8', errors='replace') as f: t = f.read()
        nat = once.NATIVE.search(t); _text[p] = k, nat and nat[1], {a or b for a, b in once.ENV_NAME.findall(t)}
    return _text[p][1:]


def changes(x):
    """The globals the step changed besides those it sets by `global`: [(module, its globals, name, its place in the label)]."""
    now = Uses(x.fn, x.root); made = {(g.get('__name__'), n) for g, n in x.uses.sets}; out = []
    for p in sorted(x.uses.parts.keys() | now.parts.keys()):
        if x.uses.parts.get(p) == now.parts.get(p) or not p.startswith('value '): continue
        w = x.uses.where.get(p) or x.uses.absent.get(p)
        if w:
            if (w[0], w[2]) not in made: out.append((*w, p))
        elif p in x.uses.parts and p in now.parts: raise CantKeep(f'it changes {p[6:]} in place')
    return out, made


def save(x, out, secs):
    """Saves a result with its label; CantKeep where what it depends on is not all known."""
    u, trace = recorder(); args, uses, root = bound(x.fn, *x.call), x.uses, x.root
    if value_hash(args, 'an argument') != x.args: raise CantKeep('it changes its arguments in place')
    more = {}; reads, writes, why = once.read_trace(os.path.dirname(trace), x.t, more); why = why or next(iter(more.get('Q', ())), None)
    if any(getattr(f, 'cache_info', None) and f.cache_info().currsize for f in uses.caches): reads |= {p for p in once.read_trace(os.path.dirname(trace))[0] if not p.endswith('.py')}   # a remembered answer: its file may have been read before
    ran = {c for c, n in list(called.items()) if n >= x.began}; seen = {c for c in uses.seen if isinstance(c, types.CodeType)}
    code = {os.path.realpath(c.co_filename) for c in ran - seen} | {p for p in more.get('C', ()) if p != x.src}   # programs it reached in a way the look before it could not follow
    env = set()
    for p in {x.src} | code | {q for q in reads if q.endswith('.py')} | {c.co_filename for c in seen}:
        in_time(); nat, e = facts(p); env |= e; why = why or (nat and f'{nat} reads files by itself')
    if why: raise CantKeep(why)
    mine = tuple(os.path.realpath(p) for p in (STORE, kept_store.spool()) if p)
    ins = {once.short(p, root) for p in reads | code if not os.path.realpath(p).startswith(mine) and (p in code or not ours(p))} - {once.short(p, root) for p in writes}; inputs = once.states(ins, root); in_time()
    late = [p for p in ins if os.path.isfile(once.long(p, root)) and os.path.getmtime(once.long(p, root)) > x.t]
    if late: raise CantKeep(f'{late[0]} changed while it ran')
    changed, made = changes(x); sets = []
    for g, n in uses.sets:
        try: Loads(io.BytesIO(pickle.dumps(g.get(n), protocol=5)), made).load(); sets.append(('set', *held(g[n])) if n in g else ('none', None, None))
        except Exception: sets.append(('lazy', None, None))
    after = rng(); b, a = rng_hash(x.rng), rng_hash(after)
    if x.rng[1] is None and after[1] is not None:   # numpy was loaded by the step itself
        if after[1][2] != 623 and not x.seeded[1]: raise CantKeep('it drew unseeded random numbers')   # source: numpy's MT19937 starts at position 623 when nobody seeds it (RK_STATE_LEN - 1)
        b[1] = b[1] if x.seeded[1] else a[1]
    drew = dict(before=[None if x.seeded[i] else b[i] for i in (0, 1)], changed=[a[i] != b[i] for i in (0, 1)]) if a != b else None
    if out is None and not changed and not any(h == 'set' for h, _ in sets): raise CantKeep('it returns nothing')
    path = os.path.join(kept_store.spool() or STORE, f'{x.path[len(STORE) + 1:]}_{time.time_ns()}'); os.makedirs(os.path.dirname(path), exist_ok=True); tmp = f'{path}.{os.getpid()}.tmp'
    try:
        with open(tmp, 'wb') as f: p = Out(f, numbered(args, uses, changed={c[3] for c in changed} | {f"value {g.get('__name__')}.{n}" for g, n in uses.sets})); p.dump((out, sets, [(m, n, *held(g.get(n))) for m, g, n, _ in changed], after if drew else None))
        with open(tmp, 'rb') as f: Loads(f, made, p.used).load()   # as a later run will read it
        in_time()
    except BaseException as e:
        if os.path.exists(tmp): os.remove(tmp)
        if isinstance(e, Exception): raise CantKeep(f'its result can\'t be saved ({type(e).__name__}: {str(e)[:80]})')
        raise
    os.replace(tmp, path + '.pkl'); clock = uses.clock or bool(more.get('D')) or any(names_of(c)[4] for c in ran)
    rec = dict(step=x.name, script=once.short(x.src, root), built=stamp(), seconds=round(secs, 1 if secs >= 1 else 3), date=day() if clock else None, random=drew, arguments={k: brief(v) for k, v in args.items()}, settings=uses.shown,
               uses=uses.parts, inputs=inputs, given={k: type(o).__name__ for k, o in p.used.items()}, printed=u.LOG[x.printed:], outputs=once.states({once.short(p, root) for p in writes if not os.path.realpath(p).startswith(mine)}, root), env={n: os.environ.get(n) for n in sorted(env)})
    with open(tmp, 'w') as f: json.dump(rec, f)
    os.replace(tmp, path + '.json'); known().add(place(x.name, x.src, root))


def find(x):
    """(the saved run whose label is the same, what it holds, None) or (None, None, what differs from the newest one)."""
    first = None; now = rng_hash(x.rng)
    for q in kept_store.records(x.path[len(STORE) + 1:]):
        try:
            with kept_store.open_(q) as f: rec = json.load(f)
        except (OSError, ValueError): continue
        r = rec['random']; diff = sorted(p for p in rec['uses'].keys() | x.uses.parts.keys() if rec['uses'].get(p) != x.uses.parts.get(p))
        if not diff and rec['date'] and rec['date'] != day(): diff = [f'the date (it was built on {rec["date"]})']
        if not diff and r and any(r['changed'][i] and r['before'][i] and r['before'][i] != now[i] for i in (0, 1)): diff = ['the random seed']
        diff = diff or once.differs(rec, x.root)
        if not diff:
            try:
                want = rec['given']; objs = numbered(bound(x.fn, *x.call), x.uses, want) if want else {}
                if any(type(objs.get(k)).__name__ != t for k, t in want.items()): raise CantKeep('something it was given is not where it was')
                with kept_store.open_(q.removesuffix('.json') + '.pkl') as f: got = Loads(f, objs=objs).load()
                lost = [m for m, *_ in got[2] if m not in sys.modules]
                if lost: raise CantKeep(f'it changed a setting of {lost[0]}, which this run has not loaded by name')   # 2026-12-29: Snowflake's build loads its own copy of the engine without registering it, and loading the result crashed
                return rec, got, None
            except Exception as e: diff = [f'the saved result can\'t be read ({type(e).__name__}: {str(e)[:60]})']
        first = first or diff[0]
    return None, None, first


def label(rec):
    """The label in words."""
    cut = lambda d, n=MOST: (', '.join(f'{k}={v}' for k, v in list(d.items())[:n]) + (f' and {len(d) - n} more' if len(d) > n else '')) or 'none'
    files = [os.path.basename(p) for p in rec['inputs'] if not p.startswith('git:')]; r = rec['random']; t = dt.datetime.fromisoformat(rec['built']); seed = [r['before'][i] for i in (0, 1) if r['changed'][i]] if r else []
    return (f"built {t:%b} {t.day}, {t.year} {t:%H:%M:%S} ET in {rec['seconds']:g} s; script: {os.path.basename(rec['script'])}; arguments: {cut(rec['arguments'])}; settings: {cut({k.split('.')[-1]: v for k, v in rec['settings'].items()})}; "
            f"files: {', '.join(files[:MOST]) + (f' and {len(files) - MOST} more' if len(files) > MOST else '') or 'none'}; date used: {rec['date'] or 'none'}; random numbers: {'none' if not seed else 'seeded inside' if None in seed else 'from seed state ' + seed[0]}")


# ---------------------------------------------------------------- one call
called, count = {}, itertools.count(1)   # {code: when it was last called}
_known, _floor, _spent = [], [], [0.0]   # _spent: seconds of this process spent on looks that found nothing


def known():
    """The functions that have something saved, by the name of their folder."""
    if not _known:
        _known.append({n.removeprefix('left/').rsplit('_', 1)[0] if n.endswith('.pkl') else n for n in kept_store.folders()})
    return _known[0]


def floor(own):
    """The least a save can take here: the time of writing two small files, measured the first time a call is slow enough to ask."""
    if not _floor:
        if own < IMPORT_S: return IMPORT_S
        t = time.monotonic(); os.makedirs(STORE, exist_ok=True)
        for i in (0, 1):
            p = os.path.join(STORE, f'.probe_{os.getpid()}_{threading.get_ident()}_{i}')
            with open(p, 'w') as f: f.write('x')
            os.remove(p)
        _floor.append(time.monotonic() - t)
    return _floor[0]


class State:
    """What is known of one function: calls, no longer looked at, seconds its last save and look took, its longest call, anything saved, its folder, labels said; seconds all its looks took, all its real calls, and the last of those."""
    __slots__ = ('n', 'off', 'cost', 'look', 'longest', 'saved', 'place', 'told', 'paid', 'work', 'last')
    def __init__(s): s.n, s.off, s.cost, s.look, s.longest, s.saved, s.place, s.told, s.paid, s.work, s.last = 0, False, None, 0.0, 0.0, False, None, 0, 0.0, 0.0, None


class Call: pass


_states, ROOT = {}, Call(); ROOT.inner = 0.0


@contextlib.contextmanager
def aside():
    """For work whose only result is a text it prints and saves whole: its steps run as they do without keep.py, none looked at or saved by itself, and
    what it reads is no input of the script. Without this a list of 2 s, made of thousands of quick steps, took over 100 s (linked_inputs.py, 2026-12-28)."""
    was = getattr(_tl, 'busy', False)
    with recorder()[0].quiet():
        _tl.busy = True
        try: yield
        finally: _tl.busy = was


def step(fn):
    c = getattr(fn, '__code__', None)
    if not c or c.co_flags & 0x2a0: return fn   # generators and coroutines (inspect.CO_*)
    st = _states.setdefault(c, State())

    @functools.wraps(fn)
    def go(*a, **k):
        called[c] = next(count)
        if st.off or getattr(_tl, 'busy', False): return fn(*a, **k)
        return run(fn, st, a, k)
    return go


def run(fn, st, a, k):
    u, _ = recorder(); c = fn.__code__; x = Call(); x.fn, x.call, x.name, x.inner, x.uses, x.rng, x.seeded, x.began = fn, (a, k), fn.__qualname__, 0.0, None, None, [False, False], called[c]
    if not hasattr(_tl, 'stack'): _tl.stack = []
    S = _tl.stack; up = S[-1] if S else ROOT; m0 = time.monotonic(); st.n += 1; x.src = os.path.realpath(c.co_filename); x.root = once.root_of(x.src)
    if st.place is None: st.place = place(x.name, x.src, x.root)
    with u.quiet(): was = st.place in known()
    st.off = st.look > st.longest and st.n * st.longest > st.look and not st.saved and not was   # so quick, so often, that a look costs more than any of its calls; its time counts for its caller
    # the same for one with results saved: slow when it was first built, microseconds once its files are read. When all looks have cost more than all its real calls, and a look more than the last call,
    # it runs as written (2026-12-29: a model run of 7 s took over 2 minutes, nearly all of it looks at such steps)
    if st.last is not None and st.paid > st.work and st.look > st.last: st.off = True; return fn(*a, **k)
    u.child_code(x.src); x.t = u._epoch[0] = time.time(); x.printed = len(u.LOG); rec = None
    if was or st.n == 1 or st.look < st.longest:   # the label, as far as it is known before the call
        _tl.busy = True
        try:
            with u.quiet(), within(None if was else max(m0 - _T0 - _spent[0], IMPORT_S)):   # a look at a function with nothing saved never takes longer than the run has so far
                x.uses = Uses(fn, x.root); met = []; x.args = value_hash(bound(fn, a, k), 'an argument', met); x.uses.meet(met); u.watch_seed(); x.rng = rng(); x.path = path_of(x)
                if was:
                    rec, got, changed = find(x)
                    if changed: u.tell('B', [x.name, changed])
        except (CantKeep, TypeError) as e: x.uses, x.why, rec = None, str(e), None
        except TooLong: x.uses, x.why = None, 'looking at what it was given took too long'
        finally: _tl.busy = False
        st.look = time.monotonic() - m0; st.paid += st.look
        if rec and st.told >= MOST and st.paid > st.work + rec['seconds']:   # loaded often, and looking has cost more than building it once more: built once, to see what a call takes by now; again later if that one was slow too
            _tl.busy = True; t = time.monotonic()
            try: return fn(*a, **k)
            finally: _tl.busy = False; st.last = time.monotonic() - t; st.work += st.last
        if rec: up.inner += st.look; st.saved = True; return use(x, st, rec, got, u)
        _spent[0] += st.look
    else: x.why = 'it is one of many quick calls'
    S.append(x); u.locals_of(c, not st.off); t = time.monotonic()
    try: out = fn(*a, **k)
    except BaseException as e: end(x, S, up, st, t, m0, None, e, u); raise
    end(x, S, up, st, t, m0, out, None, u); return out


def end(x, S, up, st, t, m0, out, e, u):
    """Saves what the call built, if that takes no longer than building it did."""
    d = time.monotonic() - t; own = d - x.inner; frame = u.last_frame(x.fn.__code__); del S[S.index(x):]; st.longest = max(own, st.longest); st.last = own; st.work += own; done = False
    with u.quiet(): need = max(floor(own), st.cost or 0)   # writing into the run's own folder is quick: what is worth saving still goes by the project folder
    if own >= need:
        s0 = time.monotonic(); _tl.busy = True
        try:
            with u.quiet(), within(None if own >= SLOW_S else own):
                try:
                    if e is not None: raise CantKeep('it did not get to its end')
                    if x.uses is None: raise CantKeep(x.why)
                    save(x, out, d); done = st.saved = True; u.tell('K', [x.name, d])
                    if own >= SLOW_S: say(f'{x.name} took {d:.0f} s and is saved')
                except CantKeep as why:
                    if e is not None:
                        tb = e.__traceback__
                        while tb and tb.tb_frame.f_code is not x.fn.__code__: tb = tb.tb_next
                        frame = tb and tb.tb_frame
                    p = leave(x.name, x.src, x.root, {**(frame.f_locals if frame else {}), **({} if out is None else {'return': out})}, str(why)); done = True
                    if out is not None: u.tell('N', [x.name, str(why)])
                    if own >= SLOW_S or e is not None: say(f"{x.name} took {d:.3g} s; what it built is saved by name ({why}): keep.left('{p}')")
        except TooLong: pass
        except Exception as err: say(f'what {x.name} built could not be saved ({type(err).__name__}: {err})')
        finally: _tl.busy = False
        st.cost = time.monotonic() - s0
    up.inner += (d if done else x.inner) + (time.monotonic() - m0 - d)


def held(v):
    """(a store, what it holds) or (another value, None): the store by itself, so that one the step was given stays the same one."""
    return (v, dict(v) if type(v) is dict else list(v) if type(v) is list else set(v) if type(v) is set else None)


def put_back(g, n, v, holds):
    """A global is set as the step left it."""
    if holds is not None:
        holds = holds.copy(); v.clear(); v.extend(holds) if type(v) is list else v.update(holds)
    g[n] = v


def use(x, st, rec, got, u):
    """Puts everything a saved step did in place, says its label, and returns its result."""
    out, sets, changed, after = got; r = rec['random']; a, k = x.call
    for p in rec['inputs']:
        q = once.long(p, x.root); u._note(*(('!G', p[4:]) if p.startswith('git:') else ('R', q)))
        if q.endswith('.py'): u._note('!C', q)
    for p in rec['outputs']: u._note('W', once.long(p, x.root))
    if rec['date']: u._note('!D', rec['date'])
    for (g, n), (how, v, holds) in zip(x.uses.sets, sets):
        if how == 'set': put_back(g, n, v, holds)
        elif how == 'lazy': g[n] = Lazy(f"{g.get('__name__')}.{n}", g, n, lambda: x.fn(*a, **k))
        else: g.pop(n, None)
    for m, n, v, holds in changed: put_back(vars(sys.modules[m]), n, v, holds)
    if r:
        for i in (0, 1):
            if r['changed'][i] and r['before'][i] is None: u.seeding(i)
        if r['changed'][0]: random.setstate(after[0])
        if r['changed'][1]: import numpy.random as nr; nr.set_state(after[1])
    for n, t in rec['printed']: (sys.stdout if n == 1 else sys.stderr).write(t)
    u.tell('L', [x.name, rec['seconds']]); st.told += 1
    if st.told <= MOST: say(f'{x.name} was LOADED, not built again: {label(rec)}')   # once.py gives the count of all
    return out


# ---------------------------------------------------------------- what has no result to load again
def leave(name, src, root, values, why):
    """Saves, one by one, whatever of these can be saved, under a name made of its content, and returns the file."""
    d = os.path.join(kept_store.spool() or STORE, 'left'); os.makedirs(d, exist_ok=True); tmp = os.path.join(d, f'.{os.getpid()}_{time.time_ns()}.tmp'); lost, h = [], hashlib.sha256()
    try:
        with open(tmp, 'w+b') as f:
            for n, v in values.items():
                if isinstance(v, (types.ModuleType, types.FunctionType, type, functools._lru_cache_wrapper, Lazy)) or n.startswith('__'): continue
                at = f.tell()
                try: pickle.Pickler(Sink(f.write), protocol=5).dump((n, v))
                except OSError: raise
                except Exception: f.seek(at); f.truncate(); lost.append(n)
            f.seek(0)
            while b := f.read(shutil.COPY_BUFSIZE): in_time(); h.update(b)
    except BaseException: os.remove(tmp); raise
    rel = f'left/{place(name, src, root)}_{int(h.hexdigest()[:15], 16)}.pkl'; path = os.path.join(os.path.dirname(d), rel)
    if os.path.exists(path) or os.path.exists(os.path.join(STORE, rel)) or rel in kept_store.shelf().at: os.remove(tmp)
    else:
        os.replace(tmp, path)
        with open(path.removesuffix('.pkl') + '.json', 'w') as f: json.dump(dict(step=name, script=once.short(src, root), built=stamp(), why=why, holds={n: brief(v) for n, v in values.items() if not n.startswith('__')}, not_saved=lost), f)
    return os.path.join(STORE, rel)


def rescue(x, out, failed, frame, secs):
    """For a run that was already going when this file changed (12-25): its recorder still asks for this."""
    src = os.path.realpath(x.code.co_filename); say(f"{x.code.co_qualname} is saved by name: keep.left('{leave(x.code.co_qualname, src, once.root_of(src), {**frame.f_locals, 'return': out}, 'an older recorder')}')")


def left(path):
    """What leave() saved: {name: value}."""
    out = {}; rel = kept_store.rel_of(path)
    with kept_store.open_(rel) if rel else open(path, 'rb') as f:
        while True:
            try: n, v = pickle.load(f)
            except EOFError: return out
            out[n] = v


def leave_main(G, failed):
    """What the lines outside functions had built when the script ended."""
    src = os.path.realpath(G['__file__']); own = time.monotonic() - _T0 - ROOT.inner
    if own < floor(own): return
    try:
        with within(None if own >= SLOW_S else own): p = leave('<module>', src, once.root_of(src), dict(G), 'lines outside functions')
        if own >= SLOW_S or failed: say(f"what the lines outside functions built is saved by name: keep.left('{p}')")
    except TooLong: pass
    except Exception as e: say(f'what the lines outside functions built could not be saved ({type(e).__name__}: {e})')


IMPORT_S = time.monotonic() - _T0
