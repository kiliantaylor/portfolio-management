"""ONE EPS (Kilian 2026-11-30): the P/E leg of a quarterly set is the multiple x the next-12-month sum of the engine's quarter EPS,
one_eps.problems() catches every typed EPS / FCF per share, and a stated EPS can't come back silently. python3 test_one_eps.py"""
import copy, datetime as dt, os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'routines')]
import model_engine as me, one_eps
n = 0
def ok(c, m):
    global n
    assert c, m; n += 1; print('ok ', m)
mi = me.extract(me.load(f'{HERE}/runs/2026-11-20/BKNG/supervisor.json')); R = '2026-11-20'
v = me.value(copy.deepcopy(mi), R); D = dt.date.fromisoformat; H = D(v['horizon']); E = H + dt.timedelta(days=365)
eq = sum(q['eps'] * max(0, (min(D(q['end']), E) - max(D(q['start']), H)).days) / (D(q['end']) - D(q['start'])).days for q in v['quarters'])
l = v['legs']['multiple: P/E (ntm)']; adj = sum(a.get('value', 0) * a.get('probability', 1) for a in mi.get('adjustments', []))
sh_pre = v['shares_H'] - ((v.get('buyback_reprice') or {}).get('extra_at_H') or 0) - (((v.get('deep') or {}).get('financing') or {}).get('total') or {}).get('shares', 0)
fin = (((v.get('deep') or {}).get('financing') or {}).get('total') or {})
fe = mi['balance'].get('interest_rate', 0.05) * (1 - v['rows'][0]['tax']) * fin.get('net_debt', 0) + fin.get('annual_cost', 0)
want = l['multiple'] * (eq * sh_pre - fe) / v['shares_H'] + adj / v['shares_H']
ok(same.float_eq(l['value'] / want, 1), f"BKNG P/E leg = multiple x quarter EPS sum, same floats ({l['value']:.6f} vs {want:.6f})")
ok(all('shares' in q for q in v['quarters']), 'every quarter row carries its share count')
ok(one_eps.problems(mi) == [], 'BKNG live set has no second EPS')
m2 = copy.deepcopy(mi); m2['horizon_multiples'][0]['eps'] = 13.0
ok(any('states eps' in p for p in one_eps.problems(m2)), 'a stated P/E EPS is caught')
m3 = copy.deepcopy(mi); m3.setdefault('driver_build', {}).setdefault('ntm', {})['horizon_multiples[metric=FCF yield].fcf_per_share'] = dict(years=['1', '1', '1', '1'])
ok(any('driver_build.ntm' in p for p in one_eps.problems(m3)), 'a driver_build.ntm FCF-per-share term is caught')
ok(all(not isinstance(x, float) or x != round(x, 4) or x == 0 for q in v['quarters'] if not q['actual'] for x in [q['eps']]), 'forecast quarter EPS leaves the engine unrounded')
print(f'{n} passed')
