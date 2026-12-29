"""The nightly's earnings readers with Nasdaq down (2026-12-29, adhoc/nasdaq_off_1229/DESIGN.md): one Yahoo connection, each figure on its own quarter,
Yahoo's figure beside Zacks's and never in its place, a filled part is no failed step. No network, nothing live written. python3 test_nasdaq_off.py"""
import datetime as dt, json, os, sys, tempfile, urllib.error
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.join(H, 'scoring'), os.path.join(H, '..', 'routines')]
import step_ok, yahoo_chain as yc, yahoo_quote as Q, earnings_miss as em, eps_checks as ec, preprint_log as pl, eps_path, nasdaq_est
T = tempfile.mkdtemp(); n = [0]
def ok(x, why=''):
    n[0] += 1; assert x, why
def err(code): return urllib.error.HTTPError('u', code, 'no', {}, None)
def raises(f, *a):
    try: f(*a)
    except Exception as e: return e
    raise AssertionError('did not raise')

# one connection: a kept crumb is used by the next step, a refused one is replaced
class Op:
    handlers = ()
yc.KEPT = os.path.join(T, 'y'); ok(yc._kept() is None); yc._keep(Op(), 'CR/1')
yc.urllib.request.OpenerDirector.open, real = (lambda self, *a, **k: type('R', (), {'read': lambda s: b'{}'})()), yc.urllib.request.OpenerDirector.open
ok(yc.session()[1] == 'CR/1', 'the kept crumb')
def refuse(self, *a, **k): raise err(401)
yc.urllib.request.OpenerDirector.open = refuse; ok(yc._kept() is None and not os.path.exists(os.path.join(yc.KEPT, 'crumb')), 'a refused crumb is dropped')
yc.urllib.request.OpenerDirector.open = real

# summary: waits and asks again on a 429, asks a name once a process, does not wait twice in one outage
wait, asked, script = [], [], []
Q.time = type('T', (), {'sleep': staticmethod(wait.append), 'time': staticmethod(lambda: clock[0])}); clock = [0]
def ask(s):
    asked.append(s); r = script.pop(0) if script else {'s': s}
    if isinstance(r, Exception): raise r
    return r
keep_ask, Q._ask = Q._ask, ask
script[:] = [err(429), err(429)]; ok(Q.summary('A') == {'s': 'A'} and wait == [30, 60] and Q.summary('A') and asked == ['A'] * 3)
script[:] = [err(404)]; ok(raises(Q.summary, 'B').code == 404 and len(asked) == 4, 'not covered is an answer')
script[:] = [err(429)] * 4; wait.clear(); raises(Q.summary, 'C'); k = len(asked); raises(Q.summary, 'D'); ok(wait == [30, 60, 120] and len(asked) == k, 'the others are not asked while it rests')
clock[0] = 61; script[:] = [err(429)]; wait.clear(); raises(Q.summary, 'D'); ok(not wait and len(asked) == k + 1, 'asked once, no second round of waits')
clock[0] = 200; ok(Q.summary('D') == {'s': 'D'})

# a quarter Yahoo keeps beside the printed one comes from the page, only when the page carries Yahoo's own figure
row = lambda p, e, v: dict(period=p, endDate=e, earningsEstimate=dict(avg=dict(raw=v)))
Y = {'AVGO': [row('0q', '2026-10-31', 3.82818), row('+1q', '2027-01-31', 4.62332), row('0y', '2026-10-31', 19.75174), row('+1y', '2027-10-31', 30.80855)],
     'NVDA': [row('0q', '2027-01-31', 2.87212), row('+1q', '2027-04-30', 3.30564)]}
def trend(s):
    if s not in Y: raise err(429)
    return Y[s]
ec._trend = trend; em_jload = em.jload
em.jload = lambda p, d=None: {'AVGO': dict(history=[dict(fiscal_quarter='Oct 2026', date_reported='2026-12-09', eps=1.0, consensus=1.0, source='x')])}
import market_fcf_feed as MF, peer_fcf_feed as PF
page = lambda q: ('table:{annual:{dates:["2026-11-01","2027-10-31","2028-10-31"],adjustedEps:[11.72,19.7517,"[PRO]"]},quarterly:{dates:["2026-11-01","2027-01-31",'
                  '"2027-04-30","2027-07-31"],adjustedEps:[3.91,%s,"[PRO]"]}},estimatesCharts' % q)
