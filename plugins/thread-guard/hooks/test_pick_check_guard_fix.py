# A fix is checked on a copy of the round with its build applied (2026-12-16, INTC 11-24 DCAI seam); run from test_pick_check_guard.py.
import os, tempfile as _tf
if 'g' not in globals():   # run on its own: it is a part of test_pick_check_guard.py, so run that (which execs this file)
    import runpy, sys
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_pick_check_guard.py'), run_name='__main__'); sys.exit(0)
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
