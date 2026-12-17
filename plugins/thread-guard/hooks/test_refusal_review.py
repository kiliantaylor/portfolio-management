"""Tests for refusal_review.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_refusal_review.py"""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
shared = tempfile.mkdtemp(); logs = tempfile.mkdtemp()
os.environ['THREAD_GUARD_SHARED'] = shared
os.environ['THREAD_GUARD_LOG_DIR'] = logs
import refusal_review as R
import replay_verdicts as RV

POST = 'mcp__hearthbot__post_message'
day = os.path.join(shared, 'refusals', '2026-12-17'); os.makedirs(day)
n = [0]


def refusal(f, at, tool, inp, why):
    n[0] += 1; uid = f'tg_{n[0]}'
    f.write(json.dumps({'type': 'assistant', 'timestamp': at, 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': tool, 'input': inp}]}}) + '\n')
    f.write(json.dumps({'type': 'user', 'timestamp': at, 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid, 'content': why, 'is_error': True}]}}) + '\n')


with open(os.path.join(day, 's1.jsonl'), 'w') as f:
    # refused at the time, passes the current wording check: already fixed, no verdict needed
    refusal(f, '2026-12-17T16:38:00Z', POST, {'text': 'The project memory index is down from about 6.5 KB to 1.7 KB.'},
            'refused by wording_check.py: REFUSED - ai-name: found KB')
    # still refused by the current wording check: an item, keyed as the merge gate keys it
    refusal(f, '2026-12-17T17:31:00Z', POST, {'text': 'The old checks went live at 7:58 AM UTC.'},
            'refused by wording_check.py: REFUSED - times-et: found 7:58 AM UTC')
    # a check the replay does not re-run: an item on the refusing module
    refusal(f, '2026-12-17T16:24:00Z', 'Bash', {'command': 'grep -r foo /mnt/project-files'},
            'refused by answer_first.py: WHOLE-MOUNT SEARCH REFUSED')
    # before the window: left out
    refusal(f, '2026-12-17T01:00:00Z', 'Bash', {'command': 'grep -r bar /mnt/project-files'},
            'refused by answer_first.py: WHOLE-MOUNT SEARCH REFUSED')
with open(os.path.join(day, 'test-x.jsonl'), 'w') as f:   # a test's own record is not traffic
    refusal(f, '2026-12-17T16:24:00Z', 'Bash', {'command': 'x'}, 'refused by memory_size_check.py: over the cap')

since = '2026-12-17T12:00:00Z'
found = R.items(since)
checks = sorted(c for _, c, _ in found)
assert checks == ['answer_first', 'wording'], found
k_wording = [k for k, c, _ in found if c == 'wording'][0]
k_af = [k for k, c, _ in found if c == 'answer_first'][0]
assert k_wording == RV.item_key('wording', POST, {'text': 'The old checks went live at 7:58 AM UTC.'}, RV.check_version('wording', HERE))
assert k_af == RV.item_key('answer_first', 'Bash', {'command': 'grep -r foo /mnt/project-files'}, RV.check_version('answer_first', HERE))
assert RV.check_version('answer_first', HERE) != RV.check_version('figure_check', HERE)

run = lambda *a: json.loads(subprocess.run([sys.executable, os.path.join(HERE, 'refusal_review.py'), *a], capture_output=True,
                                           text=True, env=dict(os.environ), timeout=300).stdout)
b = run('batch', '--since', since)
assert b['items'] == 2 and b['batch'], b
batch = json.load(open(b['path']))
assert {i['key'] for i in batch['items']} == {k_wording, k_af}

# a reviewer Agent in this container's session record judges the batch; record takes its verdicts into the ledger
sess = os.path.join(logs, 'sess.jsonl')
with open(sess, 'w') as f:
    f.write(json.dumps({'message': {'content': [{'type': 'tool_use', 'id': 'a1', 'name': 'Agent',
                                                 'input': {'prompt': f'Replay review key: {b["batch"]}'}}]}}) + '\n')
    f.write(json.dumps({'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'a1', 'content': 'done agentId: abc123'}]}}) + '\n')
os.makedirs(os.path.join(logs, 'sess', 'subagents'))
with open(os.path.join(logs, 'sess', 'subagents', 'agent-abc123.jsonl'), 'w') as f:
    f.write(json.dumps({'message': {'content': [{'type': 'tool_use', 'name': 'Write', 'input': {
        'content': f'{k_wording}: rightful - UTC time\n{k_af}: wrongful - a narrow folder'}}]}}) + '\n')
r = run('record')
assert r['recorded'] == 2 and r['wrongful'] == [k_af], r
assert run('batch', '--since', since)['batch'] is None   # everything judged
o = run('open', '--since', since)['open']
assert [x['key'] for x in o] == [k_af] and o[0]['check'] == 'answer_first', o
run('handed', k_af)
assert run('open', '--since', since)['open'] == []   # handed to a fix thread once
# 12-17: a handed attempt whose check code later changes is re-run on its hook, and drops out only if it passes now
assert json.load(open(R._handed_bases_path())) == [R.base('answer_first', 'Bash', {'command': 'grep -r foo /mnt/project-files'})]
calls = []
real = R.passes_now
R.passes_now = lambda mod, tool, inp: calls.append(mod) or True
assert [c for _, c, _ in R.items(since)] == ['wording'], R.items(since)   # the fixed one drops out, the new one stays
assert calls == ['answer_first'], calls
R.passes_now = lambda mod, tool, inp: False
assert sorted(c for _, c, _ in R.items(since)) == ['answer_first', 'wording']   # still refused now: still an item
R.passes_now = real
assert real('answer_first', 'Bash', {'command': 'grep -r foo /mnt/project-files'}) is False   # the real hook still refuses it
assert real('answer_first', 'Bash', {'command': 'ls /tmp'}) is True
assert real('no_such_module', 'Bash', {'command': 'ls'}) is False
print('OK refusal_review')
