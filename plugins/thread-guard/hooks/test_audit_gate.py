#!/usr/bin/env python3
"""Pre-send audit (Kilian 2026-12-20). Run: python3 plugins/thread-guard/hooks/test_audit_gate.py"""
import json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import audit_gate as A

POST, CARD = 'mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision'
ok = 0


def check(c, what):
    global ok
    if not c: print('FAIL', what); sys.exit(1)
    ok += 1


D = tempfile.mkdtemp()
MAIN = os.path.join(D, 's.jsonl')


def log(rows, path=MAIN):
    with open(path, 'w') as f:
        for r in rows: f.write(json.dumps(r) + '\n')
    return path


def agent(prompt, report, uid='t1', **inp):
    return [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': 'Agent',
                                                            'input': dict({'prompt': prompt, 'model': 'sonnet'}, **inp)}]}},
            {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid, 'content': report}]}}]


T = 'PR 184 merged at 6:15 PM ET; all 124 wrongful refusals now pass.'
empty = log([], os.path.join(D, 'e.jsonl'))
check(A.check(POST, {'text': 'Working on the tests now.'}, empty) is None, 'a plain status line is not audited')
check(A.check(POST, {'text': T}, empty) is not None, 'a message with figures needs an audit')
check(A.check(POST, {'text': 'See [the PR](https://github.com/x/y/pull/1).'}, empty) is not None, 'a link needs an audit')
check(A.check(POST, {'text': 'Pick one.\n**Keep it**: holds the build.'}, empty) is not None, 'option lines need an audit')
card = {'question': 'Merge it?', 'options': [{'label': 'Yes', 'consequence': 'merged'}, {'label': 'No', 'consequence': 'held'}]}
check(A.check(CARD, card, empty) is not None, 'every card needs an audit')
check(A.check('mcp__hearthbot__post_widget', {'widget': 'x'}, empty) is not None, 'a widget card needs an audit')

b = A.brief(T, 'see the merge call', log=MAIN, digest=os.devnull)
check(f'Audit key: {A.key(T)}' in b and T in b and MAIN in b and A.INSTR in b, 'the brief carries key, instructions, draft and record')
check(A.check(POST, {'text': T}, log(agent(b, 'No problems.\nAudit verdict: pass'))) is None, 'a passed exact text goes out')
check(A.check(POST, {'text': T + ' Also done.'}, MAIN) is not None, 'a changed text needs a new audit')
check(A.check(POST, {'text': '  ' + T.replace(' ', '  ') + ' '}, MAIN) is None, 'spacing does not change the key')
r = A.check(POST, {'text': T}, log(agent(b, '- "124": record shows 120\nAudit verdict: fail')))
check(r and 'failed this exact text' in r, 'a failed text is refused with that reason')
check(A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: fail', 'a') + agent(b, 'Audit verdict: pass', 'b'))) is None, 'the last verdict wins')

# independence and model are enforced (Kilian 2026-12-20 "address all of these")
r = A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: pass', subagent_type='fork')))
check(r and 'not independent' in r, 'a fork cannot pass a text')
r = A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: pass', model='opus')))
check(r and 'Sonnet' in r, 'another model cannot pass a text')
check(A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: pass', model=None, subagent_type='thread-guard:pre-send-auditor'))) is None,
      'the plugin auditor agent passes without a model argument')
soft = b.replace('A claim no tool result in the record shows is a problem, however plausible. ', '')
r = A.check(POST, {'text': T}, log(agent(soft, 'Audit verdict: pass')))
check(r and 'instructions were changed' in r, 'a watered-down brief cannot pass a text')
other = A.brief(T, log='/tmp/other.jsonl', digest=os.devnull)
r = A.check(POST, {'text': T}, log(agent(other, 'Audit verdict: pass')))
check(r and "session's record" in r, 'a brief pointing at another record cannot pass a text')

# re-audit brief: earlier draft and report, scope limited so rounds settle
rb = A.brief(T, prior=('old draft', 'old report\nAudit verdict: fail'), log=MAIN, digest=os.devnull)
check(A.REAUDIT in rb and 'old draft' in rb and 'old report' in rb, 'a re-audit carries the earlier draft and report')
check(A.check(POST, {'text': T}, log(agent(rb, 'Audit verdict: pass'))) is None, 'a passed re-audit counts')

# a background agent hands its report back as a tool call in its own log (seen live 12-20)
rows = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'h1', 'name': 'Agent', 'input': {'prompt': b, 'model': 'sonnet'}}]}},
        {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'h1', 'content': 'delivered as a message\nagentId: abc123'}]}}]
log(rows)
os.makedirs(os.path.join(D, 's', 'subagents'), exist_ok=True)
open(os.path.join(D, 's', 'subagents', 'agent-abc123.jsonl'), 'w').write(json.dumps({'type': 'assistant', 'message': {'content': [
    {'type': 'tool_use', 'name': 'SubagentHandback', 'input': {'report': 'fine\nAudit verdict: pass'}}]}}) + '\n')
check(A.check(POST, {'text': T}, MAIN) is None, 'a verdict handed back as a tool call counts')
cb = A.brief(json.dumps(card), log=MAIN, digest=os.devnull)
check(A.check(CARD, card, log(agent(cb, 'Audit verdict: pass'))) is None, 'a card passes on its JSON draft')

# the session record cannot be edited
L = A.LOG_DIR
check(A.check('Write', {'file_path': os.path.join(L, 's.jsonl'), 'content': 'x'}, empty) is not None, 'Write to the record refused')
check(A.check('Edit', {'file_path': os.path.join(L, 's', 'subagents', 'agent-a.jsonl')}, empty) is not None, 'Edit of a subagent record refused')
check(A.check('Bash', {'command': f'echo x >> {L}/s.jsonl'}, empty) is not None, 'Bash append to the record refused')
check(A.check('Bash', {'command': f"sed -i 's/fail/pass/' {L}/s.jsonl"}, empty) is not None, 'sed -i on the record refused')
check(A.check('Bash', {'command': f'grep -c verdict {L}/s.jsonl | head -3'}, empty) is None, 'reading the record is allowed')
check(A.check('Bash', {'command': 'ls 1 > /tmp/x'}, empty) is None, 'other writes are not touched')
check(A.check('Write', {'file_path': '/tmp/cr/DRAFT.md', 'content': 'x'}, empty) is None, 'writing a draft is allowed')

# hooks.json registers the gate for every audited tool and for the record writers; the auditor agent pins Sonnet
H = json.load(open(os.path.join(HERE, 'hooks.json')))['hooks']['PreToolUse']
m = [e['matcher'] for e in H if any('audit_gate.py' in h['command'] for h in e['hooks'])]
check(any(all(t in x.split('|') for t in A.TOOLS) for x in m), f'hooks.json registers every audited tool: {m}')
check(any(all(t in x.split('|') for t in ('Bash',) + A.WRITERS) for x in m), f'hooks.json registers the record guard: {m}')
ag = open(os.path.join(HERE, '..', 'agents', 'pre-send-auditor.md')).read()
check('model: sonnet' in ag and 'tools: Read, Grep, Glob' in ag, 'the auditor agent pins Sonnet and read-only tools')
print(f'ok {ok} checks')
