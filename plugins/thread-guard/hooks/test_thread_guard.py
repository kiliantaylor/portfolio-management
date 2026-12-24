#!/usr/bin/env python3
"""Replays the 2026-12-01 05:45-05:58Z silence in thread 'Stop the vol target forcing sells into strength'."""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import thread_guard as g

def T(s): return dt.datetime.fromisoformat('2026-12-01T' + s + '+00:00')
def wake(t, i, who='human', trust='principal'):
    return {'type': 'user', 'timestamp': f'2026-12-01T{t}Z', 'message': {'role': 'user', 'content':
            f'<wake reason="mention"><message trigger="true" from="{who}" trust="{trust}" id="{i}">x</message></wake>'}}
def call(t, name, inp=None):
    return {'type': 'assistant', 'timestamp': f'2026-12-01T{t}Z', 'message': {'content': [{'type': 'tool_use', 'name': name, 'input': inp or {}}]}}
def tr(entries):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
    f.write('\n'.join(json.dumps(e) for e in entries)); f.close(); return f.name
P = 'mcp__hearthbot__post_message'
base = [wake('05:00:00', 'a'), wake('05:46:23', 'm1'), call('05:48:32', P, {'text': 'Yes...'})]
LONG = {'command': 'git commit && python3 publish_pt.py', 'timeout': 600000}
fails = 0
def expect(name, got, want):
    global fails
    ok = (got is not None) == want
    fails += not ok
    print(('ok  ' if ok else 'FAIL'), name, '->', (got or 'allowed')[:90])

p = tr(base)
expect('05:49:15 10-min foreground Bash after 43 s of quiet is refused', g.check('Bash', LONG, p, T('05:49:15')), True)
expect('same call in background is allowed', g.check('Bash', dict(LONG, run_in_background=True), p, T('05:49:15')), False)
expect('short Bash right after a line is allowed', g.check('Bash', {'command': 'ls'}, p, T('05:49:15')), False)
p = tr(base + [wake('05:49:20', 'm2'), call('05:49:22', 'mcp__hearthbot__react')])
expect('05:49:20 msg, only a reaction, 70 s later: refused', g.check('Read', {}, p, T('05:50:30')), True)
expect('thread tools never blocked', g.check(P, {}, p, T('05:50:30')), False)
p = tr(base + [wake('05:49:20', 'm2'), call('05:49:40', P)])
expect('replied, 3.5 min of quiet later: KEEP TALKING', g.check('Read', {}, p, T('05:53:10')), True)
expect('replied, 1 min later: allowed', g.check('Read', {}, p, T('05:50:40')), False)
p = tr(base + [wake('05:53:30', 'm3', trust='peer')])
expect('edit wake (peer) does not count as a new message', g.check('Read', {}, p, T('05:50:00')), False)
p = tr([wake('05:00:00', 'a'), call('05:00:30', P)])
expect('Kilian away > 30 min: no heartbeat', g.check('Bash', LONG, p, T('05:45:00')), False)
p = tr([{'type': 'user', 'timestamp': '2026-12-01T05:00:00Z', 'message': {'content': 'nightly run'}}])
expect('no thread (scheduled run): never blocked', g.check('Bash', LONG, p, T('05:45:00')), False)
expect('Agent after other work since the last line: refused (not announced)',
       g.check('Agent', {'run_in_background': False}, tr(base + [call('05:48:40', 'Bash', {'command': 'ls'})]), T('05:49:00')), True)
relay = {'type': 'user', 'timestamp': '2026-12-01T05:57:54Z', 'message': {'role': 'user', 'content':
         '<wake reason="spawn"></wake><relay from="coordinator"><cited id="cmsg_K" author="user" name="Kilian" at="2026-12-01T05:57:45Z">too long</cited><note>fix it</note></relay>'}}
