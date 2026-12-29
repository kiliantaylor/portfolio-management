"""Offline tests of yahoo_est.py and of the P/E legs multiple_remark.py puts on it (Kilian card 2026-12-29 'Switch to Yahoo').
Nothing is fetched and nothing live is written. python3 test_yahoo_est.py"""
import copy, inspect, json, os, sys, tempfile, types, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import multiple_remark as mr, same
assert 'yahoo_est' in inspect.getsource(mr.X), 'the P/E legs do not read Yahoo'
import yahoo_est as E, nasdaq_est as NE
T = tempfile.mkdtemp(); E.OUT = T + '/y'; mr.EST = T + '/z'; os.makedirs(E.OUT); os.makedirs(mr.EST); mr.signed_targets = lambda D: {}
near = same.float_eq


def store(t, R, cur='USD'): json.dump(dict(symbol=t, currency=cur, retrieved_utc='x', readings=R), open(E.path(t), 'w'))


# ---- each value on its own year ----
P = {'2026-12-31': 10.0, '2027-12-31': 12.0}; Q = ('2026-12-31', '2027-12-31')
lab = lambda a, b, day, prev=P, rep=None, y=Q, sa=None: E.labeled(y[0], a, y[1], b, day, prev, rep, sa)
def unsettled(*a, **k):
    try: got = lab(*a, **k)
    except E.Unsettled: return True
    raise AssertionError(f'a year was guessed: {got}')


assert lab(10.2, 12.1, '2026-12-30') == {'2026-12-31': 10.2, '2027-12-31': 12.1}                                     # year still running
assert lab(10.1, 12.1, '2027-01-20', rep='2026-09-30') == {'2026-12-31': 10.1, '2027-12-31': 12.1}                                     # ended, not reported
assert unsettled(12.3, 14.0, '2027-02-03') and unsettled(12.3, 14.0, '2027-02-03', rep='2026-12-31') and unsettled(10.1, 12.1, '2027-02-03', rep='2026-12-31')  # reported, no page: never guessed
assert unsettled(12.3, 14.0, '2027-02-03', rep='2026-09-30')                                                         # moved on before Yahoo's list of quarters did
N = {'2027-12-31': 12.3, '2028-12-31': 14.0}
assert lab(12.4, 14.1, '2027-02-04', N) == {'2027-12-31': 12.4, '2028-12-31': 14.1}                                  # the night after: still behind
assert lab(12.4, 14.1, '2027-02-09', N, y=('2027-12-31', '2028-12-31')) == {'2027-12-31': 12.4, '2028-12-31': 14.1}  # Yahoo moved its labels
C = ('2026-10-31', '2027-10-31')                                                                                    # Ciena, 2026-12-28, first read
assert unsettled(12.79, 16.23, '2026-12-28', {}, '2026-10-31', C)
assert lab(12.79, 16.23, '2026-12-01', {}, '2026-07-31', C) == {'2026-10-31': 12.79, '2027-10-31': 16.23}

W, S = {'2026-12-31': 10.0, '2027-12-31': 11.0}, {'2026-12-31': 10.05, '2027-12-31': 10.4, '2028-12-31': 12.0}       # weak guidance: 11.0 cut to 10.4
assert lab(10.4, 12.0, '2027-02-03', W, sa=S) == {'2027-12-31': 10.4, '2028-12-31': 12.0}
assert lab(10.4, 12.0, '2027-02-04', {'2026-12-31': 10.4, '2027-12-31': 12.0}, sa=S) == {'2027-12-31': 10.4, '2028-12-31': 12.0}  # a wrong label last night does not carry on
assert lab(10.06, 11.0, '2027-02-03', W, '2026-12-31', sa=S) == {'2026-12-31': 10.06, '2027-12-31': 11.0}            # reported, Yahoo not moved yet
assert lab(12.79, 16.23, '2026-12-28', {}, None, C, {'2026-11-01': 6.98, '2027-10-31': 12.79, '2028-10-31': 18.52}) == {'2027-10-31': 12.79, '2028-10-31': 16.23}  # 52/53-week year end

