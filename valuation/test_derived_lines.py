"""Tests for derived_lines.py (2026-12-22): inputs worked out from other lines of the set are re-worked when those lines move.
python3 test_derived_lines.py"""
import copy, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import derived_lines as DL, derived_sync as DS
N = [0]


def ok(c, m):
    N[0] += 1
    if not c: sys.exit(f'FAIL {m}')


LAB = [f'Q{q} FY{y}' for y in (2026, 2027) for q in (1, 2, 3, 4)]


@DL.recipe
def half_of(d, keys, of, share=0.5):
    """test recipe: share x another driver."""
    R = DL._RI(d); g = {x['id']: x['quarters'] for x in R['drivers']}; return {k: {l: round(share * g[of][i], 1) for l, i in DL._ahead(R).items()} for k in keys}


def mk(rev=1000.0, actual=4):
    dr = [dict(id='rev', label='Revenue', agg='sum', quarters=[900.0] * 4 + [rev, rev + 10, rev + 20, rev + 30], years=[3600.0, 4 * rev + 60]),
          dict(id='cost', label='Cost', agg='sum', quarters=[450] * 4 + [500, 505, 510, 515], years=[1800, 2030], derivation='Half of revenue.')]
    alt = lambda **k: dict(dict(build='x'), **k)
    P = 'drivers[id=cost].quarters[4:8]'
    d = dict(key_drivers=['Cost: 1,700 -> 1,800/2,030 (estimate)', 'other 1,800/2,030'], judgment_alternatives=[dict(item='cost', booked='cost 500 / 505 / 510 / 515', alternatives=[
        alt(build='40% of revenue: 400 / 404 / 408 / 412', patch=[dict(path=P, value=[400.0, 404.0, 408.0, 412.0], derived=dict(share=0.4))]),
        alt(build='a flat level', patch=[dict(path=P, value=[480, 480, 480, 480])])])],
        model=dict(reconciled_inputs=dict(quarters=dict(labels=LAB, actual=actual), drivers=dr, driver_build=dict(quarters=dict(constants={})),
                                          inputs_detail=[dict(input='driver:cost', value='Cost: 1,700 -> 1,800/2,030 (estimate)', derivation='Half of revenue.')])))
    DL.record(d, 'driver cost', 'half_of', dict(of='rev')); return d


R = DL._RI; cost = lambda d: R(d)['drivers'][1]; raise_rev = lambda d, v: R(d)['drivers'][0]['quarters'].__setitem__(slice(4, 8), v)
# 0. fall-through margin: 40% on 1,000 of revenue, half of each added dollar kept, only after the base quarter
v = DL.fall_through(mk(), ['m'], 'rev', 0.40, 0.5, 'Q1 FY2027')['m']
ok(list(v) == LAB[5:] and v['Q4 FY2027'] == round((400 + 0.5 * 30) / 1030, 4), 'fall-through margin')
# 1. current, or no record: nothing changes
d = mk(); c = copy.deepcopy(d); ok(DL.sync(d) == [] and d == c, 'a current set stays as it is')
e = mk(2000.0); del R(e)['derived_lines']; c = copy.deepcopy(e); ok(DL.sync(e) == [] and e == c, 'a set with no record is untouched')
# 2. revenue moves: quarters, year sum, record, printed figures and one dated sentence follow
raise_rev(d, [1200.0, 1210.0, 1220.0, 1230.0]); L = DL.sync(d, today='2026-12-22'); n = cost(d)
ok(n['quarters'] == [450] * 4 + [600.0, 605.0, 610.0, 615.0] and n['years'] == [1800, 2430], f"quarters and years {n['quarters']} {n['years']}")
ok(R(d)['derived_lines']['driver cost']['booked'] == dict(zip(LAB[4:], [600.0, 605.0, 610.0, 615.0])) and any('driver cost' in x for x in L), 'record and printed line')
ok(n['derivation'].startswith('UPDATE 2026-12-22: re-worked') and n['derivation'].endswith('|| Half of revenue.') and 'FY2027 2,430 (was 2,030)' in n['derivation'], n['derivation'])
ok(R(d)['inputs_detail'][0]['value'] == 'Cost: 1,700 -> 1,800/2,430 (estimate)' and d['key_drivers'][0].endswith('1,800/2,430 (estimate)'), 'the row and the key driver line')
it = d['judgment_alternatives'][0]; a, b = it['alternatives']
ok(a['patch'][0]['value'] == [480.0, 484.0, 488.0, 492.0] and a['build'] == '40% of revenue: 480 / 484 / 488 / 492', 'an option of the same formula is re-run with its text')
ok(b['patch'][0]['value'] == [480] * 4 and b['build'] == 'a flat level', 'an option that states a level stays as typed'); ok(it['booked'] == 'cost 600 / 605 / 610 / 615', it['booked'])
c = copy.deepcopy(d); ok(DL.sync(d) == [] and d == c, 'a second run changes nothing')
raise_rev(d, [1300.0] * 4); DL.sync(d, today='2026-12-23'); t = cost(d)['derivation']
ok(t.startswith('UPDATE 2026-12-23') and t.count('re-worked on') == 2 and t.index('Half of revenue.') < t.index('PREVIOUS: UPDATE 2026-12-22'), 'the older line goes behind the working')
# 3. typed since by a card or a build: left alone, said, and not followed
d = mk(); cost(d)['quarters'][4:] = [470.0] * 4; raise_rev(d, [1200.0] * 4); L = DL.sync(d); ok(cost(d)['quarters'][4:] == [470.0] * 4 and 'left as typed' in L[0], 'a typed figure is not overwritten')
# 4. one of its own options picked: its share becomes the formula's
d = mk(); cost(d)['quarters'][4:] = [400.0, 404.0, 408.0, 412.0]; raise_rev(d, [1200.0] * 4); DL.sync(d)
ok(cost(d)['quarters'][4:] == [480.0] * 4 and R(d)['derived_lines']['driver cost']['args']['share'] == 0.4, 'a picked option is followed with its own figure')
# 5. held: printed, not moved
d = mk(); R(d)['derived_lines']['driver cost']['held'] = 'waits'; raise_rev(d, [1200.0] * 4); L = DL.sync(d); ok(cost(d)['quarters'][4] == 500 and 'held (waits)' in L[0], 'a held input stays')
# 6. a quarter reported since drops out, and a restated one does not stop the rest
d = mk(); R(d)['quarters']['actual'] = 5; cost(d)['quarters'][4] = 497.3; raise_rev(d, [1200.0] * 4); DL.sync(d)
ok(cost(d)['quarters'][4:] == [497.3, 600.0, 600.0, 600.0] and LAB[4] not in R(d)['derived_lines']['driver cost']['booked'], 'a reported quarter is neither compared nor written')
# 7. options left out while one option is placed; a formula that never settles stops with the set as it was
d = mk(); raise_rev(d, [1200.0] * 4); DL.sync(d, False); ok(d['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'][0] == 400.0, 'other options wait')


