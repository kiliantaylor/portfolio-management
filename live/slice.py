"""Copy the inputs the live run needs from the project files into a folder that becomes the `live-data` branch.

    python3 live/slice.py OUT [--root /mnt/project-files] [--date D]
    python3 live/slice.py OUT --research SYM [SYM ...] [--root /mnt/project-files]
    python3 live/slice.py OUT --tape [--root /mnt/project-files]   (tape hold file only, after tape_hold.py clear)

OUT may already hold yesterday's slice (a clone of live-data): run folders of past dates are kept when the
same file is already there with the same size and the source has not been modified since that slice was taken
(slice.json 'time'), so a nightly run only reads what changed from the slow mount.
Writes OUT/base.json, the DATA embedded in the published valuation/report.html, which the live patch is measured from.

--research (Kilian 2026-11-05, "valuation changes go live at once"): OUT is the live-data clone of the published slice.
Adds each named symbol's newest finished research round dated after the slice date D (a model update done today, which
the nightly can only pick up after the 4:15pm ET close bar) and lists it in slice.json 'research' {SYM: RDATE}; live/remark.py
then re-marks that name with combine.py --research RDATE on every live run, so the page's target, take-profit, stop and
the held names' sizing move intraday. Finished = runs/RDATE/SYM has supervisor.json, result.json and a clean
citation_audit.json, a model_engine.json that values the current supervisor.json (combine.model_leg), and
data/name_updates.json does not hold the name pending. D, base.json and every other slice file
stay as they are (only files the slice lacks are added), so the page's patch key and the close-bar guard are untouched.
A republish on the same D keeps the list (each name re-checked); the next nightly slice (D = RDATE) drops it, since the
nightly re-mark picks the round up itself."""
import concurrent.futures as cf, glob, json, os, re, shutil, sys, time

ARGS = sys.argv[1:]
OUT = os.path.abspath(ARGS[0])
ROOT = ARGS[ARGS.index('--root') + 1] if '--root' in ARGS else '/mnt/project-files'
V = f'{ROOT}/valuation'
D = ARGS[ARGS.index('--date') + 1] if '--date' in ARGS else sorted(p.split('/')[-2] for p in glob.glob(f'{V}/runs/*/review_summary.json'))[-1]
SKIP = re.compile(r'\.bak|\.tmp$|/__pycache__/|/gate/|/locks/')

def walk(base, keep=lambda p: True):
    for dp, dn, fn in os.walk(base):
        for f in fn:
            p = os.path.join(dp, f)
            if not SKIP.search(p) and keep(p): yield p

TRACER = r"""import builtins, io, json, os, sys, runpy
root, out, tmp, script = sys.argv[1:5]; seen = set()
_open, _isfile, _real = builtins.open, os.path.isfile, os.path.realpath
def under(p):
    try: return _real(p).startswith(root + '/')
    except TypeError: return False
def note(p):
    q = _real(p)
    if q.startswith(root + '/') and _isfile(q): seen.add(q)
def mirror(p): return os.path.join(tmp, 'w', _real(p)[len(root) + 1:])
def topen(p, mode='r', *a, **k):  # the run reads the project files and writes into a scratch mirror, never the mount
    if isinstance(p, (str, os.PathLike)) and under(p):
        m = mirror(p)
        if any(c in mode for c in 'wax+'):
            os.makedirs(os.path.dirname(m), exist_ok=True); return _open(m, mode, *a, **k)
        if _isfile(m): return _open(m, mode, *a, **k)  # read back what the run wrote
        if str(p).endswith('data/live_quotes.json') and os.environ.get('TRACE_QUOTES'): note(p); return _open(os.environ['TRACE_QUOTES'], mode, *a, **k)
        note(p)
    return _open(p, mode, *a, **k)
builtins.open = io.open = topen
def logged(f):
    def g(p, *a, **k):
        if under(p) and _isfile(mirror(p)): return f(mirror(p), *a, **k)
        r = f(p, *a, **k)
        if under(p): note(p)
        return r
    return g
for n in ('exists', 'isfile', 'getsize', 'getmtime'): setattr(os.path, n, logged(getattr(os.path, n)))
def blocked(f):
    def g(*a, **k):
        if any(under(x) for x in a if isinstance(x, (str, os.PathLike))):
            if f.__name__ in ('replace', 'rename'): return f(*(mirror(x) if under(x) else x for x in a))
            return None
        return f(*a, **k)
    return g
for n in ('replace', 'rename', 'remove', 'unlink', 'chmod', 'utime', 'makedirs', 'mkdir'): setattr(os, n, blocked(getattr(os, n)))
def hook(ev, args):
    if ev != 'open' or not isinstance(args[0], str) or not under(args[0]): return
    if (args[1] and any(c in str(args[1]) for c in 'wax+')) or (args[2] or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
        raise PermissionError('slice trace: no writes under ' + root)
sys.addaudithook(hook)
os.chdir(os.path.dirname(script)); sys.path.insert(0, os.path.dirname(script)); sys.argv = [script] + sys.argv[5:]
try: runpy.run_path(script, run_name='__main__')
finally: _open(out, 'w').write('\n'.join(sorted(seen)))
"""

