"""Peers of the scoring groups: a renamed peer stays in, a takeover offer's prices stay out (Kilian 2026-12-21: "that's not true
except for lumentum and modine maybe, and there's still usable data from before their acquisition announcements").
Run: python3 valuation/test_peer_events.py"""
import json, math, os, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(H, 'scoring'), H]
import target_ic as T, market_fcf_feed as F

T.ASKED = os.path.join(tempfile.mkdtemp(), 'asked.json')   # never the live record
CAL = [f'2026-11-{d:02d}' for d in (2, 3, 4, 5, 6, 9, 10, 11, 12, 13)]
A, B = CAL[0], CAL[-1]


def px(vals, last=B, status='ok'):
    p = T.Px(dict(zip(CAL, vals))); p.status, p.last_trade = status, last; return p


up = [100 * 1.01 ** i for i in range(10)]                       # +1% a day, each of three free peers
PX = dict(F1=px(up), F2=px(up), F3=px(up), X=px([100, 90, 81, 150, 150, 150, 150, 120, 60, 30]))
L = lambda t, i, j: math.log(PX[t][CAL[j]] / PX[t][CAL[i]])     # one step's log move, written out by hand below
mv = lambda ev: T.peer_moves(PX, ['F1', 'F2', 'F3', 'X'], A, B, CAL, ev)
assert mv({})[3] == L('X', 0, 9) == math.log(30 / 100), 'no offer: its own move'
g = mv({'X': {'from': '2026-11-05'}}); assert len(g) == 4 and g[3] == math.log(81 / 100) + L('F1', 2, 9), 'own to 11-04, then the rest'
assert len(mv({'X': {'from': '2026-10-01'}})) == 3 and len(mv({'X': {'from': A}})) == 3, 'offer open before the window: out'
g = mv({'X': {'from': '2026-11-05', 'until': '2026-11-10'}}); assert g[3] == math.log(81 / 100) + math.log(30 / 120) + L('F1', 2, 7), 'own, rest, own'
g = mv({'X': {'from': '2026-10-01', 'until': '2026-11-10'}}); assert g[3] == math.log(30 / 120) + L('F1', 0, 7), 'offer ended inside the window'
assert mv({'X': {'from': '2026-12-01'}})[3] == mv({'X': {'from': '2026-09-01', 'until': '2026-10-01'}})[3] == math.log(30 / 100), 'offer outside the window'
PX['X'] = px([100, 90, 81], last='2026-11-04')                  # bought, delisted
assert mv({'X': {'from': '2026-11-05'}})[3] == math.log(81 / 100) + L('F1', 2, 9), 'prices from before the deal still count'
assert mv({})[3] == math.log(81 / 100), 'a failed company stays at its final close'
assert T.traded_as('BKH', T.events()) == 'HZN' and T.traded_as('MSGS', T.events()) == 'MSGK' and T.traded_as('NVDA', T.events()) == 'NVDA'
for t, e in T.events().items(): assert e.get('source', '').startswith('https://www.sec.gov/') and (e['kind'] == 'renamed') == bool(e.get('to')) and (e['kind'] == 'offer') == bool(e.get('from')), t

E = T.events; T.events = lambda: {'Y': {'from': '2026-11-05'}}
n = T.price_notes(dict(G=px(up), S=px(up, last='2026-11-04'), Z=px(up[:3], last='2026-11-04'), Y=px(up[:3], last='2026-11-04')), B); T.events = E
assert n['ended'] == dict(S='2026-11-04', Z='2026-11-04', Y='2026-11-04') and n['ended_unexplained'] == ['S', 'Z'], 'ended by last trade or last bar'

