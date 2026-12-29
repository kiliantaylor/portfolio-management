"""Tests for linked_inputs.py: what ties two inputs and what does not, on small sets and on Credo as it stood before 2026-12-22.
python3 test_linked_inputs.py"""
import copy, json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import linked_inputs as L, model_engine as M
T = tempfile.mkdtemp(); N = [0]


def ok(c, m):
    N[0] += 1
    if not c: sys.exit(f'FAIL {m}')


def beside(f):
    """Runs f in a copy of this process beside the rest; the returned function waits for it and adds its checks or its failure (2026-12-23: one after another they took 89 s)."""
    sys.stdout.flush(); r, w = os.pipe(); n = N[0]; pid = os.fork()
    if not pid:
        try: f(); m = [N[0] - n, '']
        except BaseException as e: m = [N[0] - n, str(e) if isinstance(e, SystemExit) else f'FAIL {f.__name__}: {type(e).__name__}: {e}']
        os.write(w, json.dumps(m).encode()[:4096]); os._exit(0)  # source: a pipe takes 4096 bytes at once (Linux pipe(7), PIPE_BUF)
    os.close(w)

    def wait():
        with os.fdopen(r) as p: t = p.read()
        os.waitpid(pid, 0)
        try: k, bad = json.loads(t)
        except ValueError: k, bad = 0, f'FAIL {f.__name__} ended without a full report: {t[:900]}'
        N[0] += k
        if bad: sys.exit(bad)
    return wait


def out(*a): return subprocess.run(L.GIT + list(a), capture_output=True, check=True, text=True).stdout
def show(rev, path): return json.loads(out('show', f'{rev}:./{path}'))


D = '2026-12-11'; P = f'runs/{D}/CRDO/supervisor.json'; FIX = '14fdac5'  # the commit that booked Credo's fix
S, after = show(f'{FIX}^', P), show(FIX, P)
if os.path.exists(L.CACHE): shutil.copy(L.CACHE, f'{T}/h.json')
L.CACHE = f'{T}/h.json'; C = L.refresh(); H = C['names']['CRDO']; cut = out('show', '-s', '--format=%cI', FIX).strip()

# --- history: read in two steps equals read at once (one round's saves, so the rebuild is quick)
def two_steps():
    ok(C['head'] and all(set(n) == {'rounds', 'written', 'changes'} for n in C['names'].values()), 'the cache holds rounds, last writes and changes')
    g = L._git; mid = out('log', '--format=%H', '-3', '--', f'./{P}').split()[1]; res = []
    for steps in ([C['head']], [mid, C['head']]):
        L.CACHE = f'{T}/s{len(res)}.json'
        for c in steps:
            L._git = lambda *a, **k: (c + '\n').encode() if a[:2] == ('rev-parse', 'HEAD') else g(*[f'./{P}' if x == './runs/*/supervisor.json' else x for x in a], **k)
            r = L.refresh()
        res.append(r['names'])
    L._git = g; ok(res[0] == res[1] and res[0]['CRDO']['changes'], 'two reads give what one gives')


STEPS = beside(two_steps)

# --- from the command line, as typed. On the set the sections below end with; started here because it takes the longest
QF = copy.deepcopy(after); pt = lambda i, v: dict(path=f'drivers[id={i}].quarters[8:9]', value=[v])
QF['judgment_alternatives'][0].update(alternatives=[], rejected_alternatives=[dict(build='y', patch=[pt('gm_optical', .4), pt('opex', 180.)])])
wide = [pt('opex', 190.), pt('gm_copper', .6), pt('gm_optical', .3)]


def cmd(*a, **env):
    r = subprocess.run([sys.executable, *a], cwd=HERE, capture_output=True, text=True, env=dict(os.environ, **env)); return r.returncode, r.stdout + r.stderr


