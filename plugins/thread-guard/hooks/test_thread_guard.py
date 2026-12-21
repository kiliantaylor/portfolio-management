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
expect('Agent foreground refused while quiet budget is short',
       g.check('Agent', {'run_in_background': False}, tr(base), T('05:49:00')), True)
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
# 12-17 replay: a 300 s timeout started 1 s after a chat line is within the limit; 30 s after, it is not
p = tr([wake('16:10:00', 'k7'), call('16:10:30', P)])
expect('300 s call 1 s after a line: passes', g.check('Bash', {'command': 'x', 'timeout': 300000}, p, T('16:10:31')), False)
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

# EARLY NUDGE (2026-12-07): the PostToolUse run warns before KEEP TALKING / REPLY FIRST would refuse a call
p = tr(base)
expect('nudge: 100 s quiet after a line -> no nudge yet', (g.nudge(p, T('05:50:12')) or [None, None])[1], False)
expect('nudge: 2 min 30 s quiet -> nudge', (g.nudge(p, T('05:51:05')) or [None, None])[1], True)
expect('nudge: subagent never nudged', (g.nudge(p, T('05:51:05'), sub=True) or [None, None])[1], False)
p = tr(base + [wake('05:52:00', 'm9')])
expect('nudge: unreplied message -> nudge at once', (g.nudge(p, T('05:52:05')) or [None, None])[1], True)

print('FAILED', fails) if fails else print('all passed')
sys.exit(1 if fails else 0)
