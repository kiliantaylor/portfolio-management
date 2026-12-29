"""Tests for book_sync.py (RULES 32) on a copy of fill_intake.py and a small trades.json; GitHub is stubbed.
python3 test_book_sync.py"""
import importlib.util, json, os, shutil, sys, tempfile

SRC = os.path.dirname(os.path.abspath(__file__))


def setup(trades):
    d = tempfile.mkdtemp(); v = os.path.join(d, 'valuation'); os.makedirs(os.path.join(v, 'data'))
    for f in ('book_sync.py', 'settings_repo.py', 'fill_intake.py', 'shared_json.py', 'keep_order.py'): shutil.copy(os.path.join(SRC, f), v)
    # fill_intake refuses to run from a copy (home_guard, RULES 37; tested in test_home_guard.py). This test copies it on
    # purpose to fold into a scratch trades.json, so the scratch folder gets a home_guard that lets its own copy run.
    open(os.path.join(v, 'home_guard.py'), 'w').write('def check(path): pass\n')
    json.dump({'trades': trades}, open(os.path.join(v, 'data', 'trades.json'), 'w'))
    spec = importlib.util.spec_from_file_location('bs_' + os.path.basename(d), os.path.join(v, 'book_sync.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m, v


FILL = {'symbol': 'T', 'side': 'sell', 'shares': 24, 'price': 23.16, 'date': '2026-11-30', 'note': '', 'entered_at': '2026-11-30T16:30:24Z'}
OLD = {'date': '2026-11-24', 'symbol': 'T', 'side': 'buy', 'shares': 50, 'price': 22.0, 'fees': 0.0, 'fill_id': 'old1'}


def test_folds_missing_fill():
    m, v = setup([OLD]); m.fetch_fills = lambda: {'new1': FILL}
    T = m.trades()
    assert [t['fill_id'] for t in T] == ['old1', 'new1'] and T[1]['folded_by'] == 'book_sync' and T[1]['shares'] == 24


def test_idempotent_and_cached():
    m, v = setup([OLD]); calls = []
    m.fetch_fills = lambda: calls.append(1) or {'new1': FILL}
    m.sync(); m.sync(); r = m.sync(force=True)
    assert len(calls) == 2 and r['logged'] == []
    assert sum(t['fill_id'] == 'new1' for t in json.load(open(os.path.join(v, 'data', 'trades.json')))['trades']) == 1


def test_unreachable_refuses():
    m, v = setup([OLD])
    def boom(): raise m.StaleBookError('BOOK-STALE: cannot read the page fills on GitHub: offline')
    m.fetch_fills = boom
    try: m.trades(); assert False
    except m.StaleBookError as e: assert 'BOOK-STALE' in str(e)


def test_rejected_fill_refuses():
    m, v = setup([OLD]); m.fetch_fills = lambda: {'bad1': {**FILL, 'side': 'short'}}
    try: m.sync(force=True); assert False
    except m.StaleBookError as e: assert 'bad1' in str(e) and 'bad side' in str(e)


def test_page_removal_mirrored_nightly_kept():
    m, v = setup([OLD]); m.fetch_fills = lambda: {'new1': FILL, 'new2': {**FILL, 'shares': 5}}
    m.sync(force=True)
    m.fetch_fills = lambda: {}
    m.removed_on_page = lambda fid: fid == 'new2'  # new2 removed on the page, new1 cleared by the nightly fold
    r = m.sync(force=True)
    T = json.load(open(os.path.join(v, 'data', 'trades.json')))['trades']
    assert r['removed'] == ['new2'] and [t['fill_id'] for t in T] == ['old1', 'new1']
    assert T[1]['folded_by'].startswith('book_sync, kept')
    m.removed_on_page = lambda fid: (_ for _ in ()).throw(AssertionError('settled rows are not re-checked'))
    m.sync(force=True)


def test_slice_exempt():
    m, v = setup([OLD]); open(os.path.join(os.path.dirname(v), 'slice.json'), 'w').write('{}')
    m.fetch_fills = lambda: (_ for _ in ()).throw(AssertionError('no GitHub call in the live slice'))
    assert len(m.trades()) == 1


if __name__ == '__main__':
    fails = 0
    for k, f in list(globals().items()):
        if k.startswith('test_'):
            try: f(); print('ok  ', k)
            except Exception as e: fails += 1; print('FAIL', k, repr(e))
    sys.exit(1 if fails else 0)
