"""Tests for once_check.py: python3 plugins/thread-guard/hooks/test_once_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, shutil, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import once_check as h, study_design_check as sd
T = tempfile.mkdtemp(prefix='test_once_check_'); h.ROOT = T
B = lambda c, cwd='/home/user', tool='Bash': h.check(tool, {'command': c}, cwd)
V, O = '/mnt/project-files/valuation', 'python3 /mnt/project-files/valuation/once.py '
NAME = 'analyze_' + 'x'
try:
    assert B(f'python3 {V}/{NAME}.py') is None                      # no once.py there: nothing to send it to
    os.makedirs(f'{T}/valuation'); os.makedirs(f'{T}/usage'); open(f'{T}/valuation/once.py', 'w').close()
    assert B(f'python3 {V}/{NAME}.py') and B(f'cd {V} && python3 test_slow.py') is None   # no list yet
    json.dump(['test_slow.py'], open(f'{T}/usage/long_tests.json', 'w'))
    for c in (f'python3 {V}/{NAME}.py 2026 --a', f'cd {V} && python3 -u {NAME}.py | tail -5', f'cd {V}; X=1 python3 test_slow.py', f'python3 /tmp/copy/valuation/test_slow.py',
              f'echo a\npython3 wrds/{NAME}.py > /tmp/o 2>&1'):
        r = B(c); assert r and 'once.py' in r, c
    for c in (O + f'python3 {V}/{NAME}.py', f'cd {V} && python3 once.py python3 test_slow.py | tail -3', f'python3 {V}/test_quick.py', f'grep -n x {V}/{NAME}.py', f'cat {V}/test_slow.py',
              f'git commit -m "python3 {NAME}.py"', f"cat > /tmp/n.md <<'E'\npython3 {NAME}.py\nE", f'python3 {V}/nightly.py 2026-12-24', 'python3 plugins/thread-guard/hooks/test_slow.py', 'ls'):
        assert B(c) is None, c
    assert B('python3 test_slow.py', cwd='/r/plugins/thread-guard/hooks') is None and B(f'python3 {NAME}.py', tool='Write') is None
    t = time.perf_counter(); [B('git log --oneline -5 && ls -la /tmp && python3 build.py') for _ in range(1000)]; assert time.perf_counter() - t < .2   # an ordinary command: under 0.2 ms
    # the study check still sees a study that is started through once.py
    assert [s for _, s in sd.scripts(O + f'python3 {V}/{NAME}.py 1')] == [NAME] == [s for _, s in sd.scripts(f'python3 {V}/{NAME}.py 1')]
finally: shutil.rmtree(T, ignore_errors=True)
print('once_check tests passed')
