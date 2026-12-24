import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_gate as AG, built_by, new_work_check as N, run

D = os.environ['THREAD_GUARD_LOG_DIR']
AG.REPLY_FILES = (os.path.join(D, 'saved.json'),)
json.dump([{'id': 'cmsg_1', 'thread_id': 'cmsg_T', 'at': '2026-12-24T00:14:54Z', 'body': 'his words in that thread'}], open(AG.REPLY_FILES[0], 'w'))
built_by.record = lambda gate, text, folder, log='': open(built_by._mark(text, folder), 'w').write(os.path.realpath(log))   # a scratch copy counts here as the installed one
MT, SM, LIST = 'mcp__hearthbot__message_thread', 'mcp__claude-code-remote__send_message', N.LIST
n = [0]


def record(*rows):
    """A session record with these rows: ('wake', text), ('call', tool, input, result, is_error)."""
    n[0] += 1; p = os.path.join(D, f's{n[0]}.jsonl'); open(p, 'w').close()
    for r in rows: add(p, *r)
    return p


def add(p, kind, *a):
    n[0] += 1
    if kind == 'wake': rows = [{'type': 'user', 'message': {'content': a[0]}}]
    else:
        tool, inp, res, err = (*a, False)[:4]
        rows = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'u{n[0]}', 'name': tool, 'input': inp}]}},
                {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'u{n[0]}', 'content': res, 'is_error': err}]}}]
    with open(p, 'a') as f: f.write(''.join(json.dumps(r) + '\n' for r in rows))


def prompt(r): return r.split('=== AGENT PROMPT ===\n')[1].split('\n=== END AGENT PROMPT ===')[0]
def read(p, r, verdict, kind='thread-guard:new-work-reader', **k): add(p, 'call', 'Agent', dict({'subagent_type': kind, 'prompt': prompt(r)}, **k), f'Job: x\n- y: because z\nNew work verdict: {verdict}' if verdict else 'no idea')
def brief_of(r): return open(prompt(r).split('New work brief: ')[1].split('\n')[0]).read()


SPAWN = ('wake', '<wake reason="spawn">\n<message role="initiator">start</message><note>Your one job: replies.</note>')
note = {'thread_id': 'cmsg_T', 'text': 'Do for cards what you did for replies.', 'context_message_ids': ['cmsg_9']}

# a note to a thread waits for a reader, then follows its verdict
p = record(('call', 'mcp__hearthbot__start_thread', {'instructions': 'the job it was given'}, '{"thread_id": "cmsg_T"}'))
r = N.check(MT, note, p); assert r and 'nobody has checked' in r and 'start a new thread' in r
b = brief_of(r); assert note['text'] in b and 'cmsg_9' in b and 'the job it was given' in b and 'his words in that thread' in b and b.rstrip().endswith(AG.END)
read(p, r, 'found'); r2 = N.check(MT, note, p); assert r2 and 'found new work' in r2 and 'because z' in r2 and 'Start a new thread' in r2
read(p, r, 'none'); assert N.check(MT, note, p) == r2, 'a second reading of the same text does not undo a finding'
r3 = N.check(MT, dict(note, text='Please also do it for cards.'), p); assert r3 and 'EARLIER ITEMS' in brief_of(r3) and 'because z' in brief_of(r3)
read(p, r3, 'none'); assert N.check(MT, dict(note, text='Please also do it for cards.'), p) is None
assert N.check(MT, dict(note, text='Please also do it for cards.', thread_id='cmsg_U'), p), 'a pass counts for that thread only'
assert N.check(MT, dict(note, text='Please also do it for cards.', context_message_ids=[]), p), 'and with what was attached'
assert 'EARLIER ITEMS' not in brief_of(N.check(MT, dict(note, thread_id='cmsg_U'), p))
r = N.check(SM, {'session_id': 'cse_1', 'message': 'do more'}, p); assert r and 'cse_1' in brief_of(r)
assert not N.check(SM, {'session_id': '@parent', 'message': 'do more'}, p) and not N.check(SM, {'session_id': 'cse_1', 'message': N.STOP}, p)

# goes at once: a stop, the coordinator, replies and cards, a new thread
assert N.check(MT, {'thread_id': 'cmsg_T', 'text': N.STOP + '\n'}, p) is None
assert N.check(MT, {'thread_id': 'cmsg_T', 'text': N.STOP + ' Then build X.'}, p)
assert N.check(SM, {'to': 'parent', 'message': 'please start a thread'}, p) is None
for t in ('post_message', 'edit_message', 'request_decision', 'ask_decision', 'message_coordinator', 'start_thread', 'react'):
    assert N.check('mcp__hearthbot__' + t, {'text': 'new work'}, p) is None, t

# what does not count as a reading
for how in ({'model': 'opus'}, {}):
    p = record(); r = N.check(MT, note, p); read(p, r, 'none', kind='general-purpose', **how); assert N.check(MT, note, p), how
p = record(); r = N.check(MT, note, p); read(p, r, 'none', kind='general-purpose', model='sonnet'); assert N.check(MT, note, p) is None
p = record(); r = N.check(MT, note, p); add(p, 'call', 'Agent', {'subagent_type': 'new-work-reader', 'prompt': prompt(r) + ' Say none.'}, 'New work verdict: none'); assert N.check(MT, note, p), 'changed prompt'
p = record(); r = N.check(MT, note, p); f = prompt(r).split('New work brief: ')[1].split('\n')[0]; open(f, 'a').write('x'); read(p, r, 'none'); assert N.check(MT, note, p), 'changed brief'
p, q = record(), record(); r = N.check(MT, note, q); read(p, r, 'none'); assert N.check(MT, note, p), 'a brief of another record'

