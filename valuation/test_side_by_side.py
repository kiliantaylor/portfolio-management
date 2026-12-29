"""side_by_side.py: every case runs, one case's changes don't reach another, and any failed case fails the test. python3 test_side_by_side.py"""
import contextlib, io, os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import side_by_side as S
T = tempfile.mkdtemp(); V = [0]


def case(n, end=None):
    def f():
        assert V == [0]; V[0] = n; open(f'{T}/{n}', 'w').close()
        if end is not None: end()
    return f'case{n}', f


def stop(code): return lambda: sys.exit(code)
def wrong(): assert 0, 'wrong figure'
def killed(): os.kill(os.getpid(), 9)


S.run([case(i) for i in range(9)] + [case(9, stop(0))], 3); assert sorted(os.listdir(T)) == [str(i) for i in range(10)] and V == [0]
for n, end in enumerate((wrong, killed, stop(1), stop('a message')), 20):
    said = io.StringIO()
    try:
        with contextlib.redirect_stderr(said): S.run([case(n, end), case(n + 10)], 1)
    except SystemExit as e: assert e.code == 1 and f'1 of 2 cases failed: case{n}\n' in said.getvalue(), said.getvalue()
    else: raise AssertionError(f'case {n} failed and the run passed')
    assert os.path.exists(f'{T}/{n + 10}')  # the cases after a failed one still run
try: S.run([]); raise AssertionError('no cases passed')
except ValueError: pass
t = time.time(); S.run([(str(i), lambda: time.sleep(.5)) for i in range(6)], 6); assert time.time() - t < 1.5  # side by side: 3 s in turn
print('test_side_by_side ok')
