#!/usr/bin/env python3
"""Tests for what approach_gate.py fix runs before a review: the save's own checks, on the finished copies (Kilian 2026-12-24, "THEN FIX IT!!!!!",
on work redone because refusals of the save showed only after the review)."""
import testenv  # noqa: F401  (first: never touch the live record)
import contextlib, io, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import approach_gate as g

fails = []
def ok(cond, name):
    if not cond: fails.append(name)


class Rec:
    def __init__(self):
        d = os.environ['THREAD_GUARD_LOG_DIR']; self.path = os.path.join(d, f'order-{len(os.listdir(d))}.jsonl'); open(self.path, 'w').close()

    def he(self, i, text):
        with open(self.path, 'a') as f: f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': f'<wake reason="mention"><message from="human" trust="principal" id="{i}">{text}</message></wake>'}}) + '\n')


def said(f, *a):
    with contextlib.redirect_stdout(io.StringIO()) as o: rc = f(*a)
    return rc, o.getvalue()


def put(p, t):
    with open(p, 'w') as f: f.write(t)


T = os.path.join(tempfile.mkdtemp(prefix='tg_save_'), 'hooks'); os.mkdir(T); D = os.path.join(T, 'DESIGN.md')
r = Rec(); r.he('m1', 'fix it'); put(D, '# x\nAsk: a bug.\n## Files\nx.py\n')

# --- fix(): nothing the save would refuse goes to the review ---
new = os.path.join(T, 'score.py'); put(new, 'x = 1\n'); live = '/mnt/project-files/valuation/score.py'
g.trials, keep = (lambda h: [dict(rc=0, out='', cmd='')]), g.save_refuses
fixed = lambda: said(g.fix, ['--review', D, f'{live}={new}'], r.path)
g.save_refuses = lambda p: ['the save refuses it: MADE-UP NUMBER']
rc, out = fixed(); ok(rc == 1 and 'MADE-UP' in out and 'Approach key' not in out, 'fix: what the save refuses holds the review: ' + out[:200])
g.save_refuses = lambda p: []; rc, out = fixed(); ok(rc == 0 and 'Approach key' in out, 'fix: clean work goes to its one review: ' + out[:200])
g.save_refuses = keep
ok(g.save_refuses([('/tmp/elsewhere/x.py', new)]) == [], 'no project file, no trial save')
P = '/mnt/project-files/valuation/pack_repo.py'
if os.path.isfile(P):
    c, c2, P2 = os.path.join(T, 'pack_repo.py'), os.path.join(T, 'step_check.py'), os.path.join(os.path.dirname(P), 'step_check.py')
    put(c, open(P).read() + '\n\ndef late(n): return n > 37\n'); put(c2, open(P2).read() + '\n# a remark\n')
    no = str(g.save_refuses([(P, c), (P2, c2)], verify=False))
    ok('MADE-UP NUMBER' in no and '37' in no, 'the save: a number with no source is found in the copy: ' + no[:300])
    ok('step_check.py' not in no, 'the save: a sound copy beside it is not named: ' + no[:300])

print('FAIL ' + '\nFAIL '.join(fails) if fails else 'all passed'); sys.exit(bool(fails))
