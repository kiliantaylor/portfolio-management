#!/usr/bin/env python3
"""Tests for run_tests.py (a throwaway plugin folder, never the real suite)."""
import testenv  # first
import json, os, tempfile
d = tempfile.mkdtemp(); os.environ['RUN_TESTS_RESULT'] = os.path.join(d, 'result.json')
import run_tests as R
h = os.path.join(d, 'plugin', 'hooks'); os.makedirs(h)
w = lambda n, t: open(os.path.join(h, n), 'w').write(t)
w('a.py', 'x = 1\n'); w('test_a.py', 'print("fine")\n'); w('test_b.py', 'print("why it broke"); raise SystemExit(1)\n')
assert R.recorded(h) is None
res, rows = R.run(here=h)
assert res['files'] == 2 and res['failed'] == ['test_b.py'] and 'why it broke' in [r for r in rows if not r['ok']][0]['out']
assert R.recorded(h)['failed'] == ['test_b.py']
w('test_b.py', 'pass\n'); assert R.recorded(h) is None, 'a result of other code is not reused'
R.run(['b'], here=h); assert R.recorded(h) is None, 'a partial run is no suite result'
assert R.run(here=h)[0]['failed'] == [] and R.recorded(h)
w('a.py', 'x = 2\n'); assert R.recorded(h) is None
w('test_b.py', f'open({os.path.join(h, "a.py")!r}, "a").write("# moved")\n'); R.run(here=h)
assert R.recorded(h) is None, 'code that changed during the run has no result'
# only the tests of what changed since the last full run (Kilian 2026-12-24: "stop taking so long")
for f in os.listdir(h): os.path.isfile(os.path.join(h, f)) and os.remove(os.path.join(h, f))
w('a.py', 'x = 1\n'); w('c.py', 'x = 1\n'); w('run.py', 'x = 1\n'); w('test_a.py', 'import c\n'); w('test_b.py', 'from a import x\n'); w('test_c.py', 'pass\n'); w('test_d.py', 'raise SystemExit(1)\n')
R.run(here=h); assert R.touched(h)[0] == ['d'], 'nothing changed: only what failed'
w('test_d.py', 'pass\n'); R.run(here=h); assert R.touched(h)[0] == []
w('a.py', 'x = 2\n'); assert R.touched(h)[0] == ['a', 'b']; w('c.py', 'x = 2\n'); assert R.touched(h)[0] == ['a', 'b', 'c']
w('new.py', ''); assert R.touched(h)[0] is None, 'a file no test imports takes every test'
os.remove(os.path.join(h, 'new.py')); w('run.py', 'x = 2\n'); assert R.touched(h)[0] is None, 'so does one every hook goes through'
# a test run leaves nothing in the live usage records (2026-12-22: the nightly's first list of slow steps named a test's session)
import usage_log
assert not usage_log.ROOT.startswith('/mnt/'), usage_log.ROOT
print('run_tests tests passed')
