#!/usr/bin/env python3
"""A check's test run of a fix build leaves live project files untouched (2026-12-16, NVDA 12-04 a2 applied twice).
Run: python3 plugins/thread-guard/hooks/test_build_sandbox.py"""
import testenv  # first: a test never touches the live thread-guard record
import glob, hashlib, json, os, re, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import pick_check_guard as g


def tree(d):
    """{relpath: (sha1, mtime_ns)} for every file under d."""
    out = {}
    for b, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(b, f); out[os.path.relpath(p, d)] = (hashlib.sha1(open(p, 'rb').read()).hexdigest(), os.stat(p).st_mtime_ns)
    return out


proj = tempfile.mkdtemp(prefix='sbx_proj_'); val = os.path.join(proj, 'valuation'); rd = os.path.join(val, 'runs', '2026-12-04', 'NVDA')
os.makedirs(os.path.join(rd, 'fixes')); os.makedirs(os.path.join(rd, 'sources')); os.makedirs(os.path.join(val, 'data'))


def reset():
    json.dump({'alts': [], 'bad': True}, open(os.path.join(rd, 'supervisor.json'), 'w'))
    open(os.path.join(rd, 'sources', 's1.txt'), 'w').write('filed text')
    open(os.path.join(rd, 'driver_model_NVDA.xlsx'), 'wb').write(b'xlsx')
    open(os.path.join(val, 'data', 'registry.json'), 'w').write('{"n": 0}')
    shutil.rmtree(os.path.join(rd, 'newdir'), ignore_errors=True)
    return tree(rd), tree(os.path.join(val, 'data'))


# the checker: fails unless the round's alternative list is exactly one a2 (so a double-applied build is caught too)
open(os.path.join(val, 'pick_check.py'), 'w').write(
    "import json, os, sys\nroot = os.environ.get('VAL_RUN_ROOT', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'runs'))\n"
    "d = json.load(open(os.path.join(root, sys.argv[2], sys.argv[3], 'supervisor.json')))\n"
    "ok = d['alts'] == ['a2'] and not d['bad']\nprint('0 problem(s)' if ok else '[pick-dated-contradiction|x] ' + str(d)); sys.exit(0 if ok else 1)\n")
# NOT idempotent, and names the LIVE round and project files by absolute path, like real builds (V = '/mnt/project-files/valuation')
open(os.path.join(rd, 'fixes', 'a2.py'), 'w').write(
    f"import json, os\nV = {val!r}\nP = os.path.join(V, 'runs', '2026-12-04', 'NVDA', 'supervisor.json')\n"
    "S = json.load(open(P)); S['alts'].append('a2'); S['bad'] = False\n"
    "tmp = P + '.tmp'; json.dump(S, open(tmp, 'w')); os.replace(tmp, P)\n"
    "R = os.path.join(V, 'data', 'registry.json'); r = json.load(open(R)); r['n'] += 1; json.dump(r, open(R, 'w'))\n"
    "assert json.load(open(R))['n'] == 1  # the build reads back its own write\n"
    "os.makedirs(os.path.join(V, 'runs', '2026-12-04', 'NVDA', 'newdir'), exist_ok=True)\n"
    "open(os.path.join(V, 'runs', '2026-12-04', 'NVDA', 'newdir', 'x.json'), 'w').write('{}')\n"
    "open(os.path.join(V, 'runs', '2026-12-04', 'NVDA', 'driver_model_NVDA.xlsx'), 'wb').write(b'changed')\n"
    "assert open(os.path.join(V, 'runs', '2026-12-04', 'NVDA', 'sources', 's1.txt')).read() == 'filed text'  # left-out files still read\n")
# a build that starts another Python: redirected as well
open(os.path.join(rd, 'fixes', 'child.py'), 'w').write(
    f"import subprocess, sys\nsubprocess.run([sys.executable, {os.path.join(rd, 'fixes', 'a2.py')!r}], check=True)\n")
# a write the redirect cannot see (a shell): put back, and the run refused
open(os.path.join(rd, 'fixes', 'shell.py'), 'w').write(
    f"import subprocess\nsubprocess.run(['sh', '-c', 'echo junk > {os.path.join(rd, 'supervisor.json')}; echo new > {os.path.join(rd, 'stray.txt')}'], check=True)\n")
open(os.path.join(rd, 'fixes', 'boom.py'), 'w').write(f"open({os.path.join(rd, 'supervisor.json')!r}, 'w').write('half'); raise SystemExit(3)\n")

_old = g.VAL; g.VAL = val; os.environ.pop('VAL_RUN_ROOT', None)
B = lambda c: {'command': c}
try:
    before, before_data = reset()
    # 1. the check sees the build's effect on the copy (allowed), and no live file changed: bytes AND mtimes
    assert g.check('Bash', B('python3 name_update.py fix 2026-12-04 NVDA runs/2026-12-04/NVDA/fixes/a2.py')) is None
    assert tree(rd) == before and tree(os.path.join(val, 'data')) == before_data, 'a check run wrote live files'
    # 2. so the real application afterwards lands once, not twice
    subprocess.run([sys.executable, os.path.join(rd, 'fixes', 'a2.py')], check=True)
    assert json.load(open(os.path.join(rd, 'supervisor.json')))['alts'] == ['a2']
    before, before_data = reset()
    # 3. a child Python process is redirected too
    assert g.check('Bash', B('python3 name_update.py fix 2026-12-04 NVDA runs/2026-12-04/NVDA/fixes/child.py')) is None
    assert tree(rd) == before and tree(os.path.join(val, 'data')) == before_data
    # 4. a failing build that wrote half a file: refused, live untouched
    assert 'failed on a copy' in g.check('Bash', B('python3 name_update.py fix 2026-12-04 NVDA runs/2026-12-04/NVDA/fixes/boom.py'))
    assert tree(rd) == before
    # 5. a write that escapes the redirect: refused, and the live round put back (changed file restored, new file removed)
    r = g.check('Bash', B('python3 name_update.py fix 2026-12-04 NVDA runs/2026-12-04/NVDA/fixes/shell.py'))
    assert r and 'wrote to the live round' in r and 'supervisor.json' in r, r
    assert {k: v[0] for k, v in tree(rd).items()} == {k: v[0] for k, v in before.items()}
    # 6. every hook that copies a round to test-run something goes through build_sandbox (the whole class, not just this guard)
    for f in glob.glob(os.path.join(H, '*.py')):
        n = os.path.basename(f); t = open(f).read()
        if n.startswith('test_') or n == 'build_sandbox.py': continue
        if re.search(r'copytree|mkdtemp', t) and re.search(r'subprocess\.(run|Popen|call)\(\[sys\.executable', t) and re.search(r'\bbuild|fixes', t):
            assert 'build_sandbox' in t, f'{n} test-runs a build without build_sandbox'
finally:
    g.VAL = _old; shutil.rmtree(proj, ignore_errors=True)
print('build_sandbox tests passed')