assert unsettled(12.79, 16.23, '2026-12-28', {}, '2026-10-31', C, {'2026-11-01': 6.98, '2027-10-31': 12.79})          # the page has no year to hold the second figure against
AZ, AS = {'2026-12-31': 12.8, '2027-12-31': 10.7}, {'2025-12-31': 7.17, '2026-12-31': 9.6, '2027-12-31': 10.93}       # Amazon: Yahoo counts investment gains, the page does not
assert lab(12.8, 10.7, '2027-01-05', AZ, '2026-09-30', sa=AS) == AZ                                                  # not reported: never moved on, however close to the next year
assert unsettled(12.9, 10.7, '2027-02-05', AZ, '2026-12-31', sa={'2026-12-31': 9.7, '2027-12-31': 10.9, '2028-12-31': 13.0})  # reported, the two figures disagree
G, GS = ('2026-10-31', '2028-10-31'), {'2026-10-31': 11.94, '2027-10-31': 9.9291, '2028-10-31': 12.3109}              # Toll Brothers, 2026-12-29: rows two years apart
assert lab(10.1038, 12.31188, '2026-12-29', {}, '2026-10-31', G, GS) == {'2027-10-31': 10.1038, '2028-10-31': 12.31188}
assert unsettled(11.94, 12.31188, '2026-12-29', {}, '2026-10-31', G, GS) and unsettled(10.1038, 12.31188, '2026-12-29', {}, '2026-10-31', G)
assert unsettled(11.94, 12.31, '2026-10-01', {}, '2026-07-31', G) and unsettled(1.0, 2.0, '2026-10-01', {}, None, ('2026-10-31', '2029-10-31'))  # a year missing between, or two

# ---- the window ----
no_fx = lambda *a: 1 / 0
store('A', {'2026-12-28': {'2026-12-31': 10.0, '2027-12-31': 12.0}})
v, day = E.ntm('A', '2026-12-28', '2026-12-28', no_fx); assert near(v, (10 * 3 + 12 * 362) / 365) and day == '2026-12-28'
v, _ = E.ntm('A', '2027-01-20', '2027-01-20', no_fx); assert near(v, 12 * 345 / 365 + 12 * 1.2 * 20 / 365)  # past the last year: growing on as before
v, _ = E.ntm('A', '2027-01-04', '2027-01-04', no_fx); assert near(v, 12 * 361 / 365 + 12 * 1.2 * 4 / 365)     # no dip in the first days of January
assert E.ntm('A', '2027-04-05', '2027-04-05', no_fx)[0] is None                       # more than 90 days short: none
store('L', {'2026-12-28': {'2026-12-31': -1.0, '2027-12-31': 12.0}}); store('NET', {'2026-12-28': {'2026-12-31': 1.0, '2027-12-31': 8.0}})
assert near(E.ntm('L', '2027-01-20', '2027-01-20', no_fx)[0], 12.0) and near(E.ntm('NET', '2027-01-20', '2027-01-20', no_fx)[0], 8 * 345 / 365 + 16 * 20 / 365)
assert E.ntm('A', '2025-06-01', '2025-06-01', no_fx)[0] is None and E.ntm('NONE', '2026-12-28', '2026-12-28', no_fx) == (None, None)
store('A', {'2026-11-28': {'2026-12-31': 9.0, '2027-12-31': 9.0}, '2026-12-21': {'2026-12-31': 10.0, '2027-12-31': 10.0}, '2026-12-28': {'2026-12-31': 11.0, '2027-12-31': 11.0}})
at = lambda n: E.ntm('A', '2026-11-18', '2026-11-18', no_fx, n)
assert near(at('2026-12-02')[0], 9) and at('2026-12-16')[1] == '2026-12-21' and at(None)[1] == '2026-12-28'
Y3 = {'2026-12-28': {'2026-12-31': 10.0, '2027-12-31': 10.0}}; asked = []
store('ASML', Y3, 'EUR'); fx = lambda pair, d, exact: asked.append((pair, d)) or 1.2
assert near(E.ntm('ASML', '2027-01-01', '2026-12-28', fx)[0], 12.0 * 364 / 365) and asked == [('EURUSD=X', '2026-12-28')]         # US listing: dollars, of the day marked
store('8035.T', Y3, 'JPY'); store('ASM.AS', Y3, 'USD'); store('X.L', Y3, 'GBP')
assert near(E.ntm('8035.T', '2026-12-28', '2026-12-28', no_fx)[0], 10.0)                                                # home listing in its own currency
assert E.ntm('ASM.AS', '2026-12-28', '2026-12-28', no_fx)[0] is None is E.ntm('X.L', '2026-12-28', '2026-12-28', no_fx)[0]  # another currency: none

# ---- reading: 429 is asked again, a failed read keeps the file and its date ----
def res(a, b): return dict(quoteSummary=dict(result=[dict(earningsTrend=dict(trend=[dict(period=p, endDate=e, epsTrend=dict(current=dict(raw=x)), earningsEstimate=dict(earningsCurrency='USD')) for p, e, x in (('0y', '2098-12-31', a), ('+1y', '2099-12-31', b))]), earningsHistory=dict(history=[]))]))


calls, waits, busy = [], [], [2]
def get(op, url):
    t = url.split('/')[-1].split('?')[0]; calls.append(t)
    if t == 'B2' and busy[0]: busy[0] -= 1; raise urllib.error.HTTPError(url, 429, 'Too Many Requests', {}, None)
    if t == 'A': raise ValueError('page gone')
    return res(1.0, 2.0)


