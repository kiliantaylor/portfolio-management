"""Tests for last_step.py: a narrow fix answers only for what it changes, in every check of the step, including any added later
(RULES 28; Kilian 2026-12-22: "you said specifically that you had fixed narrow-fix refusals so clearly that was incorrect")."""
import ast, copy, io, json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import last_step as L
HERE = os.path.dirname(os.path.abspath(__file__))

# ---- reading the step's code: from name_update.fix and scoped_finish.preview, every function of these two modules that is called or
# passed on; in each, every exit (raise, sys.exit, undo, named by the start of its message) and every call into another project module,
# whatever its name. A site is '<function>: <what>'; last_step.SITES says for each why it cannot refuse over an old problem.
MODS = ('name_update', 'scoped_finish')
START = (('name_update', 'fix'), ('scoped_finish', 'preview'))
OWN = ('before', 'judge', 'refuse', 'tie', 'always')  # last_step's functions the step may use


def project_module(n):
    return any(os.path.exists(os.path.join(d, n + '.py')) for d in (HERE, os.path.join(os.path.dirname(HERE), 'routines')))


def _said(call):
    """The first words of an exit's message: its text constants, f-string parts included."""
    t = ' '.join(x.value for a in (call.args if isinstance(call, ast.Call) else [call]) for x in ast.walk(a) if isinstance(x, ast.Constant) and isinstance(x.value, str))
    return ' '.join(t.split())[:60]


def sites(src=None):
    """[(site, always key or None)] of the step; src {module: source} replaces a file (tests)."""
    T = {m: ast.parse((src or {}).get(m) or open(os.path.join(HERE, m + '.py'), encoding='utf-8').read()) for m in MODS}
    F = {m: {n.name: n for n in t.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))} for m, t in T.items()}
    top = {m: [n for n in t.body if isinstance(n, (ast.Import, ast.ImportFrom))] for m, t in T.items()}
    out, seen, todo = {}, set(), list(START)
    while todo:
        m, f = todo.pop(0)
        if (m, f) in seen: continue
        seen.add((m, f)); node = F[m][f]; mod, name = {}, {}
        for n in top[m] + [x for x in ast.walk(node) if isinstance(x, (ast.Import, ast.ImportFrom))]:
            for a in n.names:
                if isinstance(n, ast.Import): mod[(a.asname or a.name).split('.')[0]] = a.name
                else: name[a.asname or a.name] = (n.module, a.name)
        params = {a.arg for a in node.args.args + node.args.kwonlyargs}

        def reached(owner, fn, what, key=None):
            if owner in MODS and fn in F[owner]: todo.append((owner, fn))
            elif owner == 'last_step' and fn in OWN and fn != 'always': pass
            elif project_module(owner): out.setdefault(f'{f}: {what}', key)
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                if n.id in F[m] and n.id not in params: todo.append((m, n.id))   # called, or handed to something that calls it
                elif n.id in name: reached(name[n.id][0], name[n.id][1], '.'.join(name[n.id]))
            elif isinstance(n, ast.Raise): out.setdefault(f"{f}: raise {_said(n.exc) if n.exc else ''}".rstrip(), None)
            elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load):
                v = n.value
                if isinstance(v, ast.Name) and v.id in mod and mod[v.id] not in ('last_step', 'sys', 'os'): reached(mod[v.id], n.attr, f'{mod[v.id]}.{n.attr}')
                elif isinstance(v, ast.Call) and getattr(v.func, 'id', '') in ('__import__', 'import_module'): reached(_said(v), n.attr, f'{_said(v)}.{n.attr}')
            if isinstance(n, ast.Call):
                g = n.func; owner = mod.get(g.value.id) if isinstance(g, ast.Attribute) and isinstance(g.value, ast.Name) else None
                fn = g.attr if isinstance(g, ast.Attribute) else getattr(g, 'id', '')
                if owner == 'last_step':
                    if fn == 'always': out[f'{f}: always {_said(n.args[0])}'] = _said(n.args[0])
                    elif fn not in OWN: out[f'{f}: last_step.{fn}'] = None
                elif (owner in ('sys', 'os') and fn in ('exit', '_exit', 'abort')) or (owner is None and fn in ('undo', 'exit', 'quit', 'SystemExit')):
                    out.setdefault(f'{f}: {fn} {_said(n)}'.rstrip(), None)
    return sorted(out.items())


