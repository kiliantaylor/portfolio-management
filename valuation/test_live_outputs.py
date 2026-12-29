"""live_outputs.py: a save that leaves a live output older than its code is named, kept until the output is made again, and an edit that changes no figure is not.
The Broadcom save of 2026-12-29 (ef5dd9b6) is replayed from git. Everything else runs in a scratch folder. python3 test_live_outputs.py"""
import datetime as dt, json, os, re, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import live_outputs as L

R = tempfile.mkdtemp(prefix='live_outputs_'); sh = lambda *a: subprocess.run(['git', '-C', R, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], capture_output=True, text=True, check=True).stdout.strip()
def w(p, t, age=0):
    q = os.path.join(R, p); os.makedirs(os.path.dirname(q), exist_ok=True)
    with open(q, 'w') as f: f.write(t)
    os.utime(q, (time.time() - age,) * 2)
O = {'scores': (['revisions_sleeve/live.py'], 'revisions_sleeve/snapshots/20*.csv', f'echo new > {R}/revisions_sleeve/snapshots/2026-12-29.csv', True),
     'multiples': (['valuation/remark.py'], 'valuation/runs/20*/remark.json', f'echo 2 > {R}/valuation/runs/2026-12-28/remark.json', False),
     'broken': (['valuation/other.py'], 'valuation/data/other.json', 'exit 3', True)}
LIVE = '"""Doc."""\nimport feed as F, sys\nCUT = 5\ndef year(x):\n    """Doc."""\n    return F.labeled(x)  # note\nif __name__ == "__main__": print(year(CUT))\n'
FEED = 'def labeled(x):\n    return deep(x)\ndef deep(x):\n    return x + 1\ndef unused(x):\n    return x\n'
w('revisions_sleeve/live.py', LIVE, 900); w('valuation/feed.py', FEED, 900); w('valuation/remark.py', 'print(1)\n', 900); w('valuation/other.py', 'print(1)\n', 900); w('valuation/test_feed.py', 'x = 1\n')
w('revisions_sleeve/snapshots/2026-12-22.csv', 'old', 800); w('valuation/runs/2026-12-28/remark.json', '1', 800); w('valuation/runs/2026-12-28/portfolio.json', '{}'); w('valuation/data/other.json', '1', 800)
sh('init', '-q'); sh('add', '-A'); sh('commit', '-qm', 'a')
def save(**files):
    """Save these edits and return the outputs named."""
    P = [p.replace('__', '/') + '.py' for p in files]; base = sh('rev-parse', 'HEAD')
    for p, t in zip(P, files.values()): w(p, t)
    sh('add', '-A'); sh('commit', '-qm', 'x'); return sorted(e['output'] for e in L.saved(sh('rev-parse', 'HEAD'), base, P, R, O))
owed = lambda **k: sorted({e['output'] for e in L.owed(R, outputs=O, **k)})
os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = 'cse_me'

