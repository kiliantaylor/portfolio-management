"""A case's deltas.eps_pct reaches every leg that values an EPS (2026-12-03, AMZN gate: the quarter-EPS P/E leg dropped it, so the
downside/upside re-mark riding in eps_pct never moved the case), and a set whose eps_pct no leg reads is refused. python3 test_case_eps.py"""
import copy, os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import model_engine as me
n = 0
def ok(c, m):
    global n
    assert c, m; n += 1; print('ok ', m)
R = '2026-11-23'; mi = me.extract(me.load(f'{HERE}/runs/{R}/AMZN/supervisor.json'))
ok(bool(mi.get('quarters') or mi.get('driver_build')), 'AMZN live set is a quarterly driver set')
v0 = me.value(copy.deepcopy(mi), R, deltas={'eps_pct': 0.0}); v1 = me.value(copy.deepcopy(mi), R, deltas={'eps_pct': -0.10})
k = 'multiple: P/E (ntm)'
l0, l1 = v0['legs'][k], v1['legs'][k]
import datetime as dt
D = dt.date.fromisoformat; H = D(v0['horizon']); E = H + dt.timedelta(days=365)
eq = sum(q['eps'] * max(0, (min(D(q['end']), E) - max(D(q['start']), H)).days) / (D(q['end']) - D(q['start'])).days for q in v0['quarters'])
fin = (((v0.get('deep') or {}).get('financing') or {}).get('total') or {})
sh_pre = v0['shares_H'] - ((v0.get('buyback_reprice') or {}).get('extra_at_H') or 0) - fin.get('shares', 0)
fe = me._ir(mi['balance']) * (1 - v0['rows'][0]['tax']) * fin.get('net_debt', 0) + fin.get('annual_cost', 0)
term = l0['multiple'] * (eq * sh_pre - fe) / v0['shares_H']  # the EPS part of the leg (the rest is the per-share adjustments)
ok(same.float_eq(l1['value'], (l0['value'] - 0.10 * term)), f"quarter-EPS P/E leg scales its EPS term by 1 + eps_pct ({l0['value']:.4f} -> {l1['value']:.4f})")
ok(all(same.float_eq(v1['legs'][x]['value'], v0['legs'][x]['value']) for x in v0['legs'] if x != k), 'legs that value no EPS do not move')
r = me.run_set(copy.deepcopy(mi), R); dn = mi['scenarios'].get('downside') or mi['scenarios'].get('bear')
m0 = copy.deepcopy(mi)
for s in m0['scenarios'].values(): (s.get('deltas') or {}).pop('eps_pct', None)
r0 = me.run_set(m0, R)
ok(dn['deltas']['eps_pct'] < 0 and r['scenarios']['downside']['value'] < r0['scenarios']['downside']['value'] - 1, f"AMZN downside takes its eps_pct ({r0['scenarios']['downside']['value']:.2f} -> {r['scenarios']['downside']['value']:.2f})")
m2 = copy.deepcopy(mi)
for hm in m2['horizon_multiples']:
    if hm['metric'] == 'P/E': hm['metric'] = 'EV/EBIT'
try: me.value(m2, R, deltas={'eps_pct': -0.05}); ok(False, 'eps_pct with no EPS leg refused')
except me.ModelError as e: ok('eps_pct' in str(e), f'eps_pct with no leg reading it is refused: {e}')
ok(me.value(copy.deepcopy(m2), R, deltas={'eps_pct': 0.0}) is not None, 'a zero eps_pct on such a set is not refused')
print(f'{n} passed')
