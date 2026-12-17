import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import found_work_check as c

# fake project: CRDO rounds 12-01, 12-02, 12-11 (live 12-11); AVGO rounds 11-20 (live), 12-11 (in progress)
V = tempfile.mkdtemp()
def put(p, d):
    os.makedirs(os.path.dirname(os.path.join(V, p)), exist_ok=True); json.dump(d, open(os.path.join(V, p), 'w'))
for d in ('2026-12-01', '2026-12-02', '2026-12-11'): put(f'runs/{d}/CRDO/supervisor.json', {})
for d in ('2026-11-20', '2026-12-11'): put(f'runs/{d}/AVGO/supervisor.json', {})
put('runs/2026-12-16/CRDO/result.json', {'research_as_of': '2026-12-11'})
put('runs/2026-12-16/AVGO/result.json', {'research_as_of': '2026-11-20'})
put('data/cik_map.json', {'CRDO': {'name': 'Credo Technology Group Holding Ltd'}, 'AVGO': {'name': 'Broadcom Inc.'}})

ST = 'mcp__hearthbot__start_thread'
chk = lambda tool, text, **kw: c.check(tool, dict(kw, text=text), V)

# the case that started it: Credo's Dec 1 round test failure, nothing live
r = chk(ST, "Investigate the test failure on Credo's Dec 1 round.")
assert r and 'Live impact' in r, r
r = chk(ST, "Investigate the test failure on Credo's Dec 1 round.\nLive impact: the CRDO research target, because the round feeds it.")
assert r and 'superseded' in r and 'CRDO 2026-12-01' in r, r
r = chk(ST, "Fix the CRDO 12-01 gm_optical carry flag.\nLive impact: none, it is a finished round.")
assert r and 'nothing live' in r, r
assert chk(ST, 'Fix the seam.\nLive impact: the numbers.') and 'live thing' in chk(ST, 'Fix the seam.\nLive impact: the numbers.')
assert 'why' in chk(ST, 'Fix the seam.\nLive impact: the AVGO research target.')
# passes: names the live thing and why
ok = "Fix the AVGO AI-revenue seam in the Dec 11 round.\nLive impact: the AVGO research target, because that round goes live when it finishes."
assert chk(ST, ok) is None
assert chk(ST, "Fix Credo's Dec 11 round copper text.\nLive impact: the CRDO live research target, which reads that round.") is None
# a superseded round named next to the live one passes (not only old work)
assert chk(ST, "CRDO Dec 1 and Dec 11 rounds share the bug.\nLive impact: the CRDO research target, since the Dec 11 round feeds it.") is None
# code/tooling found work passes when it names the checks every session runs
assert chk(ST, 'The carry check false-alarms.\nLive impact: every update round, because the check blocks gate acceptance.') is None
# Kilian's own ask (his message attached) is not checked
assert c.check(ST, {'text': "Look at Credo's Dec 1 round", 'context_message_ids': ['cmsg_1']}, V) is None
# threads handing found work to the coordinator
MC = 'mcp__hearthbot__message_coordinator'
assert chk(MC, 'Please start a new thread to fix the INTC capex seam I found.')
assert chk(MC, 'Please start a new thread to fix the INTC capex seam.\nLive impact: the INTC research target, as the seam feeds FY29 capex.') is None
assert chk(MC, 'Status: done, the PR is merged.') is None  # not a hand-off
# coordinator to an existing thread / other sessions
MT = 'mcp__hearthbot__message_thread'
assert chk(MT, 'The nightly flagged a stale SNOW figure; take this on.')
assert chk(MT, 'Thanks, carry on with the round.') is None
assert c.check('mcp__claude-code-remote__send_message', {'message': 'Found a broken AMAT link, please pick it up.'}, V)
assert c.check('mcp__hearthbot__post_message', {'text': 'anything'}, V) is None
# unreadable project data: the round test is skipped, the live-impact line still needed
E = tempfile.mkdtemp()
assert c.check(ST, {'text': "Credo's Dec 1 round.\nLive impact: the CRDO research target, because it feeds it."}, E) is None
assert c.check(ST, {'text': "Credo's Dec 1 round."}, E)
# hook entry point prints a deny
h = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'found_work_check.py')
out = subprocess.run([sys.executable, h], input=json.dumps({'tool_name': ST, 'tool_input': {'text': 'fix x'}}), capture_output=True,
                     text=True, env=dict(os.environ, FOUND_WORK_VAL_DIR=V)).stdout
assert json.loads(out)['hookSpecificOutput']['permissionDecision'] == 'deny'
print('found_work_check tests passed')
