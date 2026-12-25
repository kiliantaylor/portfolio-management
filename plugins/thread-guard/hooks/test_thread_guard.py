#!/usr/bin/env python3
"""thread_guard.py: what a session's record says about the thread. python3 plugins/thread-guard/hooks/test_thread_guard.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_gate as A, thread_guard as g

P, CARD = 'mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision'
fails = 0


def ok(cond, name):
    global fails
    fails += not cond; print('ok  ' if cond else 'FAIL', name)


def row(t, kind, content): return {'type': kind, 'timestamp': f'2026-12-01T{t}Z', 'message': {'role': kind, 'content': content}}
def turn(t): return row(t, 'user', f'<wake source="thread-guard-log" current-time="2026-12-01T{t}Z"></wake>')
def call(t, name, uid, inp=None, err=False):
    return [row(t, 'assistant', [{'type': 'tool_use', 'id': uid, 'name': name, 'input': inp or {}}]), row(t, 'user', [{'type': 'tool_result', 'tool_use_id': uid, 'content': 'x', 'is_error': err}])]
def tr(*rows):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
    for r in rows:
        for x in r if isinstance(r, list) else [r]: f.write(json.dumps(x) + '\n')
    f.close(); return f.name
def waits(*rows): s = g.state(tr(*rows)); return s[1] is not None and not s[2]


# his words are not in the record: any turn may be one he waits on, until something reached him in it
ok(waits(turn('17:00:00')), 'a turn with nothing sent: he may be waiting')
ok(not waits(turn('17:00:00'), call('17:00:04', P, 'a')), 'a post answers')
ok(waits(turn('17:00:00'), call('17:00:04', P, 'a', err=True)), 'a refused one does not')
ok(waits(turn('17:00:00'), call('17:00:04', 'mcp__hearthbot__update_progress_checklist', 'a')), 'nor a checklist')
ok(waits(turn('17:00:00'), call('17:00:04', P, 'a'), turn('17:05:00')), 'the next turn starts anew')
ok(g.state(tr(row('17:00:00', 'user', 'nightly run')))[:2] == (False, None), 'a session outside the project is no thread')

# the steps that review a held text
CARD_IN = {'question': '1. Merge it?', 'options': [{'label': 'Yes', 'consequence': 'merged'}], 'reason': 'r'}
def aud(t, **k): return dict({'subagent_type': 'thread-guard:pre-send-auditor', 'prompt': f'Audit key: {A.key(t)}\nAudit brief: {A.ready_paths(A.key(t))[0]}\nRead'}, **k)
T = 'PR 209 merged'; C = g.held_text(CARD, CARD_IN)
for tool, inp, hold, want in (('Agent', aud(T), T, True), ('Agent', aud(T, subagent_type='general-purpose', model='sonnet'), T, True), ('Agent', aud(T, subagent_type='general-purpose'), T, False), ('Agent', aud('Other'), T, False),
                              ('Write', {'content': 'PR 209  merged\n'}, T, True), ('Write', {'content': 'x'}, T, False), ('Write', {'content': json.dumps(CARD_IN)}, C, True), ('Agent', aud(C), C, True),
                              ('Bash', {'command': 'python3 /h/hooks/audit_gate.py brief /tmp/d.md'}, T, True), ('Bash', {'command': 'ls'}, T, False), ('Read', {}, T, False)):
    ok(bool(g.releases_line(tool, inp, hold)) == want, f'{tool} {json.dumps(inp)[:60]}: {"reviews it" if want else "does not"}')
ok(g.state(tr(turn('17:00:00'), call('17:00:04', P, 'a', {'text': T}, True)), held=True)[5] == T, 'the held text is known')
ok(g.is_subagent({'agent_id': 'a'}) and g.is_subagent({'transcript_path': '/x/s/subagents/agent-a1.jsonl'}) and not g.is_subagent({'transcript_path': '/x/s.jsonl'}), 'a helper is known')
print('FAILED', fails) if fails else print('all passed')
sys.exit(1 if fails else 0)