rows = [('425', '2026-12-22', '', '1-1'), ('10-Q', '2026-12-22', '', '1-2'), ('DEFA14A', '2026-12-23', '', '1-3'), ('PREM14A', '2026-12-20', '', '1-4'), ('8-K', '2026-12-24', '1.01', '1-5'), ('8-K', '2026-12-25', '1.01', '1-6'), ('8-K', '2026-12-26', '1.02', '1-7')]
sub = dict(filings=dict(recent=dict(zip(('form', 'filingDate', 'items', 'accessionNumber'), map(list, zip(*rows)))) | dict(primaryDocument=['a.htm'] * len(rows))))
keep = F.sec_json, F.sec_ciks, T.urllib.request.urlopen, T.step_ok.read
T.step_ok.read = lambda p, d: dict(read_through='2026-12-21', read=['1-6']) if p == T.EV else keep[3](p, d)
F.sec_json, F.sec_ciks = (lambda u: sub), (lambda: dict(P=1, Q=2))
T.urllib.request.urlopen = lambda *a, **k: type('R', (), dict(read=lambda s: b'<p>an Agreement and Plan of Merger</p>'))()
r = T.deal_filings(['P', 'Q', 'R'], {'Q': {'from': '2026-12-01'}})
# only a company the SEC's own lists name is asked; when they can't be read, everyone is (above)
idx = lambda *R: '\n'.join(f'{f:17}CO  {c}  2026-12-22  edgar/data/{c}/x.txt' for f, c in R)
feed = lambda *R: '<feed>' + ''.join(f'<entry><title>{f} - CO ({c:010d}) (Filer)</title><summary>&lt;b&gt;Filed:&lt;/b&gt; {d} </summary></entry>' for f, c, d in R)
def sec(req, timeout=0):
    u = req.full_url; q = u.split('/QTR')[-1]
    if u.endswith('index.json'): b = json.dumps(dict(directory=dict(item=[dict(name='form.20261222.idx'), dict(name='form.20261221.idx')] if q[0] == '4' else [])))
    elif u.endswith('.idx'): b = idx(('8-K', 1), ('10-Q', 5)) if '20261222' in u else 1 / 0
    else: b = LIVE if 'type=8-K&' in u else feed()
    return type('R', (), dict(read=lambda s: b.encode()))()
T.urllib.request.urlopen = sec
LIVE = feed(('8-K', 2, '2026-12-23'), ('8-K', 7, '2026-12-22')); assert T.filers_since('2026-12-21') == {1, 2, 7}, 'finished days from the list, the rest from the feed'
LIVE = feed(('8-K', 2, '2026-12-23')); assert T.filers_since('2026-12-21') is None, 'a feed that does not reach back far enough is not used'
LIVE = '<feed><entry>changed form</entry>'; assert T.filers_since('2026-12-21') is None and T.filers_since('') is None, 'an unread entry is not passed over'
LIVE = feed(('8-K', 2, '2026-12-23'), ('8-K', 7, '2026-12-18')); assert T.filers_since('2026-12-17') is None, 'no list for Friday the 18th: everyone is asked'
idx = lambda *R: 'another layout'; assert T.filers_since('2026-12-21') is None, 'a list nothing is read from: everyone is asked'
# a peer that was clean is asked again only when it files; one with a filing to read, or a changed events row, is asked again every run
CO = {1: [('10-Q', '2026-12-22', '', '2-1')], 2: [('425', '2026-12-22', '', '2-2')], 3: []}; Q = []; NEW = set()
def one_co(u):
    c = int(u.split('CIK')[1][:10]); Q.append(c); R = CO[c]
    return dict(filings=dict(recent={k: [r[i] for r in R] for i, k in enumerate(('form', 'filingDate', 'items', 'accessionNumber'))} | dict(primaryDocument=['a.htm'] * len(R))))
F.sec_json, F.sec_ciks, keep_f, T.filers_since = one_co, (lambda: dict(P=1, Q=2, R=3)), T.filers_since, lambda d: NEW
def run(E={}): Q.clear(); r = T.deal_filings(['P', 'Q', 'R'], E); return sorted(Q), [x['accession'] for x in r['unread']]
os.remove(T.ASKED); assert run() == ([1, 2, 3], ['2-2']), 'nobody asked yet: everyone'
assert run() == ([2], ['2-2']), 'clean and nothing new: skipped; one with a filing to read: asked again'
CO[3] = [('PREM14A', '2026-12-24', '', '2-3')]; NEW = {3}; assert run() == ([2, 3], ['2-2', '2-3']), 'it filed: asked'
assert run({'P': {'from': '2026-12-22'}})[0] == [1, 2, 3], 'its events row changed: asked'
T.filers_since = lambda d: None; assert run()[0] == [1, 2, 3], 'the lists were not read: everyone'
T.filers_since = keep_f
F.sec_json, F.sec_ciks, T.urllib.request.urlopen, T.step_ok.read = keep
assert [(x['peer'], x['accession']) for x in r['unread']] == [('P', '1-1'), ('P', '1-5'), ('Q', '1-7')] and r['no_cik'] == ['R'], r
print('test_peer_events: ok')
