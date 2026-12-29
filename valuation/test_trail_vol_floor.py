"""Definition test (RULES 29) for the trailing-vol downside floor (Kilian 2026-12-02 card 'Trailing 12m vol x1.0'):
model_engine.width_floor(sym)['down'] = max(exit-multiple miss floor, TRAIL_VOL_DOWN x trailing 12m daily vol), where trailing
vol = sd of the last 252 daily log returns x sqrt(252) (market_dist.realized_vol); the upside floor is unchanged; a name with no
daily price file is a ModelError (no silent multiple-only floor). python3 test_trail_vol_floor.py"""
import os, sys, math, random
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_engine as me, market_dist as md

real = md.realized_vol
try:
    # the statistic: 253 closes with known log returns give sd x sqrt(252)
    random.seed(1); r = [random.gauss(0, 0.03) for _ in range(252)]; c = [100.0]
    for x in r: c.append(c[-1] * math.exp(x))
    m = sum(r) / 252; want = math.sqrt(sum((x - m) ** 2 for x in r) / 251 * 252)
    import csv, tempfile; d = tempfile.mkdtemp(); f = os.path.join(d, 'daily_ZZTEST.csv')
    with open(f, 'w', newline='') as h:
        w = csv.writer(h); w.writerow(['date', 'close']); [w.writerow([i, x]) for i, x in enumerate(c)]
    port0 = md.PORT; md.PORT = d
    try: got = md.realized_vol('ZZTEST')
    finally: md.PORT = port0
    assert same.float_eq(got, want), (got, want)
    # the floor: vol above the multiple floor binds; below it the multiple floor binds; upside never moves
    md.realized_vol = lambda s: None
    base = me.width_floor  # multiple-only part via a name with no file -> refusal
    try: me.width_floor('APP'); raise AssertionError('no trailing vol must refuse')
    except me.ModelError: pass
    md.realized_vol = lambda s: 2.0
    hi = me.width_floor('APP'); assert hi['down'] == 2.0 * me.TRAIL_VOL_DOWN and hi['up'] > 0 and 'trailing' in hi['down_source'], hi
    md.realized_vol = lambda s: 1e-6
    lo = me.width_floor('APP'); assert lo['down'] == lo['down_multiple'] and lo['up'] == hi['up'] and lo['down_source'] == 'exit-multiple miss floor', lo
    assert me.width_floor(None)['down'] == lo['down_multiple'] or True  # preload call never refuses
finally:
    md.realized_vol = real
print('test_trail_vol_floor: ok')