@DL.recipe
def runaway(d, keys): R_ = DL._RI(d); return {keys[0]: {l: R_['drivers'][1]['quarters'][i] + 1 for l, i in DL._ahead(R_).items()}}


d = mk(); R(d)['derived_lines']['driver cost'].update(recipe='runaway', args={}); c = copy.deepcopy(d); L = DS.apply(d, '2026-12-22', 'ZZZ'); ok(d == c and any('NOT synced' in x for x in L), f'a failure is said and nothing is half written: {L}')
# a balance figure (net debt worked out from the set's lines): re-worked with its row, its options, the target date; typed, picked and held as above
class _B:
    @staticmethod
    def bridge(R_, to, share=0.1): return round(share * sum(R_['drivers'][0]['quarters'][4:]) + int(to[-2:]), 1), 0.0


@DL.recipe
def bridge_at(d, keys, share): return {keys[0]: {'value': _B.bridge(DL._RI(d), d['horizon'], share)[0]}}


def mb():
    d = mk(); R(d)['balance'] = dict(net_debt=0.0); d['horizon'] = '2027-12-02'; R(d)['inputs_detail'].append(dict(input='Net debt at the balance date', value='$408.0M', derivation='A tenth of revenue.'))
    v = bridge_at(d, ['balance net_debt'], 0.1)['balance net_debt']['value']; R(d)['balance']['net_debt'] = v
    d['judgment_alternatives'].append(dict(item='debt', alternatives=[dict(build='a fifth', patch=[dict(path='balance.net_debt', value=bridge_at(d, ['k'], 0.2)['k']['value'], derived=dict(share=0.2))]),
        dict(build='more revenue', patch=[dict(path='drivers[id=rev].quarters[4:8]', value=[2000.0] * 4), dict(path='balance.net_debt', value=802.0, derived={})]), dict(build='typed', patch=[dict(path='balance.net_debt', value=5.0)])]))
    DL.record(d, 'balance net_debt', 'bridge_at', dict(share=0.1), row='Net debt at the balance date'); return d


