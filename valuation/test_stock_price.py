"""Tests of the nightly share-price mark (stock_price.py, model_engine.apply_stock_price) on a small set with a stub build."""
import copy, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_engine as me, stock_price as S
MI = dict(quarters=dict(actual=1), balance=dict(net_debt=-10.0), shares=dict(annual_change=.01, horizon=101.0, stock_price=dict(ref=100.0, date='2026-12-22', symbol='X', build='stub', lines=['i'])), driver_build=dict(quarters=dict(constants=dict(i=[1.0, 2.0, 3.0], j=[7.0, 7.0, 7.0]))))
D = dict(model=dict(reconciled_inputs=MI)); NEW = dict(net_debt=-8.0, annual_change=.02, horizon=102.0, lines=dict(i=[4.0, 5.0])); asked = []
class Stub:
    def at_price(self, f, price, alt=None): asked.append(alt or price); return dict(copy.deepcopy(NEW), **(dict(horizon=90.0) if alt else {}))
S.DL._mod = lambda rel: Stub(); n = 0
def ok(c, what):
    global n; n += 1; assert c, what
ok(me.extract(D) is MI, 'a set with no mark is returned untouched')
m = S.marked(D, 'f', 50.0, '2026-12-23', 't'); x = me.extract(m); b = m['model']['reconciled_inputs']
ok(asked == [50.0], 'the build is asked at the close'); ok((x['balance']['net_debt'], x['shares']['annual_change'], x['shares']['horizon']) == (-8.0, .02, 102.0), 'net debt, growth and count follow the close')
ok(x['driver_build']['quarters']['constants'] == dict(i=[1.0, 4.0, 5.0], j=[7.0, 7.0, 7.0]), 'forecast quarters of the marked line only; reported quarters stay')
ok(b['balance']['net_debt'] == -10.0 and b['driver_build']['quarters']['constants']['i'] == [1.0, 2.0, 3.0] and 'reprice' not in MI['shares']['stock_price'], 'booked figures stay as written')
ok(me.apply_stock_price(x) is x, 'a set already on the close is not marked twice')
b['balance']['net_debt'] = -9.0; ok(me.extract(m)['balance']['net_debt'] == -7.0, 'on other figures (an option) the mark moves them by as much as the booked ones')
for w in (lambda q: q['quarters'].update(actual=2), lambda q: q['shares']['stock_price'].update(ref=60.0)):
    z = copy.deepcopy(b); w(z); ok(me.apply_stock_price(z) is z, 'a new reported quarter or a new booked price ends the old mark')
o = copy.deepcopy(D); o['judgment_alternatives'] = [dict(alternatives=[dict(build='built by stub --alt notes', patch=[dict(path='shares.horizon', value=80.0)]), dict(build='typed', patch=[])])]; asked.clear(); k = S.marked(o, 'f', 50.0, 'd', 't')['model']['reconciled_inputs']
ok(asked == [50.0, 'notes'] and me.apply_stock_price(k)['shares']['horizon'] == 102.0, 'an option made by the same build is built at the close too, the typed one is not')
k['shares']['horizon'] = 80.0; ok(me.apply_stock_price(k)['shares']['horizon'] == 90.0, 'that option is valued on its own mark')
ok('reprice' not in S.marked(m, 'f', 100.0, 'd', 't')['model']['reconciled_inputs']['shares']['stock_price'], 'back at the booked price there is no mark')
with tempfile.TemporaryDirectory() as t:
    f = os.path.join(t, 'runs', 'U', 'X', 'supervisor.json'); os.makedirs(os.path.dirname(f)); raw = json.dumps(D, indent=1); open(f, 'w').write(raw)
    S.set_file = lambda s, d: (f, None); S.target = lambda d, U, s: me.extract(d)['shares']['horizon']; ran = []; S.subprocess.run = lambda *a, **k: ran.append(a) or type('R', (), dict(returncode=0))()
    S.close_on = lambda s, d: (_ for _ in ()).throw(ValueError('none')); ok('no close' in S.one('X', 'd', False)['error'] and open(f).read() == raw, 'no close: an error, and the set is left alone')
    S.close_on = lambda s, d: (50.0, 't'); r = S.one('X', 'd', True); ok(r['target_after'] == 102.0 and open(f).read() == raw, 'a dry run writes nothing')
    S.one('X', 'd', False); ok(me.extract(json.load(open(f)))['shares']['horizon'] == 102.0 and len(ran) == 1, 'a mark is written and the set valued'); r = S.one('X', 'd', False); ok(not r['changed'] and len(ran) == 1, 'the same close again changes nothing')
    S.set_file = lambda s, d: (None, 'name update building'); ok(S.one('X', 'd', False) == dict(skipped='name update building'), 'a name being updated is skipped')
