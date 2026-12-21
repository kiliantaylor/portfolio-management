"""Tests for pick_check_guard.py: python3 plugins/thread-guard/hooks/test_pick_check_guard.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pick_check_guard as g

B = lambda c: {'command': c}
FAIL = lambda U, s, b=None: types.SimpleNamespace(returncode=1, stdout='[pick-dated-contradiction|driver dcai_rev|Q1 FY2028|x]\n1 problem(s)', stderr='')
OK = lambda U, s, b=None: types.SimpleNamespace(returncode=0, stdout='0 problem(s)', stderr='')
seen = []
def REC(U, s, b=None): seen.append((U, s, b)); return OK(U, s)

for c in ['cd /mnt/project-files/valuation && python3 name_update.py finish 2026-11-24 INTC',
          'python3 /mnt/project-files/valuation/name_update.py fix 2026-12-09 intc fix_dcai.py',
          'timeout 900 python3 name_update.py finish 2026-12-09 INTC 2>&1 | tail -40']:
    r = g.check('Bash', B(c), FAIL); assert r and r.startswith('PICK RE-CHECK') and 'Q1 FY2028' in r, c
assert g.check('Bash', B('python3 name_update.py finish 2026-11-24 INTC'), REC) is None and seen[-1] == ('2026-11-24', 'INTC', None)
g.check('Bash', B('python3 name_update.py fix 2026-12-09 intc b.py'), REC); assert seen[-1] == ('2026-12-09', 'INTC', 'b.py')
# not a finish: gate, start, reading the file, the check itself, other tools
for c in ['python3 name_update.py gate 2026-12-09 INTC --why x', 'python3 name_update.py start INTC', 'grep -n finish name_update.py',
          'python3 pick_check.py check 2026-12-09 INTC', 'sed -n 1,20p name_update.py']:
    assert g.check('Bash', B(c), FAIL) is None, c
assert g.check('Edit', {'file_path': 'name_update.py'}, FAIL) is None
# a check that cannot run refuses
def BOOM(U, s, b=None): raise OSError('x')
assert g.check('Bash', B('python3 name_update.py finish 2026-12-09 INTC'), BOOM).startswith('PICK RE-CHECK')
# a refusal names the route to close a hit that is no choice for Kilian (filed-data fix or sweep middle), not only carding
_m = g.check('Bash', B('python3 name_update.py finish 2026-12-09 INTC'), FAIL)
assert 'pick_check.py close 2026-12-09 INTC' in _m and '--basis filed|sweep' in _m, _m
# A fix is checked on a copy of the round with its build applied (2026-12-16, INTC 11-24 DCAI seam).
import tempfile as _tf
_val = _tf.mkdtemp(prefix='pcg_val_'); _rd = os.path.join(_val, 'runs', '2026-11-24', 'INTC'); os.makedirs(os.path.join(_rd, 'fixes'))
open(os.path.join(_rd, 'supervisor.json'), 'w').write('{"bad": true}')
open(os.path.join(_val, 'pick_check.py'), 'w').write(
    "import json, os, sys\nroot = os.environ.get('VAL_RUN_ROOT', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'runs'))\n"
    "d = json.load(open(os.path.join(root, sys.argv[2], sys.argv[3], 'supervisor.json')))\n"
    "print('[pick-dated-contradiction|x]' if d.get('bad') else '0 problem(s)'); sys.exit(1 if d.get('bad') else 0)\n")
open(os.path.join(_rd, 'fixes', 'good.py'), 'w').write(
    "import os, json\nF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'supervisor.json')\n"
    "json.dump({'bad': False}, open(F, 'w'))\n")
open(os.path.join(_rd, 'fixes', 'noop.py'), 'w').write("pass\n")
open(os.path.join(_rd, 'fixes', 'boom.py'), 'w').write("raise SystemExit(3)\n")
_old = g.VAL; g.VAL = _val; os.environ.pop('VAL_RUN_ROOT', None)
try:
    # the build resolves the open contradiction: allowed, and the real round is untouched
    assert g.check('Bash', B('python3 name_update.py fix 2026-11-24 INTC runs/2026-11-24/INTC/fixes/good.py')) is None
    assert open(os.path.join(_rd, 'supervisor.json')).read() == '{"bad": true}'
    # a build that leaves it open, or fails, is refused; finish still checks the round as it is
    assert g.check('Bash', B('python3 name_update.py fix 2026-11-24 INTC runs/2026-11-24/INTC/fixes/noop.py')).startswith('PICK RE-CHECK')
    assert 'failed on a copy' in g.check('Bash', B('python3 name_update.py fix 2026-11-24 INTC runs/2026-11-24/INTC/fixes/boom.py'))
    assert g.check('Bash', B('python3 name_update.py fix 2026-11-24 INTC runs/2026-11-24/INTC/fixes/noop.py,runs/2026-11-24/INTC/fixes/good.py')) is None
    assert g.check('Bash', B('python3 name_update.py finish 2026-11-24 INTC')).startswith('PICK RE-CHECK')
    # a build outside the round is refused
    assert 'not inside the round' in g.check('Bash', B('python3 name_update.py fix 2026-11-24 INTC /tmp/x.py'))
finally:
    g.VAL = _old
print('pick_check_guard tests passed')
