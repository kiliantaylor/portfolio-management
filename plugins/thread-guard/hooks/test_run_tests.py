#!/usr/bin/env python3
"""Tests for run_tests.py (a throwaway plugin folder, never the real suite)."""
import testenv  # first
import ast, contextlib, glob, io, json, os, tempfile
import run_tests as R, testrun
d = tempfile.mkdtemp(); R.RESULT = os.path.join(d, 'result.json')
def full(h):
    try: r = json.load(open(R.RESULT))
    except OSError: return None
    return r if r['blobs'] == R.blobs(h) else None   # as merge_check.py reads it
h = os.path.join(d, 'plugin', 'hooks'); os.makedirs(h)
w = lambda n, t: open(os.path.join(h, n), 'w').write(t)
w('a.py', 'x = 1\n'); w('test_a.py', 'print("fine")\n'); w('test_b.py', 'print("why it broke"); raise SystemExit(1)\n')
assert full(h) is None
res, rows = R.run(here=h)
assert res['files'] == 2 and res['failed'] == ['test_b.py'] and 'why it broke' in [r for r in rows if not r['ok']][0]['out']
assert full(h)['failed'] == ['test_b.py'] and R.left(h) == ['b']
w('test_b.py', 'pass\n'); assert full(h) is None and R.left(h) == ['a', 'b'], 'a result of other code is not reused'
R.run(['b'], here=h); assert full(h) is None and R.left(h) == ['a'], 'one test is kept, and is no full run'
R.run(['a'], here=h); assert full(h)['failed'] == [] and full(h)['files'] == 2 and R.left(h) == [], 'one by one, all of them are the full run'
w('a.py', 'x = 2\n'); assert full(h) is None
w('test_b.py', f'open({os.path.join(h, "a.py")!r}, "a").write("# moved")\n'); res = R.run(['b'], here=h)[0]
assert res['unsaved'] == ['test_b.py'] and full(h) is None, 'code that changed during the run has no result'
# every run keeps its record (Kilian 2026-12-24: "make all runs follow a protocol that keeps a record")
def cli(*a):
    o = io.StringIO()
    with contextlib.redirect_stdout(o): rc = R.main(list(a), h)
    return rc, o.getvalue()
n = os.path.join(d, 'ran'); ran = lambda: os.path.getsize(n) if os.path.exists(n) else 0
w('test_b.py', f'open({n!r}, "a").write("x")\n')
os.environ['APPROACH_TRIAL'] = '/tmp/x'
for a in (['--all'], ['b'], []):
    try: R.main(a, h); raise AssertionError('ran where nothing is kept')
    except SystemExit as e: assert 'NOT RUN' in str(e) and not ran()
del os.environ['APPROACH_TRIAL']
assert cli('b')[0] == 0 and ran() == 1
rc, o = cli('--all'); assert rc == 0 and '1 of 2 tests already passed' in o and ran() == 1 and full(h)['failed'] == [], o
rc, o = cli('--all'); assert rc == 0 and '2 of 2' in o and ran() == 1, o
was = R.code_hash; R.code_hash = lambda *a: str(os.urandom(4)); w('a.py', 'x = 3\n'); assert cli('--all')[0] == 0 and full(h)['code'] and not full(h)['failed'], 'a project script saved meanwhile by another thread takes no record away'; R.code_hash = was
main = os.path.join(R.HERE, 'test_glob_args.py')
assert testrun.by_hand(main, {}) == 'glob_args' and not testrun.by_hand(main, {'TG_STARTS': 'x'}) and not testrun.by_hand(main, {}, ['x']) and not testrun.by_hand('/tmp/test_glob_args.py', {}) and not testrun.by_hand(os.path.join(R.HERE, 'run.py'), {})
for p in glob.glob(os.path.join(R.HERE, 'test_*.py')):   # a new test file has to follow it too
    first = min((n for n in ast.walk(ast.parse(open(p, encoding='utf-8').read())) if isinstance(n, (ast.Import, ast.ImportFrom))), key=lambda n: n.lineno)
    assert isinstance(first, ast.Import) and first.names[0].name in ('testenv', 'testrun'), f'{os.path.basename(p)}: its first import must be testenv (or testrun), which keeps the record of a run started by hand'