# ---- the rule, for every check in the list
res = lambda *f, void=None, unsaved=(): dict(found=[list(x) for x in f], void=void, unsaved=list(unsaved))
assert len({c['name'] for c in L.CHECKS}) == len(L.CHECKS) and {c['when'] for c in L.CHECKS} == {'set', 'tail', 'end'}
for c in L.CHECKS:
    n, old = c['name'], ('optics_rev is 4382.4, the shared figure is 3734.0', 'optics_rev')
    go = lambda a, b, names=set(): tuple(len(x) for x in L.sort_out({n: a}, None if b is None else {n: b}, names))
    assert go(res(old), res(old)) == (0, 1), n                                              # already live, left alone: carried
    assert go(res(old), res()) == (1, 0), n                                                 # new
    assert go(res(('optics_rev is 4400.0, the shared figure is 3734.0', 'optics_rev')), res(old)) == (1, 0), n    # changed
    assert go(res(old, old), res(old)) == (1, 1), n                                         # one more of the same
    assert go(res(old), res(old), {'optics_rev'}) == (1, 0), n                              # on something the fix touched
    assert go(res(old), res(old), {'rev'}) == (0, 1), n
    assert go(res(old), None) == (1, 0), n                                                  # finish, or a round that is not live
    assert go(res(old), res(old, void='starts git')) == (1, 0), n                           # no usable before
    R, _ = L.sort_out({n: res(old)}, {n: res(unsaved=['valuation/driver_models/shared_markets.json'])}, set())
    assert 'unsaved edits: valuation/driver_models/shared_markets.json' in R[0]['why'], n    # names the file, maybe another thread's

# ---- what counts as touched
S0 = dict(model=dict(reconciled_inputs=dict(drivers=[dict(id='optics_rev', years=[1, 2]), dict(id='gm', years=[3])],
          horizon_multiples=[dict(metric='P/E', value=30), dict(metric='EV/FCF', value=25)], shared_markets=dict(ai_optics=dict(values=dict(CY2027=1.0)))), ))
def ch(f): S = copy.deepcopy(S0); f(S['model']['reconciled_inputs']); return L.touched_names(S0, S)
def words(r): d = r['drivers'][0]; d['derivation'] = str(d.get('derivation') or 'as filed') + ' and more'
_d0 = _d(S0)[0]['id'] if (_d := lambda S: S['model']['reconciled_inputs'].get('drivers')) and _d(S0) else None
if _d0:
    S0['model']['reconciled_inputs']['drivers'][0].setdefault('derivation', 'as filed'); assert _d0 not in ch(words), 'only a sentence of the driver changed'  # 2026-12-22
    assert _d0 in ch(lambda r: (words(r), r['drivers'][0].update(note2=1))), 'and a figure'
N = ch(lambda r: r['horizon_multiples'][1].update(value=26)); assert 'EV/FCF#0' in N and 'P/E#0' not in N and 'optics_rev' not in N
N = ch(lambda r: r['drivers'][0].update(years=[1, 3])); assert 'optics_rev' in N and 'gm' not in N
N = ch(lambda r: r['shared_markets']['ai_optics']['values'].update(CY2027=1.1)); assert 'ai_optics' in N

# ---- three findings that name their thing in other words than the set does
def found_by(fn, ri, **mods):
    keep = {k: sys.modules.get(k) for k in mods}, L._set; sys.modules.update(mods); L._set = lambda U, s: dict(model=dict(reconciled_inputs=ri))
    try: return getattr(L, fn)('U', 'S')
    finally:
        L._set = keep[1]
        for k, m in keep[0].items(): sys.modules.pop(k) if m is None else sys.modules.update({k: m})
