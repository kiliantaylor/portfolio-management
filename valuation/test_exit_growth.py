"""Tests for the growth factor refresh in exit_growth.py (sync, problems, year mapping). python3 test_exit_growth.py"""
import copy, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, '/mnt/project-files/valuation'] if not os.path.exists(os.path.join(HERE, 'model_engine.py')) else [HERE]
import exit_growth as G, model_engine as me, multiple_remark as MR
FY0, NOPAT = '2025-12-31', [100.0, 120.0, 150.0, 165.0, 170.0]
me.project = lambda mi: [dict(i=i + 1, nopat=v, label=f'FY{2026 + i}') for i, v in enumerate(mi['nopat'])]
me.resolve_drivers = lambda mi: mi
me.apply_buyback_reprice = lambda mi: (mi, None)
near = lambda a, b: round(a, 6) == round(b, 6)


def rm(b, m, **k): return dict(booked_value=b, value=MR.remark_value(b, m, k.get('offset', 0.0), k.get('growth', 1.0), k.pop('y', False)), multiplier=m, by='multiple_remark.py', date='2026-12-21', **k)


def leg(metric, b, m=1.1, y=False, **k):
    r = rm(b, m, y=y, **k); return dict(metric=metric, value=r['value'], weight=0.5, remark=r)


def mk(legs, gt=None, **ri):
    g = dict(factor=1.0, dG_ours=0.0, dG_cons=-0.1, fy1='2026-12'); g.update(gt or {})
    return dict(model=dict(reconciled_inputs=dict(base=dict(fy_end=FY0), nopat=list(NOPAT), horizon_multiples=legs, comps_summary=dict(growth_term=g), **ri)))


U, dO = '2026-12-02', (150 / 120 - 1) - (120 / 100 - 1)
F = round(G.term(dO, -0.1), 4); N = dict(names={}, coupled={})
C = lambda b, y=False, fixed=0.0: dict(pre=b - fixed, booked=b, **({'fixed': fixed} if fixed else {}))  # booked at factor 1
pt = lambda p, v, on, **k: dict(path=p, value=v, struck_value=v, struck_on=on, **k)
alt = lambda item, *ps: dict(item=item, alternatives=[dict(aid=f'a{i + 1}', patch=[p]) for i, p in enumerate(ps)])
ri_ = lambda S: S['model']['reconciled_inputs']


def refused(S, word, spec=N):
    b = copy.deepcopy(S); P = G.problems(U, 'ZZ', S, spec); L = G.sync(S, U, 'ZZ', spec)
    assert any(word in p for p in P), P
    assert L and all('not refreshed' in x for x in L) and S == b, L


