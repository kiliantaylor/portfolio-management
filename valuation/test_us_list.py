"""us_list.py: the nightly stock list, medians compared on one list only, and what a refused list leaves behind. No network. python3 test_us_list.py"""
import contextlib, io, json, os, sys, tempfile, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import us_list as U, market_fcf_feed as MF, multiple_remark as mr
n = 0
def ok(c, m):
    global n
    assert c, m
    n += 1
def refuses(f, word):
    try: f()
    except MF.Incomplete as e: ok(word in str(e), f'{word!r} not in {e}'); return
    raise AssertionError(f'should refuse: {word}')
def page(cols, rows, total): return 'x{data:{columns:' + json.dumps(cols) + ',rows:' + rows + ',noStart:1},resultsCount:' + str(total) + ',y'

rs, t = U.parse(page(['s', 'n', 'marketCap', 'price', 'change'], '[["A","A ].5, \\"x\\" Inc.",.5,-.25,void 0],["B","B",7]]', 2))
ok(t == 2 and rs[0] == dict(s='A', n='A ].5, "x" Inc.', marketCap=0.5, price=-0.25, change=None) and rs[1]['s'] == 'B', rs)
try: U.parse('<html>blocked</html>'); raise AssertionError('a page with no list must raise')
except ValueError: n += 1

C1, C2 = ['s', 'n', 'industry', 'marketCap'], ['s', 'n', 'marketCap', 'price', 'change', 'revenue']
# a stock's own page: Cboe's as read 2026-12-22 (features cut), with symbol, price, market value and trade date set by the test
OWN = ('data: [{type:"data",data:{session:null,user:null},uses:{},slash:"always"},{type:"data",data:{info:{type:"stocks",subtype:"stock",symbol:"cboe",ticker:"CBOE",name:"Cboe Global Markets",'
       'nameFull:"Cboe Global Markets, Inc.",titleName:"Cboe Global Markets",exchange:"BATS",bu:"/stocks/cboe/",quote:{e:false,p:368.13,c:-2.56,cp:-.69,cdr:-1,cl:370.69,o:365.39,h:373,l:364.42,'
       'v:724281.779087,u:"Dec 21, 2026, 4:00 PM EST",td:"2026-12-21",h52:391.37,l52:227.15,ms:"closed",fms:"pre",exp:1797942434558,days:0,ts:1797886800000,uid:"CBOE",extd:{c:-.63,p:367.5,'
       's:"After-hours",u:"Dec 21, 2026, 6:30 PM EST",cp:-.17,ts:1797895801678.652}},state:"normal",archived:false,ipoDate:"2010-06-15",cik:"0001374310",curr:{main:"USD",price:"USD"},'
       'marketCap:38407089411,stream:true,uid:"CBOE",interval:5000,features:{chart:true},transcriptsLinkSymbol:"CBOE"}},uses:{params:["symbol"]}},{type:"data",data:{marketCap:"38.41B"}}]')
ok(U.quote(OWN, 'CBOE') == dict(price=368.13, marketCap=38407089411, date='2026-12-21'), 'the real page')
def own(sym, p='350.5', cap='8000000000', td='2026-12-21'):
    return OWN.replace('"CBOE"', f'"{sym}"').replace('p:368.13', 'p:' + p).replace('marketCap:38407089411', 'marketCap:' + cap).replace('td:"2026-12-21"', f'td:"{td}"')
ok(U.quote(own('CBOE', cap='3.8e10'), 'CBOE')['marketCap'] == 3.8e10, 'an exponent is read whole')
q = U.quote(own('CBOE', '.5', '38407089411'), 'CBOE'); ok(q == dict(price=.5, marketCap=38407089411, date='2026-12-21'), q)
q = U.quote(own('CBOE', 'void 0', 'null'), 'CBOE'); ok(q['price'] is None and q['marketCap'] is None, f'a blank price is not the extended-hours one: {q}')
for h in (own('CBOT'), '<html>blocked</html>'):
    try: U.quote(h, 'CBOE'); raise AssertionError('a page without this stock\'s quote must raise')
    except ValueError: n += 1
