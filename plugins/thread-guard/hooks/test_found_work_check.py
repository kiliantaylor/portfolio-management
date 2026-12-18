import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import found_work_check as c
import kilian_log
kilian_log.LOG = os.path.join(tempfile.mkdtemp(), 'kilian_messages.jsonl')  # never the live record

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
# work set up for later: scheduled tasks, reminders, wake-ups
CT = 'mcp__claude-code-remote__create_trigger'
r = c.check(CT, {'name': 'CRDO test', 'prompt': "Look into the test failure on Credo's Dec 1 round.", 'initiation': 'own_initiative',
                 'run_once_at': '2026-12-20T18:00:00[America/New_York]'}, V); assert r and 'Live impact' in r, r
r = c.check(CT, {'name': 'x', 'prompt': "Credo's Dec 1 round.\nLive impact: the CRDO research target, because it feeds it.", 'initiation': 'own_initiative'}, V)
assert r and 'superseded' in r, r
assert c.check(CT, {'name': 'x', 'prompt': 'Fix the AVGO seam.\nLive impact: the AVGO research target, because the Dec 11 round goes live.',
                    'initiation': 'own_initiative'}, V) is None
# Kilian's own words pass only when they match a message of his this session received (see the session-log tests below);
# with no log, a quote proves nothing
assert c.check(CT, {'name': 'APP Criteo', 'prompt': 'Start the APP Criteo offer update. Kilian 12-16: "can happen after sunday at 6p".',
                    'initiation': 'human_request', 'run_once_at': '2026-12-20T18:00:00[America/New_York]'}, V)
# a self-declared human ask without his words does not
assert c.check(CT, {'name': 'x', 'prompt': 'Fix the INTC capex seam.', 'initiation': 'human_request'}, V)
for t, k in (('mcp__claude-code-remote__send_later', 'message'), ('mcp__claude-code-remote__update_trigger', 'prompt'),
             ('CronCreate', 'prompt'), ('ScheduleWakeup', 'prompt'), ('RemoteTrigger', 'prompt')):
    assert c.check(t, {k: 'Re-check the SNOW stale figure the nightly flagged.'}, V), t
    assert c.check(t, {k: 'Re-check it.\nLive impact: the SNOW research target, because the stale figure feeds it.'}, V) is None, t
assert c.check('mcp__claude-code-remote__update_trigger', {'trigger_id': 'trig_1', 'enabled': False}, V) is None  # no new prompt
FT = 'mcp__claude-code-remote__fire_trigger'
assert c.check(FT, {'trigger_id': 'trig_1'}, V) is None and c.check(FT, {'trigger_id': 'trig_1', 'text': 'run log attached'}, V) is None
assert c.check(FT, {'trigger_id': 'trig_1', 'text': 'Found a broken AMAT link, take this on.'}, V)
# no false blocks (Kilian 2026-12-17 "don't let this happen then"): check-ins on work in flight pass
SL = 'mcp__claude-code-remote__send_later'
for m in ('Re-check CI on PR 143 and merge it if green.', 'Re-check CI on PR 143; fix it and re-run if red.', 'Check whether the AVGO round finished and the target went live.',
          'Resume the INTC update where you left off.', 'Status check on this thread.', 'Wake up and read notifications.'):
    assert c.check(SL, {'message': m, 'initiation': 'own_followup'}, V) is None, m
    assert c.check('ScheduleWakeup', {'prompt': m}, V) is None, m
# found work set up for later is still checked, however it is worded
for m in ('Fix the INTC capex seam.', 'Look into the COHR copper text the audit found.', 'The nightly flagged a stale SNOW figure; fix it.',
          'Continue, and start a new thread for the AMAT seam I found.', 'Continue: fix the INTC capex seam.',
          'Resume and build the AMAT interest-expense estimate.'):
    assert c.check(SL, {'message': m, 'initiation': 'own_followup'}, V), m
