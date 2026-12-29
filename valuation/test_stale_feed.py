"""A feed that fails keeps its last figures, says from when, and stays in the night's error list until the same work ran again
(2026-12-22: Nasdaq stopped answering on Dec 17; three nights ran on Dec 16 EPS and an --after-targets run erased the failure).
No network, no project data written. python3 test_stale_feed.py"""
import contextlib, io, json, os, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nasdaq_est as NE, multiple_remark as mr, yahoo_est as YE, market_fcf_feed as MF, nightly as N

# ---- nasdaq_est.save ----
NE.OUT = mr.EST = tempfile.mkdtemp(); mr.PF.SA = tempfile.mkdtemp(); YE.OUT = tempfile.mkdtemp(); NE.time = types.SimpleNamespace(sleep=lambda s: None)
UP = json.dumps(dict(data=dict(yearlyForecast=dict(rows=[dict(fiscalEnd='Dec 2027', consensusEPSForecast=5.0, highEPSForecast=6, lowEPSForecast=4, noOfEstimates=9, up=1, down=0)]))))


def rev(v):
    return lambda s: (dict(url='u', currency='USD', last_updated='x'), {('fiscal year', '2027-12-31'): dict(mean=v, n=3, label='FY'), ('fiscal year', '2028-12-31'): dict(mean=v * 2, n=3, label='FY')})


def down(u): raise TimeoutError('no answer')


def boom(s): raise ValueError('page gone')


def fails(f, kind):
    with contextlib.redirect_stdout(io.StringIO()):
        try: f()
        except kind as e: return str(e)
    raise AssertionError(f'no {kind.__name__}')


path = os.path.join(NE.OUT, 'AAA.json')
def load(): return json.load(open(path))


NE.get, NE.sa_revenue = lambda u: UP, rev(100.0)
with contextlib.redirect_stdout(io.StringIO()): NE.save('AAA')
d = load(); assert d['revenue_retrieved_utc'] == d['retrieved_utc'] and 'eps_error' not in d
d['retrieved_utc'] = d['revenue_retrieved_utc'] = '2026-12-16T23:00:00Z'; json.dump(d, open(path, 'w'))
NE.get, NE.sa_revenue = down, rev(110.0)
for _ in range(2):  # twice: a second night down keeps the same EPS date and source text
    assert '2026-12-16' in fails(lambda: NE.save('AAA'), NE.StaleEPS)
    n = load(); r = {x['date']: x for x in n['records']}
    assert n['retrieved_utc'] == '2026-12-16T23:00:00Z' < n['revenue_retrieved_utc'] and n['source'].count('Zacks') == 1 == n['source'].count('S&P'), n
    assert r['2027-12-31']['eps_estimate_average'] == '5.0' and r['2027-12-31']['revenue_estimate_average'] == '110.0' and len(r) == 2 and r['2028-12-31']['sales_only'], r
was = open(path).read()
NE.sa_revenue = boom; fails(lambda: NE.save('AAA'), NE.StaleEPS); assert open(path).read() == was       # both down: untouched
fails(lambda: NE.save('BBB'), TimeoutError); assert not os.path.exists(os.path.join(NE.OUT, 'BBB.json'))   # no earlier snapshot

# ---- the date follows the figure divided by ----
D = '2026-12-21'
def eps_read(t, day): json.dump(dict(currency='USD', readings={'2026-11-28': {}, day: {}}), open(YE.path(t), 'w'))


eps_read('AAA', '2026-12-16'); eps_read('NEW', D); eps_read('PXO', '2026-12-01')
assert mr.consensus_date('AAA', 'pe@2027-01-01') == '2026-12-16' and mr.consensus_date('AAA', 'ps') > D and mr.consensus_date('AAA', 'ev') is None is mr.consensus_date('NONE', 'pe')
json.dump(dict(retrieved_utc='2026-12-15T01:00:00Z'), open(os.path.join(mr.PF.SA, 'AAA.json'), 'w'))
assert mr.consensus_date('AAA', 'evfcf') == '2026-12-15' and mr.consensus_date('9999.T', 'evfcf') is None
json.dump(dict(retrieved_utc='2026-12-16T23:00:00Z'), open(os.path.join(mr.EST, 'OLDFORM.json'), 'w')); assert mr.consensus_date('OLDFORM', 'ps') == '2026-12-16'
mr.signed_targets = lambda D: {}
mr.X = lambda t, D_, kind, *a, **k: dict(x=10.0, price=10.0, basis='px' if t == 'PXO' else kind)


def legs(*ls):
    mi = {'horizon_multiples': [{'metric': x['metric'], 'value': 10.0} for x in ls]}
    return mr.remark_set('ZZ', D, list(ls), mi), mi


