"""nasdaq_chain.fetch on a cached empty Nasdaq answer (12-07: lastTrade None, 0 rows; the TypeError turned the 9:55 AM ET
live run red): it retries with a fresh URL and reads the chain, or fails with a plain 'empty chain' error after 3 tries."""
import io, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nasdaq_chain as n

EMPTY = {'data': {'totalRecord': 0, 'lastTrade': None, 'table': None, 'filterlist': None}}
FULL = {'data': {'lastTrade': 'LAST TRADE: $308.89 (AS OF DEC 7, 2026 10:35 AM ET)', 'table': {'rows': [
    {'expirygroup': 'December 18, 2026'},
    {'strike': '300.00', 'c_Bid': '12.1', 'c_Ask': '12.5', 'p_Bid': '3.0', 'p_Ask': '3.2',
     'drillDownURL': '/market-activity/stocks/amat/option-chain/call-put-options/amat--261218c00300000'}]}}}


def run(answers):
    urls = []
    def fake(req, timeout=None):
        urls.append(req.full_url); return io.BytesIO(json.dumps(answers[min(len(urls), len(answers)) - 1]).encode())
    n.urllib.request.urlopen, n.time.sleep = fake, lambda s: None
    try: return n.fetch('2026-12-07', 'AMAT'), urls
    except ValueError as e: return e, urls


j, urls = run([EMPTY, FULL])
assert len(urls) == 2 and len(set(urls)) == 2 and all('&_=' in u for u in urls), urls
d = j['data']; assert d['close'] == 308.89 and d['last_trade_time'] == '2026-12-07T10:35:00' and len(d['options']) == 2, d
e, urls = run([EMPTY])
assert isinstance(e, ValueError) and 'empty chain 3 times' in str(e) and len(urls) == 3, (e, urls)
print('test_nasdaq_chain ok')