def typed():
    c_, t_ = cmd('linked_inputs.py', 'show', D, 'CRDO', 'copper_share', 'EV/FCF'); ok(c_ == 0 and 'gm_copper' in t_, f'show takes input names: {t_[-300:]}')
    ok('REFUSED' in cmd('linked_inputs.py', 'show', D, 'CRDO')[1], 'show without an input')
    os.makedirs(f'{T}/cli/{D}/CRDO'); json.dump(QF, open(f'{T}/cli/{D}/CRDO/supervisor.json', 'w')); p_ = json.dumps(wide)
    c_, t_ = cmd('judgment_check.py', 'screen', D, 'CRDO', p_, VAL_RUN_ROOT=f'{T}/cli'); ok(c_ and 'NOT SIZED YET' in t_ and 'base_target' not in t_, f'screen stops before the engine: {t_[-300:]}')
    c_, t_ = cmd('judgment_check.py', 'screen', D, 'CRDO', p_, VAL_RUN_ROOT=f'{T}/cli'); ok('NOT SIZED YET' not in t_, f'the same screen goes on: {t_[-300:]}')
    c_, t_ = cmd('judgment_check.py', 'size', D, 'CRDO', VAL_RUN_ROOT=f'{T}/cli'); ok(c_ and 'NOT SIZED YET' in t_, f'size stops once: {t_[-300:]}')
    c_, t_ = cmd('judgment_check.py', 'size', D, 'CRDO', VAL_RUN_ROOT=f'{T}/cli'); ok('NOT SIZED YET' not in t_, f'the same size goes on: {t_[-300:]}')


TYPED = beside(typed)

# --- Credo before the fix: every input the fix moved is in the first list
past = [set(h['inputs']) for h in H['changes'] if h['time'] < cut and not h['start']]
X = L.Set(S, S['as_of'], 'CRDO', past); mult = next(k for k in X.I if k.startswith('multiple FCF yield')); last = {}
saves = [l.split()[3] for l in out('log', '--raw', '--no-abbrev', '--reverse', '--format=', f'{FIX}^', '--', f'./{P}').splitlines() if l]
for n, (b, raw) in enumerate(zip(saves, L._blobs(saves))):  # when each input was last set, as `written` records it
    s = json.loads(raw); I, W = L.inputs(s), L.workings(s); c = f'save {n:03}'
    for k in I:
        if k not in last or last[k][3:] != (I[k], W[k]): last[k] = ('', c[:10], b, I[k], W[k])
X.saves = {k: v[:3] for k, v in last.items()}
text = '\n'.join(L.report(X, [mult])); tied = X.tied([mult])
for k in ('growth term', 'multiple P/E#0', 'multiple EV/sales#1', 'driver opex', 'driver copper_share', 'driver gm_copper', 'driver hs_self_funded'):
    ok(k in tied, f'{k} is tied to the cash flow multiple')
behind = {b: set(W) for b, _, W in L.older(X, X.saves)}
for k in ('constant cash_inv', 'growth term', 'driver opex', 'driver gm_copper', 'driver gm_optical'): ok(k in behind, f'{k} was already behind')
ok('driver optical_share' in behind['growth term'], 'the later optical share is named under the growth factor')
moved = L.moves(S, after)[0]; ok(all(k in text for k in moved), f'every input the fix moved is named: {[k for k in moved if k not in text]}')
ok(not X.problems, f'nothing left unread: {X.problems}')


# --- small sets: one kind at a time, and what must not tie
def small(**k):
    t = k.get('text', {})
    q = dict(segments={'A': dict(revenue='a_rev', ebit='a_rev*a_margin'), 'B': dict(revenue='b_rev', ebit='b_rev*b_margin')},
             constants=k.get('constants', {}), other_income=k.get('oi', ''), interest=k.get('ie', ''), constants_note=k.get('note', {}))
    dr = [dict(id=i, label=i, quarters=[v] * 8, derivation=t.get(i, ''), unit=u)
          for i, v, u in (('a_rev', 412.7, '$M'), ('a_margin', .2371, 'fraction'), ('b_rev', 93.4, '$M'), ('b_margin', .1183, 'fraction'))]
    RI = dict(drivers=dr, driver_build=dict(quarters=q), horizon_multiples=[dict(metric='P/E', value=20.0)], adjustments=k.get('adj', []))
    return dict(model=dict(reconciled_inputs=RI), **k.get('top', {}))


