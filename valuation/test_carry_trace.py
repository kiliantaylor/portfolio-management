"""Checks for carry_trace.py (Kilian 2026-11-18, AMZN Q4 FY2026 AWS $49,663M). Run: python3 test_carry_trace.py
Synthetic series first (no files); then the AMZN 2026-11-17 states when the run folders are still there (copied to a temp dir)."""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import carry_trace as ct

n = 0
def ok(c, m):
    global n; n += 1
    if not c: sys.exit(f'FAIL {n}: {m}')

L = ['Q1 FY2026', 'Q2 FY2026', 'Q3 FY2026', 'Q4 FY2026', 'Q1 FY2027']
def S_(**kw):  # name -> (values, kind, inputs)
    return {k: dict(labels=L, values=v, actual=3, kind=kind, inputs=ins, id=k) for k, (v, kind, ins) in kw.items()}

# carry-step: last actual x a round factor
s = S_(**{'line AWS revenue': ([37587.0, 42232.0, 45984.0, 45984.0 * 1.08, 54065.1], 'line', {'ppe', 'turn'})})
h = ct.steps(s); ok(len(h) == 1 and h[0]['rule'] == 'carry-step' and 'x 1.08' in h[0]['value'], f'x1.08 step found: {h}')
s = S_(**{'line AWS revenue': ([37587.0, 42232.0, 45984.0, 49099.0, 53232.9], 'line', {'ppe', 'turn'})})
ok(not ct.steps(s), 'a built quarter off its drivers is not a step')
s = S_(**{'driver margin': ([0.58, 0.59, 0.5872, 0.5872 * 1.02, 0.6], 'driver', None)})
ok(not ct.steps(s), 'ratios (margins) are not level series')

# carry-held: built line at its base value while the inputs moved
cur = S_(**{'line AWS revenue': ([1, 2, 3, 49663.0, 5], 'line', {'ppe', 'turn'}), 'driver ppe': ([1, 2, 3, 340.741, 5], 'driver', None),
            'driver turn': ([1, 2, 3, 0.583, 5], 'driver', None)})
base = S_(**{'line AWS revenue': ([1, 2, 3, 49663.0, 5], 'line', {'ppe', 'turn'}), 'driver ppe': ([1, 2, 3, 326.521366, 5], 'driver', None),
             'driver turn': ([1, 2, 3, 0.608389, 5], 'driver', None)})
h = ct.holds(cur, [], [('base round 2026-10-29', base, [])])
ok([x['rule'] for x in h] == ['carry-held'] and 'ppe 326.521 -> 340.741' in h[0]['why'], f'inputs moved, output held: {h}')
ok(not ct.holds(base, [], [('base', base, [])]), 'nothing moved: no hit')

# carry-base: same value, the reason in words changed (and the same reason kept = no hit)
v = {'driver ads': ([1, 2, 3, 24.941, 5], 'driver', None)}
old = [('guidance_check net sales Q4 FY2026 drivers_note', "AWS $49,663M (Q3 x 1.08, +39.6%) + advertising $24,941M (+17%, the release's 'high teens') = $245,178M.")]
same = [('guidance_check net sales Q4 FY2026 drivers_note', "GATE ROUND 3 FIX 2026-11-17: AWS $49,099M (+38% y/y) + advertising $24,941M (+17%, the release's 'high teens') = $244,614M.")]
ok(not ct.holds(S_(**v), same, [('base', S_(**v), old)]), 'unchanged clause beside a changed one: no hit')
new = [('driver ads derivation', 'Q4 FY2026 advertising $24,941M from the agency ad-spend survey and Prime Video ad load.')]
h = ct.holds(S_(**v), new, [('base', S_(**v), old)])
ok(len(h) == 1 and h[0]['rule'] == 'carry-base', f'same value, new reason: {h}')
own = [('driver ads derivation', 'The release guides high teens growth.')]; ok(not ct.holds(S_(**v), own + [('driver aws derivation', 'Advertising of $24,941M sits beside it, from the ad-spend survey.')], [('base', S_(**v), own + old)]), 'a neighbour note changed, its own words did not: no hit')
ok(ct.holds(S_(**v), new, [('base', S_(**v), own + old)]), 'its own words changed: a hit')
ok(not ct.holds(S_(**{'driver ads': ([1, 2, 3, 25.5, 5], 'driver', None)}), new, [('base', S_(**v), old)]), 'value changed: no hit')
ok(ct.quotes('AWS $49.66B', 49663.0) and ct.quotes('49,663', 49663.0) and not ct.quotes('+38%', 0.38), 'figure matching by scale and printed precision')