import types, one_eps, eps_tieout, shared_drivers, scoped_finish as F
NS = types.SimpleNamespace
RI = dict(horizon_multiples=[dict(metric='P/E', value=30, eps=5.0), dict(metric='P/E', value=20), dict(metric='EV/FCF', value=9, fcf_per_share=2)],
          driver_build=dict(ntm={'horizon_multiples.P/E.eps': '5'}), scenarios=dict(low=dict(deltas=dict(paths=[dict(path='horizon_multiple.eps')]))))
got = found_by('one_eps', RI, one_eps=NS(check_round=lambda U, s: one_eps.problems(RI), alternatives_problems=lambda U, s: []))
hits = lambda n: [F._hit({n}, h) for _, h in got]
assert hits('P/E#0') == [True, False, False, False] and hits('EV/FCF#0') == [False, True, False, False] and not any(hits('P/E#1'))
assert hits('driver_build.ntm.horizon_multiples.P/E.eps') == [False, False, True, False] and hits('scenarios.low.deltas') == [False, False, False, True]
def tie(rows, fq, excl=None):
    P = NS(mi=dict(balance=dict(nonop_excluded=excl or {})), Q=[dict(actual=True)] + fq); fc = eps_tieout.forecast_check(P, rows)
    assert fc['ok'] == (not fc['fails']) and set(fc) == {'ok', 'carries_line', 'how', 'fails'}
    return dict(found=[list(x) for x in fc['fails']], void=None, unsaved=[])
def cmp(b, a, names=()): return tuple([f['text'].split('. To fix')[0][:28] for f in x] for x in L.sort_out({'EPS tie-out (RULES 19)': a}, {'EPS tie-out (RULES 19)': b}, set(names)))
row = lambda end, bad=False, **k: dict(end=end, status='ok', gaap_ties=not bad, why=f'rebuilt 1.0 vs filed 1.10', lines=dict(filed_nonop_ex_marks=5.0), **k)
A, B, C = '2026-01-31', '2026-04-30', '2026-07-31'; line = [dict(end='2026-10-31', interest=1), dict(end='2027-01-31', interest=1)]; bare = [dict(end='2026-10-31', interest=1), dict(end='2027-01-31')]
old = tie([row(A, True), row(B, True)], line)
assert cmp(old, tie([row(A), row(B, True)], line)) == ([], ['2026-04-30 does not rebuild ' ])                         # one of two repaired: the other is left alone
assert cmp(old, tie([row(A, True), row(B, True), row(C, True)], line))[0] == ['2026-07-31 does not rebuild ']           # one more
R, I = cmp(old, tie([row(A, True), row(B, True)], bare)); assert R == ['forecast quarter 2027-01-31 '] and len(I) == 2   # an old quarter does not hide a dropped line
assert cmp(old, tie([dict(row(A, True), model_formula=9, walk=dict(tax=3)), row(B, True)], line)) [0] == []              # the model's own figures moved (net debt, tax)
none = tie([row(A)], [dict(end='2026-10-31'), dict(end='2027-01-31')])
assert [len(x) for x in cmp(none, tie([row(A)], bare), ['driver_build.quarters.interest'])] == [0, 1]                   # the line filled for one quarter
assert [len(x) for x in cmp(tie([row(A), row(B)], bare), tie([row(A), row(B)], bare, {A: dict(reason='r', source='s')}))] == [0, 1]
assert [len(x) for x in cmp(tie([row(A)], line), tie([row(A)], line, {A: dict(reason='r')}))] == [1, 0]                  # an exclusion with no source
V = dict(found=[['the check could not run', '']], void='SystemExit: set not read', unsaved=[]); assert [len(x) for x in cmp(V, V)] == [1, 0]
def refuse(U, s): x = SystemExit('REFUSED'); x.fails = [('t', 'n')]; raise x
assert found_by('eps_tieout', dict(balance=dict(nonop_excluded={A: dict(reason='r', source='s')})), eps_tieout=NS(refuse=refuse, excluded=eps_tieout.excluded)) == [('t', 'n')]
assert L.tie('U', 'S')['excluded'] == {A: dict(reason='r', source='s')}   # a carried gap still reports what was left out
def uses(*f):
    ri = dict(driver_build=dict(quarters={f'x{i}': x for i, x in enumerate(f)}))
    fake = NS(diff=lambda p, s: [('hs_self_funded', 'not applied', 'first')], _spec=lambda s, i: None, _uses_without_hs=shared_drivers._uses_without_hs)
    return found_by('shared_drivers', ri, shared_drivers=fake)