head = 'Date,' + ','.join(S.TENORS) + '\n'; row = lambda day, x, n=10: f"{day}," + ','.join([x] * n + [''] * (10 - n)) + '\n'; csvs = {'2027': head, '2026': head + row('12/31/2026', '4.40') + row('12/30/2026', '4.41', 9) + row('12/29/2026', '4.42')}; get = lambda u: csvs[u.split('.csv/')[1][:4]]
full = lambda x: {k: x for k in S.TENORS}
ok(S.treasury('2027-01-01', get) == (dict(date='2026-12-31', day='2027-01-01', yields=full(4.4)), None), 'before the first curve of a year the last one of the year before is used'); ok(S.treasury('2026-12-30', get)[0] == dict(date='2026-12-29', day='2026-12-30', yields=full(4.42)), 'never a curve after the day asked for, nor one with a blank yield')
S.SAVED = '/nonexistent'; c, w = S.treasury('2027-01-01', lambda u: 1 / 0); ok(c is None and 'booked curve' in w, 'no page and nothing saved: the booked curve, with a note')
with tempfile.NamedTemporaryFile('w', suffix='.json') as t: json.dump(dict(date='2026-12-22', yields={'3 Yr': 4.85}), t); t.flush(); S.SAVED = t.name; c, w = S.treasury('2026-12-24', lambda u: 1 / 0); ok(c == dict(date='2026-12-22', day='2026-12-24', yields={'3 Yr': 4.85}) and '2026-12-22' in w, 'no page: the saved curve, with a note'); ok(S.treasury('2026-12-01', lambda u: 1 / 0)[0] is None, 'a saved curve later than the day is not used')
got = []; Stub.at_price = lambda self, f, price, alt=None, curve=None: got.append(curve) or copy.deepcopy(NEW); same = dict(date='2026-12-22', day='2026-12-23', yields={})
ok('reprice' not in S.marked(D, 'f', 100.0, 'd', 't', same)['model']['reconciled_inputs']['shares']['stock_price'], 'booked price and booked curve: no mark'); q = dict(same, date='2026-12-23'); ok(S.marked(D, 'f', 100.0, 'd', 't', q)['model']['reconciled_inputs']['shares']['stock_price']['reprice']['curve'] == q and got == [q], 'a new curve marks the set at an unchanged price')
import multiple_remark as M; leg = dict(metric='P/E', index=0, mode='k_rule', x='px', own='X', k=.5, peers=['P'], struck='2026-12-01'); follow = dict(segment='s', mode='follow', follow='P/E#0', struck='2026-12-01'); real = M.close_day; px = lambda v: dict(x=v, price=v, basis='px')
z = dict(model=dict(reconciled_inputs=dict(horizon_multiples=[dict(metric='P/E', value=20.0, remark=dict(value=20.0, booked_value=20.0, struck='2026-12-01', x='px', date='2026-12-22', ref=dict(X=px(100.0), P=px(50.0)), now=dict(X=px(100.0), P=px(50.0))))], segments=[dict(name='s', multiple=8.0)])))
f = lambda *a: (lambda r: (r['horizon_multiples'][0]['value'], r['segments'][0]['multiple']))(S.multiples(z, 'X', *a)['model']['reconciled_inputs'])
with tempfile.NamedTemporaryFile('w', suffix='.json') as t: json.dump(dict(exit_k=.9, names=dict(X=[leg, follow])), t); t.flush(); M.SPEC = t.name; ok((f(1.0), f(.25), f(.25, True)) == ((20.0, 8.0), (10.0, 4.0), (5.0, 2.0)) and M.close_day is real, 'the re-mark itself runs: own part 20 x .25 ** .5 = 10, every stock 20 x .25 = 5, and a leg that follows moves with it')
d = dict(model=dict(reconciled_inputs=dict(adjustments=[dict(name='Stake A', value=60.0, mark=dict(close=10.0)), dict(name='Discount', value=-16.0)])))
rep, ch = S.SM.mark(d, 'H', dict(stakes=[dict(id='a', match='Stake A', ticker='A', shares_m=8.0, tax_rate=.25, cost=40.0, counted=10.0, in_overlay=True), dict(id='b', ticker=None)], overlay=dict(match='Discount', rate=.25, fixed_part=4.0)), '2026-12-22', lambda s, a: (a['mark']['close'] * .5, 't'))
ok([a['value'] for a in d['model']['reconciled_inputs']['adjustments']] == [30.0, -11.0] and ch, 'a listed stake at half its close: 8 x 5 = 40, its cost, so no gain to tax, less 10 counted elsewhere; the discount is a quarter of 4 + 40')
print(f'{n} tests passed')
