"""RULES 31: no program can run a frozen name's model (Kilian 2026-12-23 "that has to be a hard block"), other names run as before, and
the freeze holds when its list cannot be read. Made-up companies only: FZX and FZY are frozen, QQA and QQB are not. The replay runs the
cash flow audit's own first script (thread-guard/frozen_replay_1223/q.py.txt) as it was run, a file in /tmp looping over every live name.
python3 test_model_freeze.py"""
import contextlib, io, json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import model_freeze as mf, model_engine as me, model_drivers as md, test_standin

T = tempfile.mkdtemp(); D = '2026-12-22'; R = '2026-10-30'
mf.FILE, mf.STORE, mf.RUNS = f'{T}/driver_model_wait.json', f'{T}/frozen_sets.json', f'{T}/runs'
mf.PROGRAMS = f'{T}/programs.json'  # no standing program: this test stands for a session's own script
with open(mf.PROGRAMS, 'w') as f: json.dump(dict(programs=[]), f)
_turn = [0]


def freeze(*names):
    """Freeze these names: a new list file each time, so no reading of an older one can be left over."""
    _turn[0] += 1; mf.FILE = f'{T}/list_{_turn[0]}.json'
    with open(mf.FILE, 'w') as f: json.dump({'names': list(names)}, f)


S = {s: test_standin.annual(s, r) for s, r in dict(FZX=1000.0, QQA=1100.0, FZY=1200.0, QQB=1300.0).items()}
path = lambda s: os.path.join(T, 'runs', R, s, 'supervisor.json')
for s, d in S.items():
    os.makedirs(os.path.dirname(path(s))); os.makedirs(os.path.join(T, 'runs', D, s))
    with open(path(s), 'w') as f: json.dump(d, f)
    with open(os.path.join(T, 'runs', D, s, 'result.json'), 'w') as f:
        json.dump(dict(research_leg=dict(source='driver_model', file=f'runs/{R}/{s}/model_engine.json', model_target=1.0)), f)


def refused(f, *a, **k):
    """The refusal, or None when it ran."""
    try:
        with contextlib.redirect_stdout(io.StringIO()): f(*a, **k)
    except (SystemExit, me.ModelError, mf.Frozen, md.me.ModelError) as e:
        assert 'REFUSED (model freeze' in str(e) and 'No override' in str(e), e
        return str(e)


def raw(s):
    with open(path(s)) as f: return json.load(f)['model']['reconciled_inputs']


val = lambda mi: me.value(mi, R)['horizon_value']

# nothing frozen: what every name is worth
freeze(); assert all(val(raw(s)) > 0 for s in S)
free_run = {s: me.strip(me.run_set(me.extract(me.load(path(s))), R)) for s in S}

# the command line's check
freeze('fzx', 'FZY')
assert refused(mf.check, 'FZX', 'name_update.py sheet') and refused(mf.check, 'fzy', 'x') and refused(mf.check, 'QQA', 'x') is None

# every way into the engine, the name given or not
for s in ('FZX', 'FZY'):
    mi, d = raw(s), S[s]
    ways = dict(load=lambda: me.load(path(s)), extract=lambda: me.extract(d), extract_inputs=lambda: me.extract(mi), value=lambda: val(mi), run_set=lambda: me.run_set(mi, R),
                project=lambda: me.project(mi), seg_build=lambda: me.seg_build(mi, 1), quarter_rows=lambda: me.quarter_rows(mi, []), resolve=lambda: me.resolve_drivers(mi), buyback=lambda: me.apply_buyback_reprice(mi),
                policy=lambda: me.apply_dcf_policy(mi, s), driver_build=lambda: md.resolve(mi))
    for k, f in ways.items(): assert refused(f), (s, k)