def ties(a, b, **k): return {x for x, _ in L.Set(small(**k), '2026-12-22', 'ZZZ', k.get('past', ())).tied([a]).get(b, {}).get(a, [])}


def fake(R, d):
    q = {x['id']: x['quarters'][-1] for x in R['drivers']}
    return {'revenue': {'Q1': q['a_rev'] + q['b_rev'], 'Q2': 77.0}, 'fcff': {'Q1': q['a_rev'] * .3}, 'eps': {'Q1': 1.4402}}


def boom(R, d): raise ValueError('no years')


A, B, BM = 'driver a_rev', 'driver b_rev', 'driver b_margin'; keep, L._lines = L._lines, fake
ok(ties(A, B) == set(), 'two inputs with nothing in common are not tied')
ok(ties(A, 'driver a_margin') == {'formula'}, 'same segment formula')
ok(ties(A, BM, text=dict(b_margin='scaled with a_rev')) == {'names'}, 'names')
ok(ties(BM, A, text=dict(b_margin='scaled with a_rev')) == {'names'}, 'names, the other way round')
ok(ties(A, BM, text=dict(b_margin='not scaled with a_revenue')) == set(), 'part of a longer word is not the name')
ok(ties(A, BM, text=dict(b_margin='cost of 48.8 on rev of $412.7M')) == {'figure'}, 'a figure whose sentence names its owner')
ok(ties(A, BM, text=dict(b_margin='cost of 48.8 on $412.7M')) == {'possible'}, 'a figure alone is only possible')
ok(ties(A, BM, text=dict(b_margin='rev grows 412.7%')) == set(), 'a percent is not a dollar amount')
ok(ties(A, BM, text=dict(b_margin='on revenue of $506.1M')) == {'line'}, 'a figure of a line it moves')
ok(ties(A, BM, text=dict(b_margin='on revenue of $77.0M')) == set(), 'the same line in a period it does not move')
ok(ties(A, BM, constants=dict(c=412.7), text=dict(b_margin='on $412.7M')) == set(), 'a figure two inputs share, neither named, says nothing')
ok(ties(A, BM, constants=dict(c=412.7), text=dict(b_margin='on rev of $412.7M')) == {'figure'}, 'a figure two inputs share belongs to the one named')
ok(ties(A, BM, text=dict(b_margin='on rev || PREVIOUS: $412.7M rev, a_rev')) == set(), 'a replaced working is history')
ok(ties(A, B, text=dict(a_rev='plan of $65B [src 12]', b_rev='from the $65B plan [src 12]')) == {'evidence'}, 'one sourced figure under both')
ok(ties(A, B, text=dict(a_rev='plan of $65B [src 12]', b_rev='from the $65B plan [src 13]')) == set(), 'the same figure from another source')
ok(ties(A, B, top=dict(source_trace=[dict(drivers=dict(a_rev='changed', b_rev='changed'))])) == {'evidence'}, 'source_trace changed both')
ok(ties(A, B, top=dict(source_trace=[dict(drivers=dict(a_rev='changed', b_rev='measures something else: unchanged'))])) == set(), 'source_trace changed one')
both = [dict(path='drivers[id=a_rev].quarters[4:8]'), dict(path='drivers[id=b_rev].quarters[4:8]')]
ok(ties(A, B, top=dict(judgment_alternatives=[dict(alternatives=[dict(patch=both)])])) == {'patch'}, 'an alternative moves both')
ok(ties(A, B, past=[{A, B}]) == {'before'}, 'moved together before')
cash = dict(constants=dict(cash=900.0, yld=.01), oi='cash*yld', note=dict(cash=dict(unit='$M'), yld=dict(unit='rate')))
ok(ties(A, 'constant cash', **cash) == {'cash'}, 'cash follows free cash flow')
ok(ties(B, 'constant cash', **cash) == set(), 'an input that moves no cash')
ok(ties(A, 'constant yld', **cash) == set(), 'an interest rate does not follow cash')
debt = dict(constants=dict(paid=40.0), ie='paid', note=dict(paid=dict(unit='$M')))
ok(ties(A, 'constant paid', **debt) == {'cash'} and ties(B, 'constant paid', **debt) == set(), 'interest expense follows the debt that cash pays down')
ok('line' in ties(A, 'adjustment pause', adj=[dict(name='pause', value=-4.0, note='2% of revenue')]), 'a typed adjustment on revenue')
L._lines = lambda R, d: {'capex': {'Q1': R['drivers'][0]['quarters'][-1] * .2}, 'gross_profit': {'Q1': R['drivers'][0]['quarters'][-1] * .6}}
ok(ties(A, BM, text=dict(b_margin='4% of capex of $82.5M')) == {'line'} and ties(A, BM, text=dict(b_margin='4% of gross profit of $247.6M')) == {'line'}, 'every engine line can be named')
# behind: the stale text quotes the old value; each naming the other, or a figure alone, is still listed
old = small(text=dict(a_rev='see b_margin', b_margin='scaled with a_rev', b_rev='on $412.7M')); now = copy.deepcopy(old); now['model']['reconciled_inputs']['drivers'][0]['quarters'] = [500.0] * 8
kb, L._blobs = L._blobs, lambda w: [json.dumps(old).encode() for _ in w]; O = {b: W for b, _, W in L.older(L.Set(now, '2026-12-22', 'ZZZ'), {k: ('', 't', 'x') for k in L.inputs(old)})}; L._blobs = kb
ok('named by it' in O[BM][A][0][1], 'two workings that name each other'); ok(O[B][A][0][1].startswith('possible'), 'a stale figure alone is listed as possible'); ok(A not in O, 'the input being changed is not behind')
L._lines = boom; ok(any('did not run' in p for p in L.Set(small(), '2026-12-22').problems), 'an engine failure is said'); L._lines = keep

