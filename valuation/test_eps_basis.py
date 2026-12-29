"""Every EPS call is scored against an actual on the basis it was filed on (2026-12-22). No network. python3 valuation/test_eps_basis.py"""
import datetime as dt, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ.update(PREPRINT_LOG=f'{T}/p.json', GUIDE_CALL_LOG=f'{T}/g.json')
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.join(H, 'scoring'), os.path.join(os.path.dirname(H), 'routines')]
import consensus_calls as cc, earnings_miss as em, eps_checks as ec, eps_path, preprint_log as pl, whisper as wh
n = 0
def ok(c, m=''):
    global n; assert c, m; n += 1
CO = {'AVGO', 'CRDO', 'SNOW', 'NEW'}; eps_path.company_scored = lambda s, B=None: s in CO; eps_path.basis = lambda s: dict(zacks_stopped='2026-12-21') if s in CO - {'NEW'} else {}
Z = lambda fq, d, e, c: dict(fiscal_quarter=fq, date_reported=d, eps=e, consensus=c, source='Nasdaq (Zacks)')
Y = lambda fq, d, e, c: dict(Z(fq, d, e, c), source=em.YSRC, s=0.1)

# past reports: Zacks' row wins over Yahoo's in either store order; a quarter only Yahoo has says it printed and no more
a, b = dict(history=[Z('Oct 2026', '2026-12-01', 0.86, 1.03)]), dict(history=[Y('Oct 2026', '2026-12-01', 1.36, 1.2), Y('Jan 2027', '2027-03-01', 1.5, 1.6)])
for st in ((a, b), (b, a)):
    r = em.past_reports(*st); ok([x['eps'] for x in r] == [0.86, None] and r[1]['consensus'] is None and r[1]['s'] is None, r)
ok(em.past_reports(None, {}) == [])

# consensus calls: the actual follows the call's own basis, not the name's setting now
def call(s, end, basis, slot='Q+1', **k): return dict(symbol=s, fy_end=end, slot=slot, eps_basis=basis, cons_basis=basis, **k)
S = dict(quarters={}, calls={'z': call('CRDO', '2026-10-31', 'zacks', actual_eps=1.36), 'c': call('CRDO', '2026-10-31', 'company'),
                             'late': call('CRDO', '2027-01-31', 'zacks'), 'y': call('DDD', '2026-10-31', 'zacks', actual_eps=9.0), 'open': call('DDD', '2027-01-31', 'zacks')})
cc.file_quarters(S, 'CRDO', em.past_reports(a, b), {'CRDO': {'2026-10-31': dict(eps=1.36, consensus=1.2, source='Yahoo'), '2027-01-31': dict(eps=1.5, consensus=1.6, source='Yahoo')}})
cc.file_quarters(S, 'DDD', em.past_reports(dict(history=[Y('Oct 2026', '2026-12-01', 5.0, 4.0)])), {})
cc.score_actuals(S); C = S['calls']
ok(C['z']['actual_eps'] == 0.86 and C['c']['actual_eps'] == 1.36, C)
ok('actual_eps' not in C['late'] and 'stopped' in C['late']['unscored'], 'a Zacks call of a company-scored name that prints after the stop')
ok('actual_eps' not in C['y'] and 'no actual on file' in C['y']['unscored'] and set(S['unscored']) == {'late', 'y'}, "Yahoo's figure never scores a Zacks call, an old one is taken off, and it is named")
ok('unscored' not in C['open'], 'a quarter that has not printed is not named')
S['quarters']['CRDO'].clear(); cc.file_quarters(S, 'CRDO', [Z('Oct 2026', '2026-12-01', 0.86, 1.03)], {}); cc.file_quarters(S, 'CRDO', em.past_reports(dict(history=[Y('Oct 2026', '2026-12-01', 1.36, 1.2)])), {})
ok(cc.score_actuals(S) is None and C['z']['actual_eps'] == 0.86, "a later night with only Yahoo's row keeps Zacks' figure")

