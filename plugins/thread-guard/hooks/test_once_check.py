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
    # the case of 12-25: a study with another name, from any folder; and a scratch script of one's own
    E, P = f'{V}/adhoc/erc_ai_1224', '/mnt/project-files'
    for c, d in ((f'python3 {E}/books_like_ours.py 3 1500', None), (f'cd {E} && python3 books_like_ours.py 3 1500 > /tmp/o.txt 2>&1', None), ('python3 books_like_ours.py', E), (f'cd {P} && python3 wrds/code/x.py', None),
                 ('python3 /tmp/probe.py 5', None), ('cd /tmp/w && timeout 500 python3 -u probe.py', None), ("cat > /tmp/a.py <<'E'\nprint(1)\nE\npython3 /tmp/a.py", None)):
        r = B(c, d or '/home/user'); assert r and 'loaded by itself' in r, c
    for c, d in ((O + f'python3 {E}/books_like_ours.py 3', None), (O + 'python3 /tmp/probe.py', None), (f'python3 {V}/publish_pt.py', None), (f'python3 {P}/routines/usage_report.py', None),
                 ('python3 /tmp/copy/valuation/nightly.py 2026-12-24', None), ('python3 run_tests.py --all', '/tmp/x/thread-guard/hooks'), ('python3 build.py', '/home/user/portfolio-management-settings/live'),
                 ('grep -n x /tmp/probe.py', None), ('python3 -c "import probe"', '/tmp'), ('python3 test_probe.py', '/tmp')):
        assert B(c, d or '/home/user') is None, c
    # Python typed into the command: refused only when the call is meant to run long
    I = lambda c, **k: h.check('Bash', {'command': c, **k}, '/home/user')
    for c in ("python3 - <<'E'\nprint(1)\nE", "cd /tmp && timeout 500 python3 -u - 5 <<'E' > o.txt\nimport x\nE", "python3 -c 'print(1)' | tail", 'python3 <<E\nprint(2)\nE'):
        assert I(c) is None and I(c, timeout=120000) is None and 'IN A FILE' in I(c, timeout=600000) and 'IN A FILE' in I(c, run_in_background=True), c
    for c in (O + 'python3 /tmp/probe.py', f'python3 {V}/nightly.py', 'python3 -m http.server', "git commit -m 'python3 - x'", 'python3 -V'): assert I(c, timeout=600000) is None, c
    # another store or time limit hides what is saved
    for c in (f'export KEEP_STORE=/tmp/x; {O}python3 /tmp/a.py', f'ONCE_STEP_S=9999 {O}python3 /tmp/a.py'): assert 'ONE STORE' in B(c), c
    assert B('ONCE_STEP_S=1 python3 valuation/test_keep.py') is None and B("git commit -m 'KEEP_STORE=x is refused'") is None
    t = time.perf_counter(); [B('git log --oneline -5 && ls -la /tmp && python3 -V') for _ in range(1000)]; assert time.perf_counter() - t < .2   # an ordinary command: under 0.2 ms
    # the study check still sees a study that is started through once.py
    assert [s for _, s in sd.scripts(O + f'python3 {V}/{NAME}.py 1')] == [NAME] == [s for _, s in sd.scripts(f'python3 {V}/{NAME}.py 1')]
finally: shutil.rmtree(T, ignore_errors=True)
print('once_check tests passed')
