"""Tests for zacks_basis_io.py: per-name merge."""
import json, os, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zacks_basis_io as io


def test_concurrent_updates_keep_every_name():
    d = tempfile.mkdtemp(); p = os.path.join(d, 'zb.json')
    json.dump({f'S{i}': {'n': 0} for i in range(8)}, open(p, 'w'))
    def bump(s):
        for _ in range(10): io.update(s, lambda e: e.update(n=e['n'] + 1), p)
    T = [threading.Thread(target=bump, args=(f'S{i}',)) for i in range(8)]
    for t in T: t.start()
    for t in T: t.join()
    D = json.load(open(p))
    assert all(D[f'S{i}']['n'] == 10 for i in range(8)), D
    assert not os.path.exists(p + '.lock')


def test_changed_in_between():
    """Another thread saves the same name while fn works: fn runs again on the newer entry."""
    d = tempfile.mkdtemp(); p = os.path.join(d, 'zb.json'); json.dump({'A': {'n': 0}}, open(p, 'w')); seen = []
    def fn(e):
        seen.append(dict(e))
        if len(seen) == 1: io.update('A', lambda x: x.update(m=1), p)
        e['n'] = 5
    assert io.update('A', fn, p) == {'n': 5, 'm': 1} == json.load(open(p))['A'] and len(seen) == 2


if __name__ == '__main__':
    test_concurrent_updates_keep_every_name(); test_changed_in_between(); print('ok')