nd = lambda d: R(d)['balance']['net_debt']; opt = lambda d: [o['patch'][-1]['value'] for o in d['judgment_alternatives'][1]['alternatives']]
d = mb(); c = copy.deepcopy(d); ok(nd(d) == 408.0 and DL.sync(d) == [] and d == c, 'a current balance figure stays')
raise_rev(d, [1200.0] * 4); L = DL.sync(d, today='2026-12-22'); x = R(d)['inputs_detail'][1]
ok(nd(d) == 482.0 and R(d)['derived_lines']['balance net_debt']['booked'] == {'value': 482.0} and any('balance net_debt' in y for y in L), f'balance re-worked {nd(d)}')
ok(x['value'] == '$482.0M' and 'net_debt 482.0 $M (was 408.0)' in x['derivation'] and x['derivation'].endswith('|| A tenth of revenue.'), f'its row {x}'); ok(opt(d) == [962.0, 802.0, 5.0], f'its options {opt(d)}')
c = copy.deepcopy(d); ok(DL.sync(d) == [] and d == c, 'a second run changes nothing'); d['horizon'] = '2027-12-09'; DL.sync(d); ok(nd(d) == 489.0 and opt(d) == [969.0, 809.0, 5.0], 'the target date moves it')
d = mb(); R(d)['driver_build']['quarters']['constants']['k'] = [0.0] * 8; DL.record(d, 'constant k', 'half_of', dict(of='rev')); R(d)['driver_build']['quarters']['constants']['k'][4:] = [500.0, 505.0, 510.0, 515.0]; R(d)['derived_lines']['constant k']['booked'] = dict(zip(LAB[4:], [500.0, 505.0, 510.0, 515.0]))
_o = _B.bridge; _B.bridge = staticmethod(lambda R_, to, share=0.1: (R_['driver_build']['quarters']['constants']['k'][5], 0.0)); a_ = d['judgment_alternatives'][1]['alternatives'][1]; a_['patch'].insert(0, dict(path='driver_build.quarters.constants.k', value=[9.0] * 8))
R(d)['balance']['net_debt'] = 505.0; R(d)['derived_lines']['balance net_debt']['booked'] = {'value': 505.0}; DL.sync(d); ok(a_['patch'][-1]['value'] == 9.0, f"an option's own list, typed whole, is kept while its net debt is worked out: {a_['patch'][-1]}"); _B.bridge = _o
d = mb(); R(d)['balance']['net_debt'] = 77.0; raise_rev(d, [1200.0] * 4); L = DL.sync(d); ok(nd(d) == 77.0 and any('left as typed' in y for y in L), 'a typed balance figure stays')
d = mb(); R(d)['balance']['net_debt'] = 814.0; raise_rev(d, [1200.0] * 4); DL.sync(d); ok(nd(d) == 962.0 and R(d)['derived_lines']['balance net_debt']['args'] == {'share': 0.2}, 'a picked balance option is followed')
d = mb(); R(d)['derived_lines']['balance net_debt']['held'] = 'waits'; raise_rev(d, [1200.0] * 4); L = DL.sync(d); ok(nd(d) == 408.0 and any('held (waits)' in y for y in L), 'a held balance figure stays')
keep_mod, DL._mod = DL._mod, lambda rel: _B; ok(DL.build_bridge(mb(), ['balance net_debt'], 'x') == {'balance net_debt': {'value': 408.0}}, 'build_bridge calls the build on the target date'); DL._mod = keep_mod
# 8. interest that earns interest: the fixed point, on a stand-in engine
Q = lambda R_: [dict(label=l, fcff=100.0, returns=0.0, interest=0.0, tax=0.2) for l in LAB[4:]]; keep, DL._rows = DL._rows, Q
v = DL.yield_on_cash(mk(), ['constant inc'], 1000.0, 0.01, {})['constant inc']; i = 0.01 * (1000 + 50) / (1 - 0.01 * 0.8 / 2)
a = DL.yield_on_cash(mk(), ['constant inc'], 1000.0, 0.01, {}); ok(DL.yield_on_cash(mk(), ['constant inc'], 1000.0, {l: 0.01 for l in LAB}, {}) == a and DL.yield_on_cash(mk(), ['constant inc'], 1000.0, dict({l: 0.01 for l in LAB}, **{LAB[-1]: 0.02}), {})['constant inc'][LAB[-1]] > a['constant inc'][LAB[-1]], 'a yield per quarter')
z = DL.yield_on_cash(mk(), ['constant inc'], 1000.0, 0.01, {}, digits=6)['constant inc']
ok(DL.yield_on_cash(mk(), ['constant inc'], 1000.0, 0.01, {}, bought={LAB[-1]: 50.0}, digits=6) == DL.yield_on_cash(mk(), ['constant inc'], 1000.0, 0.01, {LAB[-1]: 50.0}, digits=6), 'a company bought leaves the cash like a repayment')
w = DL.yield_on_cash(mk(), ['constant inc'], 1000.0, 0.01, {}, other=-9.0, digits=6)['constant inc']; D_ = [z[l] - w[l] for l in z]
ok(round(D_[0], 6) == round(9 / (1 - 0.01 * 0.8 / 2), 6) and D_[-1] > D_[0], 'an amount that does not grow with cash, its after-tax cash rolled')
ok(v['Q1 FY2027'] == round(i, 1) and round(i, 1) == round(0.01 * (1000 + (100 + i * 0.8) / 2), 1), 'income on the average of cash that holds it'); DL._rows = keep
v = DL.interest_on_debt(mk(), ['constant e'], 1000.0, 0.04, {'Q2 FY2027': 200.0})['constant e']
ok(list(v.values()) == [10.0, 9.0, 8.0, 8.0], 'interest on the average of debt that is repaid inside a quarter')
# 9. an adjustment carried at the growth factor
d = mk(); R(d)['adjustments'] = [dict(name='Pause (after 2029)', value=-150.0, note='n')]; R(d)['comps_summary'] = dict(growth_term=dict(factor=0.5, carried={'adj:Pause': dict(pre=-100.0, fixed=-100.0, booked=-150.0)}))
DL.RECIPES['pause'] = lambda d_, ks: {ks[0]: dict(fixed=-90.0, pre=-120.0)}; R(d)['inputs_detail'].append(dict(input='Pause (after 2029)', value='-150.0 $M', derivation='x'))
R(d)['derived_lines'] = {'adjustment Pause': dict(recipe='pause', args={}, booked=dict(fixed=-100.0, pre=-100.0))}; DL.sync(d)
ok(R(d)['adjustments'][0]['value'] == -150.0 and R(d)['comps_summary']['growth_term']['carried']['adj:Pause'] == dict(pre=-120.0, fixed=-90.0, booked=-150.0), 'fixed + pre x factor, in the record too')
# 10. text: a run is swapped whole or not at all, never inside a quotation; the yearly sum in a segment formula
P = DL._pairs(dict(zip(LAB[4:], [1.0, 2.0, 3.0, 4.0])), dict(zip(LAB[4:], [5.0, 6.0, 7.0, 8.0])))
ok(DL.swap("a 1.0 / 2.0 / 3.0 / 4.0 b '1.0 / 2.0 / 3.0 / 4.0' 9 / 1.0 / 2.0 / 3.0 / 4.0", P) == "a 5.0 / 6.0 / 7.0 / 8.0 b '1.0 / 2.0 / 3.0 / 4.0' 9 / 1.0 / 2.0 / 3.0 / 4.0", 'whole runs only')
m = {'segments[name=Costs: x].ntm_metric': dict(years=[None, '-40.0*(1-0.17)'])}; DL._metric(m, 'Costs', {'FY2026': -1.0, 'FY2027': -44.04}); ok(m['segments[name=Costs: x].ntm_metric']['years'] == [None, '-44.0*(1-0.17)'], str(m))
# 11. COHR restricted cash: off, nothing moves; spent, it replaces borrowing and stops earning, and it never goes below zero
C = DL._mod('driver_models/COHR/interest_rate/cohr_lines.py'); ND = [(f'q{i}', '', 0, 0, 3500.0) for i in range(4)]; A = C.lines(ND); B = C.lines(ND, restricted=100.0, release=40.0)
ok(C.lines(ND, restricted=0.0, release=40.0) == A and [x['restricted'] for x in B] == [80.0, 40.0, 10.0, 0.0], 'restricted cash runs down to zero, and none held changes nothing')
ok(B[3]['new'] == A[3]['new'] - 100.0 and B[3]['interest'] < A[3]['interest'] and B[3]['other_income'] == A[3]['other_income'], 'restricted cash spent is that much less borrowed')
L = C.lines([(f'q{i}', '', 0, 0, 2000.0) for i in range(4)], nd0=2000.0, restricted=100.0, release=40.0)
ok(all(x['cash'] + x['restricted'] == 2100.6 for x in L), 'above the operating-cash floor, all cash together does not change when restricted cash pays')
# 12. VST pause: the booked figures of both live rounds through moratorium.py, and no recipe runs text cut from another script (2026-12-24)
for r_ in ('2026-11-19', '2026-12-08'):
    d = json.load(open(os.path.join(DL.HERE, 'runs', r_, 'VST', 'supervisor.json'))); k_, x_ = next((k, x) for k, x in R(d)['derived_lines'].items() if x['recipe'] == 'vst_pause')
    ok(DL.vst_pause(d, [k_], **x_['args'])[k_] == x_['booked'], f'VST {r_}: the pause gives its booked figures')
    next(q for q in R(d)['drivers'] if q['id'] == 'ercot_dc_gw')['quarters'][8] += 1
    try: DL.vst_pause(d, [k_], **x_['args']); ok(False, 'a changed Texas load path must stop it')
    except AssertionError as e: ok('ercot_dc_gw' in str(e) or 'Texas load path' in str(e), f'stops on the load path: {e}')
ok(not re.search(r'\bexec\(', open(DL.__file__).read()), 'derived_lines.py runs no cut text')
print(f'ALL OK ({N[0]} checks)')