# --- drivers code computes: tied only to what their rule reads, and not behind while they hold its value
lab = [f'Q{q} FY{y}' for y in (2026, 2027) for q in (1, 2, 3, 4)]; g2 = small(); RI = g2['model']['reconciled_inputs']; RI['quarters'] = dict(labels=lab, actual=4)
b2 = next(d for d in RI['drivers'] if d['id'] == 'b_margin'); b2.update(quarters=[.1] * 5 + [.11, .12, .13], rule=dict(kind='q_glide', first='Q2 FY2027', last='Q3 FY2027', to='Q4 FY2027'))
L._lines = fake; Y = L.Set(g2, '2026-12-22', 'ZZZ')
ok(BM in Y.computes(BM) or Y.computed, f'the rule ran: {Y.problems}'); ok(BM not in Y.computes(A) and 'code' not in {x for x, _ in Y.on(BM, A)}, 'a rule that does not read an input is not tied to it')
# an input the set records as worked out from another (derived_lines.py): tied by code, and not behind while it holds its formula's value
import derived_lines as DL; DL.RECIPES['twice'] = lambda d, ks: {ks[0]: {l: 2 * v for l, v in DL.current(DL._RI(d), 'driver a_rev').items()}}
g3 = small(); R3 = g3['model']['reconciled_inputs']; R3['quarters'] = dict(labels=lab, actual=4); DL.record(g3, 'driver b_rev', 'twice', {}); DL.sync(g3); R3['drivers'][2]['quarters'][4:] = [2 * 412.7] * 4
R3['derived_lines']['driver b_rev']['booked'] = DL.current(R3, 'driver b_rev'); Y = L.Set(g3, '2026-12-22', 'ZZZ')
ok(B in Y.computes(A) and B not in Y.computes(BM), f'a recorded input follows what its formula reads: {Y.problems}')
L._lines = keep; NV = L._load()['names']['NVDA']; ND = max(d for d in NV['rounds']); nv = show('HEAD', f'runs/{ND}/NVDA/supervisor.json'); Z = L.Set(nv, nv['as_of'], 'NVDA')
rules = [d['id'] for d in nv['model']['reconciled_inputs']['drivers'] if d.get('rule')]
if 'supply_floor' in rules: ok('driver supply_floor' in Z.computes('driver acie'), f'the supply floor follows what its rule reads: {Z.problems}')