def traced(script, *args, env=None):
    """Every file under ROOT that `script` reads or checks for, run against the project files read-only (writes go to /tmp)."""
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        open(f'{tmp}/t.py', 'w').write(TRACER)
        real = os.path.realpath(ROOT)
        r = subprocess.run(['python3', '-I', f'{tmp}/t.py', real, f'{tmp}/seen', tmp, f'{V}/{script}', *args],
                           capture_output=True, text=True, env={**os.environ, **(env or {})})
        if r.returncode: sys.exit(f'{script} trace failed:\n' + r.stderr[-2000:])
        return [ROOT + p[len(real):] for p in open(f'{tmp}/seen').read().split('\n') if p and '__pycache__' not in p]

def traced_review():  # review.py at live prices, with tonight's quotes dated tomorrow so the live repricing path runs
    import tempfile
    q = json.load(open(f'{V}/data/live_quotes.json'))
    for x in (q.get('quotes') or {}).values(): x['date'] = '9999-12-31'
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump(q, f)
    try: return traced('review.py', D, env={'LIVE_QUOTES': '1', 'TRACE_QUOTES': f.name})
    finally: os.unlink(f.name)

def wanted():
    """Every file the live run reads. 2026-11-30 (Kilian "it takes you too long to publish to pt"): the traced scripts
    run side by side (they only read the project files; their writes go to their own temp folders), not one by one."""
    out = []
    out += glob.glob(f'{V}/*.py')
    out += [f'{ROOT}/adhoc/page_search.py', f'{ROOT}/risk/riskcalc.py']
    out += glob.glob(f'{ROOT}/risk/model/*.json')
    out += [p for p in glob.glob(f'{V}/data/*.json') if not SKIP.search(p)]
    trades = json.load(open(f'{V}/data/trades.json'))
    held = {t['symbol'] for t in (trades['trades'] if isinstance(trades, dict) else trades)}
    out += [p for p in glob.glob(f'{V}/data/daily_*.csv') if p[len(V) + 12:-4] in held]
    out += list(walk(f'{ROOT}/portfolio/data'))
    # live/scorecard_live.py reruns the Scorecard box's live book (Kilian 2026-11-27); its closes for every name ever held
    out += glob.glob(f'{V}/scoring/*.py')  # all of them, as valuation/*.py above: scorecard.py alone failed every live run once it imported step_ok.py (seen 2026-12-23)
    out += [p for p in glob.glob(f'{V}/analyst_weights/history/px_*.csv') if p.split('/px_')[-1][:-4] in held | {'SPY'}]
    out += list(walk(f'{V}/priors/{D}'))
    jobs = [('build_report.py', D, '--out', '/tmp/slice_trace_page.html')]
    marked = sorted(s for s in held if os.path.exists(f'{V}/priors/{D}/{s}.json'))
    if marked: jobs.append(('combine.py', D, *marked, '--dry-run'))  # what live/remark.py needs to re-mark a held name
    # live/remark.py re-marks, and live/swaps.py scores, any unheld gate-clean name that falls under its Entry below
    out.append(f'{ROOT}/market_color/beats_check.py')
    cands = sorted(s for s in (p.split('/')[-2] for p in glob.glob(f'{V}/runs/{D}/*/result.json'))
                   if os.path.exists(f'{V}/priors/{D}/{s}.json')
                   and (json.load(open(f'{V}/runs/{D}/{s}/result.json')).get('citation_gate') or {}).get('status'))
    if cands:
        jobs.append(('combine.py', D, *cands, '--dry-run'))
        sys.path.insert(0, V); import book  # allocate.py sizes unheld names only, as the nightly does
        now = {p['symbol'] for p in book.load()['positions'] if p.get('shares')}
        jobs.append(('allocate.py', D, *[s for s in cands if s not in now]))  # the inputs of beats_check.py's probe (allocate.py's own code up to its Sharpe test)
        # 2026-11-25 (Kilian card 'Swap buys the full target'): live/swaps.py sizes a swap-in at its held-name target,
        # review.py's own sizing on the book after the trade (valuation/swap_size.py), so its inputs for each candidate go in too
        jobs += [('swap_size.py', D, s) for s in cands if s not in now]
    with cf.ThreadPoolExecutor(max(2, os.cpu_count() or 2)) as ex:
        runs = [ex.submit(traced, *j) for j in jobs] + [ex.submit(traced_review)]
        for r in runs: out += r.result()
    return out

