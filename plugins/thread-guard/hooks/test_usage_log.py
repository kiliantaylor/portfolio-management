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
print('usage_log tests passed')
