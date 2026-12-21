import testenv  # first: a test never touches the live thread-guard record
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import class_check as c

MC, MT, PM = 'mcp__hearthbot__message_coordinator', 'mcp__hearthbot__message_thread', 'mcp__hearthbot__post_message'
chk = lambda tool, text: c.check(tool, {'text': text})

# refused (as a note through run.py): a fix order with no pair, an empty class, a class that repeats the incident,
# and a class tied to the incident's one name or date
r = chk(MC, 'Please start a thread to fix the INTC 12-09 carry-trace failure.')
assert r and '"Incident:"' in r and '"Class:"' in r, r
r = chk(MC, 'Fix the carry flag.\nIncident: INTC 12-09 carry-trace failure.')
assert r and '"Class:"' in r and '"Incident:"' not in r.split('no ')[1], r
r = chk(MT, 'Fix this.\nIncident: TT am_margin says next year\nClass:')
assert r and 'empty' in r, r
r = chk(MC, 'Fix this.\nIncident: TT am_margin says next year\nClass: TT am_margin says next year')
assert r and 'repeats' in r, r
r = chk(MC, 'Fix this.\nIncident: TT am_margin says next year\nClass: TT am_margin')
assert r and 'repeats' in r, r
r = chk(MC, 'Fix this.\nIncident: the VST residual on 2026-06\nClass: VST 2026-06 Zacks gap')
assert r and 'one name or date' in r, r

# passes: a real class, a status report that a fix is done, a non-fix hand-off, and a post that is not a hand-off
assert chk(MC, 'Fix this.\nIncident: TT am_margin says "next year"\nClass: relative dates in any driver derivation that the '
               'date check cannot resolve to a year') is None
assert chk(MC, '- **Incident:** INTC 12-09 carry trace\n- **Class:** carry checks that read a round base across every name\n'
               'Please fix the class.') is None
assert chk(MC, 'The carry-trace fix is merged and the nightly passes.') is None
assert chk(MC, 'Applied fixed the check last night; the nightly passed.') is None
assert chk(MC, 'Please start a thread to update the APP peer table.') is None
assert chk(PM, 'Fix the INTC carry flag.') is None

# through run.py: the refusal reaches the session as a note (advisory since the 2026-12-20 rebuild), never a deny
ev = {'hook_event_name': 'PreToolUse', 'tool_name': MC, 'tool_input': {'text': 'Fix the INTC carry flag.'},
      'session_id': 'test-class-check', 'transcript_path': ''}
p = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'class_check.py'], input=json.dumps(ev), capture_output=True,
                   text=True, timeout=60)
assert p.returncode == 0, p
out = json.loads(p.stdout.strip().splitlines()[-1])['hookSpecificOutput']
assert 'permissionDecision' not in out and 'FIX THE WHOLE CLASS' in out['additionalContext'], out
# the bare check denies (so a hook without run.py would still refuse): SystemExit-free deny line
p = subprocess.run([sys.executable, os.path.join(HERE, 'class_check.py')], input=json.dumps(ev), capture_output=True, text=True,
                   timeout=30)
assert json.loads(p.stdout)['hookSpecificOutput']['permissionDecision'] == 'deny', p.stdout
print('test_class_check: ok')