a = 'rev*dc_mor' + ' ' * 90; assert uses(a + '+1', 'x*dc_mor')[1:] == uses('fixed', 'x*dc_mor') and uses(a + '+1') != uses(a + '+2') and uses(a)[0][1] == 'driver_build.quarters.x0'

# ---- the pick re-check: the row decides, not what a checker says of it now
import pick_check
def pset(gm=(1, 2, 3), note='grows by Q2 FY2027, src 1', capex=(5, 6, 7), src='u1', extra='x'):
    d = lambda i, q, t: dict(id=i, quarters=list(q), derivation=t)
    return dict(sources=[dict(title='t', url=src)], model=dict(reconciled_inputs=dict(quarters=dict(labels=['Q1 FY2027', 'Q2 FY2027', 'Q3 FY2027'], ends=['2026-10-31', '2027-01-31', '2027-04-30'], actual=0),
                drivers=[d('gm', gm, note), d('capex', capex, extra)])))
rowid = lambda k, rule='pick-recheck-failed': f'{rule}|{k}|abc'
def pj(S0, S1, *ids, before=()):
    keep = L._run, L._set, L.RUNS; L._run = lambda U, s, when, head=False: {'pick re-check (RULES 49)': res(*[(f'[{i}] {t}', i) for i, t in ids])}; L._set = lambda U, s: S1; L.RUNS = tempfile.mkdtemp()
    try: return tuple(len(x) for x in L.judge('U', 'S', dict(set=S0, checks={'pick re-check (RULES 49)': res(*before)}), ('tail',)))
    finally: L._run, L._set, L.RUNS = keep
P0, moved = pset(), pset(capex=(5, 6, 8))
assert pick_check._rows(L._ri(P0))['driver gm']['values'] == [1, 2, 3]
assert pj(P0, moved, (rowid('driver gm'), 'unsupported')) == (0, 1)                     # supported before, ruled unsupported in this re-check, left alone
assert pj(P0, moved, ('pick-dated-contradiction|driver gm|Q2 FY2027|abc', 'x')) == (0, 1)   # a refutation the new record dropped
assert pj(P0, moved, (rowid('driver capex', 'pick-recheck-missing'), 'x')) == (1, 0)    # the row the fix changes, no result yet
assert pj(P0, moved, (rowid('driver capex'), 'unsupported')) == (1, 0)
assert pj(P0, pset(note='grows by Q3 FY2027, src 1'), (rowid('driver gm'), 'x')) == (1, 0) and pj(P0, pset(src='u2'), (rowid('driver gm'), 'x')) == (1, 0)   # its text, its source
assert pj(P0, moved, (rowid('driver new'), 'x')) == (1, 0)
assert pj(P0, moved, ('pick-date-dropped|driver gm derivation||text', 'x')) == (0, 1) and pj(P0, pset(note='grows'), ('pick-date-dropped|driver gm derivation||text', 'x')) == (1, 0)
assert pj(P0, pset(note='grows 4% by Q2 FY2027, src 1'), ('pick-date-dropped|driver gm derivation||text', 'x')) == (0, 1)   # its other words

# ---- the step's own code: every way it could refuse is a check in the list, an ALWAYS reason, or explained in SITES
src = {m: open(os.path.join(HERE, m + '.py'), encoding='utf-8').read() for m in MODS}
found = sites(src)
assert L.unlisted(found) == [], ('This can refuse a narrow fix without asking whether the fix caused it (RULES 28). Put the check in '
                                 'last_step.CHECKS, so it is judged before against after', L.unlisted(found))
