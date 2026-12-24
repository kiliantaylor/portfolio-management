"""yahoo_chain.fetch on canned Yahoo answers: reads the close (stamped 16:00 ET), the first expiry from the first answer and the
next expiry from a dated request, keeps only quoted contracts, drops expiries past D's year + 3, and writes Cboe-format rows."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yahoo_chain as y

E1, E2, E_FAR = 1798070400, 1798675200, 1955000000  # 2026-12-24, 2026-12-31, 2031-12 (past 2029-12-31)
Q = {'regularMarketPrice': 328.26, 'regularMarketTime': 1797627601}  # 2026-12-18 16:00:01 ET
def chain(e, calls, puts=()): return {'expirationDate': e, 'calls': list(calls), 'puts': list(puts)}
C1 = {'contractSymbol': 'AMAT261224C00360000', 'bid': 0.85, 'ask': 1.05}
P1 = {'contractSymbol': 'AMAT261224P00300000', 'bid': 2.0, 'ask': 2.2}
DEAD = {'contractSymbol': 'AMAT261224C00900000', 'bid': 0.0, 'ask': 0.0}
C2 = {'contractSymbol': 'AMAT261231C00330000', 'bid': 8.1, 'ask': 8.5}
urls = []
def fake_get(op, url):
    urls.append(url)
    if 'date=' in url:
        assert f'date={E2}' in url, url
        return {'optionChain': {'result': [{'options': [chain(E2, [C2])]}]}}
    return {'optionChain': {'result': [{'quote': Q, 'expirationDates': [E1, E2, E_FAR], 'options': [chain(E1, [C1, DEAD], [P1])]}]}}
y.get = fake_get
d = y.fetch('2026-12-18', 'AMAT', sess=(None, 'CRUMB'))['data']
assert d['close'] == 328.26 and d['last_trade_time'] == '2026-12-18T16:00:00', d
assert [o['option'] for o in d['options']] == ['AMAT261224C00360000', 'AMAT261224P00300000', 'AMAT261231C00330000'], d['options']
assert len(urls) == 2 and all('crumb=CRUMB' in u for u in urls), urls
assert 'yahoo' in d['source']
print('test_yahoo_chain ok')