# no figure can change: a comment, a docstring, the layout, a test, a function nothing here uses
assert save(revisions_sleeve__live=LIVE.replace('# note', '# other note').replace('"""Doc."""', '"""New."""')) == []
assert save(valuation__feed=FEED.replace('x + 1', '(x\n        + 1)')) == []
assert save(valuation__test_feed='x = 2\n') == []
assert save(valuation__feed=FEED.replace('return x\n', 'return x * 2\n')) == [] and owed() == []
# the code that writes it, a setting in it, a function it calls two steps away in another file
assert save(revisions_sleeve__live=LIVE.replace('CUT = 5', 'CUT = 6')) == ['scores'] and owed() == ['scores']
e = L.owed(R, outputs=O)[0]; assert e['files'] == ['revisions_sleeve/live.py'] and e['changed'] == {'revisions_sleeve/live.py': ['CUT']} and 'rebuild "scores"' in L.line(e), e
assert owed(mine='cse_me') == ['scores'] and owed(mine='cse_other') == []
FEED2 = FEED.replace('x + 1', 'x + 2'); assert save(valuation__feed=FEED2) == ['scores']
# made again: every entry is gone; and an output made before the save, after the last edit, is new already
assert L.rebuild('scores', R, O) is None and owed() == [] and not [f for f in os.listdir(f'{R}/{L.OWED}') if f.endswith('.json')]
w('revisions_sleeve/live.py', LIVE.replace('CUT = 5', 'CUT = 7'), 60); base = sh('rev-parse', 'HEAD'); sh('add', '-A'); sh('commit', '-qm', 'x'); assert L.saved('HEAD', base, ['revisions_sleeve/live.py'], R, O) == []
# a run for one name writes the same file and clears nothing; a full nightly on this very code does, one on older code doesn't
assert save(valuation__remark='print(2)\n') == ['multiples']
w('valuation/runs/2026-12-28/remark.json', 'one name', -5); assert owed() == ['multiples']
import hashlib; h = lambda t: json.dumps({'valuation/remark.py': hashlib.sha256(t.encode()).hexdigest()})
w('valuation/runs/2026-12-28/nightly_code.json', h('print(1)\n')); assert owed() == ['multiples']
w('valuation/runs/2026-12-28/nightly_code.json', h('print(2)\n')); assert owed() == []
# a command that fails, or writes nothing, leaves it waiting
assert save(valuation__other='print(2)\n') == ['broken'] and 'code 3' in L.rebuild('broken', R, O) and owed() == ['broken']
O['broken'] = (*O['broken'][:2], 'true', True); assert 'wrote nothing' in L.rebuild('broken', R, O) and owed() == ['broken']
# only a time Kilian named waits: his words, in the message named, until that time
M = f'{R}/m.jsonl'; w('m.jsonl', json.dumps(dict(id='cmsg_1', body='Leave it until Thursday night, ok')) + '\n'); at = '2099-01-01 20:00'
assert 'no message' in L.later('broken', at, 'cmsg_2', 'until Thursday night', R, M, O) and 'not in message' in L.later('broken', at, 'cmsg_1', 'next month', R, M, O) and 'not in message' in L.later('broken', at, 'cmsg_1', ' ', R, M, O)
assert owed() == ['broken'] and L.later('broken', at, 'cmsg_1', 'until thursday night', R, M, O) is None and owed() == []
assert owed(now=dt.datetime(2099, 1, 2, 2, tzinfo=dt.timezone.utc)) == ['broken']   # 9 PM in New York: that time has passed

# the Broadcom save: the scores were named, and with the live code no other output
P = '/mnt/project-files'; F = 'revisions_sleeve/live_scores.py'; t0 = time.time()
if L.blobs([f'ef5dd9b6:{F}'], P)[f'ef5dd9b6:{F}']:
    B = L.blobs([f'ef5dd9b6^:{F}', f'ef5dd9b6:{F}'], P); T = L.touched({F: tuple(B.values())}, P)
    assert list(T) == ['analyst-revision scores'] and 'this_year' in T['analyst-revision scores'][F], T
    x = B[f'ef5dd9b6:{F}']; assert L.touched({F: (x, x + '\n# a comment\n')}, P) == {}
# every script the nightly runs is covered or named as one that isn't
for f in set(re.findall(r"'((?:[\w.]+/)*\w+\.py)'", open(f'{HERE}/nightly.py').read() if os.path.exists(f'{HERE}/nightly.py') else open(f'{P}/valuation/nightly.py').read())):
    b = os.path.basename(f); assert b in L.NOT_HERE or any(os.path.basename(s) == b for v in L.OUTPUTS.values() for s in v[0]), f'nightly.py runs {f}: add it to live_outputs.OUTPUTS, or to NOT_HERE with the reason'
for n, v in L.OUTPUTS.items(): assert all(os.path.exists(f'{P}/{s}') for s in v[0]) and L.written(n, P), n   # the list names files that exist
print(f'test_live_outputs: ok (the real save took {time.time() - t0:.1f} s to read)')