E.Y = types.SimpleNamespace(session=lambda: ('op', 'c'), get=get); was = open(E.path('A')).read()
bad = E.fill(['A', 'B1', 'B2', 'B3'], waits.append)
assert set(bad) == {'A'} and calls == ['A', 'B1', 'B2', 'B2', 'B2', 'B3'] and [w for w in waits if w > 1] == [30, 60], (bad, calls, waits)
assert open(E.path('A')).read() == was and list(E.load('B3')['readings'].values()) == [{'2098-12-31': 1.0, '2099-12-31': 2.0}]
# a stock whose year can't be told is named as not read, and its file stays as it was
def gapped(op, url): z = res(1.0, 2.0); z['quoteSummary']['result'][0]['earningsTrend']['trend'][1]['endDate'] = '2100-12-31'; return z
E.Y.get = gapped; was = open(E.path('B3')).read(); bad = E.fill(['B3', 'NEW'], waits.append)
assert set(bad) == {'B3', 'NEW'} and all('Unsettled' in v for v in bad.values()) and open(E.path('B3')).read() == was and not E.load('NEW'), bad
# the page's figures count only in Yahoo's currency (Taiwan Semiconductor: dollars per US share, the page in Taiwan dollars)
import market_fcf_feed as MF, peer_fcf_feed as PF
pg = "table:{annual:{dates:[],quarterly: stats:{annual:{epsNext:{last:2,this:3,x:0},epsThis:{last:1,this:2,"; keep = MF._page, PF.parse_sa, PF._arr
MF._page = lambda u: pg; PF._arr = lambda s, k: ['2025-12-31', *Q]; PF.parse_sa = lambda h: dict(currency='TWD', years=[dict(end=e, kind='estimate') for e in Q])
assert E.dated('TSM', 'TWD') == E.dated('TSM') == {'2025-12-31': 1.0, '2026-12-31': 2.0, '2027-12-31': 3.0}
try: E.dated('TSM', 'USD'); raise SystemExit('figures in another currency were compared')
except ValueError: pass
MF._page, PF.parse_sa, PF._arr = keep
# a year that ended: Stock Analysis is asked; where it cannot be, a reported year is not guessed
z = res(10.4, 12.0); tr = z['quoteSummary']['result'][0]; tr['earningsTrend']['trend'][0]['endDate'], tr['earningsTrend']['trend'][1]['endDate'] = Q
tr['earningsHistory']['history'] = [dict(quarter=dict(fmt='2026-12-31'), epsActual=dict(raw=2.0))]
assert E.parse(tr, '2027-02-03', W, lambda cur: S if cur == 'USD' else None) == ('USD', {'2027-12-31': 10.4, '2028-12-31': 12.0})
try: E.parse(tr, '2027-02-03', W); raise SystemExit('a year was guessed')
except E.Unsettled: pass
assert E.parse(tr, '2026-12-30', W, lambda cur: 1 / 0)[1] == {'2026-12-31': 10.4, '2027-12-31': 12.0}
tr['earningsTrend']['trend'][0]['earningsEstimate']['avg'] = dict(raw=10.7); assert E.parse(tr, '2026-12-30', W)[1]['2026-12-31'] == 10.7  # the estimate, not a stale trend
E.Y = types.SimpleNamespace(session=lambda: 1 / 0, get=get); assert set(E.fill(['B1', 'B2'], waits.append)) == {'B1', 'B2'}

# ---- the legs: a Zacks reference is struck again on Yahoo's reading of its time; no ratio holds both ----
D = '2026-12-28'; px = {'2026-11-18': 100.0, D: 110.0}
mr.close = lambda t, d, exact=True: px[d]; mr.close_day = lambda t, d, exact=True: (px[d], d)
F = lambda a, b, c: {'2026-11-28': {'2026-12-31': a, '2027-12-31': a}, '2026-12-21': {'2026-12-31': b, '2027-12-31': b}, D: {'2026-12-31': c, '2027-12-31': c}}
store('OWN', F(5.0, 5.4, 5.5)); store('P1', F(4.0, 4.0, 4.0)); store('7.T', F(4.0, 4.0, 4.4), 'JPY')
LEG = [dict(metric='P/E', mode='k_rule', k=0.9, x='pe', own='OWN', peers=['P1', '7.T'], struck='2026-11-18')]
ref = {'OWN': dict(x=10.0, price=100.0, basis='pe', denom=10.0, snapshot='2026-12-02T23:00:00Z', date='2026-11-18'), 'P1': dict(x=10.0, price=100.0, basis='pe', denom=10.0, snapshot='2026-12-16T23:00:00Z', date='2026-11-18'),
       '7.T': dict(x=100.0, price=100.0, basis='px', flag='no usable pe consensus snapshot: price only', date='2026-11-18')}