# 1. a plain leg, a yield and a leg without the factor; the text follows outside quotations; a second run changes nothing
S = mk([leg('P/E', 20.0), leg('FCF yield', 0.05, y=True), leg('EV/EBITDA', 10.0)], dict(carried={'P/E#0': C(20.0), 'FCF yield#0': C(0.05)}, not_carried={'EV/EBITDA#0': 'card'})); ri = ri_(S); other = copy.deepcopy(ri['horizon_multiples'][2])
ri['inputs_detail'] = [dict(input='Exit P/E', value="20x (Kilian card '20x it is') x growth 1.0000", derivation='own 20.00x of 2026-11-12 x growth 1.0000 || PREVIOUS: 20.00x x growth 1.0000'), dict(input='Shares', value='segments[name=AWS x 20].n, price 20.00 on 1.0000', derivation='d')]
assert G.problems(U, 'ZZ', S, N) == [f"growth factor booked 1.0, on the set's profit path it is {F}"] and G.sync(S, U, 'ZZ', N)
a, y, o = ri['horizon_multiples']
assert near(a['remark']['booked_value'], 20 * F) and near(a['value'], 20 * F * 1.1) and a['value'] == a['remark']['value']
assert near(y['remark']['booked_value'], 0.05 / F) and near(y['value'], round(0.05 / F, 6) / 1.1) and o == other
assert ri['inputs_detail'][0]['value'] == f"{20 * F:.2f}x (Kilian card '20x it is') x growth {F:.4f}" and ri['inputs_detail'][0]['derivation'].endswith(' || own 20.00x of 2026-11-12 x growth 1.0000 || PREVIOUS: 20.00x x growth 1.0000')
assert ri['inputs_detail'][1] == dict(input='Shares', value='segments[name=AWS x 20].n, price 20.00 on 1.0000', derivation='d')  # same digits, other figure
g = G.booked(S); assert g['factor'] == F and g['dG_cons'] == -0.1 and g['previous']['factor'] == 1.0
b = copy.deepcopy(S); assert G.sync(S, U, 'ZZ', N) == [] and S == b and not G.problems(U, 'ZZ', S, N)
# 2. a later change of the profit path is caught and carried from the figure before the factor, so nothing builds up
ri['nopat'][2] = 130.0; assert 'booked' in G.problems(U, 'ZZ', S, N)[0]
d0 = ri['inputs_detail'][0]['derivation']; assert G.sync(S, U, 'ZZ', N); d1 = ri['inputs_detail'][0]['derivation'].split(' || ')  # the second change: one current line, the first one's word for word behind PREVIOUS:
l0 = d0.split(' || ')[0]; assert d1[0].startswith('UPDATE') and d1[0] != l0 and d1[1:] == ['own 20.00x of 2026-11-12 x growth 1.0000', 'PREVIOUS: ' + l0, '20.00x x growth 1.0000']
ri['nopat'][2] = 150.0; G.sync(S, U, 'ZZ', N); assert ri['horizon_multiples'][0]['value'] == b['model']['reconciled_inputs']['horizon_multiples'][0]['value']
# 3. an offset leg takes the new factor inside its own formula
S = mk([leg('EV/EBITDA', 8.7, 1.16, offset=1.1, growth=1.0)], dict(carried={'EV/EBITDA#0': C(8.7)})); G.sync(S, U, 'ZZ', N); h = ri_(S)['horizon_multiples'][0]
assert h['remark']['growth'] == F and near(h['value'], MR.remark_value(round(8.7 * F, 6), 1.16, 1.1, F))
# 4. a coupled item, a part-capitalised adjustment, alternatives with the factor, without it, and about the factor itself
c = dict(target='Loss add-back', kind='adjustment', fixed=5.0, terms=[dict(leg='P/E#0', coef=100.0)])
S = mk([leg('P/E', 20.0)], dict(carried={'P/E#0': C(20.0), 'adj:Tail': C(-300.0, fixed=-100.0)}), adjustments=[dict(name='Loss add-back', value=2005.0), dict(name='Tail', value=-300.0, note='n')]); ri = ri_(S)
MR.remark_coupled(ri, c, '2026-12-21'); s = dict(names={}, coupled=dict(ZZ=[c]))
P0 = 'horizon_multiples[0].value'
S['judgment_alternatives'] = [alt('Exit P/E', pt(P0, 24.0, 20.0, growth=dict(pre=24.0)), pt(P0, 20.0, 20.0, growth=dict(not_carried='no factor'))),
                              alt('growth_term', dict(path=P0, scale=0.9, growth=dict(factor=0.9))), alt('Exit P/E range', dict(path=P0, scale=1.2))]
