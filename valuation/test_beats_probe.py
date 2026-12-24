"""The swap test's probe (market_color/beats_check.py) is a function allocate.py calls by name, not text pasted into it. 2026-12-23: a removed
comment line and a removed setting stopped every swap test, nightly and live. Usage: python3 valuation/test_beats_probe.py"""
import ast, builtins, glob, hashlib, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); MC = os.path.join(os.path.dirname(HERE), 'market_color')
A = open(os.path.join(HERE, 'allocate.py')).read(); B = open(os.path.join(MC, 'beats_check.py')).read()
ta, tb = ast.parse(A), ast.parse(B)
probe = next(n for n in tb.body if isinstance(n, ast.FunctionDef) and n.name == 'probe')


def stored(t):
    return ({n.id for n in ast.walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {a.arg for n in ast.walk(t) if isinstance(n, ast.arguments) for a in n.args}
            | {n.name for n in ast.walk(t) if isinstance(n, ast.FunctionDef)} | {(a.asname or a.name).split('.')[0] for n in ast.walk(t) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names})


def unknown(fn, module):
    """Names a function reads that nothing gives it."""
    top = {x for n in module.body if n is not fn for x in ([n.name] if isinstance(n, ast.FunctionDef) else stored(n))}
    return {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} - stored(fn) - top - set(dir(builtins))


calls = [n for n in ast.walk(ta) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'probe']
assert len(calls) == 1 and not calls[0].args, 'allocate.py calls the probe once, by name'
passed = {k.arg: k.value.id for k in calls[0].keywords}; args = {a.arg for a in probe.args.args}
assert set(passed) == args, set(passed) ^ args
assert set(passed.values()) <= stored(ta), f'allocate.py no longer has {set(passed.values()) - stored(ta)}'
assert not unknown(probe, tb), f'the probe reads names nobody gives it: {unknown(probe, tb)}'
bad = ast.parse('def probe(syms):\n    return [x for x in syms if x != IDX]'); assert unknown(bad.body[0], bad) == {'IDX'}, 'the Dec 23 fault is caught'
assert "'allocate.py')).read()" not in B and '.replace(' not in ast.unparse(next(n for n in tb.body if getattr(n, 'name', '') == 'main')), 'allocate.py is run, not patched'
writes = [n.lineno for n in ast.walk(ta) if isinstance(n, ast.Call) and getattr(n.func, 'id', '') == 'open' and len(n.args) > 1 and getattr(n.args[1], 'value', '') == 'w']
assert calls[0].lineno < min(writes), 'the probe runs before anything is written'

# a real run on the newest day sized: an answer in its own file, and that day's allocation untouched
D = max(f.split(os.sep)[-2] for f in glob.glob(os.path.join(HERE, 'runs', '20*', 'portfolio.json'))
        if os.path.exists(os.path.join(os.path.dirname(f), 'review_summary.json')))
sys.path.insert(0, HERE); import book
held = {p['symbol'] for p in book.load()['positions'] if p.get('shares')}
sym = next(s for s in sorted(os.listdir(os.path.join(HERE, 'runs', D))) if s not in held and os.path.exists(os.path.join(HERE, 'runs', D, s, 'result.json')) and os.path.exists(os.path.join(HERE, 'priors', D, s + '.json')))
sha = lambda: {f: hashlib.sha256(open(f, 'rb').read()).hexdigest() for f in (os.path.join(HERE, 'runs', D, 'portfolio.json'), os.path.join(HERE, 'runs', D, sym, 'allocation.json')) if os.path.exists(f)}
was = sha(); out = os.path.join(tempfile.mkdtemp(prefix='beats_probe_'), 'x.json')
r = subprocess.run([sys.executable, '-c', f'import sys; sys.path.insert(0, {MC!r}); import beats_check; beats_check.main({D!r}, [{sym!r}], {out!r})'], capture_output=True, text=True, timeout=600)
assert r.returncode == 0, r.stderr[-1500:]
t = json.load(open(out)); assert t['as_of'] == D and isinstance(t['base_sharpe'], float) and (sym in [c['sym'] for c in t['candidates']] + t['gated_out'] or t['not_researched_skipped'] == 1), t
assert sha() == was, 'the test changed the day\'s allocation'
print('test_beats_probe: ok', D, sym)