# AMZN 2026-11-17 states (rounds 1-3 and the final set) against the 10-29 base
R = os.path.join(HERE, 'runs'); A = f'{R}/2026-11-17/AMZN'
if os.path.exists(f'{A}/supervisor.json.pre_gatefix') and os.path.exists(f'{R}/2026-10-29/AMZN/supervisor.json'):
    import forecast_lint as fl
    tmp = tempfile.mkdtemp(); os.makedirs(f'{tmp}/2026-10-29/AMZN'); os.makedirs(f'{tmp}/2026-11-17/AMZN')
    shutil.copy(f'{R}/2026-10-29/AMZN/supervisor.json', f'{tmp}/2026-10-29/AMZN/'); shutil.copy(f'{A}/update.json', f'{tmp}/2026-11-17/AMZN/')
    fl.RUNS = tmp
    def state(suf):
        shutil.copy(f'{A}/supervisor.json{suf}', f'{tmp}/2026-11-17/AMZN/supervisor.json'); return ct.trace('2026-11-17', 'AMZN')
    for i, suf in enumerate(('.pre_gatefix', '.pre_gatefix2', '.pre_gatefix3'), 1):
        h = state(suf)
        ok(any(x['where'] == 'line AWS revenue' and x['rule'] == 'carry-held' for x in h), f'AMZN gate round {i}: AWS $49,663M caught as held')
        ok(any(x['where'] == 'line AWS revenue' and x['rule'] == 'carry-step' for x in h), f'AMZN gate round {i}: Q3 x 1.08 caught')
    ok(not [x for x in state('') if 'AWS' in x['where']], 'AMZN final set (rebuilt AWS $49,099M): no AWS hit')
    # round 2 against a round 1 snapshot
    shutil.copy(f'{A}/supervisor.json.pre_gatefix', f'{tmp}/2026-11-17/AMZN/supervisor.json')
    ct.snapshot(f'{tmp}/2026-11-17/AMZN', 1, json.load(open(f'{A}/supervisor.json.pre_gatefix'))['model']['reconciled_inputs'], 't')
    ok(any(r[0].startswith('gate round 1') for r in ct.refs('2026-11-17', 'AMZN')), 'gate/values_r1.json read as a reference round')
    shutil.rmtree(tmp)
else: print('(AMZN 2026-11-17 run folders gone: real-case checks skipped)')

# coordinator 2026-12-17: two false carries on real rounds (run folders in the project's git)
import forecast_lint as fl
fl.RUNS = R
if os.path.exists(f'{R}/2026-12-09/INTC/supervisor.json'):
    # the base round 11-24 got DCAI Q3 FY2027 9,189.1 from the same reshape on a later commit (c7820f6, 12-16): not a carry
    h = ct.trace('2026-12-09', 'INTC')
    ok(not [x for x in h if x['key'] == 'carry-base:driver dcai_rev:Q3 FY2027'], f'INTC 12-09: base read as of the update start: {[x["key"] for x in h]}')
    ok(any(r[0].startswith('base round 2026-11-24 (as of 2026-12-09T18:26Z') for r in ct.refs('2026-12-09', 'INTC')), 'INTC 12-09 base read as of its start')
if os.path.exists(f'{R}/2026-12-01/CRDO/supervisor.json'):
    # hs_self_funded is in the Optical formula but Q3 FY2027 is pinned: halving it leaves the line, so nothing was re-solved
    h = ct.trace('2026-12-01', 'CRDO')
    ok(not [x for x in h if x['rule'] == 'carry-held'], f'CRDO 12-01: an input that does not feed the quarter is not "moved": {[x["key"] for x in h]}')
    # a re-solve on an unpinned quarter is still caught: the reference had another optical_share there and the same line
    import copy
    RI = json.load(open(f'{R}/2026-12-01/CRDO/supervisor.json'))['model']['reconciled_inputs']; S = ct.series(RI)
    nm = [k for k in S if k.startswith('line Optical') and k.endswith('revenue')][0]; x = S[nm]; lab = x['labels'][-1]
    RS = copy.deepcopy(S); RS['driver optical_share']['values'][-1] *= 0.9
    h = ct.holds(S, [], [('base', RS, [])], RI)
    ok(any(y['rule'] == 'carry-held' and y['where'] == nm and 'optical_share' in y['why'] for y in h), f'CRDO re-solve on {lab} still caught: {h}')