def base_key(data):  # the page computes the same key from its embedded DATA (applyLive in report_template.html)
    return f"{data.get('as_of')}|{data.get('generated')}|{(data.get('live') or {}).get('time_utc')}"

def research(syms):
    meta = json.load(open(f'{OUT}/slice.json')); D0 = meta['date']
    today = __import__('datetime').datetime.now(__import__('zoneinfo').ZoneInfo('America/New_York')).date().isoformat()
    try: pend = json.load(open(f'{V}/data/name_updates.json')).get('names') or {}
    except FileNotFoundError: pend = {}
    got, why = dict(meta.get('research') or {}), {}
    import datetime as _dt
    built = _dt.datetime.fromisoformat(meta['base'].split('|')[1].replace('Z', '+00:00')).timestamp()  # the page build the slice holds
    for s in syms:
        rs = sorted(p.split('/')[-3] for p in glob.glob(f'{V}/runs/*/{s}/supervisor.json'))
        # 2026-11-10: also a round dated on or before D0 that was finished (or updated in place) after the page build the
        # slice was cut from: NVDA/AMAT rounds dated D0 and T/VST updated in their 11-05 rounds all finished after it
        def touched(r): return max((os.path.getmtime(f) for f in (f'{V}/runs/{r}/{s}/supervisor.json', f'{V}/runs/{r}/{s}/model_engine.json') if os.path.exists(f)), default=0) > built
        rs = [r for r in rs if D0 < r <= today or (r <= D0 and touched(r))]
        if not rs: why[s] = f'no research round after the slice date {D0} or finished after the slice build'; continue
        R = rs[-1]; rd = f'{V}/runs/{R}/{s}'
        try: ca = json.load(open(f'{rd}/citation_audit.json'))
        except FileNotFoundError: ca = {}
        if ca.get('clean') is not True: why[s] = f'runs/{R}/{s}/citation_audit.json missing or not clean'; continue
        if not os.path.exists(f'{rd}/result.json'): why[s] = f'runs/{R}/{s} has no result.json (round not finished)'; continue
        if os.path.exists(f'{rd}/model_engine.json'):  # the model must value this exact set, as the nightly's combine will see it
            sys.path.insert(0, V); import combine
            sm, sm_why = combine.model_leg(R, s, 'clean')  # was standard_model until 2026-11-14; live/contract.py checks the name
            if not sm: why[s] = f'runs/{R}/{s}: standard model not usable ({sm_why})'; continue
        e = pend.get(s) or {}
        if e.get('status') == 'pending': why[s] = f'data/name_updates.json holds {s} pending: run name_update.py finish first'; continue
        files = set(walk(rd))
        for f in (f'{V}/priors/{R}/{s}.json', f'{V}/priors/{R}/1m/{s}.json'):
            if os.path.exists(f): files.add(f)
        # what combine.py reads to re-mark at D on this round; the slice already holds the nightly's copy of anything shared
        own = (f'{V}/runs/{R}/{s}/', f'{V}/priors/{R}/')
        for f in traced('combine.py', D0, s, '--research', R, '--dry-run'):
            if f.startswith(own) or not os.path.exists(os.path.join(OUT, os.path.relpath(f, ROOT))): files.add(f)
        for f in files:
            dst = os.path.join(OUT, os.path.relpath(f, ROOT)); os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(f, dst)
        got[s] = R
    meta['research'] = got
    tape()  # 2026-11-05: a hold cleared alongside the research reaches the live job with it
    json.dump(meta, open(f'{OUT}/slice.json', 'w'))
    print(json.dumps(dict(date=D0, base=meta['base'], research=got, refused=why)))
    return [x for x in syms if x in got and x not in why]