p = tr([relay])
expect('Kilian message forwarded by the coordinator, 90 s unanswered: refused', g.check('Read', {}, p, T('05:59:24')), True)
p = tr([relay, call('05:58:10', P), dict(relay, timestamp='2026-12-01T06:05:00Z')])
expect('same cited id forwarded again does not reset the reply clock', g.check('Read', {}, p, T('06:01:00')), False)
# 2026-12-01 false positives ("Prove every rule check actually blocks"): a relayed thread message, and OPEN CARDS
def relay_from(t, frm, cid, at):
    return {'type': 'user', 'timestamp': f'2026-12-01T{t}Z', 'message': {'role': 'user', 'content':
            f'<wake reason="relay"></wake><coordinator-relay><relay from="{frm}" session="s"><cited id="{cid}" author="user" at="2026-12-01T{at}Z">x</cited>'
            '<note>merged, rebase</note></relay></coordinator-relay>'}}
spawn = relay_from('16:03:00', 'coordinator', 'cmsg_K1', '16:01:00')
p = tr([spawn, call('16:07:00', P), relay_from('16:08:15', 'thread', 'cmsg_K2', '16:01:30')])
expect('Kilian message cited in a relay from another thread does not restart the reply clock',
       g.check('Read', {}, p, T('16:09:20')), False)
p = tr([spawn, call('16:07:00', P), relay_from('16:08:15', 'coordinator', 'cmsg_K2', '16:08:00')])
expect('same message forwarded by the coordinator still needs a reply', g.check('Read', {}, p, T('16:09:20')), True)
p = tr([relay_from('16:40:00', 'coordinator', 'cmsg_K3', '16:01:00'), call('16:40:20', P)])
expect('forwarded message Kilian wrote 40 min ago: no heartbeat', g.check('Read', {}, p, T('16:45:00')), False)
expect('... but its reply clock starts on arrival', g.check('Read', {}, tr([relay_from('16:40:00', 'coordinator', 'cmsg_K3', '16:01:00')]), T('16:41:30')), True)
p = tr([relay_from('16:10:00', 'coordinator', 'cmsg_K4', '16:09:50'), call('16:10:20', P)])
expect('forwarded message written 10 min ago, quiet 4 min: KEEP TALKING', g.check('Read', {}, p, T('16:14:30')), True)
def card_post(t, uid, cid):
    return [{'type': 'assistant', 'timestamp': f'2026-12-01T{t}Z', 'message': {'content': [{'type': 'tool_use', 'id': uid,
             'name': 'mcp__hearthbot__request_decision', 'input': {'question': 'q', 'options': [{'label': 'a'}, {'label': 'b'}]}}]}},
            {'type': 'user', 'timestamp': f'2026-12-01T{t}Z', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid,
             'content': [{'type': 'text', 'text': json.dumps({'message_id': cid})}]}]}}]
carded = [wake('16:10:00', 'k5'), call('16:11:00', P)] + card_post('16:16:32', 'u1', 'cmsg_CARDaaaaaaaaaaaa')
p = tr(carded)
expect('card went out this turn, 4 min quiet: no KEEP TALKING (OPEN CARDS refuses the line)', g.check('Read', {}, p, T('16:20:40')), False)
expect('... nor LONG SILENT CALL', g.check('Bash', LONG, p, T('16:20:40')), False)
# 12-17 replay, changed 12-21 by design: the budget is Kilian's 3-minute beat, so a 300 s timeout is refused even 1 s after
p = tr([wake('16:10:00', 'k7'), call('16:10:30', P)])
expect('300 s call 1 s after a line: LONG SILENT CALL (over the 3-min beat)', g.check('Bash', {'command': 'x', 'timeout': 300000}, p, T('16:10:31')), True)
expect('300 s call 30 s after a line: LONG SILENT CALL', g.check('Bash', {'command': 'x', 'timeout': 300000}, p, T('16:11:00')), True)
expect('400 s call right after a line: LONG SILENT CALL', g.check('Bash', {'command': 'x', 'timeout': 400000}, p, T('16:10:31')), True)
p = tr(carded + [wake('16:21:00', 'k6')])
expect('Kilian writes after the card: reply clock runs again', g.check('Read', {}, p, T('16:22:30')), True)
p = tr(carded + card_post('16:16:40', 'u2', 'cmsg_CARDbbbbbbbbbbbb') + [
    {'type': 'user', 'timestamp': '2026-12-01T16:30:00Z', 'message': {'role': 'user', 'content':
     '<wake reason="decision"><message trigger="true" from="human" trust="principal" id="t1">chose a on cmsg_CARDaaaaaaaaaaaa</message></wake>'}}])
