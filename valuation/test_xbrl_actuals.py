"""Offline tests of xbrl_actuals.py check (2026-12-25): the live set is compared, a zero base prints, and reported quarters, net debt
and share counts are compared with the newest filing.
python3 valuation/test_xbrl_actuals.py"""
import contextlib, io, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import model_engine as me, xbrl_actuals as X

def filing(form, period, filed): return dict(form=form, period=period, filed=filed, accn=f'{form}-{period}', url=f'https://sec/{period}')
def book(filings, m=None):
    """A Book of [(filing, [(concept, start, end, value in $M, member)])], oldest first."""
    fl = [f for f, _ in filings]; rows = {f['accn']: [('us-gaap:' + c if ':' not in c else c, s, e, (('us-gaap:Ax', mem),) if mem else (), v * 1e6, u) for c, s, e, v, mem, u in r] for f, r in filings}
    X.filings = lambda sym: list(reversed(fl)); X.facts = lambda f: rows[f['accn']]; X._map = lambda sym: m or {}
    return X.Book('X')
q = lambda c, s, e, v, mem=None, u='': (c, s, e, v, mem, u)
Q1, Q2, Q3 = ('2026-01-01', '2026-03-31'), ('2026-04-01', '2026-06-30'), ('2026-07-01', '2026-09-30')
F1, F2, F3 = filing('10-Q', Q1[1], '2026-04-30'), filing('10-Q', Q2[1], '2026-07-30'), filing('10-Q', Q3[1], '2026-10-30')
def model(rev, na=3, nd=None, sh=None, as_of=Q3[1], **reported):
    ends = [Q1[1], Q2[1], Q3[1], '2026-12-31']; labels = [f'Q{i} FY2026' for i in (1, 2, 3, 4)]
    return dict(base=dict(fy_end='2025-12-31'), drivers=[dict(id='rev', base=0, years=[1], quarters=rev)], quarters=dict(labels=labels, ends=ends, actual=na),
                driver_build=dict(quarters=dict(reported={labels[i]: {k: v[i] for k, v in reported.items()} for i in range(na)})),
                balance=dict(as_of=as_of, net_debt=nd), shares=dict(diluted_now=sh, as_of=as_of))
off = lambda r: [(x['input'], x['when'], x['set'], x['filed']) for x in r['off']]

# the live set is the one the published run names; a newer round and a run after the published one are not live
with tempfile.TemporaryDirectory() as t:
    def put(path, o): os.makedirs(os.path.dirname(f'{t}/{path}'), exist_ok=True); json.dump(o, open(f'{t}/{path}', 'w'))
    put('data/hourly_publish_state.json', dict(run_date='2026-12-20'))
    for d in ('2026-11-24', '2026-12-08'): put(f'runs/{d}/X/supervisor.json', dict(d=d))
    put('runs/2026-12-20/Y/result.json', {}); put('runs/2026-12-19/X/result.json', dict(research_leg=dict(set_file='runs/2026-11-24/X/supervisor.json')))
    put('runs/2026-12-21/X/result.json', dict(research_leg=dict(set_file='runs/2026-12-08/X/supervisor.json')))
    put('runs/2026-12-08/N/supervisor.json', dict(d='new'))
    keep = X.HERE, me.load, me.extract; X.HERE = t; me.load = lambda p: json.load(open(p)); me.extract = lambda d: dict(d, drivers=[1], driver_build={1: 1})
    assert X.live_set('X')[1]['d'] == '2026-11-24', X.live_set('X')
    assert X.live_set('N')[1]['d'] == 'new' and X.live_path('N') is None  # no published target: its newest round
    X.HERE, me.load, me.extract = keep