mi = {'horizon_multiples': [dict(metric='P/E', value=21.0, remark=dict(booked_value=20.0, value=21.0, struck='2026-11-18', x='pe', ref=copy.deepcopy(ref)))]}
rep = mr.remark_set('OWN', D, LEG, mi)['P/E#0']; rm = mi['horizon_multiples'][0]['remark']; R = rm['ref']
assert rm['booked_value'] == 20.0 and [R[t]['snapshot'] for t in ('OWN', 'P1', '7.T')] == ['2026-11-28', '2026-12-21', '2026-11-28'], R
assert all(x['source'] == 'Yahoo' and x['basis'] == 'pe' for x in [*R.values(), *rm['now'].values()]) and rep['flags'] == [] and 'consensus_from' not in rep, rep
own = (110 / 5.5) / (100 / 5.0); peers = ((110 / 4.0 + 110 / 4.4) / 2) / (100 / 4.0)
assert near(rm['multiplier'], own ** 0.9 * peers ** 0.1), rm['multiplier']
# the next night the references stand, and only the new estimate moves the leg
kept = copy.deepcopy(R); store('OWN', {**F(5.0, 5.4, 5.5), '2026-12-29': {'2026-12-31': 6.0, '2027-12-31': 6.0}}); px['2026-12-29'] = 110.0
mr.remark_set('OWN', '2026-12-29', LEG, mi); rm = mi['horizon_multiples'][0]['remark']; assert rm['ref'] == kept and rm['own_ratio'] == round((110 / 6) / 20, 5)
assert rm['consensus_from'] == D                                       # P1 and 7.T were not read on the 29th: the leg says so
# a peer whose close fails on the first night keeps its old reference and is struck from the same day later
m4 = {'horizon_multiples': [dict(metric='P/E', value=21.0, remark=dict(booked_value=20.0, value=21.0, struck='2026-11-18', x='pe', ref=copy.deepcopy(ref)))]}; good = mr.close
mr.close = lambda t, d, exact=True: 1 / 0 if t == 'P1' else good(t, d); mr.remark_set('OWN', D, LEG, m4); mr.close = good
assert m4['horizon_multiples'][0]['remark']['ref']['P1'] == ref['P1']; mr.remark_set('OWN', D, LEG, m4); assert m4['horizon_multiples'][0]['remark']['ref']['P1']['snapshot'] == '2026-12-21'
# a company with no Yahoo figure yet is on price, and struck again from the same day once it has one
os.remove(E.path('P1')); m2 = {'horizon_multiples': [dict(metric='P/E', value=21.0, remark=dict(booked_value=20.0, value=21.0, struck='2026-11-18', x='pe', ref=copy.deepcopy(ref)))]}
mr.remark_set('OWN', D, LEG, m2); r = m2['horizon_multiples'][0]['remark']['ref']['P1']; assert r['basis'] == 'px' and r['flag'] and r['read_near'] == '2026-12-16'
store('P1', F(4.0, 4.0, 4.0)); mr.remark_set('OWN', D, LEG, m2); r = m2['horizon_multiples'][0]['remark']['ref']['P1']; assert r['basis'] == 'pe' and r['snapshot'] == '2026-12-21', r
# a newly booked leg: the last reading at both ends, as before
m3 = {'horizon_multiples': [dict(metric='P/E', value=20.0)]}; mr.remark_set('OWN', D, LEG, m3); assert m3['horizon_multiples'][0]['remark']['ref']['P1']['snapshot'] == D

# ---- the nightly's refresh: every 'pe' ticker is read from Yahoo; Nasdaq's outage alone fails nothing; a Yahoo failure is named ----
got = []; E.fill = lambda ts: got.extend(ts) or {'7.T': 'HTTP Error 429'}
def save(t):
    json.dump(dict(retrieved_utc='2026-12-16T00:00:00Z', revenue_retrieved_utc=None if t == 'S2' else '2026-12-29T23:00:00Z', records=[]), open(f'{mr.EST}/{t}.json', 'w')); raise NE.StaleEPS('no EPS')
NE.save = save
rf = mr.refresh(dict(OWN=LEG + [dict(metric='EV/sales', x='ps', own='S1', peers=['S2'])]), '2026-12-29')
assert got == ['7.T', 'OWN', 'P1'] and rf['failed'] == ['S2'] and rf['zacks_not_answering'] == ['OWN', 'P1', 'S1'], (got, rf)
assert mr.consensus_problem({}, rf) == '2 consensus refreshes failed' and mr.consensus_problem({}, dict(rf, failed=[], yahoo_failed={})) is None
print('test_yahoo_est: ok')
