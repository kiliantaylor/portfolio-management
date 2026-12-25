"""Tests for kept_call.py: python3 plugins/thread-guard/hooks/test_kept_call.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import kept_call as K, run, session_log as SL
LIVE, T = SL.LOG_DIR, tempfile.mkdtemp(prefix='test_kept_call_'); SL.LOG_DIR = os.path.join(T, 'log')
CODE = "import os\n\nprint(f'{os.getcwd()} $HOME `x` \\\\n')\n\ttabbed = 'é'\n"
ev = lambda tool, **i: dict(session_id='s1', hook_event_name='PreToolUse', tool_name=tool, tool_input=i, cwd='/tmp')
DENY = json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': 'NO'}})
def read(p):
    with open(p, encoding='utf-8', newline='') as f: return f.read()
use = lambda why: subprocess.run(why.split('\nUse it: ')[1], shell=True, capture_output=True, text=True, executable='/bin/bash')
why = lambda e: json.loads(run.kept(e, DENY))['hookSpecificOutput']['permissionDecisionReason']
try:
    # Write: the command it gives puts exactly the text there
    to = f"{T}/it's a.py"; w = why(ev('Write', file_path=to, content=CODE)); assert w.startswith('NO\n') and 'DO NOT WRITE IT OUT AGAIN' in w and not os.path.exists(to)
    assert use(w).returncode == 0 and read(to) == CODE and why(ev('Write', file_path=to, content=CODE)) == w   # the same call, the same copy
    # Edit: likewise, on the file as it is by then; nothing when the old text is not there once
    e = ev('Edit', file_path=to, old_string="print(f'{os.getcwd()} $HOME", new_string='print("new $HOME'); w = why(e)
    assert use(w).returncode == 0 and read(to) == CODE.replace(e['tool_input']['old_string'], 'print("new $HOME') and use(w).returncode != 0
    with open(to, 'w') as f: f.write('a a\n')
    assert use(why(ev('Edit', file_path=to, old_string='a', new_string='b'))).returncode and read(to) == 'a a\n'
    assert use(why(ev('Edit', file_path=to, old_string='a', new_string='b', replace_all=True))).returncode == 0 and read(to) == 'b b\n'
    # Bash: each heredoc, under the name it was for
    w = why(ev('Bash', command=f"mkdir -p /tmp/q && cat > /tmp/q/one.py <<'EOF' && python3 /tmp/q/one.py\n{CODE}EOF\npython3 - 5 <<'E2'\nx = 1\nE2\ntee /tmp/q/two.md >/dev/null <<\\E3\nhi\nE3"))
    S = re.findall(r'(/\S+) \(the text (.*)\)', w); assert [read(p) for p, _ in S] == [CODE, 'x = 1\n', 'hi\n'] and [t for _, t in S] == ['for /tmp/q/one.py', 'given to: python3 - 5', 'for /tmp/q/two.md'], w
    assert 'before the shell' not in w and 'before the shell' in why(ev('Bash', command='cat > /tmp/a <<E\n$HOME\nE'))
    w = why(ev('Bash', command='python3 -c "\nx = 1\n"')); assert read(re.search(r'Saved: (\S+)', w)[1]) == 'python3 -c "\nx = 1\n"'
    for x in (ev('Bash', command='rm -rf /x'), ev('Read', file_path='/x')): assert run.kept(x, DENY) == DENY
    # THE CASE OF 12-25, 1:06 AM, through all checks at once: code written by heredoc and a script run in the same command
    SL.LOG_DIR = LIVE   # testenv's folder, as the started run.py has it
    x = dict(ev('Bash', command=f"cat > {T}/made_up.py <<'EOF'\n{CODE}EOF\npython3 {T}/made_up.py"), session_id=f'kept{os.getpid()}')
    os.makedirs(f'{T}/root/valuation'); open(f'{T}/root/valuation/once.py', 'w').close()   # once_check.py refuses only where there is a once.py to send it to
    r = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'every'], input=json.dumps(x), capture_output=True, text=True, env=dict(os.environ, THREAD_GUARD_FRESH='1', ONCE_ROOT=f'{T}/root'))
    h = json.loads(r.stdout)['hookSpecificOutput']; w = h['permissionDecisionReason']
    assert h['permissionDecision'] == 'deny' and 'once.py' in w and read(re.search(r'Saved: (\S+)', w)[1]) == CODE, r
    shutil.rmtree(K.folder(x))
finally: shutil.rmtree(T, ignore_errors=True)
print('kept_call tests passed')