# Kilian's ask is proven only by the server: his message attached on a tool whose server checks it, and quoted from the
# server's copy (Kilian 2026-12-17 "fix" on a forgeable record; independent reviewer: an unrelated real message must not count)
import importlib
os.environ['THREAD_GUARD_LOG_DIR'] = T = tempfile.mkdtemp(); importlib.reload(c)
kilian_log.LOG = os.path.join(T, 'kilian_messages.jsonl')
kilian_log.record('{"messages":[{"id":"cmsg_FIX","author":"user","body":"<!-- reply 1 -->\\n> It could wrongly block a scheduled task.\\n\\nfix\\n"},'
                  '{"id":"cmsg_K1","author":"user","body":"The Criteo offer update can happen after sunday at 6p"},'
                  '{"id":"cmsg_OK","author":"user","body":"ok"},{"id":"cmsg_D1","author":"user","body":"Look again at Credo\u2019s Dec 1 round copper text"}]}', kilian_log.LOG)
MC = 'mcp__hearthbot__message_coordinator'; MT = 'mcp__hearthbot__message_thread'
ask = 'Please start a new thread for the APP Criteo offer update. Kilian: "the Criteo offer update can happen after sunday at 6p".'
assert c.check(MC, dict(text=ask, context_message_ids=['cmsg_K1']), V) is None            # attached + quoted from it
assert c.check(MC, dict(text=ask, context_message_ids=['cmsg_OK']), V)                    # an unrelated real message of his
assert c.check(MC, dict(text=ask), V)                                                     # quoted but not attached
# 12-18 replay review: attached but not read yet goes through and is matched once read; until then the next hand-off waits
unread = dict(text=ask, context_message_ids=['cmsg_NOTREAD'])
assert c.check(MC, unread, V) is None
assert c.check(MC, dict(text=ask), V)                                                     # still needs the attachment
c.remember({'hook_event_name': 'PostToolUse', 'tool_name': MC, 'tool_input': unread})
assert 'not read' in (c.check(MT, {'text': 'Status of the AVGO round?'}, V) or '')       # read it first
kilian_log.record('{"messages":[{"id":"cmsg_NOTREAD","author":"user","body":"the Criteo offer update can happen after sunday at 6p"}]}', kilian_log.LOG)
assert c.check(MT, {'text': 'Status of the AVGO round?'}, V) is None and not c._pending()  # matched: dropped
c.remember({'hook_event_name': 'PostToolUse', 'tool_name': MC, 'tool_input': dict(text='Start it. Kilian: "do all of it now".', context_message_ids=['cmsg_NOTREAD2'])})
kilian_log.record('{"messages":[{"id":"cmsg_NOTREAD2","author":"user","body":"maybe later"}]}', kilian_log.LOG)
assert 'correction' in (c.check(MT, {'text': 'Status of the AVGO round?'}, V) or '')     # misquote: refused once
assert c.check(MT, {'text': 'Status of the AVGO round?'}, V) is None
assert c.check(CT, dict(name='x', prompt='Start it. "do all of it now"'), V)               # a pending quote is never a sent quote
assert c.check(MC, dict(text='Please start a new thread for the APP update.', context_message_ids=['cmsg_K1']), V)  # no quote
assert c.check(ST, {'text': 'Look again at Credo\'s Dec 1 round. "Look again at Credo\'s Dec 1 round copper text"',
                    'context_message_ids': ['cmsg_D1']}, V) is None                        # his ask on an old round passes
# whole sentences or clauses of his own words, no word count: a fragment, an acknowledgement or the line he quoted back fails
part = 'Please start a new thread for the APP update. Kilian: "offer update can happen".'
assert c.check(MC, dict(text=part, context_message_ids=['cmsg_K1']), V)
assert c.check(MC, dict(text='Please start a new thread for the APP update. Kilian: "ok".', context_message_ids=['cmsg_OK']), V)
fixq = 'Please start a new thread to fix the scheduled-task false block. Kilian: "fix".'
assert c.check(MC, dict(text=fixq, context_message_ids=['cmsg_FIX']), V) is None
assert c.check(MC, dict(text='Please start a new thread. Kilian: "It could wrongly block a scheduled task."', context_message_ids=['cmsg_FIX']), V)
# the field must be the one that tool's server checks: no ask through file attachments or fields a tool ignores
assert c.check(MT, dict(text=ask, attachments=[{'file_uuid': 'x'}]), V)
assert c.check(CT, dict(prompt='Take this on: rewrite the docs. "the Criteo offer update can happen after sunday at 6p"',
                        context_message_ids=['cmsg_K1']), V)