assert not (set(L.SITES) - {s for s, _ in found}), ('gone from the code: take it out of SITES', set(L.SITES) - {s for s, _ in found})
def add(m, at, code, more=''):
    assert src[m].count(at) == 1, at
    return L.unlisted(sites(dict(src, **{m: src[m].replace(at, at + code) + more})))
tail, inner, loop = "    _ao = set_as_of(U, s)", "    S1 = json.load(open(sp)); T = touched(S0, S1)\n", "    F0 = findings(U, s)\n"
assert add('name_update', tail, "\n    import shared_markets as sm\n    if sm.problems(U, s): sys.exit('REFUSED (one market)')\n    #")          # as on Dec 2, 15 and 16
assert add('name_update', tail, "\n    import timeliness\n    timeliness.gate_check(rd)\n    #")                                          # whatever it is called
assert add('name_update', tail, "\n    _x_refuse(U, s)\n    #", "\n\ndef _x_refuse(U, s):\n    if s: sys.exit('no')\n")                  # a helper of its own
assert add('name_update', tail, "\n    list(map(_y, [U]))\n    #", "\n\ndef _y(U):\n    raise ValueError('old problem')\n")               # handed on, not called
assert add('scoped_finish', inner, "    import note_fill\n    if note_fill.problems(S1): undo('tokens')\n")                                # the first half
assert add('scoped_finish', loop, "    from note_fill import problems as pp\n    pp({})\n")
assert add('scoped_finish', loop, "    __import__('note_fill').problems({})\n")
assert add('name_update', tail, "\n    last_step.always('because', 'no')\n    #")                                                      # not a listed reason
assert add('name_update', tail, "\n    x = 1\n    #") == []

# ---- the before run reads everything as committed
d = tempfile.mkdtemp(prefix='last_step_'); g = lambda *a: subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', *a], cwd=d, capture_output=True, check=True)
w = lambda n, t: open(os.path.join(d, n), 'w').write(t)
rd = lambda n, m='r': open(os.path.join(d, n), m).read()
g('init', '-q'); w('.gitignore', '*.json\n'); w('kept.json', '{"v": 1}'); w('gone.txt', 'was here'); w('same.txt', 's\u00e9'); g('add', '-f', 'kept.json', 'gone.txt', 'same.txt', '.gitignore'); g('commit', '-qm', 'x')
w('kept.json', '{"v": 2}'); os.remove(os.path.join(d, 'gone.txt')); w('cik_map.json', '{"T": 7}')
out = tempfile.NamedTemporaryFile('w', delete=False); out.write('cache'); out.close()
with L.head_reads(d) as st:
    assert json.load(open(os.path.join(d, 'kept.json')))['v'] == 1 and rd('kept.json', 'rb') == b'{"v": 1}' and rd('gone.txt') == 'was here' and rd('same.txt') == 's\u00e9'
    assert io.open(os.path.join(d, 'kept.json')).read() == '{"v": 1}'
    assert rd('cik_map.json') == '{"T": 7}'                        # git does not track it: as on disk
    assert open(out.name).read() == 'cache' and not st['void']      # outside the project: as it is
    import shared_json; assert shared_json._disk(os.path.join(d, 'kept.json'))[0] == b'{"v": 1}'   # a shared record as committed (2026-12-29: three checks could not read theirs)
    assert st['unsaved'] == {'kept.json', 'gone.txt'}
    subprocess.run(['curl', '--version'], capture_output=True); assert not st['void']   # a download is not project data
    w('kept.json.1', '{"v": 9}'); os.replace(os.path.join(d, 'kept.json.1'), os.path.join(d, 'kept.json')); assert rd('kept.json') == '{"v": 9}'   # a lookup saving its answer
    w('new.json', 'n'); assert rd('new.json') == 'n'; os.remove(os.path.join(d, 'new.json'))
    with open(os.path.join(d, 'same.txt'), 'a') as f: f.write('+')
    assert rd('same.txt') == 's\u00e9+' and not st['void']
    for bad in (lambda: subprocess.run(['git', 'status']), lambda: os.remove(os.path.join(d, 'cik_map.json')), lambda: os.replace(os.path.join(d, 'cik_map.json'), os.path.join(d, 'x'))):
        n = len(st['void'])
        try: bad(); raise AssertionError('allowed')
        except L.Voided: assert len(st['void']) == n + 1