# 2026-12-17 (nightly data commit timed out): one history walk per process gives the commit `rev-list -1 --before` prints
import subprocess
g = tempfile.mkdtemp(); run = lambda *a, **e: subprocess.run(['git', '-C', g, *a], capture_output=True, text=True,
                                                            env=dict(os.environ, **e)).stdout.strip()
run('init', '-q'); os.makedirs(f'{g}/r')
for i, d in enumerate(['2026-11-20T10:00:00Z', '2026-11-25T10:00:00Z', '2026-12-09T18:00:00Z']):
    json.dump(dict(v=i), open(f'{g}/r/supervisor.json', 'w')); run('add', '-A')
    run('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', str(i), GIT_COMMITTER_DATE=d, GIT_AUTHOR_DATE=d)
ct._WALK.clear()
for c in ['2026-11-19T00:00Z', '2026-11-20T10:00Z', '2026-11-30T01:50Z', '2026-12-09T18:26Z', '2026-12-31T00:00:00+00:00']:
    ok(ct._rev_before(g, c) == run('rev-list', '-1', f'--before={c}', 'HEAD'), f'history walk lookup = git rev-list --before for {c}')
ok(len(ct._WALK) == 1, f'one history walk serves every cutoff: {len(ct._WALK)}')
ok(ct.base_as_of(f'{g}/r/supervisor.json', '2026-11-30T01:50Z')[0] == dict(v=1), 'base read as of its cutoff')
ok(ct.base_as_of(f'{g}/r/supervisor.json', '2026-11-19T00:00Z')[0] == dict(v=2), 'no commit before the cutoff: the file as it is now')
shutil.rmtree(g)
# the figure index answers exactly what quotes() answers per sentence
T_ = [('a', 'AWS $49,663M (+20%)'), ('b', 'capex 1,067.46 then 1,246.19; margin 31.25%'), ('c', 'no figures'), ('d', '$49.663B and 1,067.5')]
Q = ct.Quoting(T_)
for v in (49663, 49663.4, 49.663, 1067.46, 1067.5, 1246.19, 0.3125, 31.25, -49663, 1234.5):
    ok(Q.hits(v) == [i for i, (_, t) in enumerate(T_) if ct.quotes(t, v)], f'figure index = quotes() for {v}: {Q.hits(v)}')
# 2026-12-21 (Kilian on unsourced cutoffs, "GET RID OF THEM"): a level is what the set declares, and a match must be able to tell steps apart
ok(not ct._tells(6, 4), '6 to 4 written whole: any value is some round factor, no step read')
ok(not ct._tells(0.186, 0.22) and ct._tells(1000, 1030.0) and ct._tells(1.5, 1.545), 'written digits decide, not size')
D = lambda unit: dict(kind='driver', unit=unit, values=[1.0, 1.1, 1.2, 1.236], actual=3)
ok(ct._level('driver a', D('$bn')) and ct._level('driver a', D('M shares')), 'a small amount is a level whatever its size')
ok(not any(ct._level('driver a', D(u)) for u in ('%', 'fraction', 'ratio', 'x', 'bps', 'rate', '')), 'a ratio or undeclared unit is not')
T_ = ct._terms(dict(ebit_margin='m_dev', tax_rate='tq', lines=dict(prod=dict(expr='ly_prod*nrr + new_cust'), nrr=dict(expr='p_nrr - nstep')),
                    segments=dict(a=dict(revenue='prod + units*asp + other', ebit_margin='m_a'))))