ri['adjustments'][0]['note'] = 'after the remark'; KO = list(ri['adjustments'][0]); G.sync(S, U, 'ZZ', s); b1 = round(20 * F, 6); A = ri['adjustments']; assert list(A[0]) == KO and 'remark' in KO, 'the coupled item keeps its keys in the saved order'
assert MR.coupled_check(ri, c) is None and near(A[0]['value'], round(5 + 100 * ri['horizon_multiples'][0]['value'], 4)) and A[1]['value'] == round(-100 - 200 * F, 1)
p1, p2 = (x['patch'][0] for x in S['judgment_alternatives'][0]['alternatives']); p3, p4 = (S['judgment_alternatives'][i]['alternatives'][0]['patch'][0] for i in (1, 2))
assert near(p1['struck_value'], 24 * F) and p1['struck_on'] == b1 == p2['struck_on'] and p2['struck_value'] == 20.0 and p3['scale'] == 0.9 / F and p4['scale'] == 1.2
assert not MR.alt_problems(S, 'ZZ', s) and not G.problems(U, 'ZZ', S, s)
# 5. what nobody recorded is refused, never guessed
full = lambda **k: mk([leg('P/E', 20.0)], dict(carried={'P/E#0': C(20.0)}, **k.pop('gt', {})), **k)
S = full(); G.booked(S).pop('carried'); refused(S, 'which figures')
refused(full(adjustments=[dict(name='Tail', value=-300.0)]), 'neither in')
S = full(); S['judgment_alternatives'] = [alt('Exit P/E', pt(P0, 24.0, 20.0))]; refused(S, 'is missing')
S = full(); S['judgment_alternatives'] = [alt('growth_term', dict(path=P0, scale=0.9))]; refused(S, 'records {factor}')
S = full(); S['judgment_alternatives'] = [alt('Exit P/E', pt(P0, 25.0, 20.0, growth=dict(pre=24.0)))]; refused(S, 'struck at 25.0')
S = full(); ri_(S)['horizon_multiples'][0]['remark']['booked_value'] = 21.0; refused(S, 'booked at 21.0')  # a figure typed again after the record
S = full(); r = ri_(S)['horizon_multiples'][0]; r['remark']['booked_value'] = round(20 * F, 6); refused(S, 'its record says 20.0')  # scaled by hand, record left behind
S = full(gt=dict(not_carried={'adj:': 'cash'}), adjustments=[dict(name='Tail', value=-300.0), dict(name='Claims', value=-9.0)]); refused(S, 'names no one figure')
S = full(); G.booked(S)['carried']['EV/EBIT#0'] = C(9.0); refused(S, 'is not in the set')
# 6. held (this round only), not applied, no term, no consensus
S = full(); b = copy.deepcopy(S); s = dict(names={}, coupled={}, growth_held=dict(ZZ=dict(round=U, why='w')))
assert 'held' in G.sync(S, U, 'ZZ', s)[0] and S == b and not G.problems(U, 'ZZ', S, s) and G.problems('2026-12-20', 'ZZ', S, s)
S = mk([leg('P/E', 20.0)], dict(applied=False)); b = copy.deepcopy(S); assert G.sync(S, U, 'ZZ', N) == [] and S == b and not G.problems(U, 'ZZ', S, N)
S = full(gt=dict(dG_cons=None, fy1=None)); G.sync(S, U, 'ZZ', N); assert G.booked(S)['factor'] == round(G.term(dO, None), 4)
S = full(); ri_(S)['comps_summary'] = {}; assert G.problems(U, 'ZZ', S, N) == [] == G.sync(S, U, 'ZZ', N)
# 6b. the first application: seeded at 1, every figure is pre x factor and a bare 1 in a text about growth stays
S = mk([leg('P/E', 20.0)], dict(first=True, carried={'P/E#0': C(20.0)})); ri_(S)['inputs_detail'] = [dict(input='Exit P/E', value='20x', derivation='1 of 1 on growth'), dict(input='Note', value='growth in 1 of 4 regions', derivation='d')]
L = G.sync(S, U, 'ZZ', N); h = ri_(S)['horizon_multiples'][0]; g = G.booked(S); r = ri_(S)['inputs_detail']
assert L and h['remark']['booked_value'] == round(20 * F, 6) and near(h['value'], round(20 * F, 6) * 1.1) and g['factor'] == F and 'first' not in g and 'previous' not in g
assert 'put on' in h['peer_basis'] and 'in place of' not in h['peer_basis'] and r[0]['value'] == f'{20 * F:.2f}x' and r[1]['value'] == 'growth in 1 of 4 regions'
b = copy.deepcopy(S); assert G.sync(S, U, 'ZZ', N) == [] and S == b and not G.problems(U, 'ZZ', S, N)
l0 = h['peer_basis'].split(' || ')[0]; ri_(S)['nopat'][2] = 130.0; assert G.sync(S, U, 'ZZ', N)  # a later re-run: one current line, the first behind PREVIOUS
l1 = h['peer_basis'].split(' || '); assert 're-run' in l1[0] and l1[1:] == [x for x in l1[1:] if 'put on' not in x or x.startswith('PREVIOUS: ' + l0)] and any(x.startswith('PREVIOUS: ' + l0) for x in l1)
# 6c. due: was the factor worked out at this round
T0 = '2026-12-02T10:00Z'; due = lambda S, spec=N, snap={}: G.due(U, 'ZZ', S, spec, T0, snap); old, new = '2026-11-18T00:41:00Z', '2026-12-02T10:09:00Z'
S = full(); ri_(S)['comps_summary'] = {}; assert 'no growth_term' in due(S)[0] and due(S, s) == []  # s holds this round
assert due(full(gt=dict(retrieved_utc=new))) == [] and 'before this round' in due(full(gt=dict(retrieved_utc=old)))[0] and 'not recorded' in due(full())[0]
assert due(full(gt=dict(dG_cons=None))) == [] == due(mk([], dict(retrieved_utc=old))) == due(mk([leg('P/E', 20.0)], dict(applied=False)))
S = full(gt=dict(retrieved_utc=old)); down = dict(retrieved_utc=old, eps_error='TimeoutError', revenue_retrieved_utc=new)
assert due(S, snap=down) == [] and due(S, snap=dict(retrieved_utc=old, revenue_retrieved_utc=new)) and due(S, snap=dict(down, revenue_retrieved_utc=old)) and due(S, snap=dict(down, retrieved_utc=new))
S = full(); ri_(S)['nopat'][1] = -5.0
try: G.factor(ri_(S), U, 'ZZ', False); raise AssertionError('a loss year gives no factor')
except ValueError as e: assert 'not positive' in str(e)
# 6d. book_consensus: a newer read is booked with everything built on the factor; anything else leaves the set as it was
import json, tempfile
HERE0, value0 = G.HERE, me.value; G.HERE = tempfile.mkdtemp(); os.makedirs(os.path.join(G.HERE, 'data', 'estimates'))
me.value = lambda mi, U: dict(horizon_value=100 * mi['horizon_multiples'][0]['value'])
def est(*eps, read='2026-12-16T23:00:00Z'):
    json.dump(dict(source='Zacks', retrieved_utc=read, records=[dict(horizon='fiscal year', date=f'{2026 + i}-12-31', eps_estimate_average=str(e)) for i, e in enumerate(eps)]),
              open(os.path.join(G.HERE, 'data', 'estimates', 'ZZ.json'), 'w'))
