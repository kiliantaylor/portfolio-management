"""Tests for usage_log.py: python3 plugins/thread-guard/hooks/test_usage_log.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import usage_log as h

d = tempfile.mkdtemp()
U = {'input_tokens': 2, 'cache_read_input_tokens': 1000, 'cache_creation_input_tokens': 50, 'output_tokens': 10,
     'cache_creation': {'ephemeral_1h_input_tokens': 50, 'ephemeral_5m_input_tokens': 0}}
def asst(mid, content, t='2026-12-07T17:00:00Z'):
    return {'type': 'assistant', 'timestamp': t, 'message': {'id': mid, 'model': 'claude-opus-5-5', 'usage': U, 'content': content}}
def res(i, text, err=False):
    return {'type': 'user', 'timestamp': '2026-12-07T17:00:01Z', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': i,
            'content': text, 'is_error': err}]}}
main = [
    {'type': 'user', 'timestamp': '2026-12-07T16:59:00Z', 'message': {'content': 'Thread title: "Log token usage"\n<thread ts="cmsg_X1">'}},
    asst('m1', [{'type': 'thinking', 'thinking': ''}]),
    asst('m1', [{'type': 'tool_use', 'id': 't1', 'name': 'Bash', 'input': {'command': 'grep -r foo /mnt/project-files/'}}]),  # same id: one call
    res('t1', 'PreToolUse:Bash hook error: KEEP TALKING (Kilian 2026-12-01: ...). Post a line', True),
    asst('m2', [{'type': 'tool_use', 'id': 't2', 'name': 'Read', 'input': {'file_path': '/x/METHOD.md'}}]),
    res('t2', 'x' * 25000),
    asst('m3', [{'type': 'tool_use', 'id': 't3', 'name': 'Read', 'input': {'file_path': '/x/METHOD.md'}}]), res('t3', 'y'),
    asst('m4', [{'type': 'tool_use', 'id': 't4', 'name': 'Read', 'input': {'file_path': '/x/METHOD.md'}}]), res('t4', 'y'),
]
tp = os.path.join(d, 'sess.jsonl')
open(tp, 'w').write('\n'.join(json.dumps(e) for e in main))
os.makedirs(os.path.join(d, 'sess', 'subagents'))
open(os.path.join(d, 'sess', 'subagents', 'agent-a.jsonl'), 'w').write(json.dumps(asst('s1', [])))
a = h.summarize(tp, 'sess')
m = a['models']['claude-opus-5-5']
assert m['calls'] == 5 and m['cache_read'] == 5000 and m['cache_write_1h'] == 250, m
assert a['main_calls'] == 4 and a['agent_transcripts'] == 1 and a['max_context'] == 1052, a
assert a['title'] == 'Log token usage' and a['thread'] == 'cmsg_X1', a
assert a['refusals'] == {'KEEP TALKING': 1}, a['refusals']
assert a['mount_searches'] == 1 and a['repeat_reads'] == {'/x/METHOD.md': 3}, a
assert a['big'][0]['chars'] == 25000 and a['big'][0]['key'] == '/x/METHOD.md', a['big']
assert h.refusal_key('PreToolUse:Write hook error: BACKTEST TAX (RULES 36, ...)') == 'BACKTEST TAX'
assert h.refusal_key('Exit code 1\nboom') is None
# hook run: writes the session file under USAGE_ROOT only when the project folder is mounted
root = os.path.join(d, 'root')
env = dict(os.environ, USAGE_ROOT=root)
inp = json.dumps({'transcript_path': tp, 'session_id': 'sess'})
r = subprocess.run([sys.executable, os.path.join(here, 'usage_log.py')], input=inp, capture_output=True, text=True, env=env)
assert r.stdout == '' and not os.path.exists(os.path.join(root, 'usage')), r
os.makedirs(os.path.join(root, 'valuation')); open(os.path.join(root, 'valuation', 'RULES.md'), 'w').close()
subprocess.run([sys.executable, os.path.join(here, 'usage_log.py')], input=inp, capture_output=True, text=True, env=env)
out = json.load(open(os.path.join(root, 'usage', 'sessions', '2026-12-07', 'sess.json')))
assert out['models']['claude-opus-5-5']['calls'] == 5

# ---- what held the thread up ----
import datetime as dt
DAY = 1_797_000_000.0; ISO = lambda s: dt.datetime.fromtimestamp(DAY + s, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
def log(calls, times=(), wakes=()):
    """calls: (start, end, name, input, turn, extra); times: hook lines; wakes: (time, text)."""
    p = os.path.join(tempfile.mkdtemp(), 's.jsonl'); E = []
    for i, (a, b, n, inp, turn, *x) in enumerate(calls):
        x = x[0] if x else {}
        E.append((a, dict(type='assistant', timestamp=ISO(a), promptId=turn, message={'content': [dict(type='tool_use', id=f'u{i}', name=n, input=inp)]})))
        E.append((b, dict(type='user', timestamp=ISO(b), promptId=turn, message={'content': [dict(type='tool_result', tool_use_id=f'u{i}', content=x.get('text', 'ok'), is_error=x.get('err', False))]})))
    for a, s in wakes: E.append((a, dict(type='user', timestamp=ISO(a), promptId='x', message={'content': s})))
    open(p, 'w').write('\n'.join(json.dumps(e) for _, e in sorted(E, key=lambda z: z[0])))
    tp = p[:-6] + '.times'
    open(tp, 'w').write('\n'.join(json.dumps([DAY + z[0]] + list(z[1:])) for z in times))
    return p, tp
def line(calls, times=(), wakes=(), now=1e6):
    S, T, G = h.timeline(*log(calls, times, wakes), now=DAY + now)
    out = {}
    for d in S.values():
        for k, r in d.items():
            assert len(r) == 7 and r[6] <= r[0], r
            o = out.setdefault(k, dict(n=0, held=0, el=0, long=0, killed=0))
            for f, v in zip(('n', 'held', 'el'), r): o[f] = round(o[f] + v, 3)
            o['long'] = max(o['long'], r[3]); o['killed'] += r[5]
    return out, sum(T.values()), G
B = lambda c: {'command': c}
PRE = lambda run, a, b, c='a.py', t='t1', ev='PreToolUse', sub=False, u='u1': [[a, 'start', run, c, ev, t, sub, u]] + ([[b, 'end', run, c, ev, t, sub, u]] if b is not None else [])
# two calls side by side share their seconds, thinking takes the rest, and the rows add up to the turn
o, n, g = line([(0, 10, 'Read', {}, 't1'), (0, 20, 'Grep', {}, 't1'), (30, 40, 'Read', {}, 't1')])
assert o['Read'] == dict(n=2, held=15, el=20, long=10, killed=0) and o['Grep']['held'] == 15 and o['Grep']['el'] == 20, o
assert o[h.THINK]['held'] == 10 and sum(v['held'] for v in o.values()) == 40 and n == 1 and not g, o
# names: scripts, git, sleep, scratch, a heredoc that names a script, an agent
N = lambda c: h.steps_of('Bash', B(c))
assert N('cd /x && python3 valuation/safe_commit.py -m "a" p; git -C /r status --short') == ['safe_commit.py']  # a quick git question beside a program gets none of its time
assert N('git config a b && git push origin c') == ['git config', 'git push'] and N('git fetch -q; git rev-parse HEAD; python3 a.py') == ['git fetch', 'a.py']
assert N("git config a b; python3 - <<'E'\nimport x\nE") == N('git config a b; python3 -c "import x"') == ['scratch script']
assert N('python3 $(cat /tmp/tgdir)hooks/approach_gate.py build --log x | tail -3') == ['approach_gate.py build']
assert N("cat > /tmp/a.txt <<'E'\npython3 safe_commit.py\nE\nsleep 5") == ['sleep'] and N("python3 - <<'E'\nimport x\nE") == ['scratch script']
assert N('python3 /tmp/x.py') == ['scratch script'] and N('python3 /tmp/x.py && python3 a.py') == ['a.py', 'scratch script'] and N('grep x a.py') == ['other commands']
assert N('sh valuation/vgit.sh log') == ['vgit.sh log'] and N('X=1 python3 -I a/b.py --f') == ['b.py']
assert N('(timeout 100 python3 run_tests.py | tail -3) 2>&1') == ['run_tests.py'] and N('for i in 1 2; do python3 x.py; done') == ['x.py']
assert N('while ! git push origin b; do sleep 10; done') == ['git push', 'sleep'] and N('if true; then git push; else { python3 a.py; }; fi') == ['git push', 'a.py']
assert N('python3 "/a b/c/b.py" go') == ['b.py go'] and N('python3 "$D/b.py" --x') == ['b.py'] and N('( cd /x && sh vgit.sh log )') == ['vgit.sh log'] and N('dodo x') == ['other commands']
assert h.steps_of('Agent', {'subagent_type': 'z'}) == ['agent z']
A = lambda q, t='general-purpose': h.steps_of('Agent', {'subagent_type': t, 'prompt': q})
assert A('Read /mnt/project-files/valuation/runs/2026-11-27/GOOGL/gate/brief_pick_check_dates.md in full') == ['agent general-purpose brief_pick_check_dates']
assert A('Read runs/D/S/gate/brief_shard_3.md') == A('Read runs/D/S/gate/brief_shard_12.md') == ['agent general-purpose brief_shard'] and A('x', '') == ['agent general-purpose']
assert A('Run python3 /r/answer_copy.py wait (timeout 300000)') == ['agent general-purpose answerer'] and A('Read brief_a.md', 'thread-guard:approach-reviewer') == ['agent thread-guard:approach-reviewer']
o, _, _ = line([(0, 10, 'Bash', B('python3 a.py; git push'), 't1')]); assert o['a.py']['held'] == o['git push']['held'] == 5 and o['a.py']['el'] == 0 and o['a.py']['long'] == 10, o  # chained: no time of its own, the command's as longest
# a slow check before a call gets its seconds, also when the call is refused, and when it was killed though a sibling wrote right after
R = {'text': 'PreToolUse:Bash hook error: SOME CHECK (x)', 'err': True}
o, _, _ = line([(0, 1, 'Read', {}, 't1'), (61, 61, 'Bash', B('git push'), 't1', R)], PRE('1', 1, 61))
assert o['check a.py']['held'] == 60 and 'git push' not in o and o[h.THINK]['held'] == 0, o
o, _, _ = line([(0, 1, 'Read', {}, 't1'), (31, 32, 'Read', {}, 't1')], PRE('1', 1, None) + PRE('2', 1.1, 1.1, 'b.py'))
assert o['check a.py']['killed'] == 1 and o['check a.py']['el'] == 30, o
# a check before one call isn't killed because a call beside it returned
o, _, _ = line([(0, 1, 'Read', {}, 't1'), (0.5, 9, 'Read', {}, 't1')], PRE('1', 1, None, u='u7'), now=10); assert 'check a.py' not in o, o
# a check of a turn with no recorded call, or at a session's start, doesn't turn idle hours into thinking
for z in (PRE('1', 9000, 9001, t='t9', ev='Stop'), PRE('1', 9000, 9001, t='', ev='SessionStart')):
    o, _, _ = line([(0, 1, 'Read', {}, 't1'), (9500, 9501, 'Read', {}, 't2')], z); assert o[h.THINK]['held'] == 0 and o['check a.py']['el'] == 1, o
# a check after a call that is still running isn't killed (the summary is written inside one); a hung one runs to the next call
o, _, _ = line([(0, 1, 'Read', {}, 't1')], PRE('1', 1, None, ev='PostToolUse'), now=2); assert 'check a.py' not in o, o
o, _, _ = line([(0, 1, 'Read', {}, 't1'), (51, 52, 'Read', {}, 't1')], PRE('1', 1, None, ev='PostToolUse')); assert o['check a.py']['held'] == 50 and o['check a.py']['killed'] == 1, o
o, _, _ = line([(0, 1, 'Read', {}, 't1')], PRE('1', 1, None, 'live_push_check.py', ev='PostToolUse'), now=400); assert o['check live_push_check.py']['el'] == 300, o
# two checks side by side: when one is fixed, the other's own time stays what it was
a, _, _ = line([(0, 1, 'Read', {}, 't1'), (61, 62, 'Read', {}, 't1')], PRE('1', 1, 61) + PRE('2', 1, 61, 'b.py'))
b, _, _ = line([(0, 1, 'Read', {}, 't1'), (61, 62, 'Read', {}, 't1')], PRE('1', 1, 61) + PRE('2', 1, 2, 'b.py'))
assert a['check a.py']['held'] == 30 and b['check a.py']['held'] == 59.5 and a['check a.py']['el'] == b['check a.py']['el'] == 60, (a, b)
# an agent's inner checks don't cut its run
o, _, _ = line([(0, 100, 'Agent', {'subagent_type': 'z'}, 't1')], PRE('1', 10, 60, sub=True)); assert o['agent z']['held'] == 100 and o['check a.py']['el'] == 50 and o['check a.py']['held'] == 0, o
# background: worked alongside gets nothing, waited for after the turn gets the wait, still running is left out
f = os.path.join(tempfile.mkdtemp(), 'o'); bg = {'text': '{"backgroundOutputPath": "%s"}' % f}
open(f, 'w').write('x\n\n[exited with code 0]\n'); os.utime(f, (DAY + 90, DAY + 90))
P = 'mcp__hearthbot__post_message'
o, n, _ = line([(0, 0, 'Bash', B('git push'), 't1', bg), (0, 40, 'Read', {}, 't1'), (100, 101, 'Read', {}, 't2')]); assert o['git push']['held'] == 50 and o['git push']['el'] == 90 and n == 2, o
o, _, _ = line([(0, 0, 'Bash', B('git push'), 't1', bg), (0, 95, 'Read', {}, 't1')]); assert o['git push']['held'] == 0, o
o, _, _ = line([(0, 4, 'Read', {}, 't1', bg)]); assert o['Read']['held'] == 4, o  # a file that only quotes the marker
open(f, 'w').write('x'); o, _, _ = line([(0, 0, 'Bash', B('git push'), 't1', bg), (0, 40, 'Read', {}, 't1')]); assert 'git push' not in o, o
# hours between two calls of one prompt are a wait, not thinking (the project chat, 2026-12-24)
o, _, _ = line([(0, 1, 'Read', {}, 't1'), (101, 102, 'Read', {}, 't1'), (9102, 9103, 'Read', {}, 't1')]); assert o[h.THINK]['held'] == 100, o
# gaps between turns: never ranked; listed with both first lines unless a person ended them
C = [(0, 1, 'mcp__hearthbot__message_coordinator', {'text': 'Narrow fixes are in.\nMore'}, 't1'), (1, 2, P, {'text': 'x', 'last_message': True}, 't1'), (36000, 36001, 'Read', {}, 't1')]
o, n, g = line(C, wakes=[(36000, '<wake reason="relay">\n<relay from="coordinator"><note>\nPlease start on X.\nWhy</note></relay></wake>')])
assert n == 2 and g[0]['secs'] == 35998 and g[0]['sent'] == 'x' and g[0]['woke'] == 'Please start on X.' and sum(v['held'] for v in o.values()) == 3, (o, g)
_, _, g = line(C, wakes=[(36000, '<wake><message trigger="true" from="human" id="c">go</message></wake>')]); assert not g
assert h.summarize(tp, 'sess')['steps'] is not None
# the list of helpers: each with its job and its own description
with tempfile.TemporaryDirectory() as d2:
    q = os.path.join(d2, 's.jsonl'); J = lambda t, kind, c: json.dumps({'type': kind, 'timestamp': t, 'message': {'content': c}})
    with open(q, 'w') as f: f.write('\n'.join([J('2026-12-24T10:00:00Z', 'assistant', [{'type': 'tool_use', 'id': 'a', 'name': 'Agent', 'input': {'description': 'Check  figures', 'prompt': 'Read gate/brief_pick_check.md'}}]),
        J('2026-12-24T10:04:23Z', 'user', [{'type': 'tool_result', 'tool_use_id': 'a', 'content': 'ok'}])]))
    assert h.summarize(q, 's2')['helpers'] == [['2026-12-24T10:00:00Z', 'agent general-purpose brief_pick_check', 263.0, 'Check figures']]
# a hook or its test in a copy of the repo keeps its name; what has no name is listed with its command, the longest first
assert N('python3 /tmp/tg/hooks/run_tests.py --all') == ['run_tests.py'] and N('python3 /tmp/x.py') == ['scratch script']
with tempfile.TemporaryDirectory() as d2:
    q = os.path.join(d2, 's.jsonl'); L = []
    for i, (n, cmd) in enumerate([(12, 'grep -c x  big.txt'), (40, 'python3 /tmp/x.py'), (9, 'cat a'), (50, 'python3 a.py'), (30, 'python3 a.py && python3 /tmp/x.py')]):
        L += [J(f'2026-12-24T10:0{i}:00Z', 'assistant', [{'type': 'tool_use', 'id': str(i), 'name': 'Bash', 'input': {'description': 'Look', 'command': cmd}}]), J(f'2026-12-24T10:0{i}:{n:02}Z', 'user', [{'type': 'tool_result', 'tool_use_id': str(i), 'content': 'ok'}])]
    with open(q, 'w') as f: f.write('\n'.join(L))
    assert h.summarize(q, 's3')['unnamed'] == [['2026-12-24T10:01:00Z', 'scratch script', 40.0, 'Look: python3 /tmp/x.py'], ['2026-12-24T10:04:00Z', 'a.py + scratch script', 30.0, 'Look: python3 a.py && python3 /tmp/x.py'], ['2026-12-24T10:00:00Z', 'other commands', 12.0, 'Look: grep -c x big.txt']]
print('usage_log tests passed')