expect('tap on one card while another is open: no REPLY FIRST (RULES 5: no reply)', g.check('Read', {}, p, T('16:31:30')), False)
p = tr([wake('16:10:00', 'k7'), call('16:11:00', P)] + card_post('16:12:00', 'u3', 'cmsg_CARDcccccccccccc') + [wake('16:13:00', 'k8')])
expect('card from an earlier turn, Kilian writes: REPLY FIRST still applies', g.check('Read', {}, p, T('16:14:30')), True)

# SUBAGENTS (2026-12-02, CRDO citation gate): the parent posted, started background checker agents and ended its turn;
# 3+ min later every checker Read/WebFetch/Write was refused by KEEP TALKING, and a subagent can never post to clear it.
import subprocess
def run_hook(inp, path):
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'thread_guard.py')],
                         input=json.dumps(dict(inp, transcript_path=path)), capture_output=True, text=True).stdout
    return json.loads(out)['hookSpecificOutput']['permissionDecisionReason'] if out.strip() else None
now = dt.datetime.now(dt.timezone.utc)
iso = lambda d: d.isoformat().replace('+00:00', 'Z')
gate = [{'type': 'user', 'timestamp': iso(now - dt.timedelta(minutes=10)), 'message': {'role': 'user', 'content':
         '<wake reason="mention"><message trigger="true" from="human" trust="principal" id="g1">update CRDO</message></wake>'}},
        {'type': 'assistant', 'timestamp': iso(now - dt.timedelta(minutes=9)), 'message': {'content': [
         {'type': 'tool_use', 'name': P, 'input': {'text': 'Starting the citation gate'}}]}}]
p = tr(gate)
for tool, inp in [('Read', {'file_path': '/mnt/project-files/valuation/runs/2026-12-01/CRDO/gate/brief_shard_2.md'}),
                  ('WebFetch', {'url': 'https://www.sec.gov/x'}),
                  ('Write', {'file_path': '/mnt/project-files/valuation/runs/2026-12-01/CRDO/gate/shard_2.json'}),
                  ('Bash', {'command': 'python3 x.py', 'timeout': 600000})]:
    expect(f'subagent {tool} 9 min after the parent line: allowed',
           run_hook({'tool_name': tool, 'tool_input': inp, 'agent_id': 'a1b2', 'agent_type': 'general-purpose'}, p), False)
expect('subagent found by its transcript path: allowed',
       g.check('Read', {}, p, sub=g.is_subagent({'transcript_path': '/x/s/subagents/agent-a1.jsonl'})), False)
expect('parent itself 9 min quiet: still KEEP TALKING', run_hook({'tool_name': 'Read', 'tool_input': {}}, p), True)

# 2026-12-22: a missing status is a reminder, once per 3 min of quiet and kind, through the runner every hook call goes through
def runner(inp, path, sid):
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run.py'), 'thread_guard.py'],
                       input=json.dumps(dict(inp, transcript_path=path, session_id=sid, hook_event_name=inp.get('hook_event_name', 'PreToolUse'))),
                       capture_output=True, text=True).stdout
    h = json.loads(r)['hookSpecificOutput'] if r.strip() else {}
    return h.get('permissionDecision'), h.get('additionalContext') or ''
def quiet_log(age_s, wrote_s=None):
    at = lambda s: iso(dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=s))
    return tr([{'type': 'user', 'timestamp': at(wrote_s or age_s + 60), 'message': {'role': 'user', 'content':
                '<wake reason="mention"><message trigger="true" from="human" trust="principal" id="r1">go</message></wake>'}}] +
              ([{'type': 'assistant', 'timestamp': at(age_s), 'message': {'content': [{'type': 'tool_use', 'id': 'l1', 'name': P, 'input': {'text': 'x'}}]}}] if age_s else []))