P = {U.ALL: page(C1, '[["USA","Usa, Inc.","x",3e9],["BF.B","Brown","x",4e9]]', 6), U.ALL + '?page=2': page(C1, '[["ADR","Adr PLC","x",5e9],["PIPE","Pipe L.P.","x",6e9]]', 6),
     U.ALL + '?page=3': page(C1, '[["IRL","Irish plc","x",7e9],["CBOE","Cboe","x",8e9]]', 6), U.ALL + 'cboe/': own('CBOE'),
     U.EXCHANGES[0]: page(C2, '[["USA","Usa, Inc.",3e9,10],["IRL","Irish plc",7e9,20],["ADR","Adr PLC",5e9,30]]', 3),
     U.EXCHANGES[1]: page(C2, '[["BF.B","Brown",4e9,40]]', 1), U.EXCHANGES[2]: page(C2, '[["PIPE","Pipe L.P.",6e9,50]]', 1)}
END = 'File Creation Time: 1222202606:00||'
D = {U.DIRECTORY[0]: 'Symbol|Security Name|x\nUSA|Usa, Inc. - Common Stock|\nADR|Adr PLC - American Depositary Shares|\nIRL|Irish plc - Ordinary Shares|\n' + END,
     U.DIRECTORY[1]: 'ACT Symbol|Security Name|x\nBF.B|Brown Class B Common Stock|\nPIPE|Pipe L.P. Common Stock|\nCBOE|Cboe Common Stock|\n' + END}
get = lambda u: D[u] if u in D else P[u.replace(U.SITE, '')]
MF.sec_ciks = lambda: {'USA': 1, 'BF.B': 2, 'ADR': 3, 'PIPE': 4, 'IRL': 5, 'CBOE': 6}
inc = lambda ciks, today: ({1: 'DE', 2: 'KY', 3: 'DE', 4: 'X1', 5: 'L2', 6: None}, {})
rows, how = U.rows(1e9, get=get, inc=inc); R = {r['symbol']: r for r in rows}
ok(R['BF/B']['lastsale'] == 40 and R['CBOE']['lastsale'] == 350.5, 'class shares in the Nasdaq form; another exchange is priced from its own page')
ok([R[s]['country'] for s in ('USA', 'IRL', 'CBOE')] == ['United States', 'L2', None] and 'left out: CBOE' in how, how)
MF.TOPN = 2; real = U.rows; U.rows = lambda m: (rows, how)
u, _, lst = MF.universe()
ok([x[0] for x in u] == ['BF.B', 'USA'] and lst == 'stockanalysis', f'an ADR, a partnership and an Irish company stay out: {u}')
MF.TOPN = 3; refuses(MF.universe, 'only 2 US common')

P2 = dict(P); P[U.ALL + '?page=3'] = page(C1, '[["IRL","Irish plc","x",7e9]]', 6); refuses(lambda: real(1e9, get=get, inc=inc), 'its own total is 6'); P.update(P2)
d1 = D[U.DIRECTORY[1]]; D[U.DIRECTORY[1]] = d1.replace(END, ''); refuses(lambda: real(1e9, get=get, inc=inc), 'closing line'); D[U.DIRECTORY[1]] = d1
r2, h2 = real(1e9, get=get, inc=lambda c, t: (inc(c, t)[0], {1: 'OSError'})); ok('last answer kept: USA' in h2 and r2[0]['country'] == 'United States', h2)

