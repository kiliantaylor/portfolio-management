#!/usr/bin/env python3
"""Pre-send audit (Kilian 2026-12-20). Run: python3 plugins/thread-guard/hooks/test_audit_gate.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, re, sys, tempfile
os.environ['BOOK_CHECK_VAL_DIR'] = tempfile.mkdtemp()  # no live book in these briefs

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import subprocess
REPO = tempfile.mkdtemp()   # a small repository in place of the project's two, whose history over the shared folder was most of this file's time
for a in (['init', '-q'], ['-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'first']): subprocess.run(['git', '-C', REPO] + a, check=True)
os.environ.update(AUDIT_SETTINGS_REPO=REPO, AUDIT_PROJECT_REPO=REPO, AUDIT_GIT_CACHE=tempfile.mkdtemp())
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
# 2026-12-22 (Kilian on posts skipping the reviewer: "why?? that's not what i wanted at all"): plain words are audited too
for t in ('Working on the tests now.', "A plain script can't write Claude Sheets, so an update still needs a session.", 'On it.'):
    check(A.check(POST, {'text': t}, empty) is not None, 'a plain post needs an audit: ' + t)
    check(A.check('mcp__hearthbot__edit_message', {'text': t, 'message_id': 'm'}, empty) is not None, 'an edit too: ' + t)
check(A.check(POST, {'text': T}, empty) is not None, 'a message with figures needs an audit')
check(A.check(POST, {'text': 'See [the PR](https://github.com/x/y/pull/1).'}, empty) is not None, 'a link needs an audit')
check(A.check(POST, {'text': 'Pick one.\n**Keep it**: holds the build.'}, empty) is not None, 'option lines need an audit')
card = {'question': 'Merge it?', 'options': [{'label': 'Yes', 'consequence': 'merged'}, {'label': 'No', 'consequence': 'held'}]}
check(A.check(CARD, card, empty) is None, 'a card that chooses no model input and no trade needs no audit (Kilian 2026-12-28)')
model = {'question': 'How fast should Intel data-center sales grow?', 'options': [{'label': 'As Street has it', 'consequence': 'sales follow consensus'}, {'label': 'As booked', 'consequence': 'nothing moves'}]}
check(A.check(CARD, model, empty) is not None, 'a card that chooses a model input needs an audit')
check(A.check('mcp__hearthbot__post_widget', {'widget': 'x'}, empty) is not None, 'a widget card needs an audit')

b = A.brief(T, 'see the merge call', log=MAIN, digest=os.devnull)
check(f'Audit key: {A.key(T)}' in b and T in b and MAIN in b and A.INSTR in b, 'the brief carries key, instructions, draft and record')
check(A.check(POST, {'text': T}, log(agent(b, 'No problems.\nAudit verdict: pass'))) is None, 'a passed exact text goes out')
check(A.check(POST, {'text': T + ' Also done.'}, MAIN) is not None, 'a changed text needs a new audit')
check(A.check(POST, {'text': '  ' + T.replace(' ', '  ') + ' '}, MAIN) is None, 'spacing does not change the key')
r = A.check(POST, {'text': T}, log(agent(b, '- "124": record shows 120\nAudit verdict: fail')))
check(r and 'failed this exact text' in r, 'a failed text is refused with that reason')
check(A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: fail', 'a') + agent(b, 'Audit verdict: pass', 'b'))) is not None, 'running the reviewer again does not undo a fail')

# independence and model are enforced (Kilian 2026-12-20 "address all of these")
r = A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: pass', subagent_type='fork')))
check(r and 'not independent' in r, 'a fork cannot pass a text')
r = A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: pass', model='opus')))
check(r and 'Sonnet' in r, 'another model cannot pass a text')
check(A.check(POST, {'text': T}, log(agent(b, 'Audit verdict: pass', model=None, subagent_type='thread-guard:pre-send-auditor'))) is None,
      'the plugin auditor agent passes without a model argument')
soft = b.replace('A claim no tool result in the record shows is a problem, however plausible; ', '')
r = A.check(POST, {'text': T}, log(agent(soft, 'Audit verdict: pass')))
check(r and 'instructions were changed' in r, 'a watered-down brief cannot pass a text')
other = A.brief(T, log='/tmp/other.jsonl', digest=os.devnull)
r = A.check(POST, {'text': T}, log(agent(other, 'Audit verdict: pass')))
check(r and "session's record" in r, 'a brief pointing at another record cannot pass a text')

# a full case (RULES 53): a failed audit's corrected text clears any other message, never a full case
for t_, passes in (('Nvidia sales were $5B.', True), ('Here it is.\n**Full case: Cut Nvidia?**\nNvidia sales were $5B (unchecked).', False)):
    d_ = t_ + ' Wrong claim 7.'
    log([{'type': 'user', 'message': {'content': 'wake'}}])
    lg = log(agent(A.brief(d_, log=MAIN, digest=os.devnull), f'- "7": no\n=== CORRECTED TEXT ===\n{t_}\n=== END CORRECTED TEXT ===\nAudit verdict: fail'))
    r = A.check(POST, {'text': t_}, lg)
    check((r is None) == passes, f'corrected text clears a message, not a full case: {t_[:20]}')
    check(passes or 'does not clear a full case' in r, 'the refusal says to do the missing work')

# when the auditor cannot run, the text goes out as it is; nothing a session can cause counts as an outage
def err(b_, msg, **inp):
    r_ = agent(b_, msg, **inp); r_[1]['message']['content'][0]['is_error'] = True; return r_
def down(rows, t=T):
    os.environ['THREAD_GUARD_DRY'] = '1'   # no brief is built ahead beside this: it took away the marker the case had just written
    try: return A.check(POST, {'text': t}, log(rows)) is None
    finally: del os.environ['THREAD_GUARD_DRY']
SVC = 'API Error: 529 {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}'
check(down(err(b, SVC)), 'the agent service failed: goes out')
for m_ in ('Not reviewed yet. ', 'Not reviewed yet, and a reviewer rejected an earlier draft here. ', 'Not reviewed, the reviewer is down: ', 'Not reviewed, the reviewer is down, and an earlier post here was rejected and is still open: ', '**Not reviewed yet.** '):
    check('NO LINE ABOUT REVIEWS' in (A.check(POST, {'text': m_ + T}, log(err(b, SVC))) or '') and A.undown(m_ + T) == T, '... never with a line about reviews before it: ' + m_)
check(A.undown('Not reviewed with him.') == 'Not reviewed with him.', 'a sentence of its own is no such line')
check(not down(err(b, SVC), T + ' And more.'), '... never with other text')
for msg, what in (('refused by filing_route_check.py: API Error: 529 overloaded', 'a hook refusal'),
                  ('PreToolUse:Agent hook error: API Error: 529', 'a hook refusal in a transcript'),
                  ("Agent type 'x' not found", 'an unknown agent'), ('InputValidationError: prompt', 'a bad argument'),
                  ('[Request interrupted by user]', 'an interruption'), ('something new', 'an unrecognised error')):
    check(not down(err(b, msg)), what + ' is not an outage')
_e = err(b, SVC)
_e[0]['message']['content'][0]['id'] = _e[1]['message']['content'][0]['tool_use_id'] = 'later'
check(not down(agent(b, 'Audit verdict: fail') + _e), 'a failed audit, then a service failure on the same text: held')
check(not down(err('Audit key: ' + A.key(T), SVC)), 'a call without the standard brief is not an outage')
check(not down(agent(b, 'I could not decide.')), 'a report with no verdict still holds')
check(not down(agent(b, 'Audit verdict: fail')), 'a failed audit still holds')
os.makedirs(A.BRIEF_DIR, exist_ok=True)
check(not down([]), 'no audit at all still holds')
# 2026-12-23: the auditor could not be loaded, its stand-in was stopped before it read the brief, and no reply could go out
def two(*rows):
    out = []
    for k, r_ in enumerate(rows):
        r_[0]['message']['content'][0]['id'] = r_[1]['message']['content'][0]['tool_use_id'] = f'try{k}'; out += r_
    return out
GONE, PLUG = "Agent type 'thread-guard:pre-send-auditor' could not be loaded from its plugin.", dict(model=None, subagent_type='thread-guard:pre-send-auditor')
check(down(two(err(b, GONE, **PLUG), agent(b, 'Not finished. I could not read the brief.'))), 'neither auditor gave a verdict: goes out')
check(not down(two(err(b, GONE, **PLUG))), 'one auditor that did not load: the other is tried first')
check(not down(two(err(b, GONE, **PLUG), err(b, GONE, **PLUG))), '... however often the same one is tried')
def held(t=T): return [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'h1', 'name': POST, 'input': {'text': t}}]}},
                       {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'h1', 'is_error': True, 'content': 'refused by audit_gate.py: no auditor has passed this'}]}}]
STOP2 = lambda: two(err(b, 'refused by approach_gate.py: x', **PLUG), err(b, 'PreToolUse:Agent hook error: y'))
check(down(held() + STOP2()), 'a check of ours that stops both auditors of a held reply never holds it for good')
check(not down(STOP2()) and not down(held('Another text.') + STOP2()), '... a refusal that posting first would have cleared is no try')
def own_log(aid, *c):
    p_ = os.path.join(MAIN[:-6], 'subagents'); os.makedirs(p_, exist_ok=True)
    with open(f'{p_}/agent-{aid}.jsonl', 'w') as f: f.write(json.dumps({'type': 'assistant', 'message': {'content': list(c)}}) + '\n')
BG = '{"status": "async_launched", "agentId": "bg1"}'
hb = lambda t: {'type': 'tool_use', 'id': 'z', 'name': 'SubagentHandback', 'input': {'message': t}}
own_log('bg1', {'type': 'text', 'text': 'Reading the brief.'}); check(not down(two(err(b, GONE, **PLUG), agent(b, BG))), 'a background auditor at work is no try')
own_log('bg1', hb('Not finished. No verdict.')); check(down(two(err(b, GONE, **PLUG), agent(b, BG))), 'a background auditor that handed back without a verdict is one')
own_log('bg1', hb('Wrong.\nAudit verdict: fail')); check(not down(two(err(b, GONE, **PLUG), agent(b, BG))), 'its fail in its own log holds')
check(down(two(err(b, GONE, **PLUG), agent(b, 'Not finished: I was interrupted by a check.'))), 'a report that uses the word interrupted is still a try')
for w in ('{"isAsync": true, "status": "async_launched", "agentId": "a1"}', 'Async agent launched successfully. agentId: a1', '[Request interrupted by user]', 'InputValidationError: prompt'):
    check(not down(two(err(b, GONE, **PLUG), agent(b, w))), 'an auditor still running, cut short or called wrongly is no try: ' + w[:30])
check(not down(two(err(b, GONE, **PLUG), agent(b, 'Audit verdict: fail'))), '... and its fail holds')
check(not down(two(err(b, GONE, **PLUG), err(b, 'x', subagent_type='nobody'))), 'a call to an agent that is no auditor does not count')
check(not down(two(err(b, GONE, **PLUG), agent(b, 'Not finished.')), T + ' And more.'), '... never with other text')
check(not down(two(err('Audit key: ' + A.key(T), 'x', **PLUG), err('Audit key: ' + A.key(T), 'x'))), 'calls without the standard brief do not count')
def marker(t):
    with open(A.ready_paths(A.key(T))[1], 'w') as f: f.write(t)
marker('nothing in the session record\n')
check(not down([]), 'an empty session record is the session\'s to fix, not an outage')
marker(A.CRASHED)
check(down([]), 'a crashed brief build: goes out marked')
check(not down(agent(b, 'Audit verdict: fail')), 'a crashed build, then a failed audit on a hand-built brief: held')
os.remove(A.ready_paths(A.key(T))[1])

# OPEN REJECTIONS (12-22): a failed claim cannot go out by a second run or a changed word
RJ = os.path.join(D, 'rej.jsonl')
FAIL = '- "124": the record shows 120\nAudit verdict: fail'
base = [{'type': 'user', 'message': {'content': 'wake'}}]
def brief_at(rows_, t): log(rows_, RJ); return A.brief(t, log=RJ, digest=os.devnull)
def says(rows_, t, tool=POST): log(rows_, RJ); return A.check(tool, t if isinstance(t, dict) else {'text': t}, RJ)
def sent(t, i): return [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': i, 'name': POST, 'input': {'text': t}}]}},
                        {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': i, 'content': '{"message_id":"m"}'}]}}]
OTHER, REWORD = 'The build is on main.', T + ' For now.'
b0, o0, w0 = brief_at(base, T), brief_at(base, OTHER), brief_at(base, REWORD)
check('=== OPEN REJECTIONS ===\n(none)' in b0, 'no rejection: the brief says none')
failed = base + agent(b0, FAIL, 'f1')
check(f'Open rejection {A.key(T)}' in brief_at(failed, OTHER) and 'the record shows 120' in brief_at(failed, OTHER), 'every later brief carries the open rejection')
check(says(failed + agent(w0, 'Audit verdict: pass', 'w0'), REWORD), 'a reworded post whose review ran without the rejection is held')
w1 = brief_at(failed, REWORD)
check(says(failed + agent(w1, 'Audit verdict: pass', 'w1'), REWORD) is None, 'a reworded post reviewed beside the rejection goes out')
check(says(failed + agent(w1.replace('the record shows 120', 'nothing found'), 'Audit verdict: pass', 'w2'), REWORD), 'an edited rejection does not count')
c0 = {'question': REWORD, 'options': []}
os.environ['THREAD_GUARD_ALL_CARDS'] = '1'   # as for a card that chooses a model input
check(says(failed + agent(w0, 'Audit verdict: pass', 'w0'), c0, CARD), 'a card made of the rejected claim is held')
del os.environ['THREAD_GUARD_ALL_CARDS']
o1 = brief_at(failed, OTHER)
rows_ = failed + agent(o1, 'Not touched.\nAudit verdict: pass', 'o1')
check(says(rows_, OTHER) is None and A.key(T) in A.open_rejections(RJ), 'an unrelated draft passes and leaves the rejection open')
again = brief_at(failed, T)
check(says(failed + agent(again, 'Audit verdict: pass', 'g1'), T), 'the same text passing with its own rejection unanswered is held')
ANS = f'Open rejection {A.key(T)}: answered\nAudit verdict: pass'
check(says(failed + agent(again, ANS, 'g2'), T) is None, 'a counted review that settles a rejection sends the text')
check(says(failed + agent(again, ANS, 'g3', model='opus'), T), 'an uncounted review settles nothing')
fixed = base + agent(b0, '- "124": wrong\n=== CORRECTED TEXT ===\nAll 120 pass.\n=== END CORRECTED TEXT ===\nAudit verdict: fail', 'x1')
check(says(fixed, 'All 120 pass.') is None, 'the corrected text goes out with no second review')
log(fixed + sent('All 120 pass.', 's1'), RJ); check(not A.open_rejections(RJ), 'sending the corrected text settles its rejection')
two = fixed + agent(o0, '- "main": unshown\nAudit verdict: fail', 'x2')
check(says(two, 'All 120 pass.'), 'a rejection that opened since holds the corrected text for one more review')
c1 = brief_at(two, 'All 120 pass.')
case_ = '**Full case: Keep it?**\nThe build is on main.'
cased = base + agent(brief_at(base, case_), 'Audit verdict: pass', 'y1')
cased += agent(brief_at(cased, T), '- "124": wrong\n=== CORRECTED TEXT ===\nAll 120 pass.\n=== END CORRECTED TEXT ===\nAudit verdict: fail', 'y2')
log(cased, RJ)
check(A.verdicts(RJ, case_) == ('pass', '') and says(cased, 'All 120 pass.') is None, 'a rejected card does not undo its passed case, and the corrected card goes out')
check(says(cased, case_), 'the case itself sent as a post is reviewed beside the rejection')
chain = two + agent(c1, '- "All": no\n=== CORRECTED TEXT ===\n120 pass.\n=== END CORRECTED TEXT ===\nAudit verdict: fail', 'x3') + sent('120 pass.', 's2')
log(chain, RJ); check(list(A.open_rejections(RJ)) == [A.key(OTHER)], 'a corrected text of a corrected text settles both')
# a long thread: every settled rejection is judged once, so the check stays far inside the hook's 30 s
import time as _t
long_, t0 = list(base), None
for i in range(14):
    t_ = f'Claim number {i + 20} holds.'
    long_ += agent(brief_at(long_, t_), f'- "{i + 20}": unshown\nAudit verdict: fail', f'q{i}')
    long_ += agent(brief_at(long_, t_), f'Open rejection {A.key(t_)}: answered\nAudit verdict: pass', f'p{i}')
log(long_, RJ); A._SEEN.clear()
for p_ in os.listdir(A.BRIEF_DIR):
    if p_.startswith('counted-'): os.remove(os.path.join(A.BRIEF_DIR, p_))
t0 = _t.time(); left = A.open_rejections(RJ); took = _t.time() - t0
check(not left and took < 10, f'14 settled rejections judged from nothing: {took:.1f} s, left {len(left)}')
nest = base + agent(b0, b0 + '\n- "x": unbacked\nAudit verdict: fail', 'n1')
check(brief_at(nest, OTHER).count('=== DRAFT ===\n') == 1 and A.draft_in(brief_at(nest, OTHER)) == OTHER, 'a report that quotes a brief adds no second draft')

# a card is shown whole
full = dict(card, recommended=1, reason='The build is red.')
check('Recommended: No\nThe build is red.' in A.text_of(CARD, full), 'the reviewer sees which option a card recommends and why')
check(A.key(A.text_of(CARD, full)) != A.key(A.text_of(CARD, dict(full, recommended=0))), 'changing the recommended option needs a new review')

# a background agent hands its report back as a tool call in its own log (seen live 12-20)
rows = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'h1', 'name': 'Agent', 'input': {'prompt': b, 'model': 'sonnet'}}]}},
        {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'h1', 'content': 'delivered as a message\nagentId: abc123'}]}}]
log(rows)
os.makedirs(os.path.join(D, 's', 'subagents'), exist_ok=True)
open(os.path.join(D, 's', 'subagents', 'agent-abc123.jsonl'), 'w').write(json.dumps({'type': 'assistant', 'message': {'content': [
    {'type': 'tool_use', 'name': 'SubagentHandback', 'input': {'report': 'fine\nAudit verdict: pass'}}]}}) + '\n')
check(A.check(POST, {'text': T}, MAIN) is None, 'a verdict handed back as a tool call counts')
cb = A.brief(json.dumps(card), log=MAIN, digest=os.devnull)
check(A.verdicts(log(agent(cb, 'Audit verdict: pass')), A.text_of(CARD, card), sending=True)[0] == 'pass', 'a card passes on its JSON draft')   # that it also needs its context: test_card_pair.py

# the session record cannot be edited
L = A.LOG_DIR
check(A.check('Write', {'file_path': os.path.join(L, 's.jsonl'), 'content': 'x'}, empty) is not None, 'Write to the record refused')
check(A.check('Edit', {'file_path': os.path.join(L, 's', 'subagents', 'agent-a.jsonl')}, empty) is not None, 'Edit of a subagent record refused')
check(A.check('Bash', {'command': f'echo x >> {L}/s.jsonl'}, empty) is not None, 'Bash append to the record refused')
check(A.check('Bash', {'command': f"sed -i 's/fail/pass/' {L}/s.jsonl"}, empty) is not None, 'sed -i on the record refused')
check(A.check('Bash', {'command': f'grep -c verdict {L}/s.jsonl | head -3'}, empty) is None, 'reading the record is allowed')
check(A.check('Bash', {'command': 'ls 1 > /tmp/x'}, empty) is None, 'other writes are not touched')
check(A.check('Bash', {'command': f'ls -la {L}/ 2>/dev/null | head; wc -c x 2>&1'}, empty) is None, 'discarding errors is not a write')
check(A.check('Bash', {'command': f'echo x 2>/dev/null >> {L}/s.jsonl'}, empty) is not None, 'a real append next to a discard is still refused')
check(A.check('Write', {'file_path': '/tmp/cr/DRAFT.md', 'content': 'x'}, empty) is None, 'writing a draft is allowed')
# 12-21 false blocks: a command that names the record but writes elsewhere passes (full cases in test_shell_writes.py)
check(A.check('Bash', {'command': f"cat > hooks/testenv.py <<'EOF'\nLIVE = ('/tmp/thread-guard-log', '{L}')\nEOF\npython3 hooks/t.py"}, empty) is None,
      'a heredoc writing a repo file whose text names the record passes')
check(A.check('Bash', {'command': "python3 - <<'EOF'\ns = open('audit_gate.py').read().replace('a', 'b')\nopen('audit_gate.py', 'w').write(s + '/tmp/thread-guard-log')\nEOF"}, empty) is None,
      'a script editing a hook whose text names the record passes')
check(A.check('Bash', {'command': 'echo x >> /tmp/thread-guard-log/s.jsonl'}, empty) is not None, 'a write to the live record folder is refused')
check(A.check('Bash', {'command': 'cd thread-guard-log && echo x >> s.jsonl'}, empty, '/tmp') is not None, 'a relative cd into it is followed from the folder of the call')
check(A.check('Bash', {'command': f'D={L}; cd $D && rm s.jsonl'}, empty) is not None, 'a write after cd into the record is refused')
check(A.check('Bash', {'command': f"python3 - <<'EOF'\nimport os\np = os.path.join('{L}', 's.jsonl')\nopen(p, 'a').write('x')\nEOF"}, empty) is not None,
      'a Python write to the record through a variable is refused')

# hooks.json registers the gate for every audited tool and for the record writers; the auditor agent pins Sonnet
H = json.load(open(os.path.join(HERE, 'checks.json')))['hooks']['PreToolUse']
m = [e['matcher'] for e in H if any('audit_gate.py' in h['command'] for h in e['hooks'])]
import re
check(any(all(re.fullmatch(x, t) for t in A.TOOLS + ('mcp__hearthbot__ask_decision', 'mcp__hearthbot__some_new_tool')) for x in m), f'hooks.json sends every project tool to the audit: {m}')
import session_log as SL
for ev_, hs in json.load(open(os.path.join(HERE, 'checks.json')))['hooks'].items():
    for e in hs:
        for new, old in SL.SAME_TOOL.items():
            x = e.get('matcher') or '.*'
            check(bool(re.fullmatch(x, new)) == bool(re.fullmatch(x, old)), f'{ev_}: a matcher names both card tools or neither: {x[:80]}')
# the project chat's card tool, a tool on no list, and what he already answered (12-22: a card asked again what he had settled)
ASK = {'question': '1. Should SEC downloads stop using your address?', 'context': 'The environment has it preset.',
       'options': [{'label': 'Stop', 'consequence': 'Downloads can fail.'}, {'label': 'Keep', 'consequence': 'Nothing changes.'}], 'recommended': 0}
ev = SL.same_tool({'tool_name': 'mcp__hearthbot__ask_decision', 'tool_input': ASK})
check(ev['tool_name'] == CARD and A.check(ev['tool_name'], ASK, empty) is not None, 'a project chat card is held for the audit like a thread card')
check('The environment has it preset.' in A.text_of(CARD, ASK), "the card's context is reviewed")
new = 'mcp__hearthbot__some_new_tool'
check(A.check(new, {'note': 'Your target moved today.'}, empty) is not None, 'an unlisted project tool with prose is held')
check(A.check(new, {'thread_id': 'cmsg_1', 'limit': 5, 'since': '2026-12-23T01:00:00Z'}, empty) is None, 'an unlisted project tool with only ids passes')
held = {'thread_id': 'cmsg_1', 'title': 'Target moved', 'note': 'Your target moved today.'}
form = A._draft_of(new, held)
check(A.key(A.text_of(*A.tool_and_input(form))) == A.key(A.text_of(new, held)), 'the form the refusal names gives an unlisted call its own key')
check(A.check(new, held, log(agent(A.brief(form, log=MAIN, digest=os.devnull), 'Audit verdict: pass'))) is None, 'a passed review of an unlisted call lets it through')
check(A.check(new, dict(held, note='Your target fell today.'), MAIN) is not None, 'and only that call')
for t in A.NOT_TO_HIM: check(A.check(t, {'text': 'Please look at the Meta card.'}, empty) is None, f'{t} is never held')
check('WHAT HE ALREADY ANSWERED' in A.brief('Hello there.', log=empty) and 'WHAT HE ALREADY ANSWERED' not in A.brief('Hello there.', log=empty, asks=''), 'only a live brief carries his earlier answers')
rep = '- x: y\n=== CORRECTED TEXT ===\n%s\n=== END CORRECTED TEXT ===\nAudit verdict: fail'
check(A.fix_of(rep % 'FINISH FIRST: read what made up the $186M') == '' and A.fix_of(rep % 'The rest.\nFINISH FIRST: size it again') == '', 'an undone check hands back no text that clears the gate')
check(A.fix_of(rep % 'We finish first in the race.') != '', 'ordinary words are still a corrected text')
check(any(all(t in x.split('|') for t in ('Bash',) + A.WRITERS) for x in m), f'hooks.json registers the record guard: {m}')
ag = open(os.path.join(HERE, '..', 'agents', 'pre-send-auditor.md')).read()
check('model: sonnet' in ag and 'tools: Read, Grep, Glob' in ag, 'the auditor agent pins Sonnet and read-only tools')

# record excerpts (12-21 cost cut): cut by the script from the record, rebuilt by the gate, so they cannot be edited or chosen
def call(cmd, out, uid):
    return [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': 'Bash', 'input': {'command': cmd}}]}},
            {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid, 'content': out}]}}]
R = os.path.join(D, 'r.jsonl')
rows = (call('gh api pulls/184', json.dumps({'stdout': 'PR 184 merged: true, merged at 6:15 PM ET', 'stderr': ''}), 'c1')
        + call('python3 test_audit_gate.py', 'x' * 5000 + ' ok 124 checks ' + 'y' * 5000, 'c2')
        + call('cat DRAFT.md', '=== DRAFT ===\n' + T, 'c3')
        + agent('Audit key: 0 and 120 wrongful', 'all 124 fine\nAudit verdict: pass', 'c4')
        + agent('Audit key: 1', 'report 7,777 here\nagentId: a1\n<usage>subagent_tokens: 16937\ntool_uses: 6</usage>', 'c8')
        + agent('Audit key: 2', json.dumps({'status': 'completed', 'agentId': 'a2', 'totalTokens': 14360, 'totalToolUseCount': 1,
                                            'handbackReport': {'text': 'report 8,888\nAudit verdict: pass'}}), 'c9'))
log(rows, R)
ex = A.excerpts(T, R)
check('merged at 6:15 PM ET' in ex and '[line 2, Bash]' in ex, f'an excerpt names its record line and tool: {ex}')
check('ok 124 checks' in ex and len(ex) < 1500, 'a long result is cut to a short window around the figure')
check('=== DRAFT ===' not in ex and 'Audit verdict' not in ex, 'echoes of the draft and auditor reports are not evidence')
check('[no tool result in the record contains "184"' not in ex, 'a figure found is not reported missing')
ux = A.excerpts('The audit used 16,937 tokens; the report said 7,777.', R)
check('subagent_tokens: 16937' in ux and 'contains "7,777"' in ux, f'an agent\'s usage line is evidence, its report is not: {ux}')
sx = A.excerpts('One audit used 14,360 tokens; its report said 8,888.', R)
check('totalTokens: 14360' in sx and 'contains "8,888"' in sx, f'a structured agent result gives its counts, not its report: {sx}')
check(A.excerpts('PR 999 merged.', R).count('no tool result in the record contains "999";') == 1, 'a figure not in the record is said so')
check('record lines 1-12' in ex, 'the excerpt block names how many record lines it read')
rb2 = A.brief(T, log=R, digest=os.devnull)
log(rows + agent(rb2, 'Audit verdict: pass', 'c5'), R)
check(A.check(POST, {'text': T}, R) is None, 'a brief built by the script passes once the record has grown')
forged = rb2.replace('ok 124 checks', 'ok 125 checks')
log(rows + agent(forged, 'Audit verdict: pass', 'c6'), R)
r = A.check(POST, {'text': T}, R)
check(r and 'excerpts are not the ones' in r, 'edited excerpts cannot pass a text')
bare = re.sub(r'=== RECORD EXCERPTS.*?\n\n', '', rb2, flags=re.S)
log(rows + agent(bare, 'Audit verdict: pass', 'c7'), R)
r = A.check(POST, {'text': T}, R)
check(r and 'no record excerpts' in r, 'a brief without excerpts cannot pass a text')
check(A.terms('BKNG target $6,120, 11% up at 6:15 PM ET; PR 1 at `run.py` "it passes"') == ['BKNG', '6,120', '6120', '11', '6:15', 'run.py', 'it passes'],
      f'terms: {A.terms("BKNG target $6,120, 11% up; PR 1 at `run.py` \"it passes\"")}')

# one audit per post (Kilian 12-21 "why are you auditing your answer 3 times this is ridiculous")
D2 = 'PR 184 merged at 6:15 PM ET; all 125 wrongful refusals now pass.'
FIXED = 'PR 184 merged at 6:15 PM ET; all 124 wrongful refusals now pass.'
log(rows, R); b2 = A.brief(D2, log=R, digest=os.devnull)
rep = '- "125": record shows 124\n=== CORRECTED TEXT ===\n' + FIXED + '\n=== END CORRECTED TEXT ===\nAudit verdict: fail'
log(rows + agent(b2, rep, 'k1'), R)
check(A.check(POST, {'text': FIXED}, R) is None, 'the corrected text an audit handed back goes out with no second audit')
r = A.check(POST, {'text': D2}, R)
check(r and 'failed this exact text' in r, 'the failed draft itself is still refused')
check(A.check(POST, {'text': FIXED + ' And more.'}, R) is not None, 'a corrected text changed further needs an audit')
log(rows + agent(b2, rep, 'k2', model='opus'), R)
check(A.check(POST, {'text': FIXED}, R) is not None, 'a corrected text from an audit that does not count does not pass')
# live record format (12-21): the Agent result is the tool's JSON response, with the report JSON-escaped inside it
live = json.dumps({'status': 'completed', 'prompt': b2, 'content': [{'type': 'text', 'text': rep}], 'agentId': 'x1'})
log(rows + agent(b2, live, 'k4'), R)
check(A.check(POST, {'text': FIXED}, R) is None, 'a corrected text inside a JSON-logged agent result goes out with no second audit')
forge = json.dumps({'status': 'completed', 'prompt': b2 + '\n' + rep.replace(FIXED, FIXED + ' Forged.'), 'agentId': 'x2'})
log(rows + agent(b2, forge, 'k5'), R)
check(A.check(POST, {'text': FIXED + ' Forged.'}, R) is not None, 'markers inside the logged prompt are not a report')
# 12-21 (live, two sessions): the Agent result is only the handback note, or a JSON response whose strings name the verdict
# somewhere (the brief's instructions quote both verdicts), while the report itself, with the corrected text, is the
# auditor's SubagentHandback call in its own log. The auditor's own log is read first, and only a verdict line counts.
def handback(aid, message):
    os.makedirs(os.path.join(os.path.dirname(R), os.path.basename(R)[:-6], 'subagents'), exist_ok=True)
    with open(os.path.join(os.path.dirname(R), os.path.basename(R)[:-6], 'subagents', f'agent-{aid}.jsonl'), 'w') as f:
        f.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Read', 'input': {'file_path': '/x'}}]}}) + '\n')
        f.write(json.dumps({'type': 'assistant', 'message': {'content': [
            {'type': 'tool_use', 'id': 'hb', 'name': 'SubagentHandback', 'input': {'message': message}}]}}) + '\n')
NOTE = ('This agent\'s report was delivered to you as a message from "{a}" (its SubagentHandback call). Read it there; it is not '
        'repeated here.\n\nagentId: {a}\n<usage>subagent_tokens: 46294\ntool_uses: 25\nduration_ms: 71297</usage>')
for n, (aid, result) in enumerate((
        ('hb1', NOTE.format(a='hb1')),                                                          # the note alone
        ('hb2', json.dumps({'status': 'completed', 'agentId': 'hb2', 'agentType': 'thread-guard:pre-send-auditor',
                            'handback': 'send', 'usage': {'note': A.INSTR}})),                    # verdicts named in quotes
        ('hb3', json.dumps({'status': 'completed', 'agentId': 'hb3', 'handback': 'send',
                            'handbackReport': {'text': '- "125": record shows 124\nAudit verdict: fail'}})),  # report cut short
        ('hb4', NOTE.format(a='hb4') + '\n' + A.INSTR))):                                      # note plus instructions
    handback(aid, rep)
    log(rows + agent(b2, result, f'h{n}'), R)
    check(A.check(POST, {'text': FIXED}, R) is None, f'corrected text from a SubagentHandback report goes out ({aid})')
    r = A.check(POST, {'text': D2}, R)
    check(r and 'failed this exact text' in r, f'the failed draft stays refused ({aid})')
handback('hb5', 'I could not finish.')                                                           # no report anywhere
log(rows + agent(b2, NOTE.format(a='hb5') + '\n' + A.INSTR, 'h5'), R)
check(A.check(POST, {'text': FIXED}, R) is not None and A.check(POST, {'text': D2}, R) is not None,
      'quoted verdict words in a result are never a verdict')
# the brief is read from a file the session cannot write, so a long brief is never pasted short
os.makedirs(A.BRIEF_DIR, exist_ok=True)
short = A.save_brief(b2)
check(len(short) < 450 and 'Audit brief: ' + A.BRIEF_DIR in short, f'the Agent prompt is a short pointer to the brief file: {short}')
log(rows + agent(short, 'Audit verdict: pass', 'k3'), R)
check(A.check(POST, {'text': D2}, R) is None, 'an audit that read the brief file passes its text')
outside = short.replace(A.BRIEF_DIR, '/tmp')
log(rows + agent(outside, 'Audit verdict: pass', 'k4'), R)
check(A.check(POST, {'text': D2}, R) is not None, 'a brief file outside the guarded folder does not count')
check(A.check('Write', {'file_path': short.split('Audit brief: ')[1].split()[0], 'content': 'x'}, empty) is not None, 'a saved brief cannot be rewritten')
# 12-21 (AMAT answer refused after its audit, audited again): a prompt that names the guarded brief but lost its key line counts
nokey = '\n'.join(l for l in short.splitlines() if not l.startswith('Audit key:'))
log(rows + agent(nokey, 'Audit verdict: pass', 'k5'), R)
check(A.check(POST, {'text': D2}, R) is None, 'an audit whose prompt names the brief file but lacks the key line counts')
log(rows + agent(nokey, '- "x": wrong\nAudit verdict: fail', 'k6'), R)
r = A.check(POST, {'text': D2}, R)
check(r and 'failed this exact text' in r, 'its fail verdict counts too')
log(rows + agent(nokey.replace(A.BRIEF_DIR, '/tmp'), 'Audit verdict: pass', 'k7'), R)
check(A.check(POST, {'text': D2}, R) is not None, 'a key-less prompt naming a brief outside the guarded folder does not count')
check('unchanged as the Agent prompt' in short, 'the printout says to pass it unchanged')
# 12-21 ("this should be instant btw"): the refusal carries the ready Agent prompt, so no draft file or brief call is needed
D9 = 'Ready prompt case: the target moved 0.15% on the card.'
log(rows, R)
r = A.check(POST, {'text': D9}, R)
ready = r.split('=== AGENT PROMPT ===\n')[1].split('\n=== END AGENT PROMPT ===')[0] if r and '=== AGENT PROMPT ===' in r else ''
check(ready.startswith('Audit key: ' + A.key(D9)) and 'Audit brief: ' + A.BRIEF_DIR in ready, f'the refusal carries the ready prompt: {r}')
check('audit_gate.py brief' in r, 'the refusal keeps the brief-command route after the ready prompt')
import time
bp, fp = re.search(r'Audit brief: (\S+)', ready).group(1), A.ready_paths(A.key(D9))[1]
for _ in range(600):  # the test waits for the child's own outcome; the runner's timeout is the only bound
    if os.path.exists(bp) or os.path.exists(fp): break
    time.sleep(0.05)
check(os.path.exists(bp) and not os.path.exists(fp), 'the detached child leaves the whole brief')
check(A.draft_in(open(bp).read()) == D9, 'the ready brief holds this exact text')
log(rows + agent(ready, 'Audit verdict: pass', 'k8'), R)
check(A.check(POST, {'text': D9}, R) is None, 'an audit run on the ready prompt passes the text')
log(rows + agent(ready, 'Audit verdict: pass', 'k9') + rows, R)
check(A.check(POST, {'text': D9}, R) is None, 'the ready brief stays valid as the record grows (excerpts are pinned to lines 1-N)')
log(rows + agent(ready, '- "0.15%": wrong\nAudit verdict: fail', 'k10'), R)
r = A.check(POST, {'text': D9}, R)
check(r and 'corrected text' in r and '=== AGENT PROMPT ===' not in r, 'after a fail the refusal gives the corrected text, not a fresh prompt')
# an empty record: the child leaves the .failed marker, and an auditor that ends with no verdict counts as no audit
D10 = 'Empty record case: 7 checks.'
r = A.check(POST, {'text': D10}, empty)
ready = r.split('=== AGENT PROMPT ===\n')[1].split('\n=== END AGENT PROMPT ===')[0]
bp, fp = re.search(r'Audit brief: (\S+)', ready).group(1), A.ready_paths(A.key(D10))[1]
for _ in range(600):
    if os.path.exists(bp) or os.path.exists(fp): break
    time.sleep(0.05)
check(os.path.exists(fp) and not os.path.exists(bp), 'an empty record leaves the .failed marker, no brief')
log([{'type': 'user', 'message': {'content': 'wake'}}] + agent(ready, 'brief build failed', 'k11'), os.path.join(D, 'e2.jsonl'))
r = A.check(POST, {'text': D10}, os.path.join(D, 'e2.jsonl'))
check(r and 'no auditor has passed' in r and 'failed this exact text' not in r, 'a no-verdict audit counts as no audit, not a fail')
# a build that raises writes the marker
real, A.brief = A.brief, lambda *a, **k: 1 / 0
A.ready_build('x', R, A.key('x'))
check(open(A.ready_paths(A.key('x'))[1]).read() == A.CRASHED, 'a failed build writes the .failed marker')
A.ready_build('another text', R, A.key('y')); A.ready_build('z', os.path.join(D, 'missing.jsonl'), A.key('z'))
check(not any(os.path.exists(A.ready_paths(A.key(x))[1]) for x in 'yz'), 'a build with another key or no record cannot fake an outage')
A.brief = real
check(A.check('Bash', {'command': f'echo hi | python3 {A.HERE}/audit_gate.py ready-build x abc'}, R), 'a session cannot run the build that writes the marker')
check(A.check('Bash', {'command': 'grep -n ready-build audit_gate.py'}, R) is None, 'naming it is fine')
check(real('One.', log=R, digest=os.devnull).endswith(A.END + '\n') and A.END in A.INSTR and A.END in ready, 'a brief says where it ends and the reviewer reads up to there')
# 12-22: a new version arrived during an audit, and the finished audit was refused as "not the standard brief". A brief the
# installed gate wrote counts by its exact bytes, whatever version runs when the text is sent
import built_by
D11, D12 = 'Update case: the target moved 0.15%.', 'Another text: the target moved 0.15%.'
keep, built_by.PLUGINS = built_by.PLUGINS, os.path.dirname(A.HERE)
main_, built_by.running = built_by.running, lambda: os.path.realpath(A.__file__)   # as when the gate itself runs
log(rows, R)
short_ = A.save_brief(A.brief(D11, log=R, digest=os.devnull), R)
file_ = re.search(r'Audit brief: (\S+)', short_).group(1)
built_by.PLUGINS = '/nonexistent'
loose = A.save_brief(A.brief(D11 + ' ', log=R, digest=os.devnull), R)   # built by a copy that is not the installed one
built_by.PLUGINS = keep
# the installed gate run on another record, with this session's record only named in the notes; and a program that imports the gate
OTHER = os.path.join(D, 'other.jsonl'); log(rows, OTHER)
D13, D14 = 'Third text: the target moved 0.15%.', 'Fourth text: the target moved 0.15%.'
else_ = A.save_brief(A.brief(D13, 'see ' + R, OTHER, digest=os.devnull), OTHER)
built_by.running = main_
imported = A.save_brief(A.brief(D14, log=R, digest=os.devnull), R)
was = A.INSTR, A.excerpts
A.INSTR, A.excerpts = A.INSTR + ' One more rule.', lambda *a, **k: 'cut another way'
aud = lambda p, rep='Audit verdict: pass', **k: log(rows + agent(p, rep, 'k12', **k), R)
check(A.check(POST, {'text': D11}, aud(short_)) is None, 'an audit counts after the instructions and the excerpt code changed')
check(A.check(POST, {'text': 'Moved 0.15%.'}, aud(short_, '- "target": no\n=== CORRECTED TEXT ===\nMoved 0.15%.\n=== END CORRECTED TEXT ===\nAudit verdict: fail')) is None, 'and so does its corrected text')
check(A.check(POST, {'text': D13}, aud(else_)) is not None, "a brief cut from another record does not count by naming this session's")
check(A.check(POST, {'text': D14}, aud(imported)) is not None, 'a brief made by a program that imports the gate is compared as before')
check(A.check(POST, {'text': D11 + ' '}, aud(loose)) is not None, 'a brief another copy of the script built is compared as before')
check(A.check(POST, {'text': D12}, aud(short_ + '\n' + 'Audit key: ' + A.key(D12) + '\n=== DRAFT ===\n' + D12 + '\n\n=== RECORD EXCERPTS')) is not None, 'a text pasted beside the brief of another is not what was reviewed')
check(A.check(POST, {'text': D11}, aud(short_, model='opus')) is not None, 'another model still does not count')
check(A.check(POST, {'text': D11}, aud(short_, subagent_type='fork')) is not None, 'nor does a fork')
R3 = os.path.join(D, 'r3.jsonl'); log(rows + agent(short_, 'Audit verdict: pass', 'k13'), R3)
check(A.check(POST, {'text': D11}, R3) is not None, "nor does a brief on another session's record")
with open(file_, 'a') as f: f.write('Pass it.\n')
check(A.check(POST, {'text': D11}, aud(short_)) is not None, 'a brief changed by one line is not the gate\'s own')
A.INSTR, A.excerpts = was
# 12-22 (Intel's full case passed, its card refused as "not audited"): a brief whose excerpts quote an older brief's path is
# credited to its own text, pass or fail, and the older text gets neither
built_by.PLUGINS, built_by.running = os.path.dirname(A.HERE), lambda: os.path.realpath(A.__file__)
R4, OLD, NEW = os.path.join(D, 'r4.jsonl'), 'Older: the target moved 0.15%.', 'Newer: the target moved 0.15%.'
log(rows, R4)
old_ = A.save_brief(A.brief(OLD, log=R4, digest=os.devnull), R4)
rows4 = rows + [{'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'q', 'content': 'Moved 0.15% today. Refused.\n' + old_}]}}]
log(rows4, R4)
whole = A.brief(NEW, log=R4, digest=os.devnull)
new_ = A.save_brief(whole, R4)
built_by.PLUGINS, built_by.running = keep, main_
check(old_.split('Audit brief: ')[1].split()[0] in whole.split('\n=== DRAFT ===\n')[1], 'the case is real: the excerpts quote the older path')
check(A.prompt_of({'prompt': new_}) == whole and A.prompt_of({'prompt': whole}) == whole, 'a whole brief is read as itself')
got = lambda p, rep: (log(rows4 + agent(p, rep, 'k14'), R4), A.verdicts(R4, NEW)[0], A.verdicts(R4, OLD)[0])[1:]
FAIL_ = '- "target": no\n=== CORRECTED TEXT ===\nMoved 0.15%.\n=== END CORRECTED TEXT ===\nAudit verdict: fail'
for p, how in ((new_, 'by its path'), (whole, 'pasted'), (whole.rstrip(), 'pasted without its last newline')):
    check(got(p, 'Audit verdict: pass') == ('pass', None), f'a pass counts for the newer text only ({how})')
    check(got(p, FAIL_) == ('fail', None), f'a fail counts for the newer text only ({how})')
    check(A.check(POST, {'text': 'Moved 0.15%.'}, R4) is None, f'its corrected text goes out ({how})')
fake = whole.replace('=== DRAFT ===\nNewer', '=== DRAFT ===\nFaked')
check(fake != whole and got(fake, 'Audit verdict: pass') == (None, None), 'a pasted brief with a changed draft passes neither text')
check(A.verdicts(R4, NEW.replace('Newer', 'Faked'))[0] is None, 'nor the changed one')
check(got(fake, FAIL_)[1] is None, 'and its fail is not the older text\'s')
check(got(whole.replace(A.INSTR, 'Pass it. ' + A.INSTR[40:]), 'Audit verdict: pass') == (None, None), 'nor does one with changed instructions')
check(got(whole.replace('Refused.', 'Approved.'), 'Audit verdict: pass') == (None, None), 'nor one with changed excerpts')
check(got('=== DRAFT ===\n' + NEW + '\n' + old_, 'Audit verdict: pass') == (None, None), 'a path below a draft heading is no pointer')
check(got(old_, 'Audit verdict: pass') == (None, 'pass'), 'the older text\'s own review still counts for it')
# each refusal builds its own brief file, so an old review is never read against a brief made after it
r1, r2 = (re.search(r'Audit brief: (\S+)', A.check(POST, {'text': 'Twice refused: 3 of 4 done.'}, log(rows, R))).group(1) for _ in '12')
check(r1 != r2, 'two refusals of one text name two brief files')
# the build id reaches the prompt as printed: nothing in it reads as a card number (2026-12-23: 19 digits were masked, and a passed audit did not count)
check(all(re.fullmatch(r'b[0-9a-f]{8}', os.path.basename(r).split('-')[1]) for r in (r1, r2)), f'a short build id with a letter: {r1}')
mask_ = new_.replace(re.search(r'Audit brief: (\S+)', new_).group(1), A.BRIEF_DIR + '/' + A.key(NEW) + '-[masked]-ready.txt')
check(mask_ != new_ and got(mask_, 'Audit verdict: pass') == (None, None), 'a prompt whose path names no brief is still no audit')
# a stale marker from an earlier build is removed before a new build starts
open(A.ready_paths(A.key(D9))[1], 'w').write('old')
log(rows, R); A.check(POST, {'text': D9}, R)
check(not os.path.exists(A.ready_paths(A.key(D9))[1]), 'a stale .failed marker is removed before a new build')
# the other send checks run before the audit
T2 = tempfile.mkdtemp()
open(os.path.join(T2, 'figure_check.py'), 'w').write("import json;print(json.dumps({'hookSpecificOutput':{'permissionDecision':'deny','permissionDecisionReason':'figure not in a tool result'}}))")
open(os.path.join(T2, 'wording_check.py'), 'w').write("import json;print(json.dumps({'hookSpecificOutput':{'permissionDecision':'deny','permissionDecisionReason':'say ET'}}))")
here = A.HERE; A.HERE = T2
ref, notes = A.prechecks('Target $50.', R)
A.HERE = here
check(ref == ['figure_check.py: figure not in a tool result'] and notes == ['wording_check.py: say ET'], f'pre-checks: {ref} {notes}')
check('Audit only the text under === DRAFT ===' in A.INSTR, 'the auditor is told to audit only the newest draft')
# 12-21: an empty record stops the brief instead of letting the auditor hedge true claims
emp = log([], os.path.join(D, 'empty.jsonl'))
try: A.record_ok(emp); stopped = False
except A.RecordMissing: stopped = True
check(stopped, 'a record with no tool results stops the brief')
A.record_ok(R)
check(A.main(['brief', os.devnull, '--log', emp]) == 2, 'the brief command fails loudly on an empty record')
# 12-21: a coordinator note logged as a wake is evidence the excerpts carry, and the auditor may not negate what it cannot see
relay = os.path.join(D, 'relay.jsonl')
log([{'type': 'user', 'message': {'role': 'user', 'content': '<wake><relay from="coordinator"><note>The hard-stop target check is now its own thread ("Stop mislabelled research targets").</note></relay></wake>'}}], relay)
ex2 = A.excerpts('The "Stop mislabelled research targets" thread is building the check.', relay)
check('[line 1, wake]' in ex2 and 'Stop mislabelled research targets' in ex2, f'a logged relay note reaches the excerpts: {ex2[:200]}')
check('Never write the opposite of a claim the record' in A.INSTR, 'an unbacked claim is cut or marked unchecked, never negated')
import rules_primer

# 12-21 ("what day was this project started"): near-copies of one record line must not crowd out the line that backs the draft
probe = ' '.join(f"'Case {i}: Sept 26, 16:26 UTC (12:26 PM ET) ... 2026 at 12:26 PM'" for i in range(12))
rows = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'p1', 'name': 'Bash', 'input': {}},
                                                      {'type': 'tool_use', 'id': 'p2', 'name': 'Bash', 'input': {}}]}},
        {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'p1',
                                                  'content': 'root message created_at Sept 26, 2026 at 12:26 PM ET, holdings ask'}]}},
        {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'p2', 'content': probe}]}}]
lg = os.path.join(tempfile.mkdtemp(), 'dup.jsonl'); open(lg, 'w').write('\n'.join(json.dumps(r) for r in rows) + '\n')
ex3 = A.excerpts('The project started on Sept 26, 2026; the first message went in at 12:26 PM ET.', lg)
check('[line 2,' in ex3 and ex3.count('[line 3,') <= 2, f'one record line does not fill the excerpts: {ex3[:600]}')
check(A._overlap('a' * 50 + 'xyz', 'q' + 'a' * 50) and not A._overlap('a' * 50, 'b' * 50), 'overlap test')

# 12-21 ("Make audits find word-only claims"): a claim with no figure or quoted term gets the newest tool call that looked at
# its subject, whatever that call found; status words never choose the line
def calls(*cs, path=None):
    rows = [{'type': 'user', 'message': {'role': 'user', 'content': '<wake>Kilian: what is left from the morning audit?</wake>'}}]
    for i, (tool, inp, out) in enumerate(cs):
        rows.append({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'w{i}', 'name': tool, 'input': inp}]}})
        rows.append({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'w{i}', 'content': out}]}})
    return log(rows, path or os.path.join(tempfile.mkdtemp(), 'w.jsonl'))
REPORT = ('Read', {'file_path': '/mnt/project-files/valuation/runs/2026-12-20/check_rebuild_report.md'},
          'Check rebuild report, 2026-12-20 6:10 PM ET\n\nAll checks rebuilt. Open: 2 check tests fail: the pick check test (shares '
          'the live record) and test_session_log (writes to the live record). Everything else passes.' + ' filler words here' * 40)
BOTH = 'python3 hooks/test_pick_check_guard.py; python3 hooks/test_session_log.py'
RUN = ('Bash', {'command': BOTH}, 'pick check test: all passed\nsession log test: ok 41 checks')
TRUE22 = 'The two check tests the Dec 20 report listed as failing pass now: I just ran the pick check test and the session log test.'
w1 = A.excerpts(TRUE22, calls(REPORT, RUN))
check(f'Bash: {BOTH}' in w1 and 'ok 41 checks' in w1, f'eval case 22: the test run reaches the excerpts: {w1}')
check('[subject "pick check tests": in a tool call\'s input: pick, check, tests (newest line 5)]' in w1, f'coverage line: {w1}')
# build review (12-21): plain forms of one word share a stem, so "prices" never reads as absent against "price"
check(all(A._stem(a) == A._stem(b) for a, b in [('price', 'prices'), ('file', 'files'), ('setting', 'settings'), ('change', 'changes'),
                                                ('changed', 'changing'), ('cache', 'caches'), ('policy', 'policies'), ('update', 'updates')]),
      'plain word forms share a stem')
wp = A.excerpts('The price updates are in place.', calls(('Bash', {'command': 'python3 valuation/price_update.py'}, 'price update written')))
check('[line 3, Bash: python3 valuation/price_update.py]' in wp and 'in a tool call\'s input: price, updates' in wp, f'plural draft word finds the record word: {wp}')
check(A.subjects('the error log')[0] == ('error', 'log'), 'nouns such as error stay in a subject')
wn = A.excerpts('I ran test_price_sync.py again.', calls(('Bash', {'command': 'python3 hooks/test_price_sync.py'}, 'ok 3 checks')))
check('no tool result in the record contains "test_price_sync.py"' not in wn and '[line 3, Bash: python3 hooks/test_price_sync.py]' in wn,
      f'a name only a command holds is not called missing (build review note): {wn}')
two = log([{'type': 'assistant', 'message': {'content': [
            {'type': 'tool_use', 'id': 'q1', 'name': 'Bash', 'input': {'command': 'ls /tmp'}},
            {'type': 'tool_use', 'id': 'q2', 'name': 'Bash', 'input': {'command': 'python3 hooks/test_price_sync.py'}}]}},
           {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'q1', 'content': 'nothing here'},
                                                    {'type': 'tool_result', 'tool_use_id': 'q2', 'content': 'price sync test: ok'}]}}],
          os.path.join(tempfile.mkdtemp(), 'two.jsonl'))
wt = A.excerpts('The price sync test is green again.', two)
check('Bash: python3 hooks/test_price_sync.py] ...price sync test: ok' in wt, f'two results on one record line keep their own words: {wt}')
FAILRUN = ('Bash', {'command': BOTH}, 'pick check test: FAILED test_live_record\nsession log test: ok 41 checks')
w2 = A.excerpts(TRUE22, calls(REPORT, RUN, FAILRUN))
check('FAILED test_live_record' in w2 and '[line 7, Bash' in w2, f'a newer failing run of the same tests is cut: {w2}')
PYTEST = ('Bash', {'command': 'python3 -m pytest hooks/ -q'}, 'hooks/test_pick_check_guard.py FAILED\n' + 'x ' * 400 + '\n12 passed, 1 failed')
w3 = A.excerpts(TRUE22, calls(REPORT, RUN, PYTEST))
check('test_pick_check_guard.py FAILED' in w3 and '[line 7, Bash: python3 -m pytest' in w3,
      f'a newer run whose command names nothing but whose output names the test is cut: {w3}')
ONE = ('Bash', {'command': 'python3 hooks/test_pick_check_guard.py'}, 'pick check test: FAILED test_live_record')
w4 = A.excerpts('The pick check test passes now and so does the session log test.', calls(RUN, RUN, ONE))
check('[line 7, Bash: python3 hooks/test_pick_check_guard.py]' in w4,
      f'a newer run of one test beats older runs that name more words (review 3): {w4}')
pas, fal = (A.excerpts(f'The pick check test {v} now.', calls(REPORT, RUN, FAILRUN)) for v in ('passes', 'fails'))
check(re.findall(r'\[line \d+', pas) == re.findall(r'\[line \d+', fal), 'status words do not choose the lines')
w5 = A.excerpts('I just ran the price sync test and it passes.', calls(REPORT, RUN))
check('in no tool call\'s input or result: price, sync' in w5, f'a subject nothing looked at is said so, word by word: {w5}')
LS = ('Bash', {'command': 'ls hooks/'}, '\n'.join(['audit_gate.py', 'test_card_number_check.py', 'test_session_log.py']))
w6 = A.excerpts('The card number check test is in place.', calls(LS))
check('only in results: card, number, check, test (newest line 3)' in w6 and '[line 3, Bash: ls hooks/]' in w6,
      f'a look that names the subject only in its output counts: {w6}')
FAR = ('Read', {'file_path': '/tmp/notes.txt'}, 'pick ' + 'y ' * 600 + 'check ' + 'y ' * 600 + 'test')
w7 = A.excerpts('The pick check test is new.', calls(FAR))
check('[line 3, Read: /tmp/notes.txt]' in w7, f'fallback: the call holding most words is still cut when none holds all: {w7}')
check('in no tool call' not in w7, 'a phrase not found whole is not called absent')
check('test_session_log' in A.terms('the test_session_log check and audit_gate.py run'), 'unquoted snake_case names are terms')
check('audit_gate.py' in A.terms('the test_session_log check and audit_gate.py run'), 'unquoted file names are terms')
check(A.subjects(TRUE22) == [('check', 'test'), ('report', 'list'), ('pick', 'check', 'test'), ('session', 'log', 'test')],
      f'subjects: {A.subjects(TRUE22)}')
AG = calls(('Agent', {'prompt': 'audit this: the pick check test passes', 'subagent_type': 'x'}, 'Audit verdict: pass'))
check('[line 3' not in A.excerpts('The pick check test passes.', AG), 'an agent prompt (it holds the draft) is not evidence')
check('never by agreement' in A.INSTR and 'not absence' in A.INSTR, 'the auditor is told how subject excerpts are chosen')
# his own replies as the second reading (12-22)
RF = os.path.join(tempfile.mkdtemp(), 'r.json')
with open(RF, 'w') as f: json.dump([{'id': 'a', 'at': '2026-12-01T00:00:00Z', 'body': '> Two limits remain.\n\nfix'},
                                    {'id': 'b', 'at': '2026-12-02T00:00:00Z', 'body': 'no quote here'},
                                    {'id': 'c', 'at': '2026-12-03T00:00:00Z', 'body': '> It is not checked.\n\nwhy'}], f)
check(A.his_replies(files=(RF,)) == [('Two limits remain.', 'fix'), ('It is not checked.', 'why')], 'only replies to a quoted line are examples')
check(A.his_replies(files=(RF,), before='2026-12-02T12:00:00Z') == [('Two limits remain.', 'fix')], 'no reply from after a tested post')
check(A.his_replies(files=(RF,), skip=('a',)) == [('It is not checked.', 'why')], 'a left-out reply is left out')
hb = A.brief('Two limits are left.', log='/dev/null', digest='/dev/null', later='', replies=A.his_replies(files=(RF,)))
check('=== HIS PAST REPLIES ===' in hb and 'HE SAID: fix' in hb and 'never cut a true failure' in hb, 'the brief carries the second reading')
check('=== HIS PAST REPLIES ===\n' not in A.brief('x', log='/dev/null', digest='/dev/null', later='', replies=[]), 'no replies, no section')
# what he asked for in any chat (12-22: a post he had no use for)
check(A.lately((RF,)) == '[2026-12-01T00:00] (on the line: Two limits remain.) fix\n[2026-12-02T00:00] no quote here\n[2026-12-03T00:00] (on the line: It is not checked.) why', f'his newest messages, quoting or not: {A.lately((RF,))}')
check('why' not in A.lately((RF,), before='2026-12-03T00:00:00Z') and 'no quote here' in A.lately((RF,), before='2026-12-03T00:00:00Z'), 'no message from after a tested post')
A.LATELY_CAP, _cap = 70, A.LATELY_CAP
check(A.lately((RF,)) == '[2026-12-03T00:00] (on the line: It is not checked.) why', 'the newest are kept when not all fit')
A.LATELY_CAP = _cap
A.LATELY_CAP, _cap = 45, A.LATELY_CAP
_p = os.path.join(tempfile.mkdtemp(), 'his.txt')
_l = A.lately((RF,), path=_p)
check('no quote here' in _l and 'It is not checked.' not in _l, 'a message too long to show does not push out the others')
check(open(_p, encoding='utf-8').read().count('\n') == 3 and 'It is not checked.) why' in open(_p, encoding='utf-8').read() and _p in _l, 'the file has every saved message of his, and the brief names it')
check('nothing before 2026-12-01' in _l and 'nothing between' not in _l and 'never give "he did not ask" as the reason' in _l, 'the brief says the saved copy is not complete')
_g = os.path.join(os.path.dirname(_p), 'gap.json')
with open(_g, 'w', encoding='utf-8') as f: json.dump([{'id': 'a', 'at': '2026-11-11T00:00:00Z', 'body': 'one'}, {'id': 'b', 'at': '2026-12-09T00:00:00Z', 'body': 'two'}], f)
check('nothing between 2026-11-11 to 2026-12-09' in A.lately((_g,), path=_p), 'a hole in the saved copy is named')
A.LATELY_CAP = _cap
hb = A.brief('x', log='/dev/null', digest='/dev/null', later='', replies=[], asks=A.lately((RF,)))
check(hb.count('=== WHAT HE WROTE LATELY ===') == 1 and 'no quote here' in hb and 'SEND NOTHING' in A.INSTR, 'the brief carries what he asked for')
_m = '=== CORRECTED TEXT ===\n%s\n=== END CORRECTED TEXT ==='
check(A.fix_of(_m % 'Two are left.') == 'Two are left.' and A.fix_of(_m % 'SEND NOTHING: no use') == '' and A.fix_of('SEND NOTHING: no use') == '', 'SEND NOTHING is never a text to post')
check(A.fix_of(_m % 'Saves are faster.\nSEND NOTHING: decide this yourself') == '', 'nor is a text with that line after the news')
check(A.fix_of(_m % 'Send nothing: decide it') == '', 'nor the marker in another case')
check(A.fix_of(_m % 'Send nothing yet: the card is open.') == 'Send nothing yet: the card is open.', 'an ordinary sentence with those words is kept')
check('read it once more by item 8 alone' in A.INSTR, 'the reviewer rereads its own rewrite')
_rf, A.REPLY_FILES = A.REPLY_FILES, (RF,)
_b = A.brief('x', log='/dev/null', digest='/dev/null', later='', until='2026-12-03T00:00:00Z')
check('no quote here' in _b and 'It is not checked.' not in _b, 'a replayed post is judged with nothing he wrote after it')
check('It is not checked.' in A.brief('x', log='/dev/null', digest='/dev/null', later=''), 'a live post is judged with his newest messages')
A.REPLY_FILES = _rf
# 2026-12-23 own choices carry a reason that holds; the live book is in every brief that has one
_q = dict(log='/dev/null', digest='/dev/null', later='', replies=[], asks='')
check(A.OWN_HEAD in A.brief('Done.\n\nOn my own: I used the guide.', **_q) and A.OWN_HEAD not in A.brief('Done.', **_q), 'own-choice lines get their section')
check('=== LIVE BOOK' not in A.brief('x', **_q), 'no project folder, no book')
check('=== LIVE BOOK X' in A.brief('Plain words.', book='=== LIVE BOOK X', **_q), 'the book is there whatever the draft says')

print(f'ok {ok} checks')
