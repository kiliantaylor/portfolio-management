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


def log(rows):
    p = tempfile.mktemp(suffix='.jsonl')
    with open(p, 'w') as f:
        for r in rows: f.write(json.dumps(r) + '\n')
    return p


def agent(prompt, report, uid='t1'):
    return [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': 'Agent', 'input': {'prompt': prompt}}]}},
            {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid, 'content': report}]}}]


T = 'PR 184 merged at 6:15 PM ET; all 124 wrongful refusals now pass.'
empty = log([])
check(A.check(POST, {'text': 'Working on the tests now.'}, empty) is None, 'a plain status line is not audited')
check(A.check(POST, {'text': T}, empty) is not None, 'a message with figures needs an audit')
check(A.check(POST, {'text': 'See [the PR](https://github.com/x/y/pull/1).'}, empty) is not None, 'a link needs an audit')
check(A.check(POST, {'text': 'Pick one.\n**Keep it**: holds the build.'}, empty) is not None, 'option lines need an audit')
card = {'question': 'Merge it?', 'options': [{'label': 'Yes', 'consequence': 'merged'}, {'label': 'No', 'consequence': 'held'}]}
check(A.check(CARD, card, empty) is not None, 'every card needs an audit')

b = A.brief(T, 'git log: 22a360d merged', digest=os.devnull)
check(f'Audit key: {A.key(T)}' in b and T in b and 'git log' in b, 'the brief carries the key, the draft and the evidence')
passed = log(agent(b, 'No problems found.\nAudit verdict: pass'))
check(A.check(POST, {'text': T}, passed) is None, 'a passed exact text goes out')
check(A.check(POST, {'text': T + ' Also done.'}, passed) is not None, 'a changed text needs a new audit')
check(A.check(POST, {'text': '  ' + T.replace(' ', '  ') + ' '}, passed) is None, 'spacing does not change the key')
failed = log(agent(b, '- "all 124": evidence shows 120\nAudit verdict: fail'))
r = A.check(POST, {'text': T}, failed)
check(r and 'failed this exact text' in r, 'a failed text is refused with that reason')
check(A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: fail', 'a') + agent(b, 'Audit verdict: pass', 'b'))) is None, 'the last verdict wins')
cb = A.brief(json.dumps(card), 'none', digest=os.devnull)
check(A.check(CARD, card, log(agent(cb, 'Audit verdict: pass'))) is None, 'a card passes on its JSON draft')
check(A.check('Bash', {'command': 'ls 1'}, empty) is None, 'other tools are not audited')
# a background agent hands its report back as a tool call in its own log (seen live 12-20: SubagentHandback)
d = tempfile.mkdtemp(); main = os.path.join(d, 's.jsonl')
rows = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'h1', 'name': 'Agent', 'input': {'prompt': b}}]}},
        {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'h1', 'content': 'delivered as a message\nagentId: abc123'}]}}]
open(main, 'w').write('\n'.join(json.dumps(r) for r in rows) + '\n')
os.makedirs(os.path.join(d, 's', 'subagents'))
open(os.path.join(d, 's', 'subagents', 'agent-abc123.jsonl'), 'w').write(json.dumps({'type': 'assistant', 'message': {'content': [
    {'type': 'tool_use', 'name': 'SubagentHandback', 'input': {'report': 'fine\nAudit verdict: pass'}}]}}) + '\n')
check(A.check(POST, {'text': T}, main) is None, 'a verdict handed back as a tool call counts')
check(A.check('mcp__hearthbot__post_widget', {'widget': 'x'}, empty) is not None, 'a widget card needs an audit')
# the hook is registered for every tool the gate audits (12-20: post_widget was in TOOLS but not in hooks.json)
H = json.load(open(os.path.join(HERE, 'hooks.json')))['hooks']['PreToolUse']
m = [e['matcher'] for e in H if any('audit_gate.py' in h['command'] for h in e['hooks'])]
check(len(m) == 1 and all(t in m[0].split('|') for t in A.TOOLS), f'hooks.json registers every audited tool: {m}')
print(f'ok {ok} checks')