# --- a figure several owners print as: the words beside it pick; alike or unnamed is said as such
def fake(work):
    d = lambda i, l, v, w='': dict(id=i, label=l, unit='%', quarters=[v] * 4, working=w)
    return L.Set(dict(as_of=D, model=dict(reconciled_inputs=dict(drivers=[d('cu_share', 'copper share', .35), d('opt_share', 'optical share', .35), d('b', 'ramp', .2, work)]))), D, 'ZZZ', []).shown('driver b')


ok(fake('Built on the copper share of 35.0%.') == {'driver cu_share': [('35.0%', True)]}, 'a shared figure belongs to the owner its sentence names')
ok(fake('Built on 35.0%.') == {}, 'a figure two unrelated inputs share, neither named, says nothing')
ok(sorted(x for v in fake('Copper share and optical share at 35.0%.').values() for x in v) == [('35.0%', False)] * 2, 'both named alike: possible')


class Own:
    moves = lambda s, a: {('copper revenue', 'q9')} if a == 'driver cu' else set()
    words = {'driver b': {'ramp'}, 'driver cu': {'copper'}, 'driver z': {'optical'}}; _named = L.Set._named


cu = {'driver cu', ('copper revenue', 'q9')}; owns = lambda o, t: dict(L.Set._owners(Own(), o, t, 'driver b'))
ok(owns(cu, '12% of 2,340') == dict.fromkeys(cu, False), 'a driver that passes into its line, not named: possible')
ok(owns(cu, '12% of copper 2,340') == dict.fromkeys(cu, True), 'the same, named: a tie')
ok(owns(cu | {'driver z'}, '12% of 2,340') == {} and owns(cu | {'driver z'}, '12% of copper 2,340') == dict.fromkeys(cu, True), 'next to an unrelated input')
ok(owns({('ebit', 'q1'), ('ebit', 'q2')}, 'at 2,340') == {('ebit', 'q1'): False, ('ebit', 'q2'): False}, 'one line in two periods is one owner')
m = L._figures; ok(m('Copper is 35.0% of sales (src 4).') == m('Copper makes up 35.0% of revenue, see src 4.'), 'new wording is no re-working')
ok(len({m('Copper is 35.0% (src 4)'), m('Copper is 40.0% (src 4)'), m('Copper is 35.0% (src 9)')}) == 3, 'a new figure or source is')

# --- which saved round a set came from
nm = {'AAA': dict(rounds={'2026-11-01': {'driver x': [1.], 'multiple P/E#0': 20., 'balance minorities': 0}, '2026-12-01': {'driver x': [1.], 'multiple P/E#0': 22., 'balance minorities': 0}}), 'BBB': dict(rounds={'2026-12-05': {'driver y': [2.], 'balance minorities': 0}})}
f = L._round_of; ok(f({'driver x': [1.], 'multiple P/E#0': 20., 'balance minorities': 0}, nm, None)[1] == '2026-11-01', 'an older round valued unchanged is that round')
ok(f({'driver x': [1.], 'multiple P/E#0': 20., 'balance minorities': 5}, nm, None)[1] == '2026-11-01', 'the base is the round most inputs match')
ok(f({'driver x': [1.], 'multiple P/E#0': 20., 'balance minorities': 5}, nm, ('AAA', '2026-12-01'))[1] == '2026-12-01', "a build's own round comes first")
ok(f({'driver y': [2.], 'balance minorities': 1}, nm, ('AAA', '2026-12-01'))[0] == 'BBB', "a script in one name's folder that values another name")
ok(f({'driver z': [9.], 'balance minorities': 0}, nm, None) is None, 'a zero every name holds identifies nothing')