# a consensus on another basis than the number leaves the call out; the company basis takes its own period's record
ok(cc.flagged(dict(eps_basis='company', cons_basis='zacks')) and not cc.flagged(dict(eps_basis='company', cons_basis='company')) and not cc.flagged({}) and cc.flagged(dict(basis_check='x')))
q, y = [dict(date='2027-01-31', eps_estimate_average=1.22)], [dict(date='2027-01-31', eps_estimate_average=4.6)]
ok(cc.match(call('S', '2027-01-31', 'zacks'), y, q) is q[0] and cc.match(call('S', '2027-01-31', 'zacks', 'FY1'), y, q) is y[0], 'a year and its last quarter end on one date')
row = lambda p, end, v: dict(period=p, endDate=end, earningsEstimate=dict(avg=dict(raw=v), numberOfAnalysts=dict(raw=19)))
ec.company_trend = lambda s: [row('0q', '2027-01-31', 1.61), row('0y', '2027-04-30', 6.31)]
fy, qr = cc.on_company('CRDO', [dict(date='2027-04-30', eps_estimate_average=4.59, revenue_estimate_average='25'), dict(date='2028-04-30', eps_estimate_average=7.7)], q)
ok([(x['eps_estimate_average'], x['revenue_estimate_average']) for x in fy] == [(6.31, '25')] and qr[0]['eps_estimate_average'] == 1.61, (fy, qr))
for s, b_ in (('KMX', 'gaap'), ('CRDO', 'zacks')): ok(wh.filed(s, 0.4, 100.0, '2026-12-16', basis=b_)['whisper_eps'] is None, 'no consensus on that basis, no whisper')
import nasdaq_est; asked = []; nasdaq_est.save = asked.append; cc.EST = T; cc.refresh_ahead(['CRDO'], '2026-12-22')
ok([x['date'] for x in cc.consensus('CRDO', '2026-12-22')[2]] == ['2027-01-31'] and not asked, "a company-scored name: Yahoo's own periods with no estimates file, and no Zacks request")
# Yahoo moves the estimates on before the dates: after a print its rows are not used until the dates have moved too
keep = em.jload; em.jload = lambda p, d=None: {'AVGO': dict(history=[Y('Oct 2026', '2026-12-09', 3.91, 3.83)]), 'CRDO': dict(history=[Y('Oct 2026', '2026-12-01', 1.36, 1.28)])} if 'calendar' in p else {}
rows = [row('0q', '2026-10-31', 3.83), row('+1q', '2027-01-31', 4.62), row('0y', '2026-10-31', 19.75), row('+1y', '2027-10-31', 30.81)]
ok(ec.labeled_right('AVGO', rows) == [] and len(ec.labeled_right('CRDO', [row('0q', '2027-01-31', 1.61), row('0y', '2027-04-30', 6.31)])) == 2)
ok([t['period'] for t in ec.labeled_right('AVGO', [rows[0], row('0y', '2027-10-31', 19.75)])] == ['0y'], 'quarters and years are judged apart'); em.jload = keep
# a name set back to Zacks: its company calls still get the company's actual, its new history is Zacks'
B = dict(quarters={}, calls={'c': call('DDD', '2026-10-31', 'company')}); h_ = [Z('Oct 2026', '2026-12-01', 0.9, 1.0)]
ok(cc.file_quarters(B, 'DDD', h_, {'DDD': {'2026-10-31': dict(eps=1.4, consensus=1.3)}}) is h_ and cc.score_actuals(B) is None and B['calls']['c']['actual_eps'] == 1.4)
cc.spot_of = lambda s: 100.0; wh.filed = lambda *k, **kw: dict(whisper_eps=round(kw['company_street'] + 0.05, 4))
c = call('CRDO', '2027-01-31', 'company', cons_at_call=1.22, whisper_at_call=1.2359, ours_eps=1.3987, cons_path={'2026-12-20': 1.3}); cc.rebase(c, dict(eps_estimate_average=1.609), '2026-12-11')
ok((c['cons_at_call'], c['cons_zacks_at_call'], c['whisper_at_call'], c['whisper_zacks_at_call'], c['cons_basis'], c['cons_path'], c['ours_eps']) == (1.609, 1.22, 1.659, 1.2359, 'company', {}, 1.3987), c)
ok([cc.held(dict(call(x, '2027-01-31', 'company'), cons_basis=b)) for x, b in (('AVGO', 'zacks'), ('AVGO', 'company'), ('CRDO', 'zacks'))] == [True, False, False], "Broadcom's calls made against Zacks stay there")

