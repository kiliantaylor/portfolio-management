"""Tests for the pre-fix preview gate (2026-12-16): pick_check.brief refuses a re-check of an applied build until
name_update.py fixcheck is clean for exactly that state.  python3 test_fixcheck.py"""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pick_check as P

root = tempfile.mkdtemp(prefix='fixcheck_test_'); rd = os.path.join(root, 'runs', 'D', 'ZZZ'); os.makedirs(os.path.join(rd, 'gate'))
sp = os.path.join(rd, 'supervisor.json'); open(sp, 'w').write('{"a": 1}')
g = lambda *a: subprocess.run(['git', *a], cwd=root, capture_output=True, check=True)
g('init', '-q'); g('-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '.'); g('-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-qm', 'x')
assert P.fixcheck_problem(rd) is None                      # nothing applied: the committed round
open(sp, 'w').write('{"a": 2}')                             # a build applied for a re-check
assert 'no fixcheck yet' in P.fixcheck_problem(rd)
md5 = P.set_md5(open(sp, 'rb').read()); fc = os.path.join(rd, 'gate', 'fixcheck.json')
json.dump(dict(clean=False, supervisor_md5=md5, refused=['x', 'y']), open(fc, 'w'))
assert '2 refusal(s)' in P.fixcheck_problem(rd)              # a fixcheck that refused
json.dump(dict(clean=True, supervisor_md5='other', refused=[]), open(fc, 'w'))
assert P.fixcheck_problem(rd)                                # clean, but for another state
json.dump(dict(clean=True, supervisor_md5=md5, refused=[]), open(fc, 'w'))
assert P.fixcheck_problem(rd) is None                        # clean for exactly this state
untracked = tempfile.mkdtemp(prefix='fixcheck_untracked_'); open(os.path.join(untracked, 'supervisor.json'), 'w').write('{}')
assert P.fixcheck_problem(untracked) is None                 # not in git (a new round, a test): fix and finish still check
# the minute of the sizing run is not content; every real field is
S = lambda **k: json.dumps(dict(dict(a=2, drivers=[dict(id='x', years=[1.0, 2.0])], judgment_alternatives=[dict(alternatives=[dict(
    research_target=10.0, sized=dict(by='judgment_check.py', set_hash='h', utc=k.pop('t', '2026-12-22T04:01Z')))])],
    judgment_alternatives_sized=dict(set_hash='h', utc=k.pop('t2', '2026-12-22T04:01Z')), judgment_calls_resolved=[dict(decided_utc='2026-12-01T00:00Z', utc='1')]), **k)).encode()
m0 = P.set_md5(S())
assert P.set_md5(S(t='2026-12-22T04:09Z', t2='2026-12-22T04:09Z')) == m0
assert P.set_md5(S(drivers=[dict(id='x', years=[1.0, 2.1])])) != m0
assert P.set_md5(S().replace(b'10.0', b'10.1')) != m0 and P.set_md5(S().replace(b'"set_hash": "h"', b'"set_hash": "g"')) != m0
assert P.set_md5(S().replace(b'2026-12-01', b'2026-12-02')) != m0 and P.set_md5(S().replace(b'"utc": "1"', b'"utc": "2"')) != m0
print('test_fixcheck: ok')