est = lambda *e: [dict(end='2026-11-01', kind='actual')] + [dict(end=x, kind='estimate', revenue=1e9, analysts=3) for x in e]
PF.parse_sa = lambda h: dict(currency='USD', years=est('2027-10-31', '2028-10-31'), quarters=est('2027-01-31', '2027-04-30'))
MF._page = lambda u: page('4.2614,4.6233'); R = {r['period']: (r['endDate'], r['earningsEstimate']['avg']['raw']) for r in ec.rows('AVGO')}
ok(R == {'0q': ('2027-01-31', 4.2614), '+1q': ('2027-04-30', 4.62332), '0y': ('2027-10-31', 19.75174)}, R)  # the page hides 2028
ok([bool(x.get('source')) for x in ec.rows('AVGO') if x['period'] in ('0q', '+1q')] == [True, False], "only the quarter Yahoo lacks is the page's")
ec._PAGES.clear(); step_ok._NOTES.clear(); MF._page = lambda u: page('4.2614,5.1'); ok([r['period'] for r in ec.rows('AVGO')] == ['0y'], "none of Yahoo's quarters is on the page: no quarter")
ok(not step_ok._NOTES, 'another basis is an answer')
def nopage(u): raise OSError('turned away')
ec._PAGES.clear(); ec._C = {}; ec._save = lambda: None; MF._page = nopage; ok(ec.rows('NVDA') == Y['NVDA'] and not step_ok._NOTES, 'the page is asked only after a print')
ec.company_trend('AVGO'); k = len(step_ok._NOTES); step_ok._NOTES.clear(); ec.company_trend('AVGO'); ok(k == 2 and len(step_ok._NOTES) == 2, 'page not read: named, and asked again next time')
ec._C = {};  MF._page = lambda u: page('4.2614,4.6233')

# Yahoo's figure never stands in for Zacks's; Zacks's last saved one does, with its day
ec._C = {}; ec._save = lambda: None; eps_path.company_scored = eps_path.yahoo_scored = lambda s: s == 'AVGO'  # NVDA stands for a name still scored on Zacks
def dead(*a, **k): raise RuntimeError('api.nasdaq.com skipped: marked down')
ec._json = dead; pl.VAL = T; os.makedirs(os.path.join(T, 'data', 'estimates'))
json.dump(dict(retrieved_utc='2026-12-16T01:00:00Z', source='Nasdaq.com analyst earnings forecast', records=[dict(date='2027-01-31', horizon='fiscal quarter', eps_estimate_average='2.87')]),
          open(os.path.join(T, 'data', 'estimates', 'NVDA.json'), 'w'))
step_ok._NOTES.clear(); hist = [dict(date_reported='2026-11-17')]
r = pl.street_for('NVDA', {}, 'Jan 2027', None, hist); ok(r[0] is None and r[2] == {'street_zacks_saved': dict(eps=2.87, as_of='2026-12-16')}, r)
SD, pl.SAVED_DAYS = pl.SAVED_DAYS, 10**6; r = pl.street_for('NVDA', {}, 'Jan 2027', None, hist); ok(r[0] == 2.87 and r[2] == {'street_as_of': '2026-12-16'}, r); pl.SAVED_DAYS = SD
r = pl.street_for('X', dict(text='consensus EPS forecast for the quarter is $2.00', read_utc='2027-01-04T10:00Z'), 'Jan 2027'); ok(r[0] == 2.0 and r[2] == {'street_as_of': '2027-01-04'}, r)
ok(pl.street_for('NVDA', {}, 'Jan 2027', None, [dict(date_reported='2026-12-20')])[0] is None, 'read before the last report: no Street')
ok(pl.street_for('NVDA', {}, 'Apr 2027', None, hist)[0] is None, "Yahoo's quarter is not taken")
y = pl.street_yahoo('NVDA', 'Jan 2027'); ok(y['eps'] == 2.8721 and 'not Zacks' in y['basis'] and y['read_utc'] and 'Yahoo' in y['source'], y)
ok(not step_ok._NOTES, f'Yahoo answered: a dead Nasdaq is no failed step ({step_ok._NOTES})')
ec._C['AVGO Jan 2027'] = dict(street=[], street_failed=[], street_t='9'); r = pl.street_for('AVGO', {}, 'Jan 2027'); ok(r[0] == 4.2614 and r[2] == {'street_basis': 'company'}, r)
ec._C['AVGO trend'] = dict(trend=Y['AVGO'], trend_t='9'); ok(len(ec.company_trend('AVGO')) == 3, 'rows kept from before the print are read again')
was = dict(eps=4.26, source='Yahoo', read_utc='2026-12-28T23:00Z'); av = Y.pop('AVGO'); ec._C = {}
r = pl.street_for('AVGO', {}, 'Jan 2027', None, None, was); ok(r[0] == 4.26 and r[2]['street_as_of'] == '2026-12-28' and step_ok._NOTES, 'Yahoo down: its last figure stands, and the step says so')
Y['AVGO'] = av; ec._C = {}