# a print out before its expected date: our last forward number goes on with its own basis, the consensus and whisper with it
import moved_print as mp
seen = []; keep = pl.forward_fallback, pl.whisper_row; pl.forward_fallback = lambda L, r: (0.7, '2026-12-14T23:00Z', 'x', 'zacks'); pl.whisper_row = lambda r, D: seen.append((r['ours_basis'], r['street_eps']))
row_ = dict(symbol='KMX', date='2026-12-17', fiscal_quarter='Nov 2026', snapshot_D='2026-12-15', session='2026-12-17', cutoff_utc='x', ours_eps=0.52, ours_basis='gaap', ours_utc='2099-01-01T00:00Z',
            street_eps=None, street_off_basis=dict(eps=0.4, source='Zacks', basis='zacks')); L_ = dict(rows={'KMX 2026-12-17': row_})
new = mp.move(L_, mp.PREPRINT, 'KMX 2026-12-17', '2026-12-16', 'after market close', 'early', '2026-12-17T00:00Z', True); m = L_['rows'][new]; pl.forward_fallback, pl.whisper_row = keep
ok((m['ours_eps'], m['ours_basis'], m['street_eps'], 'street_off_basis' in m) == (0.7, 'zacks', 0.4, False) and seen == [('zacks', 0.4)], m)

# pre-print log
now = dict(symbol='KMX', cutoff_utc='2099-01-01T00:00Z', street_eps=0.4)
for bad in (None, 'adjusted'):
    try: pl.file_row(dict(now), 0.52, '', 'hand', basis=bad); ok(False, 'a hand number with no stated basis was filed')
    except ValueError: ok(True)
whispers = []; pl.whisper_row = lambda r, D, det: whispers.append(r['ours_basis']); pl.calibrate_row = pl.real_row = lambda r: None
r = dict(now, snapshot_D='2026-12-16'); pl.file_row(r, 0.52, '', 'hand', basis='gaap'); ok(r['ours_basis'] == 'gaap' and whispers == ['gaap'], 'the whisper is worked out again on the basis filed')
ok(r['street_eps'] is None and r['street_off_basis']['eps'] == 0.4 and r['ours_check'] is False, "Zacks' consensus does not stay beside a GAAP number")
ec.street = lambda *k: [dict(source='Zacks via Nasdaq', mean=1.0), dict(source='Yahoo Finance earningsTrend (LSEG)', mean=1.9, n=5)]
def sr(b_, have): x = dict(symbol='DDD', fiscal_quarter='Oct 2026', street_eps=1.8, street_basis=have, ours_basis=b_); pl.street_row(x); return x['street_eps'], x['street_basis']
ok([sr('zacks', None), sr('company', 'company'), sr('zacks', 'company'), sr('company', None), sr(None, None)] == [(1.8, None), (1.8, 'company'), (None, None), (1.9, 'company'), (1.8, None)])
pl.gaap_quarter_eps = lambda s, qe: 0.58; wh.refresh_company = lambda *k: {'CRDO': {'2026-10-31': dict(eps=1.36)}, 'DDD': {'2026-10-31': dict(eps=1.4)}}
def act(s, basis, h, date='2026-12-17'):
    r = dict(symbol=s, date=date, fiscal_quarter='Oct 2026', ours_eps=1.0, **(dict(ours_basis=basis) if basis else {})); o = dict(warnings=[], failed=[]); return pl._fill_actual('k', r, h, o), r, o
h = [Z('Oct 2026', '2026-12-17', 0.76, 0.4)]
for s, basis, want in (('KMX', 'gaap', 0.58), ('KMX', 'zacks', 0.76), ('CRDO', 'zacks', 0.76), ('CRDO', 'company', 1.36), ('DDD', 'company', 1.4), ('DDD', None, 0.76), ('CRDO', None, 1.36)):
    got = act(s, basis, h); ok(got[0] and got[1]['actual_eps'] == want, (s, basis, got))
ok('zacks_consensus_at_print' not in act('CRDO', 'company', h)[1] and act('CRDO', 'zacks', h, '2026-12-23')[1].get('actual_eps') is None and 'stopped' in act('CRDO', 'zacks', h, '2026-12-23')[1]['not_scored'])
ok(act('NEW', 'zacks', h, '2027-01-15')[1]['actual_eps'] == 0.76 and not eps_path.zacks_stopped('NEW', '2027-01-15'), "a name moved later keeps Zacks' actual for its Zacks numbers")
def broken(s, B=None): raise OSError('unreadable')
eps_path.company_scored = broken; g = act('CRDO', 'zacks', h); ok(g[0] is False and 'actual_eps' not in g[1] and g[2]['failed'], 'an unreadable basis file writes nothing')
print(f'test_eps_basis: {n} checks passed')
