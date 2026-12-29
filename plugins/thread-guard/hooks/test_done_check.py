"""Tests for done_check.py: python3 plugins/thread-guard/hooks/test_done_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import contextlib, io, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import done_check as h

T = tempfile.mkdtemp(); V = os.path.join(T, 'valuation'); O = os.path.join(T, 'thread-guard', 'owed_outputs'); os.makedirs(V); h.VAL = V
with open(os.path.join(V, 'live_outputs.py'), 'w') as f:   # the names this check uses of the project's live_outputs.py
    f.write('import json, os\nD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thread-guard", "owed_outputs")\nNEXT = "next"\n'
            'def session(): return os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID") or ""\n'
            'def owed(mine=None): return [e for e in (json.load(open(os.path.join(D, f))) for f in os.listdir(D)) if e["session"] == mine]\n'
            'def line(e): return e["output"] + ": rebuild it"\n')
os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = 'cse_me'
POST, COORD, RES = 'mcp__hearthbot__post_message', 'mcp__hearthbot__message_coordinator', 'mcp__hearthbot__set_thread_resolved'


def ask(tool, **inp):
    out = io.StringIO(); keep, sys.stdin = sys.stdin, io.StringIO(json.dumps(dict(tool_name=tool, tool_input=inp)))
    try:
        with contextlib.redirect_stdout(out): h.main()
    finally: sys.stdin = keep
    return json.loads(out.getvalue())['hookSpecificOutput'] if out.getvalue() else {}


DONE = [(POST, dict(text='Fixed.', update_type='result')), (COORD, dict(text='Fixed.', update_type='ready')), (RES, dict(resolved=True))]
assert not any(ask(t, **i) for t, i in DONE)                                         # nothing recorded, no folder
os.makedirs(O)
def owe(who): json.dump(dict(output='analyst-revision scores', session=who), open(os.path.join(O, 'a.json'), 'w'))
owe('cse_other'); assert not any(ask(t, **i) for t, i in DONE)                       # another thread's fix
owe('cse_me')
for t, i in DONE:
    a = ask(t, **i); assert a['permissionDecision'] == 'deny' and 'analyst-revision scores: rebuild it' in a['permissionDecisionReason'], (t, a)
for t, i in ((POST, dict(text='x', update_type='progress')), (POST, dict(text='x', update_type='needs_you')), (COORD, dict(text='x')), (RES, dict(resolved=False)), ('Bash', dict(command='x'))): assert not ask(t, **i), (t, i)
os.remove(os.path.join(O, 'a.json')); assert not any(ask(t, **i) for t, i in DONE)   # made again
C = json.load(open(os.path.join(HERE, 'checks.json')))['hooks']['PreToolUse']; import re
assert all(any(re.search(e['matcher'], t) and any('done_check.py' in k['command'] for k in e['hooks']) for e in C) for t, _ in DONE)   # it is registered for all three
import run; assert 'done_check.py' not in run.ADVISORY                               # its refusal stays one
print('done_check tests passed')
