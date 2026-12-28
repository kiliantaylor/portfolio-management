#!/usr/bin/env python3
"""deny_rule_check.py: every deny rule in settings.json has a reason and a way on, and the check answers just where the app refuses."""
import testenv  # noqa: F401
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import deny_rule_check as C, run

SETTINGS = os.path.join(HERE, '..', '..', '..', '.claude', 'settings.json')
RULES = json.load(open(SETTINGS))['permissions']['deny'] if os.path.exists(SETTINGS) else C.rules()
none = [r for r in RULES if not C.why(r)]
assert RULES and not none, f'deny rules without a reason in deny_rule_check.WHY: {none}'

R = '/tmp/wb/valuation/runs/none'
# refused by the app itself on 2026-12-28, each tried there
for c in (f'mkdir -p {R} && rm -r {R}; echo done', f'FOO=1 rm -f {R}; echo a', f'for i in 1; do rm -f {R}; done; echo a', f'echo "$(rm -f {R})"; echo a', f'timeout 5 rm -f {R}; echo a',
          'rm -f "/tmp/wb/valuation"/runs/none; echo a'):
    r = C.check('Bash', {'command': c}, RULES)
    assert r and '`rm -' in r and 'runs' in r and 'What to change: ' in r and 'mktemp -d' in r, (c, r)
# let through by the app on the same day
for c in ('mkdir -p /tmp/wb2/zz && rm -r /tmp/wb2/zz; echo done', 'rm -f /tmp/wb-none 2>/tmp/valuation/runs_x; echo a', f"cat > /tmp/n.txt <<'E'\nrm -f {R}\nE\necho a", f'ls {R}', f"echo 'rm -f {R}'"):
    assert C.check('Bash', {'command': c}, RULES) is None, c
for c, w in (('rsync -a /mnt/project-files /tmp/x', 'sizing_dry.py'), ('git commit --no-verify -m x', 'safe_commit.py')): assert w in C.check('Bash', {'command': c}, RULES), c
assert 'model_engine.py' in C.check('mcp__Google_Sheets__update_values', {}, RULES) and C.check('mcp__Google_Sheets__get_values', {}, RULES) is None
r = C.check('Bash', {'command': 'foo bar'}, ['Bash(foo *)']); assert 'nobody wrote down why' in r and '`foo bar`' in r

# the runner: no refusal goes out without words, whichever check and whichever form
J, bare = json.dumps, {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny'}}
for kind, code, out in (('PreToolUse', 0, J(bare)), ('PreToolUse', 2, ''), ('PreToolUse', 0, J({'decision': 'block'})), ('Stop', 0, J({'decision': 'block', 'reason': ' '})), ('Stop', 2, '')):
    a = json.loads(run.merge(kind, [('some_check.py', code, out, '')])[0]); said = a.get('reason') or a['hookSpecificOutput']['permissionDecisionReason']
    assert 'some_check.py' in said and 'gave no reason' in said, (kind, code, out, a)
assert 'deny_rule_check.py' in run.STILL_REFUSE and ('deny_rule_check.py' in [c for c, _ in run.checks_for({'hook_event_name': 'PreToolUse', 'tool_name': 'Bash'})])
print('deny_rule_check tests passed')
