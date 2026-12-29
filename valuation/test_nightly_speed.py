"""The speed work of 2026-12-25: a copy that equals deepcopy, a curve built once a day, one table without a new Python, and steps run
side by side whose log keeps the given order."""
import copy, datetime as dt, importlib.util, math, os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import fastcopy, nightly


def mod(rel):
    s = importlib.util.spec_from_file_location('m_' + os.path.basename(rel)[:-3], os.path.join(HERE, rel)); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


x = dict(a=[1, 2.5, None, True, 'é'], b={'c': (1, 2)}); x['again'] = x['a']; y = fastcopy.dup(x)
assert y == x and y['a'] is not x['a'] and y['again'] is y['a']; y['a'].append(1); assert len(x['a']) == 5  # source: the five entries above
f = lambda: 0
assert fastcopy.dup(dict(f=f))['f'] is copy.deepcopy(f)

c = mod('driver_models/CRDO/nonop_1123/curve.py'); n = []; real = c._curve; c._curve = lambda cd: n.append(cd) or real(cd); cd = c.latest()
v = [c.fwd(cd + dt.timedelta(k), None, cd) for k in range(0, 900, 90)]; assert len(n) == 1 and len(set(v)) > 1, n  # source: ten dates over two and a half years
DF = real(cd)


def every(DF, t):  # the reading as it was, over every node
    ks = sorted(DF); z = {k: -math.log(DF[k]) / k for k in ks}
    if t <= ks[0]: return math.exp(-z[ks[0]] * t)
    for a, b in zip(ks, ks[1:]):
        if t <= b: return math.exp(-(z[a] + (z[b] - z[a]) * (t - a) / (b - a)) * t)
    return math.exp(-z[ks[-1]] * t)


T = [k / 7 for k in range(80)] + list(DF); assert [c._df(DF, t) for t in T] == [every(DF, t) for t in T]  # source: from today past the curve's last node, and each node

m = mod('driver_models/VST/update_1209/moratorium.py'); a = m.ercot_paths(); a['w'].clear(); assert len(m.ercot_paths()['w']) == 12  # source: ercot_paths.py, 12 quarters

r = nightly.Run('2026-12-24', False); log = []; r.log = log.append; py = lambda s, t: ('t ' + s, [sys.executable, '-c', f'import time; time.sleep({t}); print("{s}")'])
t0 = time.time(); got = r.lanes([py('a', .6), py('b', .1)], [py('c', .6)]); took = time.time() - t0  # source: made-up waits of this test
assert [s['step'] for s in r.steps] == ['t a', 't b', 't c'] and got['t c'] == (True, 'c\n') and took < 1.25, (r.steps, took)  # source: 1.3 s of waits one after the other
print('test_nightly_speed ok')