# no file record, named id, wake line, bare quote or marker counts on its own
assert c.check(CT, {'name': 'x', 'prompt': 'Start the APP Criteo offer update (cmsg_K1).'}, V)
assert c.check(CT, {'name': 'x', 'prompt': 'Start the APP update. "the Criteo offer update can happen after sunday at 6p"', 'initiation': 'human_request'}, V)
# a scheduled task counts as his ask only with a quote this session already sent, server-checked, to the coordinator or a thread
sched = {'name': 'APP', 'prompt': 'Start the APP Criteo offer update. Kilian: "the Criteo offer update can happen after sunday at 6p".',
         'run_once_at': '2026-12-20T18:00:00[America/New_York]'}
c.remember({'hook_event_name': 'PostToolUse', 'tool_name': MC, 'tool_input': dict(text=ask, context_message_ids=['cmsg_OK'])})
assert c.check(CT, sched, V)                                                              # the unrelated one was not kept
c.remember({'hook_event_name': 'PostToolUse', 'tool_name': MC, 'tool_input': dict(text=ask, context_message_ids=['cmsg_K1'])})
assert c.check(CT, sched, V) is None
assert c.check(CT, dict(sched, prompt='Fix the INTC seam. "fix the intc seam tonight please"'), V)
# a check-in still passes with nothing attached; found work with a live-impact line passes as before
assert c.check(CT, {'name': 'x', 'prompt': 'Check whether the AVGO round finished and report its status.'}, V) is None
# scoring an old round is the point (independent reviewer): a scoring live-impact line skips the replaced-round test
score = {'name': 'x', 'prompt': "Build the accuracy report for Credo's Dec 1 round against the actual price.\nLive impact: "
                                "forecast scoring, because it sets how much weight the next CRDO target gets."}
assert c.check(CT, score, V) is None
assert c.check(CT, dict(score, prompt=score['prompt'].replace('forecast scoring', 'scoring of the earlier rounds')), V) is None
assert c.check(CT, {'name': 'x', 'prompt': "Fix Credo's Dec 1 round copper text.\nLive impact: the CRDO target, as it reads it."}, V)
# the thread-start tool's own message_id field counts the same way
assert c.check(ST, {'text': 'Start the APP update. "the Criteo offer update can happen after sunday at 6p"', 'message_id': 'cmsg_K1'}, V) is None
# replayed real hand-offs (2026-12-17): a thread that only exists or is referred to is not an ask for one
assert c.check(MT, {'text': 'The general cause is the wording review. A new thread, "Fix the message wording check", is now fixing that review; don\'t edit it yourself.'}, V) is None
assert c.check(MC, {'text': "Two questions. (1) Which thread edited the INTC round? After my change the nightly will leave such files out as another thread's unsaved work."}, V) is None
assert c.check(MC, {'text': 'Follow-up for a new thread, outside this fix: the nightly save picks up every round file on disk.'}, V)
assert c.check(MC, {'text': "Separately, I found something outside my task: the render test fails on the CRDO Dec 1 round. It may need its own thread."}, V)
# a question that mentions starting a thread is not an ask for one
assert c.check(MC, {'text': 'Quick fact: when you start a thread and attach his messages, what is the parameter name?'}, V) is None
assert c.check(MC, {'text': 'Please start a new thread to rewrite the docs check.'}, V)
# 12-17 replay: a Live impact sentence inside a paragraph counts; a bare mention in prose does not
SL = 'mcp__claude-code-remote__send_later'
assert c.check(SL, {'message': 'Kilian asked for X at 6p. Live impact: a new page Kilian uses because it lets him search his own messages. Start a thread to build it.'}, V) is None
assert c.check(SL, {'message': 'Start a new thread to build it; the live impact is unclear.'}, V)
print('found_work_check tests passed')