# own pages: whichever stock needs one that night, and none dropped silently
asked = []
def get2(u): asked.append(u.replace(U.SITE, '')); return get(u)
run = lambda: (lambda r: ({x['symbol']: x for x in r[0]}, r[1]))(real(1e9, get=get2, inc=inc))
own_asked = lambda: [u for u in asked if u.endswith('/') and u.startswith(U.ALL) and u != U.ALL]
P[U.ALL + '?page=3'] = page(C1, '[["IRL","Irish plc","x",7e9],["CBOE","Cboe","x",9e8]]', 6); R, how = run()
ok(own_asked() == [] and R['CBOE']['lastsale'] is None and not any('largest' in u for u in asked), f'below the floor: not asked, and the unstable list is not read: {asked}')
P[U.ALL + '?page=3'] = page(C1, '[["IRL","Irish plc","x",7e9],["CBOE","Cboe","x",1e9]]', 6); R, how = run()
ok(own_asked() == [U.ALL + 'cboe/'] and R['CBOE']['lastsale'] == 350.5, 'the night it reaches the floor it is read, with no list of names to update')
P[U.ALL + '?page=3'] = page(C1, '[["IRL","Irish plc","x",7e9],["CBOE","Cboe","x",null]]', 6); P[U.ALL + 'cboe/'] = own('CBOE'); R, how = run()
ok(R['CBOE']['marketCap'] == 8e9 and R['CBOE']['lastsale'] == 350.5, 'a blank market value is read from its own page')
P[U.ALL + 'cboe/'] = own('CBOE', cap='null'); ok('no market value: CBOE' in run()[1], 'still blank: named')
P.update(P2); P[U.ALL + 'cboe/'] = own('CBOE', p='null'); ok('no price: CBOE' in run()[1], 'no price on its own page: named')
P[U.ALL + 'cboe/'] = own('CBOE', td='2026-11-30'); P[U.EXCHANGES[0]] = page(C2, '[["USA","Usa, Inc.",3e9,10],["IRL","Irish plc",7e9,20],["ADR","Adr PLC",5e9,null]]', 3); P[U.ALL + 'adr/'] = own('ADR', p='30')
R, how = run(); ok(R['ADR']['lastsale'] == 30 and 'last traded before 2026-12-21: CBOE (2026-11-30)' in how, how)
P[U.EXCHANGES[0]] = P2[U.EXCHANGES[0]]; P[U.ALL + 'cboe/'] = own('XYZ'); refuses(run, 'is for XYZ (XYZ), not CBOE')
def gone(u):
    if u.endswith('cboe/'): raise MF.Incomplete(f'{u}: HTTP 404')
    return get(u)
refuses(lambda: real(1e9, get=gone, inc=inc), 'HTTP 404'); P.update(P2)
P[U.ALL] = page(C1, '[["USA","Usa, Inc.","x",3e9],["BF.B","Brown","x",4e9]]', 5)
P[U.ALL + '?page=2'] = page(C1, '[["ADR","Adr PLC","x",5e9],["PIPE","Pipe L.P.","x",6e9]]', 5); refuses(run, '6 different stocks, its own total is 5'); P.update(P2)

def boom(m): raise MF.Incomplete('down')
U.rows = boom; nas = [dict(symbol='IRL', name='Irish plc Ordinary Shares', marketCap='7,000,000,000', lastsale='$20', country='United States')]
MF.screener_rows = lambda fetch=None: (nas, 'whole'); incd = U.incorporated; U.incorporated = inc
r, how, lst = MF.us_rows()
ok(r[0]['country'] == 'L2' and lst != MF.NASDAQ and 'down' in how, 'Nasdaq fallback: same US test, its own list name')
def nas_down(fetch=None): raise MF.Blocked('403')
MF.screener_rows = nas_down; refuses(MF.us_rows, 'no stock list tonight'); U.incorporated = incd

# where a company is incorporated: record, else the latest cover page; kept for the quarter; a failed read is not an answer
calls = []
def sec(u):
    calls.append(u)
    if 'CIK0000000001' in u: return json.dumps(dict(stateOfIncorporation='DE'))
    if 'CIK0000000009' in u: raise OSError('timeout')
    if 'submissions' in u: return json.dumps(dict(stateOfIncorporation='', filings=dict(recent=dict(form=['4', '8-K', '10-K'], accessionNumber=['0-0-1', '0-0-2', '0-0-3'], isInlineXBRL=[0, 1, 1]))))
    if '002' in u: raise urllib.error.HTTPError(u, 404, 'x', {}, None)
    return '<td class="pl"><a>Entity Incorporation, State or Country Code</a></td>\n<td class="text">E9<span></span></td>'