def pe(*p): return dict(metric='P/E', mode='peers', x='pe', peers=list(p), struck='2026-12-01')


rep, mi = legs(pe('AAA', 'NEW'), dict(metric='EV/FCF', mode='follow', follow='P/E#0', struck='2026-12-01'))
assert [x.get('consensus_from') for x in rep.values()] == ['2026-12-16'] * 2, rep                              # a following leg carries it
assert all(h['remark']['consensus_from'] == '2026-12-16' for h in mi['horizon_multiples']), mi
assert 'consensus_from' not in legs(pe('NEW'))[0]['P/E#0'] and 'consensus_from' not in legs(pe('NEW', 'PXO'))[0]['P/E#0']  # fresh, or on price
msg = mr.consensus_problem({'ZZ': dict(legs=rep)}, dict(failed=['AAA', 'B'], fcf_consensus_failed=['C']))
assert msg == 'ANALYST CONSENSUS IS OLD, from 2026-12-16, in the legs of ZZ; 3 consensus refreshes failed', msg
assert mr.consensus_problem({'ZZ': dict(legs=legs(pe('NEW'))[0])}, dict(failed=[], fcf_consensus_failed=[])) is None


# ---- market median: pages carried are stated; the date is set only for an earlier night or when every page is old ----
def med(cov, day=D):
    s = {'2026-12-01': dict(median_yield=0.05, n_valid=5), day: dict(median_yield=0.05, n_valid=5, coverage=cov)}
    MF._json = lambda p, dflt: dict(series=s)
    return mr.market_ratio('2026-12-01', D)[0]


a = med(dict(carried_consensus_pages=1, carried_oldest='2026-12-18')); assert 'consensus_from' not in a and '1 of 5' in a['flags'][0] and '2026-12-18' in a['flags'][0], a
assert mr.carried_notes({'ZZ': dict(legs=dict(x=dict(flags=a['flags'])))}) == a['flags']
assert med(dict(carried_consensus_pages=5, carried_oldest='2026-12-18'))['consensus_from'] == '2026-12-18'
assert med({}, '2026-12-18')['consensus_from'] == '2026-12-18' and med(dict(carried_consensus_pages=0))['flags'] == []

# ---- nightly.py: a failure stays until the same work ran again on the same names ----
U = {'NVDA', 'AVGO', 'T'}
def err(step, cmd, text='boom'): return dict(step=step, cmd=cmd, error=text)
def left(before, *cmds): return [e['error'] for e in N.kept_errors(types.SimpleNamespace(cmds=list(cmds)), before, U)]
def ran(step, words): return step, words.split()


rm = err('2h3', 'python3 remark D')
k = left([rm], ran('3', 'python3 joint D AVGO')); assert k == [N.EARLIER + 'boom']
assert left([dict(rm, error=k[0])]) == k                                                                       # the prefix is added once
assert left([rm], ran('2h3', 'python3 remark D')) == []
nv = err('3', 'python3 joint D NVDA')
assert left([nv], ran('3', 'python3 joint D AVGO')) and not left([nv], ran('3', 'python3 joint D AVGO NVDA'))
al = err('3b0d', 'python3 sens run'); assert left([al], ran('3b0d', 'python3 sens run AVGO')) and not left([al], ran('3b0d', 'python3 sens run'))
mt = err('3', 'momentum tilt NVDA'); assert left([mt], ran('3', 'momentum tilt AVGO')) and not left([mt], ran('3', 'momentum tilt NVDA'))
assert left([mt], ran('3', 'python3 joint D NVDA'))                                                            # another check of the same step
assert left([err('3 one target', 'python3 one_target check D')])
# the file gets the settled list after the fold; a run that died before writing it leaves the file alone
N.HERE = tempfile.mkdtemp(); os.makedirs(os.path.join(N.HERE, 'runs', D)); sf = os.path.join(N.HERE, 'runs', D, 'nightly_summary.json')
sys.modules['active_names'] = types.SimpleNamespace(universe=lambda D: list(U))
fold = err('shared-log fold', 'shared_log.compact_all()')
run = N.Run(D, False); run.before = [rm, fold]; run.cmds.append(('shared-log fold', ['shared_log.compact_all()']))
json.dump(dict(errors=[]), open(sf, 'w')); N.final_errors(run, {}, False); assert json.load(open(sf)) == dict(errors=[])
N.final_errors(run, dict(runtime_s=1), False); assert [e['step'] for e in json.load(open(sf))['errors']] == ['2h3']
run.errors.append(fold); N.final_errors(run, dict(runtime_s=1), False)
assert [e['step'] for e in json.load(open(sf))['errors']] == ['shared-log fold', '2h3']
print('test_stale_feed: ok')
