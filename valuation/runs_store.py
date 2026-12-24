"""Read a run file whether it is still loose in runs/ or packed into the monthly archive (Kilian card 2026-11-14
"45-day window + monthly archive"; packer: routines/runs_archive.py).

Run days older than 45 days are packed into valuation/runs_archive/YYYY-MM.zip, one member per original file at its
original relative path (e.g. 2026-09-25/ABT/result.json), byte for byte. Each name's newest copy of every file, its newest
run folder and its recent research rounds stay loose, so most scripts never need this. Scripts that look further back
(e.g. scoring/scorecard.py reading a year-old forecast's result.json) read through here.

    import runs_store            # load by path in Actions: exec(open('.../valuation/runs_store.py').read(), g)
    runs_store.read_bytes('2026-09-25', 'ABT', 'result.json')   -> bytes or None
    runs_store.load_json('2026-09-25', 'ABT', 'result.json')    -> parsed JSON or None
    runs_store.exists('2026-09-25', 'ABT', 'result.json')
    runs_store.dates_with('ABT', 'result.json')                 -> sorted dates, loose and archived

2026-11-30 (Kilian "just fix it so stuff reads git" / "i don't want old runs taking up project space"): forecast data files
(result.json, supervisor.json, agent_N.json, sheet_route.json, driver_model_*.xlsx) are committed to git by nightly.py
data_commit and taken off disk by runs_archive.py once HEAD holds them byte for byte. Reads fall back loose -> zip -> git HEAD.
"""
import glob, json, os, subprocess, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, 'runs')
ARCH = os.path.join(HERE, 'runs_archive')
_ZIPS = {}
_GIT = None  # set of paths under runs/ that HEAD holds


def _git_cmd(*a):
    return ['git', '-C', os.path.dirname(HERE), '-c', 'safe.directory=*'] + list(a)


def _git_names():
    global _GIT
    if _GIT is None:
        try:
            out = subprocess.run(_git_cmd('ls-tree', '-r', '--name-only', 'HEAD', '--', 'valuation/runs'),
                                 capture_output=True, timeout=300).stdout.decode()
            _GIT = {l[len('valuation/runs/'):] for l in out.splitlines() if l}
        except Exception: _GIT = set()
    return _GIT


_GITDAYS = None  # top-level names under runs/ in HEAD
_GITHAS = {}  # rel -> bool, from one batched cat-file call


def _git_days():
    """Day folders HEAD holds under runs/: a non-recursive ls-tree (one tree object, ~0.2 s). The recursive listing in
    _git_names() reads every tree object and took 30-110 s on the shared folder's loose objects (12-21 name_history hang)."""
    global _GITDAYS
    if _GITDAYS is None:
        try:
            out = subprocess.run(_git_cmd('ls-tree', '--name-only', 'HEAD', 'valuation/runs/'),
                                 capture_output=True, timeout=60).stdout.decode()
            _GITDAYS = sorted(l.rsplit('/', 1)[-1] for l in out.splitlines() if l)
        except Exception: _GITDAYS = []
    return _GITDAYS


def _git_has(rels):
    """{rel: whether HEAD holds valuation/runs/rel}, one `git cat-file --batch-check` for all unknown rels (cached)."""
    rels = list(dict.fromkeys(rels))
    todo = [r for r in rels if r not in _GITHAS]
    if todo:
        days = set(_git_days())
        ask = [r for r in todo if r.split('/')[0] in days]
        for r in todo:
            if r not in ask: _GITHAS[r] = False
        if ask:
            try:
                out = subprocess.run(_git_cmd('cat-file', '--batch-check'), capture_output=True, timeout=120,
                                     input=''.join(f'HEAD:valuation/runs/{r}\n' for r in ask).encode()).stdout.decode().splitlines()
                if len(out) != len(ask): raise ValueError('cat-file answered %d of %d' % (len(out), len(ask)))
                for r, l in zip(ask, out): _GITHAS[r] = not l.endswith(' missing') and ' blob ' in l
            except Exception:
                for r in ask: _GITHAS[r] = r in _git_names()
    return {r: _GITHAS[r] for r in rels}


def _git_read(rel):
    if not _git_has([rel])[rel]: return None
    try:
        r = subprocess.run(_git_cmd('show', f'HEAD:valuation/runs/{rel}'), capture_output=True, timeout=120)
        return r.stdout if r.returncode == 0 else None
    except Exception: return None


def _zip(month):
    if month not in _ZIPS:
        p = os.path.join(ARCH, f'{month}.zip')
        try: z = zipfile.ZipFile(p)
        except (OSError, zipfile.BadZipFile): z = None
        _ZIPS[month] = (z, set(z.namelist()) if z else set())
    return _ZIPS[month]


def _rel(date, sym, name):
    return '/'.join(x for x in (date, sym, name) if x)


def read_bytes(date, sym, name):
    """sym may be '' for a day-level file (runs/DATE/portfolio.json)."""
    p = os.path.join(RUNS, *[x for x in (date, sym, name) if x])
    try:
        with open(p, 'rb') as f: return f.read()
    except OSError: pass
    z, names = _zip(date[:7])
    r = _rel(date, sym, name)
    if z and r in names: return z.read(r)
    return _git_read(r)


def load_json(date, sym, name):
    b = read_bytes(date, sym, name)
    if b is None: return None
    try: return json.loads(b)
    except ValueError: return None


def exists(date, sym, name):
    if os.path.exists(os.path.join(RUNS, *[x for x in (date, sym, name) if x])): return True
    r = _rel(date, sym, name)
    return r in _zip(date[:7])[1] or _git_has([r])[r]


def dates_with(sym, name):
    out = {f.split(os.sep)[-3] for f in glob.glob(os.path.join(RUNS, '*', sym, name))}
    for p in glob.glob(os.path.join(ARCH, '*.zip')):
        _, names = _zip(os.path.basename(p)[:-4])
        out |= {n.split('/')[0] for n in names if n.split('/', 1)[-1] == f'{sym}/{name}'}
    out |= {r.split('/')[0] for r, ok in _git_has([f'{d}/{sym}/{name}' for d in _git_days()]).items() if ok}
    return sorted(out)


PRI = os.path.join(HERE, 'priors')
PARCH = os.path.join(HERE, 'priors_archive')
_PZ = {}


def prior_json(date, sym, sub=''):
    """priors/DATE/[SUB/]SYM.json whether loose or packed into priors_archive/YYYY-MM.zip (2026-11-24, runs_archive.py)."""
    rel = '/'.join(x for x in (date, sub, f'{sym}.json') if x)
    p = os.path.join(PRI, *rel.split('/'))
    try: return json.load(open(p))
    except OSError: pass
    m = date[:7]
    if m not in _PZ:
        try: z = zipfile.ZipFile(os.path.join(PARCH, f'{m}.zip')); _PZ[m] = (z, set(z.namelist()))
        except (OSError, zipfile.BadZipFile): _PZ[m] = (None, set())
    z, names = _PZ[m]
    return json.loads(z.read(rel)) if z and rel in names else None