f = os.path.join(tempfile.mkdtemp(), 'inc.json')
refuses(lambda: U.incorporated([1, 2, 9], '2026-12-22', f, sec), 'where 1 companies')
code, bad = U.incorporated([1, 2], '2026-12-22', f, sec)
ok(code == {1: 'DE', 2: 'E9'} and not bad and '10-K' in json.load(open(f))['2']['by'], (code, bad))
d = json.load(open(f)); d['3'] = dict(code=None, by='not stated', read='2026-12-22'); json.dump(d, open(f, 'w'))
ok(U.incorporated([3], '2026-12-23', f, sec)[0] == {3: 'E9'}, 'a company that stated nothing is asked again the next night')
calls.clear(); U.incorporated([1, 2], '2026-12-31', f, sec); ok(not calls, 'same quarter: from the file')
U.incorporated([1], '2027-01-04', f, sec); ok(len(calls) == 1, 'next quarter: read again')
d = json.load(open(f)); d['9'] = dict(code='DE', by='x', read='2026-12-22'); json.dump(d, open(f, 'w'))
code, bad = U.incorporated([1, 9], '2027-01-05', f, sec); ok(code == {1: 'DE', 9: 'DE'} and list(bad) == [9] and json.load(open(f))['9']['read'] == '2026-12-22', 'a failed re-read keeps the last answer and is asked again next night')

# both medians on one list
MF.SERIES = os.path.join(tempfile.mkdtemp(), 'm.json')
json.dump(dict(series={'2026-12-16': dict(median_yield=.05, median_ev_fcf=20.0, by_list=dict(stockanalysis=dict(median_yield=.05, median_ev_fcf=25.0))),
                       '2026-12-21': dict(list='stockanalysis', median_yield=.05, median_ev_fcf=26.0, n_valid=5), '2026-12-22': dict(list='other', median_yield=.05, median_ev_fcf=30.0, n_valid=5)}), open(MF.SERIES, 'w'))
r, e = mr.market_ratio('2026-12-16', '2026-12-16', ev=True); ok(r['ratio'] == 1, e)
r, e = mr.market_ratio('2026-12-16', '2026-12-21', ev=True); ok(r['ratio'] == (1 / 25.0) / (1 / 26.0), 'the struck night on the new list, not 26 / 20')
r, e = mr.market_ratio('2026-12-16', '2026-12-22', ev=True); ok(r is None and 'other stock list' in e, 'no struck median on that list: refused')
# a refused list, end to end: every reader stops, its last file stays as it was, and the leg uses the last entry with its date, then refuses
import short_interest as SI, cw_spread as CW
tmp = tempfile.mkdtemp(); U.rows = boom; MF.screener_rows = nas_down
def stops(f, files, word):
    before = [open(x, 'rb').read() for x in files]; err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(err): f()
    except SystemExit as e: said = f'{e.code} {err.getvalue()}'
    else: raise AssertionError(f'{word}: should stop')
    ok(e_nonzero(said) and word in said and 'no stock list tonight' in said and before == [open(x, 'rb').read() for x in files], said)
e_nonzero = lambda said: not said.startswith(('0 ', 'None '))
json.dump(dict(series={'2026-12-16': dict(list='stockanalysis', median_yield=.05, median_ev_fcf=25.0), '2026-12-21': dict(list='stockanalysis', median_yield=.05, median_ev_fcf=26.0, n_valid=5)}), open(MF.SERIES, 'w'))
stops(lambda: MF.run('2026-12-22'), [MF.SERIES], 'series not written')
r, e = mr.market_ratio('2026-12-16', '2026-12-22', ev=True); ok(r['now_date'] == '2026-12-21' and r['flags'] == ['market median from 2026-12-21 (no 2026-12-22 entry)'], (r, e))
r, e = mr.market_ratio('2026-12-16', '2026-12-28', ev=True); ok(r['now_date'] == '2026-12-21', e)
r, e = mr.market_ratio('2026-12-16', '2026-12-29', ev=True); ok(r is None and '8 days before 2026-12-29' in e, (r, e))
for M, old, argv in ((SI, dict(settle_date='2026-11-30'), ['x', '--settle', '2026-12-15']), (CW, dict(as_of='2026-12-14'), ['x', '2026-12-22'])):
    M.OUT, M.ARCH = os.path.join(tmp, M.__name__ + '.json'), tmp; json.dump(old, open(M.OUT, 'w'))
    SI.finra = lambda *a, **k: ([dict(symbolCode='USA', marketClassCode='NYSE')], 1); CW.risk_free = lambda: .04; sys.argv = argv
    stops(M.main, [M.OUT], 'keeping the old file')
print(f'test_us_list: {n} checks pass')
