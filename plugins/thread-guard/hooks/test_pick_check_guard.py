"""Tests for pick_check_guard.py: python3 plugins/thread-guard/hooks/test_pick_check_guard.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pick_check_guard as g

B = lambda c: {'command': c}
FAIL = lambda U, s: types.SimpleNamespace(returncode=1, stdout='[pick-dated-contradiction|driver dcai_rev|Q1 FY2028|x]\n1 problem(s)', stderr='')
OK = lambda U, s: types.SimpleNamespace(returncode=0, stdout='0 problem(s)', stderr='')
seen = []
def REC(U, s): seen.append((U, s)); return OK(U, s)

for c in ['cd /mnt/project-files/valuation && python3 name_update.py finish 2026-11-24 INTC',
          'python3 /mnt/project-files/valuation/name_update.py finish 2026-12-09 intc',
          'timeout 900 python3 name_update.py finish 2026-12-09 INTC 2>&1 | tail -40']:
    r = g.check('Bash', B(c), FAIL); assert r and r.startswith('PICK RE-CHECK') and 'Q1 FY2028' in r, c
assert g.check('Bash', B('python3 name_update.py finish 2026-11-24 INTC'), REC) is None and seen[-1] == ('2026-11-24', 'INTC')
# a fix is judged by name_update.py on the rows it changes, never here on the whole round (2026-12-22: 10 live names refused any fix)
for c in ['python3 name_update.py fix 2026-12-02 AMZN runs/2026-12-02/AMZN/fixes/a.py', 'cd x && timeout 900 python3 name_update.py fix 2026-12-09 intc b.py,c.py 2>&1 | tail',
          "cat > /tmp/t.py <<'E'\npython3 name_update.py finish 2026-12-09 INTC\nE\npython3 /tmp/t.py"]:  # the last only writes the words down
    assert g.check('Bash', B(c), FAIL) is None, c
assert g.check('Bash', B("bash <<'E'\npython3 name_update.py finish 2026-12-09 INTC\nE"), FAIL)
for c in ['out=$(python3 name_update.py finish 2026-12-09 INTC)', 'bash -c "cd x && python3 name_update.py finish 2026-12-09 INTC"']:
    assert g.check('Bash', B(c), FAIL), c
# and there it is judged together with the other checks before the engine, where a refusal undoes the build
_sf = '/mnt/project-files/valuation/scoped_finish.py'
if os.path.exists(_sf): assert "undo, bef, ('set', 'tail'))" in open(_sf).read()
# a script written now for later: one that only holds the words as data passes, one that starts the finish does not (2026-12-22)
_w = lambda b: "cat > /tmp/zq/later.py <<'E'\nimport subprocess, sys, json\n" + b + "\nE"
assert g.check('Bash', B(_w("BAD = 'python3 name_update.py finish 2026-12-09 INTC'\na = [sys.executable, 'hook.py']\nsubprocess.run(a, input=json.dumps(BAD))")), FAIL) is None
for b in ["c = ['python3', 'name_update.py', 'finish', '2026-12-09', 'INTC']\nsubprocess.run(c)", "for s in ['INTC']: subprocess.run(['python3', 'name_update.py', 'finish', '2026-12-09', s])"]:
    assert g.check('Bash', B(_w(b)), FAIL), b
assert g.check('Bash', B("python3 - <<'E'\nimport subprocess\nsubprocess.run(['python3', 'name_update.py', 'finish', '2026-12-09', 'INTC'])\nE"), FAIL)
assert g.check('Bash', B("git commit -m 'python3 name_update.py finish 2026-12-09 INTC'"), FAIL) is None
# the recorded call: it edits this file through a script, runs it, and runs a program found by ls
_c = "cat > /tmp/zq/w.py <<'E'\nt = \"\"\"for c in ['x', 'cd x && python3 name_update.py finish 2026-12-09 INTC']: pass\"\"\"\nopen('/tmp/zq/test_g.py', 'a').write(t)\nE\npython3 /tmp/zq/w.py; cd /tmp/zq; python3 test_g.py; python3 $(ls -d /x/*/gate.py | head -1) build a.py"
assert g.check('Bash', B(_c), FAIL) is None and g.check('Bash', B(_c + '; python3 name_update.py finish 2026-12-09 INTC'), FAIL)
# not a finish: gate, start, reading the file, the check itself, other tools
for c in ['python3 name_update.py gate 2026-12-09 INTC --why x', 'python3 name_update.py start INTC', 'grep -n finish name_update.py',
          'python3 pick_check.py check 2026-12-09 INTC', 'sed -n 1,20p name_update.py']:
    assert g.check('Bash', B(c), FAIL) is None, c
assert g.check('Edit', {'file_path': 'name_update.py'}, FAIL) is None
# a check that cannot run refuses
def BOOM(U, s): raise OSError('x')
assert g.check('Bash', B('python3 name_update.py finish 2026-12-09 INTC'), BOOM).startswith('PICK RE-CHECK')
# a refusal names the route to close a hit that is no choice for Kilian (filed-data fix or sweep middle), not only carding
_m = g.check('Bash', B('python3 name_update.py finish 2026-12-09 INTC'), FAIL)
assert 'pick_check.py close 2026-12-09 INTC' in _m and '--basis filed|sweep' in _m, _m
print('pick_check_guard tests passed')