# the earnings table: filled by Yahoo is no failure, filled by nobody is
nx = dict(date=None, estimated_date='2027-02-02'); em.get_json = dead; em._sa_date = lambda s: None; em._yahoo = lambda s: ([dict(eps=1)], nx)
step_ok._NOTES.clear(); r = em.fetch('LITE'); ok(r[0] == [dict(eps=1)] and r[1] == nx and 'used Yahoo' in r[2] and not step_ok._NOTES, step_ok._NOTES)
em._yahoo = lambda s: ([], None); em.jload, em.HIST = em_jload, os.path.join(T, 'h.json'); json.dump({'X': {'2026-11-01': {}}}, open(em.HIST, 'w')); em.fetch('LAES'); ok(not step_ok._NOTES, 'never had a table')
r = em.fetch('X'); ok(r[2].endswith(em.NONE) and len(step_ok._NOTES) == 1 and 'table' in step_ok._NOTES[0], 'Yahoo has no table: the dead Nasdaq is still named')
step_ok._NOTES.clear(); em._sa_date = dead; em._yahoo = lambda s: ([dict(eps=1)], nx); em.fetch('X'); ok(not step_ok._NOTES, 'Yahoo filled the date Stock Analysis did not give'); em._sa_date = lambda s: None
em._yahoo = dead; r = em.fetch('X'); ok(len(step_ok._NOTES) == 2 and 'Nasdaq earnings table' in step_ok._NOTES[0], step_ok._NOTES)  # the date part was answered: none announced

# scoring calls: an old Zacks figure stays, Yahoo's goes in its own field, and only both missing is a failure
import consensus_calls as cc
def stale(s): raise nasdaq_est.StaleEPS(f'{s}: EPS consensus is still from 2026-12-16 (x); revenue refreshed')
nasdaq_est.save = stale; cc.EST = os.path.join(T, 'data', 'estimates'); step_ok._NOTES.clear(); cc._TREND.clear()
got = cc.consensus('NVDA', '2027-01-20'); ok(got[2][0]['eps_estimate_average'] == '2.87' and cc.ZACKS_OLD == {'NVDA': '2026-12-16'} and not step_ok._NOTES, got)
fy, qr = cc.on_company('NVDA', [], []); ok([(x['date'], x['eps_estimate_average']) for x in qr] == [('2027-01-31', 2.8721), ('2027-04-30', 3.3056)] and not fy, qr)
C = dict(calls={'k': dict(symbol='NVDA', slot='Q+1', fy_end='2027-01-31', cons_at_call=2.9, cons_path={}), 'done': dict(symbol='NVDA', slot='Q+1', fy_end='2027-04-30', actual_eps=1.0)})
cc.beside(C, 'NVDA', '2027-01-20', [], got[2])
ok(C['calls']['k']['yahoo_path'] == {'2027-01-20': 2.8721} and C['calls']['k']['cons_at_call'] == 2.9 and C['calls']['k']['cons_path'] == {} and 'yahoo_path' not in C['calls']['done'] and not step_ok._NOTES, C)
Y.clear(); ec._C = {}; cc.beside(C, 'NVDA', '2027-01-21', [], got[2]); ok(len(step_ok._NOTES) == 2, step_ok._NOTES)
import attribution as at
ok('NVDA from 2026-12-16' in at.zacks_old(dict(calls=dict(zacks_not_answering=cc.ZACKS_OLD))) and not at.zacks_old(dict(calls=dict(error='x'))))
print(f'test_nasdaq_off: {n[0]} checks pass')