def tape():
    """Copy the tape-triggered news hold (valuation/tape_hold.py and data/tape_hold.json) into the published slice, so a
    hold cleared intraday (tape_hold.py clear) reaches the live job before the next nightly slice. D and base stay."""
    for f in (f'{V}/tape_hold.py', f'{V}/data/tape_hold.json'):
        if os.path.exists(f):
            dst = os.path.join(OUT, os.path.relpath(f, ROOT)); os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(f, dst)

NOW = time.time()
try: _prev = json.load(open(f'{OUT}/slice.json'))
except Exception: _prev = {}
PREV = float(_prev.get('time') or 0)  # 0 with no stamp: recopy everything once
PREV_RESEARCH = _prev.get('research') or {}
MARGIN = 600  # network-mount clocks can drift; anything touched near the last slice is recopied

def copy(src):
    rel = os.path.relpath(src, ROOT); dst = os.path.join(OUT, rel)
    # reuse the last copy unless the source was edited after that slice (a same-size edit of
    # runs/2026-10-28/GOOGL/supervisor.json slipped through a size-only check on 2026-11-02). Past runs only until
    # 2026-11-30; now every file (risk models, code, price history rarely change), so a republish reads only what changed
    # from the slow mount. Today's run folder is always recopied.
    fresh = f'/runs/{D}/' not in rel
    if fresh and os.path.exists(dst):
        st = os.stat(src)
        if os.path.getsize(dst) == st.st_size and st.st_mtime < PREV - MARGIN: return 0
    os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(src, dst); return 1

if __name__ == '__main__':
    # 2026-11-16: refuse to slice when valuation/ no longer has a function or script the live job calls (the 11-14
    # standard_model -> model_leg rename broke --research); loud exit here instead of a quiet failure on the page
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import contract
    broken = contract.check(V)
    if broken:
        for b in broken: print('LIVE CONTRACT BROKEN: ' + b, file=sys.stderr)
        sys.exit('live/slice.py: not slicing until live/ and valuation/ agree again (python3 live/contract.py ' + V + ')')
    if '--tape' in ARGS:
        tape(); print(json.dumps(dict(tape=True))); sys.exit(0)
    if '--research' in ARGS:
        rest = ARGS[ARGS.index('--research') + 1:]
        syms = [a.upper() for a in rest[:next((i for i, a in enumerate(rest) if a.startswith('--')), len(rest))]]
        if not syms: sys.exit('--research needs at least one symbol')
        sys.exit(0 if research(syms) else 2)  # 2: every symbol was refused (refusals print either way)
    files = sorted(set(wanted()))
    with cf.ThreadPoolExecutor(16) as ex: n = sum(ex.map(copy, files))
    keep = {os.path.relpath(p, ROOT) for p in files}
    # 2026-12-24: publish_pt.py builds a page's inputs before the page is up, so the stamps in the project files still name the page
    # that is; SLICE_STAMPS is the folder holding the new page's own (hourly_publish_state.json, published_page.json)
    for p in glob.glob(f"{os.environ.get('SLICE_STAMPS') or '/nonexistent'}/*.json"):
        dst = f'{OUT}/valuation/data/{os.path.basename(p)}'; os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(p, dst); keep.add(os.path.relpath(dst, OUT))
    gone = 0
    for p in walk(OUT):
        rel = os.path.relpath(p, OUT)
        if rel not in keep and rel not in ('base.json', 'slice.json') and rel.split(os.sep)[0] != '.git': os.remove(p)  # .git is a folder in a clone, a file in a worktree; gone += 1
    h = open(f'{V}/report.html').read()
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', h, re.S)
    base = json.loads(m.group(1).replace('<\\/', '</'))
    json.dump(base, open(f'{OUT}/base.json', 'w'))
    key = base_key(base)
    json.dump(dict(date=D, base=key, time=NOW), open(f'{OUT}/slice.json', 'w'))
    print(json.dumps(dict(date=D, files=len(files), copied=n, removed=gone, base=key)))
    # 2026-11-05: a same-day republish re-slices on the same D; research pushed today still postdates D, so carry it
    # (re-checked and re-copied) rather than drop it until the nightly (an 11:54am ET AMAT publish dropped NVDA/AVGO)
    carry = sorted(k for k, v in PREV_RESEARCH.items() if v > D)
    if carry: research(carry)
