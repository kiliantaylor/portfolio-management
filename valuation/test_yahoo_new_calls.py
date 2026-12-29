"""New forecasts of a name with 'new_forecasts': 'yahoo' are filed, compared and scored on Yahoo; forecasts saved on Zacks stay there, and the model
checks and buy holds don't change (Kilian card 2026-12-29 'Yahoo for all 14'). No network, nothing written. python3 test_yahoo_new_calls.py"""
import os, sys
V = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [V, os.path.join(V, 'scoring'), os.path.join(V, '..', 'routines')]
import eps_path as ep, eps_checks as ec, preprint_log as pl, consensus_calls as cc, whisper as wh
n = 0


def ok(x, what=''):
    global n; assert x, what; n += 1


B = {'YYY': dict(new_forecasts='yahoo', company=dict(add=['sbc'], note='n')), 'CCC': dict(score='company', zacks_stopped='2026-12-21'), 'ZZZ': {}}
ep.basis = lambda s: B.get(s)
ok([ep.yahoo_scored(s) for s in ('YYY', 'CCC', 'ZZZ', 'none')] == [True, True, False, False])
ok(not ep.company_scored('YYY'), 'the model checks and buy holds stay as they were')
ok(ep.zacks_stop('YYY') is None, 'its calls saved on Zacks are still scored on Zacks')
ok(ep.yahoo_eps('YYY', dict(eps=1.0, sbc=100.0, tax=0.2, shares=1000.0, label='Q'), [])[0] == 1.08)
ok([pl.filed_basis(s) for s in ('YYY', 'CCC', 'ZZZ')] == ['company', 'company', 'zacks'])
# the Street: Yahoo's, with the last Zacks figure beside it
Z, Y = dict(source='Zacks via Nasdaq.com earnings forecast', mean=0.67), dict(source='Yahoo Finance earningsTrend (LSEG)', mean=0.6763)
fail = []; S = [Z, Y]; ec.street = lambda *a: S; ec.street_failed = lambda *a: fail; pl.saved_zacks = lambda *a: (0.67, '2026-12-16')
nr = dict(text='consensus EPS forecast for the quarter is $0.67')
st = pl.street_for('YYY', nr, 'Dec 2026'); ok((st[0], st[2]) == (0.6763, dict(street_basis='company', street_zacks_saved=dict(eps=0.67, as_of='2026-12-16'))), st)
ok('street_zacks_saved' not in pl.street_for('CCC', nr, 'Dec 2026')[2])
S = [Z]; ok(pl.street_for('YYY', nr, 'Dec 2026', last=dict(eps=0.6, source='Yahoo', read_utc='2026-12-28T00:00Z'))[0] is None, "Zacks's figure never stands in")
fail = ['Yahoo']; ok(pl.street_for('YYY', nr, 'Dec 2026', last=dict(eps=0.6, source='Yahoo', read_utc='2026-12-28T00:00Z'))[0] == 0.6)
# our number: only what is filed is on Yahoo's measure
pl.our_quarter = lambda *a: (0.25, 'note', D)
D = dict(yahoo_eps=0.36, yahoo_how='h'); ok(pl.to_file('YYY', {}, [])[0] == 0.36 and pl.to_file('ZZZ', {}, [])[0] == 0.25 and pl.to_file('CCC', {}, [])[0] == 0.25)
D = {}; ok(pl.to_file('YYY', {}, [])[0] is None, 'no number rather than one on the other measure')
D = dict(frozen=True); ok(pl.to_file('YYY', {}, [])[0] == 0.25)
# saved calls
ok([cc.both(s) for s in ('YYY', 'CCC', 'ZZZ')] == [True, False, False])
S = dict(calls={}, quarters={}); row = [dict(fiscal_quarter='Dec 2026', date_reported='2027-01-21', eps=0.7, consensus=0.67, source='Nasdaq.com x')]
h = cc.file_quarters(S, 'YYY', row, {'YYY': {'2026-12-31': dict(eps=0.71, consensus=0.68, source='Yahoo')}})
ok(h[0]['eps'] == 0.71 and S['quarters']['YYY']['2026-12-31']['eps'] == 0.7, 'both reported figures are kept')
mk = lambda b: dict(symbol='YYY', slot='Q+1', fy_end='2026-12-31', eps_basis=b, cons_basis=b, cons_at_call=0.67, ours_eps=0.68)
S['calls'] = {'a': mk('zacks'), 'a|yahoo': mk('company')}; cc.score_actuals(S)
ok([S['calls'][k]['actual_eps'] for k in ('a', 'a|yahoo')] == [0.7, 0.71], 'each on its own source')
# a one-off only Yahoo's figure holds
wh.month_end_close = lambda *a: 100.0; wh.company_rows = lambda *a: {'x': dict(eps=3.83, consensus=5.42, date_reported='2026-10-21')}
H = {'YYY': {'x': dict(eps=7.4, consensus=6.52, date_reported='2026-10-21')}}; E = {'_yahoo': {'YYY': {'2026-10-21': 'charge'}}}
ok(wh.reports('YYY', H, E, {}, {'YYY'})[0]['unusable'] and not wh.reports('YYY', H, E, {}, set())[0]['unusable'])
print(f'test_yahoo_new_calls: {n} checks passed')
