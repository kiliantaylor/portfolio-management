"""Revenue consensus feed (2026-12-07): nasdaq_est.py takes revenue from S&P Global via Stock Analysis and fails loudly when
a snapshot has none; peers.py and multiple_remark.py shout about a missing revenue field instead of going price-only in
silence. No network: every fetch is stubbed. python3 test_nasdaq_est.py"""
import copy, json, os, sys, tempfile
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nasdaq_est as NE, peer_fcf_feed as PF, peers, multiple_remark as mr

# 1. Stock Analysis page: annual years + the quarterly table (estimate quarters carry an analyst count; "[PRO]" dropped)
H = ('stats:{annual:{revenueNext:{last:100,this:150,growth:50},revenueThis:{last:80,this:100,growth:25}},quarterly:{}},'
     'table:{annual:{dates:["2025-01-31","2026-01-31","2027-01-31","2028-01-31"],revenue:[60,80,100,"[PRO]"],analysts:[null,null,40,"[PRO]"]},'
     'quarterly:{dates:["2026-07-31","2026-10-31","2027-01-31","2027-04-30","2027-07-31"],revenue:[20,22,25,27,"[PRO]"],'
     'analysts:[null,null,36,33,"[PRO]"]}} Financial currency is USD. lastUpdated:1796403481423,')
sa = PF.parse_sa(H)
assert [(y['end'], y['revenue'], y['kind'], y.get('analysts')) for y in sa['years']] == [
    ('2025-01-31', 60, 'actual', None), ('2026-01-31', 80, 'actual', None), ('2027-01-31', 100, 'estimate', 40), ('2028-01-31', 150, 'estimate', None)], sa
assert [(q['end'], q['revenue'], q['kind']) for q in sa['quarters']] == [
    ('2026-07-31', 20, 'actual'), ('2026-10-31', 22, 'actual'), ('2027-01-31', 25, 'estimate'), ('2027-04-30', 27, 'estimate')], sa

# 2. Zacks page behind a bot wall: an error, not {} (the 12-06 silent null)
NE.get = lambda u: '<html><script src="/_Incapsula_Resource?x"></script></html>'
try: NE.zacks_sales('NVDA'); raise AssertionError('bot-wall page returned without an error')
except NE.NoRevenue as e: assert 'bot wall' in str(e), e

# 3. save(): revenue matched to the EPS records by period end; an unmatched estimate period becomes sales-only
API = {'data': {'yearlyForecast': {'rows': [dict(fiscalEnd='Jan 2027', consensusEPSForecast=1.0, highEPSForecast=1.2, lowEPSForecast=0.8, noOfEstimates=30, up=1, down=0),
                                            dict(fiscalEnd='Jan 2029', consensusEPSForecast=2.0, highEPSForecast=2.2, lowEPSForecast=1.8, noOfEstimates=9, up=0, down=0)]},
                'quarterlyForecast': {'rows': [dict(fiscalEnd='Jan 2027', consensusEPSForecast=0.3, highEPSForecast=0.4, lowEPSForecast=0.2, noOfEstimates=20, up=0, down=0)]}}}
NE.get = lambda u: json.dumps(API)
NE.time.sleep = lambda s: None
tmp = tempfile.mkdtemp(); NE.OUT = tmp
PF.refresh_consensus = lambda sym: dict(sa, url='https://stockanalysis.com/stocks/zzz/forecast/', symbol=sym)
snap = NE.save('ZZZ')
rec = {(r['horizon'], r['date']): r for r in snap['records']}
assert rec[('fiscal year', '2027-01-31')]['revenue_estimate_average'] == '100.0' and rec[('fiscal year', '2027-01-31')]['revenue_estimate_analyst_count'] == '40'
assert rec[('fiscal year', '2027-01-31')]['revenue_source'].startswith('S&P Global consensus via Stock Analysis')
assert rec[('fiscal year', '2029-01-31')]['revenue_estimate_average'] is None                 # no revenue estimate that far: stays null
assert rec[('fiscal quarter', '2027-01-31')]['revenue_estimate_average'] == '25.0'
assert rec[('fiscal year', '2028-01-31')].get('sales_only') and rec[('fiscal quarter', '2027-04-30')].get('sales_only')  # estimate periods with no EPS row
assert not any(r['revenue_estimate_average'] for r in snap['records'] if r['date'] < '2027')  # reported years never pose as estimates
assert snap['revenue_currency'] == 'USD' and snap['revenue_error'] is None
assert NE.match_period('2027-01-31', ['2027-02-01']) == '2027-02-01' and NE.match_period('2027-01-31', ['2027-03-31']) is None

# 4. no revenue on the page: the snapshot (fresh EPS) is still written, then save() raises and the command would exit 1
def boom(sym): raise ValueError('no annual estimates table')
PF.refresh_consensus = boom
try: NE.save('ZZZ'); raise AssertionError('a snapshot with no revenue passed silently')
except NE.NoRevenue as e: assert 'no fiscal-year revenue' in str(e), e
w = json.load(open(os.path.join(tmp, 'ZZZ.json')))
assert w['revenue_error'].startswith('ValueError') and w['records'][0]['eps_estimate_average'] == '1.0'

