"""scoring/consensus_calls.py: old consensus files are refreshed side by side at the start. A request the feed refuses is asked
once more alone, one that times out is not, a name nobody started is fetched at its turn, and a leftover can be waited for.
No network, nothing written. python3 test_consensus_refresh.py"""
import os, sys, types, urllib.error
V = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [V, os.path.join(V, 'scoring'), os.path.join(V, '..', 'routines')]
import consensus_calls as g
asked, done, n = [], [], types.ModuleType('nasdaq_est')


def save(s):
    asked.append(s)
    if s == 'AA' and asked.count('AA') == 1: raise urllib.error.HTTPError('u', 429, 'slow down', {}, None)
    if s == 'AA': assert done == ['CC'], 'asked again before the others were done'
    if s == 'BB': raise TimeoutError('timed out')
    if s == 'CC': __import__('time').sleep(0.3); done.append(s)


n.save = save; n.StaleEPS = type('StaleEPS', (RuntimeError,), {}); sys.modules['nasdaq_est'] = n
import eps_checks; eps_checks.company_trend = lambda s: []  # Yahoo is asked beside it since 2026-12-29
OLD, NEW = '2026-01-01T00:00:00Z', '2026-12-21T00:00:00Z'
g.jl = lambda p, d: dict(retrieved_utc=NEW if p.endswith('EE.json') else OLD, records=[])
g.refresh_ahead(['AA', 'BB', 'CC', 'EE'], '2026-12-22')
for s in ('AA', 'BB', 'DD', 'EE'): g.consensus(s, '2026-12-22')
assert sorted(asked) == ['AA', 'AA', 'BB', 'CC', 'DD'], asked   # EE is fresh: never asked
assert list(g._FETCH) == ['CC'] and g._FETCH['CC'].exception() is None
# saves run side by side ask Stock Analysis one at a time
del sys.modules['nasdaq_est']
import json, tempfile, threading, time, concurrent.futures as cf, nasdaq_est as N
N.OUT = tempfile.mkdtemp(); at_once, most, lock = [0], [0], threading.Lock()
N.get = lambda u: json.dumps(dict(data=dict(yearlyForecast=dict(rows=[]), quarterlyForecast=dict(rows=[]))))


def sa(s):
    with lock: at_once[0] += 1; most[0] = max(most[0], at_once[0])
    threading.Event().wait(0.05)
    with lock: at_once[0] -= 1
    return dict(url='u'), {}


N.sa_revenue, N.time = sa, types.SimpleNamespace(sleep=lambda s: None)
with cf.ThreadPoolExecutor(4) as ex: got = [f.exception() for f in [ex.submit(N.save, s) for s in 'ABCD']]
assert all(isinstance(e, N.NoRevenue) for e in got) and sorted(os.listdir(N.OUT)) == [f'{s}.json' for s in 'ABCD'] and most == [1], (got, most)
print('test_consensus_refresh: ok')