import uuid
sid, p = 't' + uuid.uuid4().hex, quiet_log(240)
early = runner({'tool_name': 'Read', 'hook_event_name': 'PostToolUse'}, p, sid)
first, again = runner({'tool_name': 'Read', 'tool_input': {}}, p, sid), runner({'tool_name': 'Read', 'tool_input': {}}, p, sid)
expect('4 min quiet: the call goes through with a reminder, also after the early one', 'yes' if (early[1] and first[0] is None and 'KEEP TALKING' in first[1]) else None, True)
expect('the next call: no second reminder', again[1] or again[0] or None, False)
other = runner({'tool_name': 'Agent', 'tool_input': {'prompt': 'x'}}, quiet_log(30), sid)
expect('an agent 30 s after a line: never refused', other[0], False)
p = quiet_log(60); long = runner({'tool_name': 'Bash', 'tool_input': {'command': 'x', 'timeout': 600000}}, p, sid)
expect('a 600 s command 1 min after a line: goes through with its own reminder', 'yes' if (long[0] is None and 'LONG SILENT CALL' in long[1]) else None, True)
q = tr(gate); t0 = now
expect('still quiet 3 min later: another reminder', 'yes' if (g.reminder_key('KEEP TALKING', q, t0) != g.reminder_key('KEEP TALKING', q, t0 + dt.timedelta(seconds=180))) else None, True)
expect('his unanswered message still refuses', 'yes' if (runner({'tool_name': 'Read', 'tool_input': {}}, quiet_log(0, 90), sid)[0] == 'deny') else None, True)

# EARLY NUDGE (2026-12-07): the PostToolUse run warns before KEEP TALKING / REPLY FIRST would refuse a call
p = tr(base)
expect('nudge: 100 s quiet after a line -> no nudge yet', (g.nudge(p, T('05:50:12')) or [None, None])[1], False)
expect('nudge: 2 min 30 s quiet -> nudge', (g.nudge(p, T('05:51:05')) or [None, None])[1], True)
expect('nudge: subagent never nudged', (g.nudge(p, T('05:51:05'), sub=True) or [None, None])[1], False)
p = tr(base + [wake('05:52:00', 'm9')])
expect('nudge: unreplied message -> nudge at once', (g.nudge(p, T('05:52:05')) or [None, None])[1], True)

# 2026-12-21 "Keep status posts flowing and current": the budget is the 3-min beat, a refused line is no line, foreground
# agents have no limit, and the audit that releases a held line is never locked out.
def res(t, uid, err):
    return {'type': 'user', 'timestamp': f'2026-12-01T{t}Z', 'message': {'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': uid, 'content': 'refused by audit_gate.py: x' if err else 'ok', 'is_error': err}]}}
