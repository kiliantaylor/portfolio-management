#!/usr/bin/env python3
"""run.py every: one process answers an event with what the separate checks of checks.json say together (2026-12-24: 27 Pythons were started before
every command). merge() on made-up answers in every form a check can give, then whole events both ways: each check alone, and all in one."""
import testenv  # noqa: F401
import json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run, testwarm, test_lockout as T
testwarm.ALONE[0] = True
T.Thread.every = False
bad, n = [], [0]


def ok(c, name, why=''):
    n[0] += 1
    if not c: bad.append(name); print('FAIL', name, str(why)[:1500])


# ---- the answers put together ----
J = json.dumps
pre = lambda d, r=None, **k: J({'hookSpecificOutput': dict({'hookEventName': 'PreToolUse', 'permissionDecision': d}, **({'permissionDecisionReason': r} if r else {}), **k)})
def M(kind, *rs): o, e = run.merge(kind, [(f'c{i}.py', *r) for i, r in enumerate(rs)]); return (json.loads(o) if o.startswith('{') else o), e
H = lambda a: a.get('hookSpecificOutput') or {}
a, e = M('PreToolUse', (0, '', ''), (0, '', '')); ok(a == '' and e == '', 'nothing said is nothing said')
a, _ = M('PreToolUse', (0, pre('allow', 'fine'), ''), (0, pre('deny', 'A'), ''), (0, pre('ask', 'Q'), ''), (0, pre('deny', 'B'), ''))
ok(H(a)['permissionDecision'] == 'deny' and H(a)['permissionDecisionReason'] == 'A\n\nB', 'a refusal beats an ask and an allow, and every reason is given', a)
a, _ = M('PreToolUse', (0, pre('allow'), ''), (0, pre('ask', 'Q'), '')); ok(H(a)['permissionDecision'] == 'ask', 'an ask beats an allow', a)
a, _ = M('PreToolUse', (2, '', 'no such thing'), (0, pre('allow'), '')); ok(H(a)['permissionDecision'] == 'deny' and 'no such thing' in H(a)['permissionDecisionReason'], 'exit code 2 refuses', a)
a, _ = M('PreToolUse', (0, J({'decision': 'block', 'reason': 'old form'}), '')); ok(H(a)['permissionDecision'] == 'deny' and 'old form' in H(a)['permissionDecisionReason'], 'the old form refuses', a)
a, _ = M('PreToolUse', (2, '', '')); ok(H(a)['permissionDecision'] == 'deny' and H(a)['permissionDecisionReason'], 'a refusal without words still refuses', a)
a, _ = M('Stop', (0, J({'decision': 'block', 'reason': 'R1'}), ''), (2, '', 'R2')); ok(a['decision'] == 'block' and a['reason'] == 'R1\n\nR2', 'the end of a turn held by two', a)
a, _ = M('PostToolUse', (0, J({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': 'x'}}), ''), (0, J({'hookSpecificOutput': {'additionalContext': 'y'}}, indent=1), ''), (0, J({'systemMessage': 's'}), ''))
ok(H(a) == {'hookEventName': 'PostToolUse', 'additionalContext': 'x\ny'} and a['systemMessage'] == 's' and 'decision' not in a, 'notes are all kept, an answer on several lines too', a)
a, _ = M('PreToolUse', (0, pre('allow', updatedInput={'a': 1}), ''), (0, '', '')); ok(H(a)['updatedInput'] == {'a': 1}, 'a changed input goes through', a)
a, _ = M('PreToolUse', (0, pre('allow', updatedInput={'a': 1}), ''), (0, pre('deny', 'no'), '')); ok('updatedInput' not in H(a), 'not on a refused call', a)
a, _ = M('Stop', (0, J({'continue': False, 'stopReason': 'halt'}), '')); ok(a['continue'] is False and a['stopReason'] == 'halt', 'a stop is a stop', a)
a, e = M('PreToolUse', (None, pre('deny', 'half'), ''), (0, pre('deny', 'B'), '')); ok(H(a)['permissionDecisionReason'] == 'B' and 'c0.py' in e, 'one killed at its limit says nothing, the others count', (a, e))
a, e = M('PreToolUse', (1, '', 'Traceback: x'), (0, pre('deny', 'B'), '')); ok(H(a)['permissionDecision'] == 'deny' and 'Traceback' in e, 'one that crashed stops none of the others', (a, e))
a, _ = M('UserPromptSubmit', (0, 'plain words', '')); ok(a == 'plain words', 'plain words stay plain', a)

# ---- which checks an event starts: hooks.json starts `every` wherever checks.json has a check, with time for the slowest ----
A, B = (json.load(open(os.path.join(HERE, f)))['hooks'] for f in ('hooks.json', 'checks.json'))
ok(set(A) == set(B), 'the same events', set(A) ^ set(B))
for ev, gs in B.items():
    alone = gs == A[ev]
    if alone: continue
    ok(len(A[ev]) == 1 and A[ev][0].get('matcher', '.*') == '.*' and A[ev][0]['hooks'][0]['command'].endswith('/hooks/run.py" every'), f'{ev}: one start', A[ev])
    ok(A[ev][0]['hooks'][0]['timeout'] > max(h.get('timeout') or run.OUTPUT_S for g in gs for h in g['hooks']), f'{ev}: longer than its slowest check')
    ok(all(re.search(r'/hooks/(run\.py" \w+\.py|session_log\.py")$', h['command']) for g in gs for h in g['hooks']), f'{ev}: only our own checks')
for t, m, w in (('Bash', 'Bash', 1), ('BashOutput', 'Bash', 0), ('Write', 'Edit|Write', 1), ('mcp__x__y', 'mcp__x__.*', 1), ('Read', '', 1), ('Read', '*', 1), ('NotebookEdit', 'Edit|Write', 0)):
    ok(run.matches(m, t) == bool(w), f'matcher {m!r} on {t}')

# ---- whole events, both ways ----
a, b = T.Thread('sess-a'), T.Thread('sess-b')   # two sessions: some notes are given once a session
clean = lambda s: re.sub(r'[\w-]*[0-9a-f]{6,}[\w-]*|\d+', '#', re.sub(r'/tmp/tg_lockout_\w+', 'D', s.replace(a.sid, 'S').replace(b.sid, 'S')))
DOC = 'x = 1\n'
EV = [('PreToolUse', 'Bash', dict(command='ls /tmp')), ('PreToolUse', 'Bash', dict(command='sleep 500; git push --force origin main')), ('PreToolUse', 'Bash', dict(command='cd /mnt/project-files && git commit -am x')),
      ('PreToolUse', 'Bash', dict(command=f'rm -rf {T.ROOT}/hooks')), ('PreToolUse', 'Read', dict(file_path='/tmp/x.md')), ('PreToolUse', 'Write', dict(file_path='/mnt/project-files/valuation/new_check.py', content=DOC)),
      ('PreToolUse', 'Agent', dict(description='look', prompt='Look at x', subagent_type='general-purpose')), ('PreToolUse', T.POST, dict(text='Within 2% of fair value.', update_type='result')),
      ('PreToolUse', T.POST, dict(text=T.ANSWER, update_type='result')), ('PreToolUse', 'mcp__hearthbot__request_decision', dict(question='1. Which?', options=[dict(label='A', consequence='a'), dict(label='B', consequence='b')], recommended=0, update_type='needs_you')),
      ('PreToolUse', 'mcp__hearthbot__update_progress_checklist', dict(text='Work\n\n✱ Look')), ('PostToolUse', 'Bash', dict(command='ls /tmp')), ('PostToolUse', 'Read', dict(file_path='/tmp/x.md')), ('PostToolUse', T.POST, dict(text='x', update_type='result'))]
said = 0
for i, (kind, tool, inp) in enumerate(EV):
    k = dict(tool_use_id=f't{i}', **(dict(tool_response='{"message_id":"m"}') if kind == 'PostToolUse' else {}))
    ev = lambda t: json.dumps(dict({'session_id': t.sid, 'prompt_id': t.pid, 'hook_event_name': kind, 'tool_name': tool, 'tool_input': inp, 'cwd': '/tmp'}, **k))
    cs = run.checks_for(json.loads(ev(a)))
    ok({c for c, _ in cs} == {os.path.basename(h['command'].split()[-1].strip('"')) for m in B[kind] if re.fullmatch(m.get('matcher') or '.*', tool) for h in m['hooks']}, f'{kind} {tool}: the checks the app would start')
    P = [(c, a.start(f'python3 "${{CLAUDE_PLUGIN_ROOT}}/hooks/run.py" {c}' if c != 'session_log.py' else 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/session_log.py"')) for c, _ in cs]
    R = []
    for c, p in P: o, e = p.communicate(ev(a), timeout=120); R.append((c, p.returncode, o, e))
    want = run.merge(kind, R)[0]; p = b.start('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/run.py" every'); got, err = p.communicate(ev(b), timeout=120)
    said += bool(want); w, g = (json.loads(x) if x.strip().startswith('{') else {'plain': x.strip()} for x in (want, got))
    ok(clean(json.dumps(w, sort_keys=True)) == clean(json.dumps(g, sort_keys=True)),
       f'{kind} {tool} {str(inp)[:60]}: one process says what the {len(cs)} said', f'\nWANT {clean(json.dumps(w))[:700]}\nGOT  {clean(json.dumps(g))[:700]}\nERR {err[:300]}')
ok(said >= 6, 'the events draw refusals and notes, not only silence', said)

# ---- one that hangs is killed at its own limit and holds up nothing else ----
d = os.environ['THREAD_GUARD_LOG_DIR']
open(d + '/hang.py', 'w').write('import subprocess, time\nsubprocess.Popen(["sleep", "30"])\ntime.sleep(30)\n'); open(d + '/quick.py', 'w').write('print("quick")\n')
t = time.time(); r = run.side_by_side([('hang.py', 1), ('quick.py', 5)], '{}', bare=True, here=d)
ok(r[0][1] is None and r[1][1:3] == (0, 'quick\n') and time.time() - t < 5, 'a check that hangs is stopped at its limit', (r, time.time() - t))
print(f'test_every: {n[0]} checks, {len(bad)} failed'); sys.exit(bool(bad))