# --- before a never-sized alternative: once, then again only for a wider change
R0 = L.RUNS; L.RUNS = f'{T}/runs'; os.makedirs(f'{L.RUNS}/{D}/CRDO'); Q = copy.deepcopy(after)
one, two = [pt('opex', 190.)], [pt('opex', 190.), pt('gm_copper', .6)]
_g = L._git; L._git = lambda *a, **k: _g(*[x.replace('HEAD:', f'{FIX}:') for x in a], **k)  # the saved copy is the fix's own commit, not whatever Credo's round became since
b4 = lambda q, p=None: L.before_sizing(D, 'CRDO', q, p)
ok(b4(Q) == [], 'alternatives already sized do not stop')
ok(any('constant cash_inv' in l for l in b4(Q, one)) and b4(Q, one) == [], 'a candidate patch: listed once')
ok(b4(Q, two) != [] and b4(Q, two) == [], 'a wider patch is listed again')
Q['judgment_alternatives'][0]['alternatives'] = [dict(build='x', patch=[pt('gm_optical', .5)])]
ok(b4(Q) != [] and b4(Q) == [], 'an alternative never sized: listed once')
ok(b4(Q, [pt('nope', .5)]) == [], 'a patch that does not apply is left to the sizing')
z_ = next(a for a in L._alts(Q, 'CRDO') if a.get('sized') and a.get('patch')); was_ = z_['patch']
z_['patch'] = was_ + [pt('copper_tam', 9999.)]; ok(z_.get('sized') and b4(Q) != [] and b4(Q) == [], 'a sized alternative edited to move more is listed'); z_['patch'] = was_
Q['judgment_alternatives'][0].update(alternatives=[], rejected_alternatives=[dict(build='y', patch=[pt('gm_optical', .4), pt('opex', 180.)])])
ok(b4(Q) != [] and b4(Q) == [], 'a rejected alternative is sized too: listed once')

# --- the command: stops once, then goes on; never inside a fix; a list that fails never blocks the sizing
def stops(p=None):
    try: L.stop_once(D, 'CRDO', p); return ''
    except SystemExit as e: return str(e.code)


json.dump(Q, open(f'{L.RUNS}/{D}/CRDO/supervisor.json', 'w')); assert Q == QF and wide == two + [pt('gm_optical', .3)], 'the command-line section ran on another set'
os.environ['SCOPED_FINISH_ROUND'] = f'{D}/CRDO'; ok(stops(wide) == '', 'inside a fix it does not stop'); del os.environ['SCOPED_FINISH_ROUND']
m = stops(wide); ok('NOT SIZED YET' in m and stops(wide) == '', 'stops once, then lets the same command size')
f = m.splitlines()[-1].rsplit(': ', 1)[1]; ok(open(f).read().splitlines() == m.splitlines()[:-1] and len(m.splitlines()[-1]) < 400, 'the last line names the file with the whole list')
ok(stops() == '', 'nothing new to list: the sizing goes on')
_l, L.lists = L.lists, lambda *a, **k: sys.exit('x'); ok(stops([pt('opex', 170.), pt('gm_optical', .3)]) == '', 'a list that fails does not stop the sizing'); L.lists = _l
L.RUNS = f'{T}/none'; ok(stops() == '', 'no set: left to the sizing')
L._git = _g; L.RUNS = R0; b = L.for_build(D, 'CRDO', S, after)
ok(b and not any(l.startswith('  driver opex:') for l in b), 'a build that already moves an input is not told to move it')
ok(L.for_build(D, 'CRDO', after, after) == [], 'a build that moves nothing')

# --- the engine: a thread's own script gets the list, the valuation is the same, the project's programs and tests stay quiet
json.dump(after['model']['reconciled_inputs'], open(f'{T}/ri.json', 'w'))
TOP = (f'import copy, json, sys; sys.path.insert(0, {HERE!r})\nimport linked_inputs as L, model_engine as M\nL.CACHE = {L.CACHE!r}\n'
       'import os; d_ = os.path.dirname(os.path.abspath(sys.argv[0])); L.LISTED, L.LISTS = d_ + "/listed.json", d_ + "/lists"\n'
       f'R = json.load(open({T + "/ri.json"!r})); v = lambda q: print(repr(M.value(q, {D!r})["horizon_value"]))\n')


def script(body, name='own_script'):
    d = tempfile.mkdtemp(dir=T); open(f'{d}/{name}', 'w').write(TOP + body); r = subprocess.run([sys.executable, f'{d}/{name}'], capture_output=True, text=True)
    ok(r.returncode == 0, f'{name}: {r.stderr[-600:]}'); return r.stdout.split(), r.stderr


