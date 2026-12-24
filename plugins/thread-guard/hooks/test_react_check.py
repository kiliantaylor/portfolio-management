"""Tests for react_check.py: python3 plugins/thread-guard/hooks/test_react_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import react_check as h


def live(tool, inp):
    """The answer of the whole plugin, started as the app starts it."""
    ev = {'session_id': 'react-test', 'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_input': inp, 'cwd': '/tmp', 'tool_use_id': 't'}
    p = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'every'], input=json.dumps(ev), capture_output=True, text=True, timeout=120)
    return (json.loads(p.stdout) if p.stdout.strip() else {}).get('hookSpecificOutput') or {}


R = {'message_id': 'cmsg_x', 'emoji': 'eyes'}
for t in ('mcp__hearthbot__react', 'mcp__other_server__react'):
    a = live(t, R)
    assert a.get('permissionDecision') == 'deny' and a['permissionDecisionReason'] == h.MSG, (t, a)   # refused, with the one line and nothing added
assert live('mcp__hearthbot__unreact', R).get('permissionDecision') != 'deny'                        # taking one back
for t in ('mcp__hearthbot__post_message', 'mcp__hearthbot__no_reply_needed', 'mcp__x__react_app', 'Bash', None): assert h.check(t) is None, t
print('react_check tests passed')