assert rd('same.txt') == 's\u00e9' and sorted(os.listdir(d)) == ['.git', '.gitignore', 'cik_map.json', 'kept.json', 'same.txt']
assert rd('kept.json') == '{"v": 2}'  # nothing on disk was touched, and reads are back to normal

# ---- every live name: each check gives a usable "before" on its live round, with an empty filings cache
if '--names' in sys.argv:
    import datetime as dt, shared_drivers as D
    names = sys.argv[sys.argv.index('--names') + 1].split(',')
    def one(s):
        U = D.current_round(s, dt.date.today().isoformat()); B = L.before(U, s)
        if B is not None:  # a fix that changes nothing is refused nothing
            R, _ = L.judge(U, s, B, ('set', 'tail', 'end')); assert not R, (s, [f['text'][:200] + ' ' + str(f['why']) for f in R])
        return s, U, None if B is None else {n: (r['void'], len(r['found'])) for n, r in B['checks'].items() if r['void'] or r['found']}
    with ThreadPoolExecutor(os.cpu_count() or 1) as ex: rows = list(ex.map(one, names))
    for r in rows: print(*r)
    assert all(r[2] is not None and not any(v for v, _ in r[2].values()) for r in rows), 'a check has no usable before'
# ---- an option's numbers, judged on a set that is only in memory
_p = os.path.join(L.RUNS, 'U', 'X', 'supervisor.json')
with L.set_reads('U', 'X', dict(a=1)):
    assert json.load(open(_p)) == dict(a=1) and json.load(io.open(_p, 'rb')) == dict(a=1) and open(__file__).read(3) == '"""'
    try: open(_p, 'w'); raise AssertionError('a check may not write the set')
    except L.Voided: pass
assert not os.path.exists(_p)
_c = L.CHECKS; assert set(L.NUMBERS) <= {c['name'] for c in _c}
_bad = lambda U, s: [[f"rev is {json.load(open(_p))['rev']}, the shared figure is 1", 'rev'], ['hs_self_funded 0.5 vs file self_funded 0.4', 'hs_self_funded']] if json.load(open(_p))['rev'] != 1 else []
L.CHECKS = [dict(name='shared drivers', fn=_bad, when='set', hint='h'), dict(name='a text check', fn=lambda U, s: 1 / 0, when='set', hint='h')]; L.TIE[('U', 'X')] = 'kept'
try:
    _n = L.numbers('U', 'X', dict(rev=1)); assert list(_n) == ['shared drivers'] and _n['shared drivers']['found'] == []
    _t = L.touched_names; L.touched_names = lambda a, b, T=None: {'rev'}
    try: _o = L.option_numbers('U', 'X', dict(rev=1), dict(rev=2), _n)
    finally: L.touched_names = _t
    assert len(_o) == 1 and _o[0].startswith('shared drivers: rev is 2'), _o  # the name's own share is left out
finally: L.CHECKS = _c; assert L.TIE.pop(('U', 'X')) == 'kept'
# ---- a growth factor not worked out at this round: a finish refuses it, a fix that touches the multiple carries it
_g = {'growth factor': dict(found=[['no growth_term: x', '']], void=None, unsaved=[])}
assert len(L.sort_out(_g, None, set())[0]) == 1 and [len(x) for x in L.sort_out(_g, _g, {'P/E#0', 'horizon_multiples', 'growth_term'})] == [0, 1]
if '--sites' in sys.argv: print('\n'.join(s for s, _ in sites()))
print('test_last_step: ok')