# 5. peers.py: a row whose snapshot has no revenue (or non-USD revenue) says so, and build/show exit 2
def row(d):
    F, note = [], []
    fact = lambda key, label, value, *a: F.append(dict(key=key, value=value)) or value
    peers.av_fy(d, None, 50.0, 1000.0, fact, note, '2026-12-04')
    return dict(symbol=d['symbol'], facts=F, notes=note)
r = row(w)
assert any(n.startswith('NO REVENUE CONSENSUS') for n in r['notes']) and not any(f['key'] == 'ev_sales_ntm' for f in r['facts']), r
assert peers.no_revenue_exit([r]) == 2
ok = row(snap); assert any(f['key'] == 'ev_sales_ntm' for f in ok['facts']) and peers.no_revenue_exit([ok]) == 0, ok
twd = row(dict(snap, revenue_currency='TWD'))
assert any(n.startswith('REVENUE CONSENSUS IN TWD') for n in twd['notes']) and not any(f['key'] == 'ev_sales_ntm' for f in twd['facts']), twd

# 6. multiple_remark: a 'ps' reference struck price-only re-strikes once revenue is back; a missing one tonight is shouted
REV = {}
mr.ntm = lambda t, D, key, asof=None: (REV.get(t), 'snap') if key == 'revenue_estimate_average' else (None, None)
px = {('ZZZ', '2026-12-02'): 100, ('ZZZ', '2026-12-04'): 110, ('ZZZ', '2026-12-07'): 110,
      ('P1', '2026-12-02'): 10, ('P1', '2026-12-04'): 10, ('P1', '2026-12-07'): 10}
mr.close = lambda t, D, exact=True: px[(t, D)]
LEG = [dict(metric='EV/sales', mode='k_rule', k=1.0, x='ps', own='ZZZ', peers=['P1'], struck='2026-12-02')]
mi = {'horizon_multiples': [{'metric': 'EV/sales', 'value': 10.0}]}
rep = mr.remark_set('ZZZ', '2026-12-04', LEG, mi)                                             # 12-06 night: no revenue anywhere
assert mi['horizon_multiples'][0]['remark']['ref']['ZZZ']['basis'] == 'px'
assert mr.missing_revenue({'ZZZ': dict(legs=rep)}), rep                                  # loud: a nonzero exit in main()
REV.update(ZZZ=50.0, P1=5.0)                                                                   # revenue back
rep = mr.remark_set('ZZZ', '2026-12-07', LEG, mi)
ref = mi['horizon_multiples'][0]['remark']['ref']['ZZZ']
assert ref['basis'] == 'ps' and ref.get('restruck') == '2026-12-07' and not mr.missing_revenue({'ZZZ': dict(legs=rep)}), rep
assert same.float_eq(mi['horizon_multiples'][0]['value'], 11.0), mi                              # same price move as before: no jump on the re-strike
REV['ZZZ'] = 55.0                                                                              # a revenue revision now moves the leg
mi2 = copy.deepcopy(mi); mr.remark_set('ZZZ', '2026-12-07', LEG, mi2)
assert same.float_eq(mi2['horizon_multiples'][0]['value'], 10.0), mi2                            # 10 x (110/55)/(100/50)
REV.pop('ZZZ')                                                                                 # revenue gone again after a good night
rep = mr.remark_set('ZZZ', '2026-12-07', LEG, copy.deepcopy(mi))
assert mr.missing_revenue({'ZZZ': dict(legs=rep)}), rep
assert mr.consensus_problem({}, dict(failed=['P1'])) == '1 consensus refreshes failed'

# 7. pre-print sales Street (routines/sales_metrics.py): S&P Global quarter consensus, 'zacks_sales' an alias of 'spgi_sales'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'routines'))
import sales_metrics as SM
PF.refresh_consensus = lambda sym: dict(sa, url='https://stockanalysis.com/stocks/zzz/forecast/', symbol=sym)
for kind in ('spgi_sales', 'zacks_sales'):
    SM.metrics_for = lambda sym, ms, k=kind: [dict(id='revenue', label='Total revenue', ours=dict(kind='none'), street=k)]
    S = SM.snapshot(dict(symbol='ZZZ', fiscal_quarter='Jan 2027', date='2027-03-01'), None, '2027-02-28')
    r = S['metrics']['revenue']
    assert r.get('street') is not None and r.get('street_n') == 36 and 'ending 2027-01-31' in r['street_how'] and r['street_how'].startswith('S&P Global consensus revenue'), (kind, S)
PF.refresh_consensus = lambda sym: dict(sa, currency='EUR', url='u', symbol=sym)           # revenue not in the model's USD: no Street, a warning
S = SM.snapshot(dict(symbol='ZZZ', fiscal_quarter='Jan 2027', date='2027-03-01'), None, '2027-02-28')
assert S['metrics']['revenue'].get('street') is None and any('S&P Global' in w for w in S['warnings']), S

# 8. consensus_fetch: a Stock Analysis forecast URL is a consensus feed; S&P revenue in a snapshot never poses as Zacks sales
import consensus_fetch as CF
assert CF.feed_of('https://stockanalysis.com/stocks/snow/forecast/') == ('stockanalysis', 'SNOW')
ls = CF.sa_lines(sa); assert any('fiscal year ending 2027-01-31 (estimate): revenue 100' in l for l in ls), ls
assert CF._feed_vals(ls) and CF._hit(100.0, 0, '', CF._feed_vals(ls))
print('test_nasdaq_est: ok')