OLD, START = '2026-11-13T21:35:08Z', '2026-12-02T10:00Z'
def mb(gt=None, legs=None):
    f0 = round(G.term(dO, -0.05), 4); L = legs or [leg('P/E', round(20.0 * f0, 6)), leg('FCF yield', round(0.05 / f0, 6), y=True)]
    return mk(L, {**dict(factor=f0, dG_ours=round(dO, 4), dG_cons=-0.05, fy1='2026-12', retrieved_utc=OLD, note='old text', carried={'P/E#0': dict(pre=20.0, booked=round(20.0 * f0, 6)), 'FCF yield#0': dict(pre=0.05, booked=round(0.05 / f0, 6))}), **(gt or {})})
book = lambda S, spec=N, created=START: G.book_consensus(S, U, 'ZZ', spec, '2026-12-22', created)
def kept(S, word, spec=N, created=START):
    b = copy.deepcopy(S)
    try: got = ' '.join(book(S, spec, created))
    except ValueError as e: got = str(e)
    assert word in got and S == b, got
est(5.0, 6.0, 6.6); dC = 6.6 / 6 - 6 / 5; F2 = round(G.term(dO, round(dC, 4)), 4); S = mb(); f0 = G.booked(S)['factor']
S['judgment_alternatives'] = [alt('Exit P/E', pt('horizon_multiples[0].value', round(24.0 * f0, 6), round(20.0 * f0, 6), growth=dict(pre=24.0)))]
L = book(S); g = G.booked(S); h = ri_(S)['horizon_multiples']
assert g['dG_cons'] == round(dC, 4) and g['factor'] == F2 != f0 and g['retrieved_utc'].startswith('2026-12-16') and g['consensus_eps']['2028-12-31'] == 6.6
assert near(h[0]['remark']['booked_value'], 20 * F2) and near(h[1]['remark']['booked_value'], 0.05 / F2) and near(S['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['struck_value'], 24 * F2)
assert g['previous']['dG_cons'] == -0.05 and g['previous']['retrieved_utc'] == OLD and g['previous']['factor'] == f0 and g['note'].endswith('|| PREVIOUS: old text')
assert 're-run on the consensus of 2026-12-16' in h[0]['peer_basis'] and 'was -0.0500 on the consensus of 2026-11-13' in h[0]['peer_basis'] and 'without it' in L[-1], h[0]['peer_basis']
assert not G.problems(U, 'ZZ', S, N) and not G.due(U, 'ZZ', S, N, START)
kept(S, 'belongs to this round')  # a second run
kept(mb(), 'belongs to this round', created='2026-11-13T10:00Z')
est(5.0, 6.0, 6.6, read=OLD); kept(mb(), 'no consensus read newer')
est(5.0, 6.0); kept(mb(), 'missing a year')
est(5.0, 6.0, 6.6)
S = mb(); del ri_(S)['comps_summary']['growth_term']; kept(S, 'no growth_term')
kept(mb(dict(applied=False)), 'not applied'); kept(mb(dict(dG_cons=None)), 'uses no consensus')
kept(mb(), 'held', dict(N, growth_held=dict(ZZ=dict(round=U, why='w'))))
S = mb(); G.booked(S).pop('carried'); kept(S, 'which figures')
S = mb(dict(fy1='2025-12', retrieved_utc='2026-12-10T00:00:00Z')); assert G.booked(S)['fy1'] != '2026-12' and book(S) and G.booked(S)['fy1'] == '2026-12'  # the base year rolled after the round's own read
est(5.0, 6.0, 6.0 * (1.2 - 0.05 + 0.00001)); S = mb(); x = ri_(S)['horizon_multiples'][0]['value']; book(S); g = G.booked(S)  # the same factor: only the record moves
assert g['factor'] == f0 and ri_(S)['horizon_multiples'][0]['value'] == x and g['retrieved_utc'].startswith('2026-12-16') and g['previous']['retrieved_utc'] == OLD
# the card line reads the factor's whole effect: just over 5% is refused although the step from the booked factor is small, just under is booked
at = lambda f: (math.log(f) - G.B_DIFF * dO + G.B_EXP * G.MEAN) / (G.B_EXP - G.B_DIFF)  # the consensus change that gives factor f
def near5(f): e = 1.2 + at(f); est(5.0, 6.0, 6.0 * e)
import math
fb = 0.955; S5 = lambda: mb(dict(factor=fb, dG_cons=round(at(fb), 4), carried={'P/E#0': dict(pre=20.0, booked=round(20 * fb, 6))}, not_carried={}), [leg('P/E', round(20 * fb, 6))])
near5(0.948); kept(S5(), 'Over 5%'); near5(0.952); S = S5(); book(S); assert G.booked(S)['factor'] == 0.952
G.HERE, me.value = HERE0, value0
# 7. a consensus change of another or an unrecorded year is refused, never carried
for fy in (None, '2025-12'): refused(full(gt=dict(fy1=fy)), 'fiscal year')
# 8. the horizon's FY1 is the year after today's, also when the base year ended under 50 days ago (AMAT 2026-11-24)
S = mk([]); ri_(S)['base']['fy_end'] = '2026-10-25'; o = G.factor(ri_(S), '2026-11-24', 'ZZ', False)
assert o['fy1'] == '2027-10' and near(o['dG_ours'], dO)
print('test_exit_growth: all passed')
