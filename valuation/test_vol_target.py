"""Tests for vol_target.py (book vol target, Kilian 2026-11-24). python3 test_vol_target.py"""
import json, math, os, tempfile
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
import vol_target as V

def run():
    tmp = tempfile.mkdtemp(); V.STATE = os.path.join(tmp, 'vt.json')
    cfg = {'vol_target': {'mode': 'live', 'target': 0.20, 'window': 21, 'step': 0.10}}
    r = V.decide('2026-01-02', 0.40, 21, cfg); assert same.float_eq(r['x'], 0.5) and r['moved']            # 20 / 40 = 0.50, from 1.0
    r = V.decide('2026-01-05', 0.36, 21, cfg); assert same.float_eq(r['x'], 0.5) and not r['moved']        # 0.556: less than 0.10 away
    r = V.decide('2026-01-06', 0.30, 21, cfg); assert same.same_rounded(r['x'], '0.6667') and r['moved']         # 0.667: moves
    r = V.decide('2026-01-06', 0.30, 21, cfg); assert len(V.load()['history']) == 3                       # same date replaces its row
    r = V.decide('2026-01-07', 0.10, 21, cfg); assert r['x'] == 1.0                                       # never above 1
    assert V.current_x('2026-01-08', cfg) == 1.0 and same.float_eq(V.current_x('2026-01-07', {'vol_target': {'mode': 'shadow'}}), 1.0)
    # shadow rows never count as the x a live book was sized at
    V.STATE = os.path.join(tmp, 'vt2.json'); sh = {'vol_target': dict(cfg['vol_target'], mode='shadow')}
    V.decide('2026-01-02', 0.40, 21, sh); assert V.prev_x('2026-01-05', 'live') == (1.0, None) and V.prev_x('2026-01-05')[0] == 0.5
    # realized vol: alternating +1% / -1% days at weight 1 -> sd 1% a day
    c = {'A': {}}; p = 100.0
    for i in range(30): c['A'][f'2026-02-{i + 1:02d}'] = p; p *= 1.01 if i % 2 == 0 else 1 / 1.01
    v, n = V.realized_vol({'A': 1.0}, c, '2026-02-30', 21); _px = [c['A'][d] for d in sorted(c['A'])][-22:]; import statistics as _st
    assert n == 21 and same.float_eq(v, _st.pstdev([b / a - 1 for a, b in zip(_px, _px[1:])]) * math.sqrt(252)), v  # population sd of the same returns
    v2, _ = V.realized_vol({'A': 0.5}, c, '2026-02-30', 21); assert same.float_eq(v2, v / 2)                # scales with weight
    # 2026-11-30 'Cut by risk': calm name untouched, volatile name cut, book at the target
    c = {'A': {}, 'B': {}}; pa = pb = 100.0
    for i in range(30):
        d = f'2026-03-{i + 1:02d}'; c['A'][d] = pa; c['B'][d] = pb
        pa *= 1.002 if i % 2 == 0 else 1 / 1.002; pb *= 1.05 if i % 3 == 0 else 1 / 1.024
    w = {'A': 0.5, 'B': 0.5}; sc, cc, sig = V.risk_scales(w, c, '2026-03-30', 21, 0.20)
    assert sc['A'] == 1.0 and sc['B'] < 1.0 and same.float_eq(sc['B'], cc / sig['B'])
    v, _ = V.realized_vol({k: w[k] * sc[k] for k in w}, c, '2026-03-30', 21); assert same.float_eq(v, 0.20), v
    sc2, cc2, _ = V.risk_scales({'A': 0.5}, c, '2026-03-30', 21, 0.20); assert sc2 == {'A': 1.0} and cc2 is None  # under target
    row = dict(date='2026-03-30', x=0.6, scales=sc, c=cc, window=21)
    assert V.name_scale('A', row) == 1.0 and V.name_scale('Z', dict(row, c=None)) == 0.6 and V.name_scale('A', dict(row, x=1.0)) == 1.0
    assert same.float_eq(V.name_scale('NEW', row, c['B'], '2026-03-30'), min(1, cc / sig['B']))          # new name: c / its own vol
    # 2026-12-09 step-down trim-back (mirror of the buy-back): owed only from the last step's row when it was a step down
    V.STATE = os.path.join(tmp, 'vt3.json'); up = dict(cfg['vol_target'], invest_cap=0.9)
    V.decide('2026-04-01', 0.13, 21, {'vol_target': up}, extra=dict(base_invested=0.5)); V.set_buyback('2026-04-01', {'A': 20})
    assert V.trimback_owed('2026-04-02') == ({}, None) and V.buyback_owed('2026-04-02')[0] == {'A': 20}
    V.decide('2026-04-02', 0.175, 21, {'vol_target': up}, extra=dict(base_invested=0.5)); V.set_trimback('2026-04-02', {'A': 15})
    assert V.trimback_owed('2026-04-03') == ({'A': 15}, '2026-04-02') and V.buyback_owed('2026-04-03') == ({}, None)
    print('test_vol_target ok')

if __name__ == '__main__': run()