# a run that is stopped stops at once, with the tests it had started (Kilian 2026-12-24: "THIS BETTER NOT MEAN IF I SAY STOP A THREAD WONT STOP")
import signal, subprocess, sys, time
w('test_b.py', f'import os, time\nopen({n + ".pid"!r}, "w").write(str(os.getpid()))\ntime.sleep(20)\n')
for sig in (signal.SIGTERM, signal.SIGKILL):
    p = subprocess.Popen([sys.executable, '-c', f'import sys; sys.path.insert(0, {R.HERE!r}); import run_tests as R; R.RESULT = {R.RESULT!r}; R.run(["b"], here={h!r})'])
    end = time.time() + 15
    while not (os.path.exists(n + '.pid') and os.path.getsize(n + '.pid')) and time.time() < end: time.sleep(.02)
    pid = int(open(n + '.pid').read()); os.remove(n + '.pid'); p.send_signal(sig); p.wait(); end = time.time() + 3
    alive = lambda: os.path.exists(f'/proc/{pid}/stat') and open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()[0] != 'Z'
    while alive() and time.time() < end: time.sleep(.02)
    assert not alive(), f'a test went on after its run got signal {sig}'
# only the tests of what changed since the last full run (Kilian 2026-12-24: "stop taking so long")
for f in os.listdir(h): os.path.isfile(os.path.join(h, f)) and os.remove(os.path.join(h, f))
w('a.py', 'x = 1\n'); w('c.py', 'x = 1\n'); w('run.py', 'x = 1\n'); w('test_a.py', 'import c\n'); w('test_b.py', 'from a import x\n'); w('test_c.py', 'pass\n'); w('test_d.py', 'raise SystemExit(1)\n')
R.run(here=h); assert R.touched(h)[0] == ['d'], 'nothing changed: only what failed'
w('test_d.py', 'pass\n'); R.run(here=h); assert R.touched(h)[0] == []
w('a.py', 'x = 2\n'); assert R.touched(h)[0] == ['a', 'b']; w('c.py', 'x = 2\n'); assert R.touched(h)[0] == ['a', 'b', 'c']
w('new.py', ''); assert R.touched(h)[0] is None, 'a file no test imports takes every test'
os.remove(os.path.join(h, 'new.py')); w('run.py', 'x = 2\n'); assert R.touched(h)[0] is None, 'so does one every hook goes through'
# a slow test is a failed one, and so is one that starts Python again and again
h = os.path.join(d, 'slow', 'hooks'); os.makedirs(h)
w('test_a.py', 'import time; time.sleep(.7)\n'); w('test_b.py', 'import subprocess, sys\nfor _ in range(4): subprocess.run([sys.executable, "-c", ""])\n')
w('test_c.py', 'print("FAIL early"); print("x" * 4000); raise SystemExit(1)\n'); w('test_d.py', 'pass\n')
R.STARTS = 3; res, rows = R.run(here=h); out = {r['file']: r['out'] for r in rows}
assert res['failed'] == ['test_b.py', 'test_c.py'] and 'STARTS PYTHON 5 TIMES' in out['test_b.py'] and 'FAIL early' in out['test_c.py'], out
R.LONGEST_S = .5; res, rows = R.run(['a'], here=h); assert res['failed'] == ['test_a.py'] and 'TOO SLOW' in rows[0]['out']
o = os.path.join(d, 'other'); os.makedirs(o); open(os.path.join(o, 'sitecustomize.py'), 'w').write('import builtins; builtins.SEEN = 1\n'); os.environ['PYTHONPATH'] = o
w('test_a.py', 'SEEN\n'); assert not R.run(['a'], here=h)[0]['failed'], "a trial run's own start file is still loaded"
# a test run leaves nothing in the live usage records (2026-12-22: the nightly's first list of slow steps named a test's session)
import usage_log
assert not usage_log.ROOT.startswith('/mnt/'), usage_log.ROOT
print('run_tests tests passed')
