"""Tests for book_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_book_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
V = tempfile.mkdtemp(); os.makedirs(os.path.join(V, 'data')); open(os.path.join(V, 'book_sync.py'), 'w').write('')
os.environ['BOOK_CHECK_VAL_DIR'] = V; os.environ['BOOK_CHECK_STATE_DIR'] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import book_check as m

def book(*rows): json.dump({'trades': [dict(zip(('fill_id', 'date', 'symbol', 'side', 'shares', 'price'), r)) for r in rows]},
                           open(os.path.join(V, 'data', 'trades.json'), 'w'))
OK = lambda: None
STALE = lambda: 'BOOK-STALE: cannot read the page fills on GitHub: offline'
B = {'command': 'python3 allocate.py 2026-11-30'}
POST = 'mcp__hearthbot__post_message'

book(('a', '2026-11-24', 'T', 'buy', 100, 22.0), ('b', '2026-11-24', 'NFLX', 'buy', 35, 58.0))
assert m.check('Bash', B, 's1', OK) is None                     # first look: recorded, allowed
assert m.check(POST, {'text': 'Sell 36 T'}, 's1', OK) is None   # unchanged book
book(('a', '2026-11-24', 'T', 'buy', 100, 22.0), ('b', '2026-11-24', 'NFLX', 'buy', 35, 58.0), ('c', '2026-11-30', 'T', 'sell', 24, 23.16))
r = m.check('Bash', B, 's1', OK); assert r and r.startswith('BOOK CHANGED') and 'sell 24 T' in r, r
assert m.check('Bash', B, 's1', OK) is None                     # refused once, then the session has seen it
r = m.check(POST, {'text': 'x'}, 's2', OK); assert r is None    # another session's first look
# stale: messages about the book refused, Bash and unrelated messages pass
assert m.check('Bash', B, 's1', STALE) is None
r = m.check(POST, {'text': 'NFLX is at 23 shares'}, 's1', STALE); assert r and 'BOOK-STALE' in r and 'NFLX' in r
r = m.check('mcp__hearthbot__request_decision', {'question': 'Trim the vol cap?'}, 's1', STALE); assert r and 'BOOK-STALE' in r
assert m.check(POST, {'text': 'The PR is merged.'}, 's1', STALE) is None
# NO GITHUB HERE (coordinator): fall back to the GitHub-checked book_sync stamp, refuse a stale one
import hashlib, time
def stamp(age, sha=None, fills=()):
    t = open(os.path.join(V, 'data', 'trades.json'), 'rb').read()
    json.dump({'checked_at': 'x', 'checked_ts': time.time() - age, 'trades_sha256': sha or hashlib.sha256(t).hexdigest(),
               'page_fills': list(fills)}, open(os.path.join(V, 'data', 'book_sync.json'), 'w'))
MSG = {'text': 'Upcoming: NFLX reports Jan 20; T holds 76 shares.'}
r = m.check(POST, MSG, 's1', STALE); assert r and 'no usable book_sync stamp' in r, r   # no stamp at all: refused
stamp(30)
assert m.check(POST, MSG, 's1', STALE) is None                          # fresh stamp, same book: allowed
stamp(30, fills=['c']); assert m.check(POST, MSG, 's1', STALE) is None  # its page fills are all folded
r = m.check(POST, MSG, 's1', lambda: 'BOOK-STALE: book_sync.py timed out reading the page fills'); assert r is None
stamp(m.STAMP_MAX_AGE + 5)                                              # truly stale: refused, age named
r = m.check(POST, MSG, 's1', STALE); assert r and 'BOOK-STALE' in r and 'min old' in r and 'NFLX' in r, r
assert 'add_repo' in r, r                                                # names the route that ends the hold
json.dump({'thread_id': 'cmsg_X1'}, open(os.path.join(V, 'data', 'book_stamp_thread.json'), 'w'))
r = m.check(POST, MSG, 's1', STALE); assert r and 'message_thread thread_id cmsg_X1' in r and 'refresh book stamp' in r, r
# the sentence the refusal itself prescribes passes (2026-12-08 coordinator refusal); naming a held name beside it does not
for ok in ("I can't check the book right now.", 'The book cannot be checked right now; the PR is merged.',
           "I couldn't confirm the book is current, so no share counts here."):
    assert m.check(POST, {'text': ok}, 's1', STALE) is None, ok
r = m.check(POST, {'text': "I can't check the book right now. Sell 23 NFLX."}, 's1', STALE); assert r and 'NFLX' in r, r
r = m.check(POST, {'text': 'The book cannot be checked right now; the T update is done.'}, 's1', STALE); assert r and 'T' in r, r
stamp(30, sha='0' * 64)                                                 # trades.json edited after the stamp
r = m.check(POST, MSG, 's1', STALE); assert r and 'changed after' in r, r
stamp(30, fills=['c', 'zz'])                                            # a page fill the book lacks
r = m.check(POST, MSG, 's1', STALE); assert r and "missing from trades.json: ['zz']" in r, r
stamp(-3600)                                                            # a stamp from the future is not trusted
r = m.check(POST, MSG, 's1', STALE); assert r and 'BOOK-STALE' in r, r
open(os.path.join(V, 'data', 'book_sync.json'), 'w').write('{')         # unreadable stamp
r = m.check(POST, MSG, 's1', STALE); assert r and 'no usable book_sync stamp' in r, r
stamp(30)                                                               # fresh stamp never excuses other failures
r = m.check(POST, MSG, 's1', lambda: 'BOOK-STALE: fills on the page that fill_intake rejects: q1 bad price'); assert r and 'fill_intake' in r, r
r = m.check(POST, MSG, 's1', lambda: "BOOK-STALE: page fills still missing from trades.json after the fold: ['q2']"); assert r and 'q2' in r, r
# other tools and sessions without the project folder are not checked
assert m.check('Read', {'file_path': '/x'}, 's1', STALE) is None
os.remove(os.path.join(V, 'book_sync.py')); assert m.check(POST, {'text': 'Sell T'}, 's9', STALE) is None
# TYPED HOLDINGS (2026-12-23): a list like the one that caused it (made-up counts), right or wrong, is refused; other lists are not
NM = {'T', 'KO', 'DIS', 'PEP', 'NVDA', 'CAT', 'XOM'}; H = lambda t: m.typed_holdings(t, NM, '2026-12-23')
for bad in ("held={'T':50,'KO':7,'DIS':12,'PEP':5,'NVDA':20,'CAT':40,'XOM':4}", "held={'T':50,'KO':7,'DIS':12,'PEP':5,'NVDA':30,'CAT':40,'XOM':8}",
            "holdings = {'NVDA': 20}", 'NVDA_shares = 20', 'shares_nvda = 20', 'held = dict(T=50, NVDA=30)', "pos = {'NVDA': {'cost': 4100.0, 'shares': 30}}", "my_positions = {\n  'T': 50,\n  'NVDA': 30,\n}",
            "# book as of 2026-12-23\nheld = {'NVDA': 30}", "current_shares = {'NVDA': 30}", "held_now = {'NVDA': 20}", "live_positions = {'NVDA': 20}", "book = {'AMZN': {'px': 1}, 'NVDA': {'cost': 1.5, 'shares': 30}}", 'python3 -c "held={\\"NVDA\\": 20}"'):
    assert H(bad), bad
for good in ("target_shares = {'NVDA': 20}", "sizes = {'NVDA': 20, 'T': 50}", "prices = {'NVDA': 120.0, 'T': 25.5}", "held_weight = {'NVDA': 0.045}", "diluted_shares = {'NVDA': 24300}", "held = {p['symbol']: p['shares'] for p in book.load()['positions']}",
             "# book as of 2026-12-01\nheld = {'NVDA': 30}", "held = {'AMZN': 4}", "print('NVDA shares: 30')", "weeks = {'NVDA': 3}", "trim_shares = {'NVDA': 5}", "buy_shares = {'T': 10}", "trade_shares = dict(T=17)", "book_value = {'T': 17}", "sold_shares = {'NVDA': 5}", "orders = {'NVDA': {'shares': 5}}", "target_shares = {'NVDA': {'shares': 14}}", 'NVDA_trim_shares = 5'):
    assert not H(good), good
open(os.path.join(V, 'book_sync.py'), 'w').write(''); book(('a', '2026-08-03', 'NVDA', 'buy', 30, 150.0))
W_ = lambda f, t: m.check('Write', {'file_path': f, 'content': t}, 's9', OK)
assert 'TYPED HOLDINGS' in W_('/x/size.py', 'NVDA_shares = 20') and W_('/x/test_size.py', 'NVDA_shares = 20') is None and W_('/x/notes.md', 'NVDA_shares = 20') is None
assert 'TYPED HOLDINGS' in m.check('Edit', {'file_path': '/x/size.py', 'new_string': 'NVDA_shares = 20'}, 's9', OK)
r = m.check('Bash', {'command': "python3 -c 'held={\"NVDA\": 20}'"}, 's9', OK); assert r and 'book.load()' in r, r
for c in ("cat > /x/test_size.py <<'E'\nheld={'NVDA': 30}\nE", "python3 - <<'E'\np='test_size.py'; s=open(p).read(); s+=\"held={'NVDA': 30}\"; open(p,'w').write(s)\nE"): assert m.check('Bash', {'command': c}, 's9', OK) is None, c
for c in ("cat > /x/size.py <<'E'\nheld={'NVDA': 30}\nE\npython3 test_size.py", "python3 - <<'E'\nheld={'NVDA': 30}\nprint(held)\nE"): assert 'TYPED' in (m.check('Bash', {'command': c}, 's9', OK) or ''), c
_p = os.path.join(V, 'past.py'); open(_p, 'w').write('# book as of 2026-12-01\n'); assert m.check('Edit', {'file_path': _p, 'new_string': "held = {'NVDA': 20}"}, 's9', OK) is None
# LIVE BOOK: whatever book.load() returns is what the auditor gets; unreadable is said, no project folder means no section
assert m.live_section() == ''
P_ = dict(symbol='NVDA', shares=30, cost_basis=4100.0, price=120.0, price_date='2026-12-22', market_value=3600.0, lots=[dict(shares=1, date='2026-08-03', price=210.4, hold_from='2026-07-01', wash_from='2026-08-20'), dict(shares=29, date='2026-08-10', price=134.12, hold_from='2026-08-10')])
B_ = dict(positions=[P_], cash_in_account=3000.0, cash_to_deploy_external=7000.0, external_cash_gross=7500.0, tax_set_aside=500.0, totals=dict(equities_market_value=10000.0), realized=[dict(date='2026-05-05', symbol='MMM', shares=4, gain=1000.5, long_term=True)])
open(os.path.join(V, 'book.py'), 'w').write(f'def load(): return {B_!r}\n'); open(os.path.join(V, 'book_sync.py'), 'w').write("def trades(): return [dict(date='2026-08-10', side='buy', shares=29, symbol='NVDA', price=134.12)]\n")
os.makedirs(os.path.join(V, 'runs', '2026-12-22', 'NVDA')); json.dump({'base_shares': 20}, open(os.path.join(V, 'runs', '2026-12-22', 'NVDA', 'decider.json'), 'w'))
s_ = m.live_section()
for x in ('NVDA: holds 30 shares', "sizing run's size (not a holding): 20 shares", '1 bought 2026-08-03, cost $210.40 a share (more than was paid', 'Whole book: $20,500.00 (48.8% in stocks); without the tax set aside $20,000.00 (50.0% in stocks)', 'The account alone, stocks and its cash without the outside cash: $13,000.00',
          '2026-08-10 buy 29 NVDA at $134.12', '2026-05-05 MMM 4 sh +1,000.50 long-term'): assert x in s_, (x, s_)
# no GitHub here (the project chat): the stamp check() accepts for 10 minutes also serves the auditor; an older one does not
json.dump({'trades': [dict(fill_id='a', symbol='NVDA', side='buy', shares=30, date='2026-08-03', price=150.0)]}, open(os.path.join(V, 'data', 'trades.json'), 'w'))
open(os.path.join(V, 'book_sync.py'), 'w').write("_DONE = False\ndef trades():\n    if not _DONE: raise RuntimeError('BOOK-STALE: cannot read the page fills on GitHub (x): gh:\\nno login')\n    return []\n")
stamp(300); assert 'NVDA: holds 30 shares' in m.live_section(), m.live_section()
stamp(m.STAMP_MAX_AGE + 5); assert 'could not be read' in m.live_section()
open(os.path.join(V, 'book.py'), 'w').write("def load(): raise SystemExit('BOOK-STALE: offline')\n"); s_ = m.live_section(); assert 'could not be read: BOOK-STALE: offline' in s_ and 'unchecked' in s_, s_

print('book_check tests passed')
