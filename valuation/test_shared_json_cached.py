"""shared_json.py inside a script that uses the project's read cache (fscache.py) and inside a trial run (sizing_dry.py's overlay).
Incident 2026-12-22: load() stopped with "UnsupportedOperation: fileno" under the read cache, which build_report.py uses."""
import json, os, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import shared_json as J
OTHER = "import sys; sys.path.insert(0, sys.argv[1]); import shared_json as J; D = J.load(sys.argv[2], depth=1); D[sys.argv[3]] = 1; J.save(D)"


def other(p, k): subprocess.run([sys.executable, '-B', '-c', OTHER, HERE, p, k], check=True)


def main():
    import fscache
    d = tempfile.mkdtemp(); fscache.install(d); p = os.path.join(d, 'r.json'); json.dump({'a': 0}, open(p, 'w'))
    D = J.load(p, depth=1); assert D == {'a': 0}; other(p, 'b')  # a save by another process after this one has read and listed
    assert J.load(p, depth=1) == {'a': 0, 'b': 1}
    D['c'] = 1; assert J.save(D) == []; other(p, 'd'); L = J.load(p, depth=1)
    assert L == {'a': 0, 'b': 1, 'c': 1, 'd': 1}, L
    print('ok read cache')

    import sizing_dry
    keep = sizing_dry._canon; sizing_dry._canon = lambda q: os.path.relpath(os.path.abspath(q), d) if os.path.abspath(q).startswith(d + os.sep) else None
    before = {n: open(os.path.join(r, n), 'rb').read() for r, _, f in os.walk(d) for n in f}; ov = sizing_dry.Overlay(tempfile.mkdtemp()); ov.install(); t = time.time()
    try:
        D = J.load(p, depth=1); D['a'] = 7; J.save(D); D = J.load(p, depth=1); assert D['a'] == 7 and D['d'] == 1; D['a'] = 8; J.save(D); assert J.load(p, depth=1)['a'] == 8
    finally: ov.uninstall(); sizing_dry._canon = keep
    assert time.time() - t < J.SETTLE, 'its own save was waited for'
    assert before == {n: open(os.path.join(r, n), 'rb').read() for r, _, f in os.walk(d) for n in f}, 'a trial run changed the real record'
    assert J.load(p, depth=1)['a'] == 0
    print('ok trial run')


if __name__ == '__main__': main()
