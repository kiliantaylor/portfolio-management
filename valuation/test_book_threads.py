"""book_sync.py on trades.json when more than one thread changes it. python3 test_book_threads.py"""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, threading, time
SRC = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True
FILES = ('book_sync.py', 'settings_repo.py', 'fill_intake.py', 'shared_json.py', 'cli_words.py', 'keep_order.py')
OLD = dict(date='2026-11-24', symbol='T', side='buy', shares=50, price=22.0, fees=0.0, fill_id='old1')
FILL = dict(symbol='T', side='buy', shares=10, price=19.9, date='2026-12-03', note='', entered_at='x')


class P:
    """A small project of its own. page: the fills on the page."""
    def __init__(self, page=None):
        self.v = os.path.join(tempfile.mkdtemp(), 'valuation'); os.makedirs(self.v + '/data')
        for f in FILES: shutil.copy(os.path.join(SRC, f), self.v)
        open(self.v + '/home_guard.py', 'w').write('def check(path): pass\n')
        self.t = self.v + '/data/trades.json'
        json.dump(dict(trades=[OLD]), open(self.t, 'w'), indent=1)
        self.page(page or {}); self.s = 45; self.age()

    def page(self, fills): self.fills = fills; json.dump(fills, open(self.v + '/page.json', 'w'))
    def age(self): os.utime(self.t, (time.time() - 100,) * 2)  # past the wait for another machine's save

    def py(self, code, *a, ok=True):
        pre = ("import sys, json, os; sys.path.insert(0, %r); sys.argv = ['x'] + sys.argv[1:]; import book_sync as B, shared_json as J; B.commit = lambda m: None; "
               "B.fetch_fills = lambda: json.load(open(%r)); B.removed_on_page = lambda f: True; J.SETTLE = %d\n") % (self.v, self.v + '/page.json', self.s)
        r = subprocess.run([sys.executable, '-B', '-c', pre + code, *a], capture_output=True, text=True, cwd=self.v)
        assert not ok or not r.returncode, r.stderr[-1500:]
        return r

    def trades(self): return json.loads(self.py("B.exempt() or B.sync(force=True); print(json.dumps(B.trades()))").stdout.splitlines()[-1])
    def shares(self): return sum(t['shares'] for t in self.trades() if t['date'] > '2026-12-01')
    def by_hand(self, f): d = json.load(open(self.t)); f(d['trades']); json.dump(d, open(self.t, 'w'), indent=1); self.s = 0  # no wait for another machine's save


def test_same_fill_folded_twice():
    p = P(page={'a': FILL, 'b': dict(FILL, shares=3)}); th = [threading.Thread(target=p.trades) for _ in range(4)]; [t.start() for t in th]; [t.join() for t in th]; assert p.shares() == 13
    p = P(); p.py("D = J.load(B.TRADES); D['trades'] += [dict(date='2026-12-03', symbol='T', side='buy', shares=10, price=19.9, fees=0.0, fill_id='a', **k) for k in ({}, {'folded_by': 'book_sync'})]; J.save(D)")
    p.page({'a': FILL}); assert p.shares() == 10


def test_fill_added_during_removal():
    p = P(page={'a': FILL}); p.trades(); p.page({}); code = "def rem(f):\n    D = J.load(B.TRADES); D['trades'].append(dict(date='2026-12-04', symbol='T', side='buy', shares=7, price=1.0, fees=0.0, fill_id='z')); J.save(D); return True\nB.removed_on_page = rem\nB.sync(force=True)"
    p.py(code); assert [t['fill_id'] for t in json.load(open(p.t))['trades']] == ['old1', 'z']


def test_fill_folded_after_page_was_read():
    """Another run folds a fill entered after this run read the page: it is no removal."""
    p = P(); code = "new = json.load(open(%r))\ndef old():\n    B.fold(new, set()); return {}\nB.fetch_fills = old\nB.sync(force=True)" % (p.v + '/page.json')
    p.page({'a': FILL}); p.py(code); assert [t['fill_id'] for t in json.load(open(p.t))['trades']] == ['old1', 'a']
    p.page({}); assert p.shares() == 0  # taken off the page later: goes


def test_edits_by_hand():
    p = P(page={'a': FILL}); p.trades(); p.by_hand(lambda T: (T[0].update(price=22.5), T[1].update(price=19.5))); T = p.trades(); assert [t['price'] for t in T] == [22.5, 19.5]
    for add in (False, True):  # an old copy put back, without the newest fill
        p = P(); old = open(p.t).read(); p.page({'a': FILL}); p.trades(); open(p.t, 'w').write(old); p.by_hand(lambda T: T.append(dict(OLD, fill_id='hand', date='2026-12-05')) if add else T.append(T.pop()) or T[0].update(fees=1.0))
        r = p.py("B.trades()", ok=False); assert r.returncode and 'BOOK-STALE' in r.stderr and 'take' in r.stderr, (add, r.stderr[-300:])
        codes = list(json.loads(p.py("print(json.dumps(J.load(B.TRADES).held))").stdout.splitlines()[-1])); p.py(f"J.settle(B.TRADES, {codes!r}, False)"); assert p.trades()


def test_page_copy():
    p = P(page={'a': FILL}); open(os.path.join(os.path.dirname(p.v), 'slice.json'), 'w').write('{}'); q = p.v + '/f.json'; json.dump(dict(id='a', data=dict(FILL, status='new')), open(q, 'w'))
    subprocess.run([sys.executable, '-B', 'fill_intake.py', q], cwd=p.v, check=True, capture_output=True); assert p.shares() == 10 and not os.path.exists(p.t + '.d')


if __name__ == '__main__':
    import concurrent.futures as cf, traceback
    T = [(k, f) for k, f in list(globals().items()) if k.startswith('test_')]; bad = 0
    with cf.ThreadPoolExecutor(4) as X:
        for (k, _), r in zip(T, [X.submit(f) for _, f in T]):
            e = r.exception(); print('FAIL' if e else 'ok', k); bad += bool(e)
            if e: traceback.print_exception(e)
    sys.exit(bool(bad))