ok(T_ == {'prod', 'new_cust', 'other'}, f'dollar terms, also through a named line; names in a margin or tax formula are rates: {T_}')
# 2026-12-23 (ABT: interest income 50.9, worked out from cash and the bill path, equals 53 x 0.96): the calculation the set names says whether it is a step
import derived_lines as DL
def asked(body, past=(82.0, 71.0, 106.0, 52.0, 53.0), rev=(1000.0,) * 5 + (1040.0, 1080.0), form='file', args=None, booked=None, recipe='build_lines'):
    """built() on a small set whose build script has this body: build(R, i) gives forecast quarter i of the line."""
    with tempfile.TemporaryDirectory() as t:
        L = [f'Q{i % 4 + 1} FY{2025 + i // 4}' for i in range(7)]; p = os.path.join(t, 'build.py')
        open(p, 'w').write('import json, os\nF = [82.0, 71.0, 106.0, 52.0, 53.0]\nREV = [1000.0] * 5\n' + body + (
            '\ndef build(path, alt=None):\n    R = json.load(open(path))["model"]["reconciled_inputs"]; L = R["quarters"]["labels"]\n'
            '    return ({L[i]: dict(other_income=round(one(R, i), 1), kind="forecast") for i in (5, 6)},)\n'
            'def apply(R, alt):\n    v = [round(one(R, i), 1) for i in (5, 6)]\n    if WRITES: R["driver_build"]["quarters"]["constants"]["int_inc"][5:] = v\n'))
        RI = dict(quarters=dict(labels=L, actual=5), drivers=[dict(id='rev', quarters=list(rev))],
                  driver_build=dict(quarters=dict(constants=dict(int_inc=list(past) + [0.0, 0.0]))))
        rec = dict(recipe=recipe, args=dict(dict(build=p), **(args or {}))); sup = dict(model=dict(reconciled_inputs=RI)); C = RI['driver_build']['quarters']['constants']
        if booked is None:
            RI['derived_lines'] = {}; booked = list(DL._run(sup, {'constant int_inc': rec})['constant int_inc'].values())
        C['int_inc'][5:] = booked; RI['derived_lines'] = {'constant int_inc': rec}
        return ct.built(sup, 'constant int_inc', dict(labels=L, values=[float(x) for x in C['int_inc']], actual=5)), booked
G = 'WRITES = True\ndef one(R, i):\n    rev = R["drivers"][0]["quarters"]; own = R["driver_build"]["quarters"]["constants"]["int_inc"]\n    return '
ok(asked(G + '(sum(F) / 5 / 1000) * rev[i]')[0], 'a rate taken as the mean of five quarters, on forward revenue: built')
ok(asked(G + '(sum(own[:5]) / sum(REV)) * rev[i]')[0], 'the same, from the set\'s own actuals: built')
for what, body in {'last actual x 0.96, own table': 'F[-1] * 0.96', 'the same from the set': 'own[4] * 0.96', 'the same typed in a function': '53.0 * 0.96', 'last actual x an earlier ratio': 'F[-1] * F[1] / F[0]',
                   'last actual x its own last growth': 'F[-1] * F[-1] / F[-2]', 'a one-quarter share of forward revenue': 'F[-1] / 1000 * rev[i]', 'an earlier quarter\'s share': 'own[1] / 1000 * rev[i]',
                   'a share carried on with its own trend': 'F[-1] / 1000 * F[-1] / F[-2] * rev[i]', 'a typed result': '50.9', 'a script that fails': 'nothing'}.items():
    ok(not asked(G + body, booked=[50.9, 50.9] if body == 'nothing' else None)[0], f'still a step: {what}')
ok(asked(G + '0.049 * rev[i]')[0], 'a rate from a filing on forward revenue owes nothing to the line\'s past: built')
N = dict(past=(-82.0, -71.0, -106.0, -52.0, -53.0))
ok(not asked('F = [-82.0, -71.0, -106.0, -52.0, -53.0]\n' + G + 'F[-1] / 1000 * rev[i]', **N)[0], 'a negative line: a one-quarter share is still a step')
ok(asked('F = [-82.0, -71.0, -106.0, -52.0, -53.0]\n' + G + 'sum(F) / 5000 * rev[i]', **N)[0], 'a negative line: a mean of five quarters is built')
ok(not asked(G + '(sum(F) / 5 / 1000) * rev[i]', booked=[50.9, 52.0])[0], 'a figure typed over what the calculation gives: still a step')
ok(asked(G + '(sum(F) / 5 / 1000) * rev[i]', recipe='build_apply', args=dict(alt=None))[0], 'a script that writes the line into the set: built')
ok(not asked((G + '(sum(F) / 5 / 1000) * rev[i]').replace('WRITES = True', 'WRITES = False'), recipe='build_apply', args=dict(alt=None), booked=[50.9, 52.0])[0], 'a script that never writes the line: still a step')
ok(not ct.built(dict(model=dict(reconciled_inputs={})), 'constant int_inc', {}) and not ct.built(None, 'constant int_inc', {}), 'no record: still a step')
print(f'test_carry_trace: {n} checks ok')