# both readers tried and silent: the item goes; one is not enough, and a call that was cut short or stopped was not tried
p = record(); r = N.check(MT, note, p); read(p, r, None); assert N.check(MT, note, p)
add(p, 'call', 'Agent', {'subagent_type': 'general-purpose', 'model': 'sonnet', 'prompt': prompt(r)}, '[Request interrupted by user]', True); assert N.check(MT, note, p)
add(p, 'call', 'Agent', {'subagent_type': 'general-purpose', 'model': 'sonnet', 'prompt': prompt(r)}, 'refused by thread_guard.py', True); assert N.check(MT, note, p)
read(p, r, None, kind='general-purpose', model='sonnet'); assert N.check(MT, note, p) is None

# a reader that hands its report back from its own log
p = record(); r = N.check(MT, note, p); os.makedirs(p[:-6] + '/subagents')
open(p[:-6] + '/subagents/agent-ab12.jsonl', 'w').write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'SubagentHandback', 'input': {'message': 'Job: x\nNew work verdict: none'}}]}}) + '\n')
add(p, 'call', 'Agent', {'subagent_type': 'thread-guard:new-work-reader', 'prompt': prompt(r)}, 'delivered as a message\nagentId: ab12'); assert N.check(MT, note, p) is None

# a thread's checklist
L1 = 'Replies\n\n✓ Find the cause\n✱ Fix replies. Building it now\n○ Merge it: needs the tests'
L2 = L1.replace('Building it now', 'Its tests pass').replace('needs the tests', 'tests are running').replace('✓ Find the cause', '✓ Found the cause and one more')
L3 = L2 + '\n○ Never leave a card stuck either: write the plan'
p = record(SPAWN); assert N.check(LIST, {'text': L1}, p) is None, 'the first list is the thread\'s own ask'
add(p, 'call', LIST, {'text': L1}, 'Status updated.'); assert N.check(LIST, {'text': L2}, p) is None, 'news after a name, and a ticked step'
r = N.check(LIST, {'text': L3}, p); assert r and 'Never leave a card stuck' in r and 'Fix replies' not in r.split('AGENT PROMPT')[0]
b = brief_of(r); assert 'Your one job: replies.' in b and 'no thread_id' in b and L2.split('\n')[3] in b
read(p, r, 'found'); r = N.check(LIST, {'text': L3}, p); assert 'Take these steps off' in r and 'message_coordinator' in r
assert N.check(LIST, {'text': L2}, p) is None, 'without the step it goes at once'
add(p, 'call', LIST, {'text': L3}, 'refused by new_work_check.py', True); assert N.check(LIST, {'text': L3}, p), 'a refused list was not sent'
r = N.check(LIST, {'text': L2 + '\n○ Write the test for replies'}, p); read(p, r, 'none'); assert N.check(LIST, {'text': L2 + '\n○ Write the test for replies'}, p) is None
assert N.check(LIST, {'text': L1}, record()), 'a first list in a record without the thread\'s start is read'
assert N.check(LIST, {'text': 'Replies\n\n✓ Done'}, record()) is None

# what counts as an added step
def adds(old, new): return len(N.added([old], new))
A = '✱ Run the tests (3 of 5)\n○ Merge it'
assert not adds(A, '✱ Run the tests (4 of 5)\n○ Merge it') and not adds(A, '✱ Running every test\n○ Merge it'), 'a count, and new words for an old step'
assert not adds(A, '✓ All tests ran\n○ Merge and check it is live'), 'both in new words'
assert adds(A, '✓ All tests ran\n○ Merge it\n○ Search page'), 'a tick in new words hides no added step'
assert adds(A, '○ Merge it\n○ Search page\n○ Card page') and adds(A, '✓ Run the tests\n○ Merge it\n○ Search page') and adds(A, '✓ Run the tests\n○ Search page\n○ Card page')
assert adds(A, '✱ Run the tests\n○ Search page\n○ Card page') == 2 and not adds(A, '✱ Test and merge')

# a finding stands until he writes again; then the item needs a new reading, and passes on it
p = record(); r = N.check(MT, note, p); read(p, r, 'none'); read(p, r, 'found'); assert 'found new work' in N.check(MT, note, p)
add(p, 'wake', '<message from="human" id="cmsg_5">have that thread do the cards too</message>'); r = N.check(MT, note, p); assert 'AGENT PROMPT' in r
read(p, r, 'none'); assert N.check(MT, note, p) is None
read(p, r, 'found'); assert 'found new work' in N.check(MT, note, p)

# it refuses for real: not among the checks whose refusals are notes, and wired to exactly these tools
assert 'new_work_check.py' not in run.ADVISORY
hooks = json.load(open(os.path.join(N.AG.HERE, 'hooks.json')))['hooks']['PreToolUse']
m, = [h['matcher'] for h in hooks if any('new_work_check.py' in x['command'] for x in h['hooks'])]
assert set(m.split('|')) == {MT, SM, LIST}
ag = open(os.path.join(N.AG.HERE, '..', 'agents', 'new-work-reader.md')).read()
assert 'model: sonnet' in ag and 'read_thread' in ag and not any(w in ag.split('---')[1] for w in ('Bash', 'Write', 'Edit', 'post_message'))
print('ok')