chg = "R['drivers'][8]['quarters'][8] += 5\n"; no = lambda I: {k: v for k, v in I.items() if k != L.GROWTH}
RUN = dict(
    same=['v(R)\n'], once=[chg + 'v(R); v(R)\n'], further=[chg + "v(R)\nR['drivers'][4]['quarters'][8] += .01\nv(R)\n"],
    again=[chg + "v(R)\nL._ENGINE['listed'].clear(); L._read.d.clear(); v(R)\nR['drivers'][4]['quarters'][8] += .01; v(R)\n"],
    apart=["Z = copy.deepcopy(R); R['drivers'][4]['quarters'][8] += .01\n" + chg + "v(R)\nL._ENGINE['listed'].clear(); L._read.d.clear(); Z['drivers'][8]['quarters'][8] += 5; v(Z)\n"],
    resaved=[chg + "v(R)\nA = json.load(open(L.LISTED))\nfor x in A.values(): x['saved'] = 'another'\njson.dump(A, open(L.LISTED, 'w')); L._ENGINE['listed'].clear(); L._read.d.clear(); v(R)\n"],
    renamed=["R['horizon_multiples'][2].update(metric='FCF yield', value=.03)\nR['driver_build']['quarters']['constants']['newdeal'] = [1.0] * 16\nv(R)\n"],
    added=["R['drivers'].append(dict(R['drivers'][8], id='newline'))\nv(R)\n"],
    unknown=["f = lambda c: [x * 1.37 + .001 for x in c] if isinstance(c, list) else c * 1.37 + .001\nfor d in R['drivers']: d['quarters'] = f(d['quarters'])\n"
             "K = R['driver_build']['quarters']['constants']\nfor k in K: K[k] = f(K[k])\nv(R); v(R)\n"],
    test=[chg + 'v(R)\n', 'test_x'], program=['import os; L.HERE = os.path.dirname(os.path.abspath(sys.argv[0]))\n' + chg + 'v(R)\n'], broken=['L.refresh = lambda: 1 / 0\n' + chg + 'v(R)\n'])
with ThreadPoolExecutor(4) as e: G = dict(zip(RUN, e.map(lambda a: script(*a), RUN.values())))
err = {k: v[1] for k, v in G.items()}; got = G['once'][0]
if no(L.inputs(after)) == no(H['rounds'][D]): ok('LINKED' not in err['same'], 'an unchanged set')
ok(err['once'].count('LINKED INPUTS, CRDO') == 1 and 'constant cash_inv' in err['once'], f"a changed set, listed once: {err['once'][:300]}")
W = json.load(open(f'{T}/ri.json')); W['drivers'][8]['quarters'][8] += 5
ok(got[0] == repr(M.value(W, D)['horizon_value']) and got[0] == got[1], 'the valuation is the same')
ok(err['further'].count('LINKED INPUTS, CRDO') == 2, 'a further changed input is listed')
TOLD = 'was listed before: '; made = lambda k: err[k].count('(linked_inputs.py)\n')
ok(made('again') == 2 and err['again'].count(TOLD) == 1, f"a later script is pointed to the list, and a further input is still listed: {err['again'][:300]}")
ok(made('apart') == 2 and TOLD not in err['apart'], 'an input listed as part of a wider change is listed again when it changes alone')
ok(made('resaved') == 2 and TOLD not in err['resaved'], 'a round saved since gets a new list')
ok(all(x in err['renamed'] for x in ('multiple EV/FCF#2', 'New in this set', 'constant newdeal')), f"a renamed multiple and an added constant: {err['renamed'][:300]}")
ok('driver newline' in err['added'], 'an added driver')
ok(err['unknown'].count('NOT COMPLETE: no saved round') == 1, f"a set of no saved round: {err['unknown'][:300]}")
ok('LINKED' not in err['test'], 'a test stays quiet'); ok('LINKED' not in err['program'], 'a program of the project stays quiet')
ok('no list (ZeroDivisionError' in err['broken'], 'a failed list is said and the valuation goes on')

TYPED(); STEPS()
shutil.rmtree(T); print(f'{N[0]} checks passed')