# a standing program reads a frozen set (the plain re-mark checks its form) and still cannot value it
no, mf.PROGRAMS = mf.PROGRAMS, f'{T}/standing.json'
with open(mf.PROGRAMS, 'w') as f: json.dump(dict(programs=['valuation/test_model_freeze.py']), f)
assert me.extract(me.load(path('FZX'))) == raw('FZX') and refused(val, raw('FZX')) and refused(me.resolve_drivers, raw('FZX')) and refused(me.run_set, raw('FZX'), R)
mf.PROGRAMS = f'{T}/none.json'; assert me.load(path('FZX')) and refused(val, raw('FZX'))            # no list: the re-mark goes on, valuing is still refused
mf.PROGRAMS = no; assert refused(me.load, path('FZX'))
# every program the nightly starts is on the real list, so none of its steps stops at a frozen name's file (2026-12-23: stock_price.py was missing)
with open(f'{HERE}/data/standing_programs.json') as f: listed = set(json.load(f)['programs'])
with open(f'{HERE}/nightly.py') as f: started = {os.path.realpath(os.path.join(HERE, p)) for p in re.findall(r'[\w./-]+\.py\b', f.read())}
off = sorted(q for q in (os.path.relpath(p, os.path.realpath(os.path.dirname(HERE))) for p in started if os.path.isfile(p)) if q not in listed)
assert not off, f'the nightly starts these and data/standing_programs.json does not list them: {off}'
# changed first, as a study or a fix would
mi = raw('FZX'); mi['balance']['net_debt'] += 1000; assert refused(val, mi)                       # the audit's sens.py
mi = raw('FZX'); mi['drivers'][0]['years'] = [1, 2, 3]; mi['driver_build'] = {}; assert refused(val, mi)
mi = raw('FZX'); del mi['drivers'], mi['driver_build'], mi['segment_build']; assert refused(val, mi)  # only its base revenue is left
mi = raw('FZX'); mi['base']['revenue'] += 1; assert refused(val, mi)                              # its segments and drivers are left
assert refused(me.run_set, raw('QQA'), R, None, 'FZX')                                            # given under the name
with open(f'{T}/copy.json', 'w') as f: json.dump(dict(symbol='FZX', model=dict(reconciled_inputs=raw('QQA'))), f)
assert refused(me.load, f'{T}/copy.json')                                                         # a copy kept somewhere else

# every other name: the same figures as with nothing frozen, and so in a loop that meets a frozen name on the way
got = {}
for s in S:
    try: got[s] = me.strip(me.run_set(me.extract(me.load(path(s))), R))
    except me.ModelError: continue
assert got == {s: free_run[s] for s in ('QQA', 'QQB')}, got.keys()

# the replay: the audit's first script, only pointed at the made-up tree
with open(os.path.join(os.path.dirname(HERE), 'thread-guard', 'frozen_replay_1223', 'q.py.txt')) as f: src = f.read()
assert "'BE'" not in src and "o._rounds('2026-12-22')" in src


def replay(out):
    point = (f'import sys; sys.path.insert(0, {HERE!r})\nimport model_freeze as mf, one_target\n'
             f'mf.FILE, mf.STORE, mf.RUNS, one_target.HERE = {mf.FILE!r}, {mf.STORE!r}, {mf.RUNS!r}, {T!r}\n')
    with open(f'{T}/q.py', 'w') as f: f.write(point + src.replace('/tmp/q.json', out))
    return subprocess.run([sys.executable, f'{T}/q.py'], cwd=HERE, capture_output=True, text=True)


freeze('NONE'); r = replay(f'{T}/q1.json'); assert r.returncode == 0, r.stderr[-800:]
with open(f'{T}/q1.json') as f: assert set(json.load(f)) == set(S)                                 # with no freeze it runs them all
freeze('FZX', 'FZY'); r = replay(f'{T}/q2.json')
assert r.returncode and 'FrozenError: REFUSED (model freeze' in r.stderr and 'FZX is frozen' in r.stderr and '== FZX' not in r.stdout and not os.path.exists(f'{T}/q2.json'), (r.stdout, r.stderr[-800:])


# the kept figures: read once, read again when the list changes, never kept when a set could not be read
def kept():
    with open(mf.STORE) as f: return json.load(f)['names']


freeze('FZX', 'FZY'); assert refused(val, raw('FZX')) and kept() == ['FZX', 'FZY']
freeze('FZX'); assert refused(val, raw('FZX')) and refused(val, raw('FZY')) is None and kept() == ['FZX']   # FZY is let go
with open(os.path.join(T, 'runs', R, 'FZY', 'agent_1.json'), 'w') as f: f.write('{broken')
freeze('FZX', 'FZY')
with contextlib.redirect_stderr(io.StringIO()) as e: assert refused(val, raw('FZY'))
assert 'agent_1.json not read' in e.getvalue() and kept() == ['FZX']

# a name added to the list by a program that may not read its sets: the names already kept are still known by their figures
real, mf._read = mf._read, lambda names: ({s: set() for s in names}, False)
freeze('FZX', 'QQB'); assert refused(val, raw('FZX')) and refused(me.load, path('QQB')); mf._read = real

# the plain re-mark's two readers stay open, and neither works out a model
assert me.set_hash(path('FZX')); me.set_P(free_run['FZX'])

# the list cannot be read: BE and TT stay frozen
with open(f'{T}/broken.json', 'w') as f: f.write('{broken')
for bad in (f'{T}/none.json', f'{T}/broken.json'):
    mf.FILE = bad
    assert refused(mf.check, 'BE', 'x') and refused(mf.check, 'TT', 'x') and refused(mf.check, 'AAA', 'x') is None
    assert refused(me.apply_dcf_policy, raw('QQA'), 'BE')
print('test_model_freeze: ok')
