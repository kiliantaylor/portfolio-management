"""Tests for book_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_book_check.py"""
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
# 12-18: a thread title or other link text names a destination, not the book; the rest of the message is still checked
book(('a', '2026-11-24', 'T', 'buy', 100, 22.0), ('b', '2026-11-24', 'NFLX', 'buy', 35, 58.0), ('c', '2026-11-25', 'AMAT', 'buy', 10, 200.0))
m.check('Bash', B, 's7', OK)   # a fresh session's first look at this book
assert m.check(POST, {'text': 'Reminder: [Add reported quarters to AMAT model](#cmsg_01AbC) is due Sunday.'}, 's7', STALE) is None   # allow
assert m.check(POST, {'text': 'Merged in [PR 179 for NFLX](https://github.com/x/y/pull/179).'}, 's7', STALE) is None                # allow
r = m.check(POST, {'text': 'See [Add reported quarters to AMAT model](#cmsg_01AbC). Sell 5 AMAT.'}, 's7', STALE); assert r and 'AMAT' in r, r   # refuse
r = m.check(POST, {'text': 'AMAT model: add reported quarters.'}, 's7', STALE); assert r and 'BOOK-STALE' in r, r                       # refuse
# other tools and sessions without the project folder are not checked
assert m.check('Read', {'file_path': '/x'}, 's1', STALE) is None
os.remove(os.path.join(V, 'book_sync.py')); assert m.check(POST, {'text': 'Sell T'}, 's9', STALE) is None
print('book_check tests passed')