def callid(t, name, uid, inp=None):
    return {'type': 'assistant', 'timestamp': f'2026-12-01T{t}Z', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': name, 'input': inp or {}}]}}
ok_line = [wake('17:00:00', 'q1'), callid('17:00:10', P, 'u1'), res('17:00:10', 'u1', False)]
p = tr(ok_line)
expect('quiet 50 s + default Bash (170 s): allowed', g.check('Bash', {'command': 'ls'}, p, T('17:01:00')), False)
expect('quiet 70 s + default Bash (190 s): LONG SILENT CALL', g.check('Bash', {'command': 'ls'}, p, T('17:01:20')), True)
expect('quiet 70 s + Bash timeout 30 s: allowed', g.check('Bash', {'command': 'ls', 'timeout': 30000}, p, T('17:01:20')), False)
expect('Bash timeout 600 s right after a line: refused', g.check('Bash', {'command': 'x', 'timeout': 600000}, p, T('17:00:11')), True)
expect('... in the background: allowed', g.check('Bash', {'command': 'x', 'timeout': 600000, 'run_in_background': True}, p, T('17:00:11')), False)
expect('agent (no flag) right after a line: allowed (announced)', g.check('Agent', {'prompt': 'x'}, p, T('17:00:11')), False)
expect('agent with a visible background flag: allowed', g.check('Agent', {'prompt': 'x', 'run_in_background': True}, p, T('17:00:11')), False)
p = tr(ok_line + [call('17:00:20', 'Read'), call('17:00:25', 'Bash', {'command': 'python3 /h/hooks/approach_gate.py brief D.md'})])
expect('line, Read, approach brief, agent: allowed', g.check('Agent', {'prompt': 'x'}, p, T('17:00:30')), False)
p = tr(ok_line + [call('17:00:20', 'Bash', {'command': 'ls'})])
expect('line, Bash ls, agent: refused', g.check('Agent', {'prompt': 'x'}, p, T('17:00:30')), True)
held = ok_line + [callid('17:00:20', P, 'u2', {'text': 'PR 209 merged'}), res('17:00:20', 'u2', True)]
p = tr(held)
expect('refused status line does not count: Read at 200 s after the last line that went out -> KEEP TALKING',
       g.check('Read', {}, p, T('17:03:30')), True)
BRIEF = {'command': "cat > /tmp/d.md <<'E'\nx\nE\npython3 /h/hooks/audit_gate.py brief /tmp/d.md"}
import audit_gate as A
def aud(t, **kw):   # the prompt the send check hands out for a held text; its brief file does not exist yet
    k = A.key(t); return dict({'subagent_type': 'thread-guard:pre-send-auditor', 'prompt': f'Audit key: {k}\nAudit brief: {A.ready_paths(k)[0]}\nRead'}, **kw)
AUD = aud('PR 209 merged')
for when, what in (('17:00:40', 'no filler line since'), ('17:06:50', 'KEEP TALKING due')):   # 2026-12-22: every post is audited
    expect(f'held figure post + its auditor, {what}: allowed', g.check('Agent', AUD, p, T(when)), False)
    expect(f'held figure post + the Sonnet fallback, {what}: allowed', g.check('Agent', aud('PR 209 merged', subagent_type='general-purpose', model='sonnet'), p, T(when)), False)
    expect(f'held figure post + its draft file, {what}: allowed', g.check('Write', {'file_path': '/tmp/D.md', 'content': 'PR 209  merged\n'}, p, T(when)), False)
expect('held post + an auditor for another text at 400 s: refused', g.check('Agent', aud('Something else'), p, T('17:06:50')), True)
expect('held post + an agent on another model at 400 s: refused', g.check('Agent', aud('PR 209 merged', subagent_type='general-purpose'), p, T('17:06:50')), True)
expect('held post + another file at 400 s: refused', g.check('Write', {'file_path': '/tmp/x', 'content': 'x'}, p, T('17:06:50')), True)
CARD_IN = {'question': '1. Merge it?', 'options': [{'label': 'Yes', 'consequence': 'merged'}], 'reason': 'r'}
pc = tr(ok_line + [callid('17:00:20', 'mcp__hearthbot__request_decision', 'u9', CARD_IN), res('17:00:20', 'u9', True)])
expect('held card + its draft as JSON at 400 s: allowed', g.check('Write', {'file_path': '/tmp/D.json', 'content': json.dumps(CARD_IN)}, pc, T('17:06:50')), False)
expect('held card + its auditor at 400 s: allowed', g.check('Agent', aud(A.text_of('mcp__hearthbot__request_decision', CARD_IN)), pc, T('17:06:50')), False)
p = tr(held + [callid('17:00:45', P, 'u4', {'text': 'Checking my reply before I post it.'}), res('17:00:45', 'u4', False),
               call('17:00:50', 'Bash', BRIEF)])
expect('... after a plain line and the brief: allowed', g.check('Agent', AUD, p, T('17:00:55')), False)
expect('5-minute auditor run after a plain line: allowed (announced); Kilian last saw the plain line',
       g.check('Agent', AUD, p, T('17:00:55')), False)
hp = ok_line + [callid('17:00:20', P, 'u5', {'text': 'Checking the test results now.'}), res('17:00:20', 'u5', True)]
p = tr(hp)
expect('held plain line (wording hold) + brief Bash at 400 s: allowed', g.check('Bash', BRIEF, p, T('17:06:50')), False)
expect('held plain line + auditor at 400 s: allowed', g.check('Agent', aud('Checking the test results now.'), p, T('17:06:50')), False)
expect('held plain line + other Bash at 400 s: refused', g.check('Bash', {'command': 'ls'}, p, T('17:06:50')), True)
expect('held plain line + Read at 400 s: refused', g.check('Read', {}, p, T('17:06:50')), True)
p = tr(ok_line)
expect('no held line + audit brief Bash at 400 s: KEEP TALKING', g.check('Bash', BRIEF, p, T('17:06:50')), True)
p = tr([wake('17:00:00', 'q2'), callid('17:00:20', P, 'u3', {'text': 'On it.'}), res('17:00:20', 'u3', True)])
expect('only reply refused: REPLY FIRST at 90 s', (lambda r: r if (r or '').startswith('REPLY FIRST') else None)(g.check('Read', {}, p, T('17:01:30'))), True)
expect('... and no review starts either: the marked reply goes first (way_out.py)', g.check('Agent', aud('On it.'), p, T('17:01:30')), True)
expect('... not in the first minute either', g.check('Agent', aud('On it.'), p, T('17:00:25')), True)
expect('... its brief may be built', g.check('Bash', BRIEF, p, T('17:01:30')), False)
p2 = tr([wake('17:00:00', 'q2'), callid('17:00:20', P, 'u3', {'text': 'On it.'}), res('17:00:20', 'u3', True), callid('17:00:22', P, 'u4', {'text': 'Not reviewed yet. On it.'}), res('17:00:22', 'u4', False),
         callid('17:00:24', P, 'u5', {'text': 'On it.'}), res('17:00:24', 'u5', True)])
expect('... after the marked reply it runs', g.check('Agent', aud('On it.'), p2, T('17:00:25')), False)

# 12-22, project chat: he was answered in 4 s, the wake was logged right after, and every tool was refused as unanswered.
def owake(t, i, stamp=None, opened=True):   # a wake logged with its opening line is stamped with that line's time
    r = wake(stamp or t, i)
    if opened: r['message']['content'] = r['message']['content'].replace('<wake reason="mention">', f'<wake reason="mention" current-time="2026-12-01T{t}Z">')
    return r
def first(rows): return (lambda r: r if (r or '').startswith('REPLY FIRST') else None)(g.check('Read', {}, tr(rows), T('17:02:00')))
expect('reply after the turn began, wake logged after it: answered', first([call('17:00:04', P), owake('17:00:00', 'o1')]), False)
expect('reply from before the turn began: refused', first([call('16:59:50', P), owake('17:00:00', 'o2')]), True)
expect('wake logged without its opening line: refused', first([call('17:00:04', P), owake('17:00:00', 'o3', '17:00:09', opened=False)]), True)
expect('the only reply was refused: refused', first([callid('17:00:04', P, 'o4r', {'text': 'x'}), res('17:00:04', 'o4r', True), owake('17:00:00', 'o4')]), True)
expect('first message answered, a later one not: refused', first([owake('16:59:00', 'o5'), call('16:59:05', P), owake('17:00:00', 'o6')]), True)

# 2026-12-23 (Broadcom): an agent started in the first minute after his message kept it unanswered for 20 minutes
p = tr([owake('16:59:00', 'o7'), call('16:59:05', P), owake('17:00:00', 'o8')])
expect('his message 10 s old, unanswered: no agent starts', g.check('Agent', {'subagent_type': 'general-purpose', 'prompt': 'x'}, p, T('17:00:10')), True)
expect('... other calls have their first minute', g.check('Read', {}, p, T('17:00:10')), False)
expect('... answered: the agent starts', g.check('Agent', {'prompt': 'x'}, tr([owake('17:00:00', 'o9'), call('17:00:05', P)]), T('17:00:10')), False)

print('FAILED', fails) if fails else print('all passed')
sys.exit(1 if fails else 0)
