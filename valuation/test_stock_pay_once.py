"""Stock pay is charged once: where the share count carries the shares given to staff (shares.stock_pay_in_count), the cash roll adds stock
pay back, exactly the quarters' own line from the balance date to the horizon. python3 test_stock_pay_once.py"""
import copy, datetime as dt, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import derived_lines as DL, model_engine as me

U = {s: json.load(open(os.path.join(HERE, 'data/name_updates.json')))['names'][s]['update_date'] for s in ('NVDA', 'AVGO', 'APP', 'BKNG', 'ABT', 'COHR', 'CRDO', 'AMAT')}
S = {s: me.extract(me.load(os.path.join(HERE, 'runs', u, s, 'supervisor.json'))) for s, u in U.items()}


def flag(mi, v):
    mi = copy.deepcopy(mi); mi['shares'].pop('stock_pay_in_count', None)
    if v is not None: mi['shares']['stock_pay_in_count'] = v
    return mi


for s in ('NVDA', 'AVGO', 'APP'):
    off, on, u = flag(S[s], False), flag(S[s], True), U[s]; r = me.resolve_drivers(off); q = me.quarter_rows(r, me.project(r))
    H = (dt.date.fromisoformat(u) + dt.timedelta(days=365)).isoformat(); pay = me.qsum(q, off['balance']['as_of'], H, 'sbc'); assert pay > 0  # source: the engine's own horizon, 365 days
    hand = copy.deepcopy(off); hand['balance']['net_debt'] -= pay
    a, b, c = (me.value(x, u)['horizon_value'] for x in (off, on, hand)); assert b > a and round(b, 4) == round(c, 4), (s, a, b, c)  # source: the engine's stored decimals (model_engine.strip)
    assert me.value(flag(S[s], None), u)['horizon_value'] == a, s  # a set that says nothing is left as it was
    assert any('stock_pay_in_count' in x for x in me.stock_pay_flags(flag(S[s], None))) and not me.stock_pay_flags(off) and not me.stock_pay_flags(on), s
for s in ('BKNG', 'COHR', 'CRDO'):  # Booking's fcf_other holds stock pay already; the other two never charge it to cash: adding it is refused
    try: me.value(flag(S[s], True), U[s])
    except me.ModelError as e: assert 'stock_pay_in_count' in str(e)
    else: raise AssertionError(s)
assert not me.stock_pay_flags(flag(S['BKNG'], None)) and not me.stock_pay_flags(flag(S['ABT'], None))
a = S['AVGO']['derived_lines']['constant other_inc_q']['args']
lo, hi = (DL.yield_on_cash({'model': {'reconciled_inputs': flag(S['AVGO'], v)}}, ['constant other_inc_q'], **a)['constant other_inc_q'] for v in (False, True))
assert all(hi[k] > lo[k] for k in lo), (lo, hi)  # income is earned on the cash stock pay leaves in the company
# the two builds that roll the same cash themselves
sup = json.load(open(os.path.join(HERE, 'runs', U['NVDA'], 'NVDA', 'supervisor.json'))); P = 'driver_build.quarters.constants.oth_inc[7:16]'
a1 = next(p['value'] for x in sup['judgment_alternatives'] if x['item'] == 'oth_inc cash path' for y in x['alternatives'] for p in y['patch'] if p['path'] == P)
B = DL._mod('driver_models/NVDA/share_1229/build.py'); lo, hi = (B.interest_income(flag(S['NVDA'], False), flag(S['NVDA'], v), a1)[0] for v in (False, True)); assert all(y > x for x, y in zip(lo, hi)), (lo, hi)
B = DL._mod('driver_models/AMAT/nonop_1125/build.py'); r = [me.resolve_drivers(flag(S['AMAT'], v)) for v in (False, True)]; lo, hi = ([v['other_income'] for v in B.build(x['quarters'], me.quarter_rows(x, me.project(x)))[0].values() if v['kind'] == 'forecast'] for x in r)
assert lo and all(y > x for x, y in zip(lo, hi)), (lo, hi)
adj = dict(ebit_basis='adjusted', sbc_treatment='cost'); assert me.stock_pay_charged(adj, 0.25) == 0.75 and me.stock_pay_charged({}, 0.25) == 1.0  # source: made-up tax rate; the engine takes stock pay off after tax there
print('test_stock_pay_once: ok')