# NVDA Dec 9: two quarters equal a filed line, the third still holds the estimate
rev = lambda v, p, mem='A': q('Revenues', *p, v, mem)
fs = [(F1, [rev(100, Q1)]), (F2, [rev(120, Q2)]), (F3, [rev(131, Q3), q('Cash', None, Q3[1], 40), q('Debt', None, Q3[1], 90), q('WeightedAverageNumberOfDilutedSharesOutstanding', *Q3, 50, None, 'shares')])]
nd = dict(_net_debt=dict(expr="i('Debt') - i('Cash')", scale=1e6)); b = book(fs, nd)
r = X.reported('X', b, model([100, 120, 130, 140], nd=50, sh=50)); assert off(r) == [('driver:rev', 'Q3 FY2026', 130, 131)] and r['same'] == 4 and not r['notes'], r
assert 'https://sec/2026-09-30' == r['off'][0]['url'] and '10-Q filed 2026-10-30' in X.reported_text(r)
# a filed quarter the set still forecasts, an old balance date, a wrong net debt, a share count from an earlier filing
r = X.reported('X', b, model([100, 120, 130, 140], na=2, nd=51, sh=50, as_of=Q2[1])); assert ('net_debt', '2026-09-30', 51, 50) in off(r) and ('driver:rev', 'Q3 FY2026', 130, 131) in off(r)
assert any('is a forecast in the set and is filed' in n for n in r['notes']) and any('net debt is dated 2026-06-30' in n for n in r['notes']), r['notes']
b2 = book([(F2, [q('WeightedAverageNumberOfDilutedSharesOutstanding', *Q2, 48, None, 'shares')])] + fs[2:], nd)
assert [x[:3] for x in off(X.reported('X', b2, model([1, 2, 3, 4], nd=50, sh=48)))] == [('shares', '2026-09-30', 48)]
r = X.reported('X', b2, model([1, 2, 3, 4], nd=50, sh=47)); assert not r['off'] and 'no filed count' in r['notes'][0] and r['unmatched'] == ['driver:rev'], r
# one equal quarter can be chance: not matched
assert X.reported('X', b, model([100, 7, 8, 9], nd=50, sh=50))['unmatched'] == ['driver:rev']

# year-to-date lines, company rounding, and a first quarter recast by the next filing
H1, M9 = ('2026-01-01', '2026-06-30'), ('2026-01-01', '2026-09-30')
b = book([(F1, [q('Capex', *Q1, 10)]), (F2, [q('Capex', *H1, 25)]), (F3, [q('Capex', *M9, 44)])])
assert off(X.reported('X', b, model([10, 15, 20, 5]))) == [], '44 less 25 is 19, and rounded totals allow 20'
assert off(X.reported('X', b, model([10, 15, 21, 5]))) == [('driver:rev', 'Q3 FY2026', 21, 19)]
assert X.reported('X', b, model([10.4, 15.4, 19.4, 5]))['unmatched'] == ['driver:rev'], 'a figure written finer than the filing is no filed figure'
b = book([(F1, [rev(100, Q1)]), (F2, [rev(120, Q2), rev(210, H1)]), (F3, [rev(131, Q3)])])
assert off(X.reported('X', b, model([90, 120, 131, 5]))) == [] and off(X.reported('X', b, model([100, 120, 131, 5]))) == [('driver:rev', 'Q1 FY2026', 100, 90)]

# a year less nine months uses the nine months as they stood when the year was filed (ABT electrophysiology 2025)
Y, K, F4 = ('2026-01-01', '2026-12-31'), filing('10-K', '2026-12-31', '2027-02-20'), filing('10-Q', '2027-09-30', '2027-10-30')
b = book([(F3, [rev(300, M9)]), (K, [rev(400, Y)]), (F4, [rev(320, M9)])])
assert X.evaluate(b, "f('Revenues', 'us-gaap:Ax=A')", '2026-10-01', '2026-12-31', 1e6)[0] == 100

# a mapped driver built from two lines is compared by its map; a base of zero prints
m = dict(rev=dict(expr="f('Revenues', 'us-gaap:Ax=A') - f('Revenues', 'us-gaap:Ax=B')", scale=1e6))
b = book([(f, [rev(v, p), rev(w, p, 'B'), rev(999 + v, p, None)]) for f, p, v, w in ((F1, Q1, 100, 5), (F2, Q2, 120, 6), (F3, Q3, 131, 7))], m)
assert off(X.reported('X', b, model([95, 114, 120, 5]))) == [('driver:rev', 'Q3 FY2026', 120, 124)]
b = book([(filing('10-K', '2025-12-31', '2026-02-20'), [rev(3, ('2025-01-01', '2025-12-31')), rev(9, ('2025-01-01', '2025-12-31'), None)])], dict(rev=dict(expr="f('Revenues', 'us-gaap:Ax=A')", scale=1e6)))
X.live_set = lambda s: (HERE + '/x', model([1, 2, 3, 4])); out = io.StringIO()
with contextlib.redirect_stdout(out): res = X.check('X', b)
assert res['rev']['gap'] is None and 'base is zero' in out.getvalue(), out.getvalue()
print('test_xbrl_actuals: ok')
