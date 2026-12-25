import testenv  # first: a test never touches the live thread-guard record
import datetime as dt, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_gate as AG, built_by, kilian_log, new_work_check as N, run

D = os.environ['THREAD_GUARD_LOG_DIR']
AG.REPLY_FILES = (os.path.join(D, 'saved.json'),)
json.dump([{'id': 'cmsg_1', 'thread_id': 'cmsg_T', 'at': '2026-12-24T00:14:54Z', 'body': 'his words in that thread'}], open(AG.REPLY_FILES[0], 'w'))
built_by.record = lambda gate, text, folder, log='': open(built_by._mark(text, folder), 'w').write(os.path.realpath(log))   # a scratch copy counts here as the installed one
MT, SM, LIST = 'mcp__hearthbot__message_thread', 'mcp__claude-code-remote__send_message', N.LIST
n = [0]


CUR = ['']


def stamp(k): return (dt.datetime(2026, 12, 24) + dt.timedelta(seconds=k)).strftime('%Y-%m-%dT%H:%M:%S.000Z')


def served():
    """What the server returned of his: each message of the record at hand, written a second before its row."""
    rows = [(json.loads(l), l) for l in open(CUR[0])]
    return {f'm{i}': {'id': f'm{i}', 'at': stamp(d['n'] - 1), 'body': 'x'} for i, (d, l) in enumerate(rows) if 'from=\\"human' in l}


kilian_log.load = served


def record(*rows):
    """A session record with these rows: ('wake', text), ('call', tool, input, result, is_error)."""
    n[0] += 1; p = CUR[0] = os.path.join(D, f's{n[0]}.jsonl'); open(p, 'w').close()
    for r in rows: add(p, *r)
    return p


def add(p, kind, *a):
    n[0] += 2; CUR[0] = p
    if kind == 'wake': rows = [{'type': 'user', 'message': {'content': a[0]}}]
    else:
        tool, inp, res, err = (*a, False)[:4]
        rows = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'u{n[0]}', 'name': tool, 'input': inp}]}},
                {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'u{n[0]}', 'content': res, 'is_error': err}]}}]
    with open(p, 'a') as f: f.write(''.join(json.dumps(dict(r, timestamp=stamp(n[0]), n=n[0])) + '\n' for r in rows))


def prompt(r): return r.split('=== AGENT PROMPT ===\n')[1].split('\n=== END AGENT PROMPT ===')[0]
def read(p, r, verdict, kind='thread-guard:new-work-reader', close='no', **k): add(p, 'call', 'Agent', dict({'subagent_type': kind, 'prompt': prompt(r)}, **k), f'Job: x\n- y: because z\nClose call: {close}\nNew work verdict: {verdict}\ntoolu_x raw' if verdict else 'no idea')
def brief_of(r): return open(prompt(r).split('New work brief: ')[1].split('\n')[0]).read()


SPAWN = ('call', N.LIST, {'text': 'Replies'}, 'Status updated.')   # a thread: it keeps a list
note = {'thread_id': 'cmsg_T', 'text': 'Do for cards what you did for replies.', 'context_message_ids': ['cmsg_9']}

# a note to a thread waits for a reader, then follows its verdict
p = record(('call', 'mcp__hearthbot__start_thread', {'instructions': 'the job it was given'}, '{"thread_id": "cmsg_T"}'))
r = N.check(MT, note, p); assert r and 'nobody has checked' in r and 'start a new thread' in r
b = brief_of(r); assert note['text'] in b and 'cmsg_9' in b and 'the job it was given' in b and 'his words in that thread' in b and b.rstrip().endswith(AG.END)
read(p, r, 'found'); r2 = N.check(MT, note, p); assert r2 and 'found new work' in r2 and 'because z' in r2 and 'toolu_x' not in r2 and 'Start a new thread' in r2
read(p, r, 'none'); assert N.check(MT, note, p) == r2, 'a second reading of the same text does not undo a finding'
r3 = N.check(MT, dict(note, text='Please also do it for cards.'), p); assert r3 and 'EARLIER ITEMS' in brief_of(r3) and 'because z' in brief_of(r3)
read(p, r3, 'none'); assert N.check(MT, dict(note, text='Please also do it for cards.'), p) is None
assert N.check(MT, dict(note, text='Please also do it for cards.', thread_id='cmsg_U'), p), 'a pass counts for that thread only'
assert N.check(MT, dict(note, text='Please also do it for cards.', context_message_ids=['cmsg_8']), p), 'and with what was attached'
assert N.check(MT, dict(note, text='Please also do it for cards.', context_message_ids=[]), p) is None, 'an attachment left out asks for nothing new'
b = brief_of(N.check(MT, dict(note, thread_id='cmsg_U'), p)); assert 'EARLIER ITEMS' not in b and 'list_threads' not in b
r = N.check(SM, {'session_id': 'cse_1', 'message': 'do more'}, p); b = brief_of(r); assert 'cse_1' in b and 'list_threads' in b and 'get_session' in b
assert not N.check(SM, {'session_id': '@parent', 'message': 'do more'}, p) and not N.check(SM, {'session_id': 'cse_1', 'message': N.STOP}, p)

# goes at once: a stop, the coordinator, replies and cards, a new thread
assert N.check(MT, {'thread_id': 'cmsg_T', 'text': N.STOP + '\n'}, p) is None
assert N.check(MT, {'thread_id': 'cmsg_T', 'text': 'STOP NOW: Kilian did not approve this. Commit nothing further.'}, p) is None, 'a stop with its reason never waits'
assert N.check(MT, {'thread_id': 'cmsg_T', 'text': 'Stop that and build X.'}, p)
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

def do(p, k, desc='step'): [add(p, 'call', 'Bash', {'command': 'x', 'description': f'{desc} {i}'}, 'ok') for i in range(k)]
B, G = {'command': 'ls', 'description': 'List files'}, {'command': "cd x && git commit -qm 'y'", 'description': 'Save it'}

# a thread's checklist
L1 = 'Replies\n\n✓ Find the cause\n✱ Fix replies. Building it now\n○ Merge it: needs the tests'
L2 = L1.replace('Building it now', 'Its tests pass').replace('needs the tests', 'tests are running').replace('✓ Find the cause', '✓ Found the cause and one more')
L3 = L2 + '\n○ Never leave a card stuck either: write the plan'
p = record(); assert N.check(LIST, {'text': L1}, p) is None, 'the first list is the thread\'s own ask'
add(p, 'call', LIST, {'text': L1}, 'Status updated.'); assert N.check(LIST, {'text': L2}, p) is None, 'news after a name, and a ticked step'
r = N.check(LIST, {'text': L3}, p); assert r and 'Never leave a card stuck' in r and 'Fix replies' not in r.split('AGENT PROMPT')[0]
b = brief_of(r); assert 'no thread_id' in b and L2.split('\n')[3] in b
read(p, r, 'found'); r = N.check(LIST, {'text': L3}, p); assert 'Take these steps off' in r and 'message_coordinator' in r
assert N.check(LIST, {'text': L2}, p) is None, 'without the step it goes at once'
add(p, 'call', LIST, {'text': L3}, 'refused by new_work_check.py', True); assert N.check(LIST, {'text': L3}, p), 'a refused list was not sent'
r = N.check(LIST, {'text': L2 + '\n○ Write the test for replies'}, p); read(p, r, 'none'); assert N.check(LIST, {'text': L2 + '\n○ Write the test for replies'}, p) is None
do(p, N.WINDOW); b = brief_of(N.check('Bash', B, p)); assert 'LET THROUGH ===\n- Write the test for replies' in b and 'are settled' not in b and 'belongs here. ' in b and '- Never leave a card' not in b.split('LET THROUGH')[1].split('===')[1]
assert N.check(LIST, {'text': 'Replies\n\n✓ Done'}, record()) is None

# what counts as an added step
def adds(old, new): return len(N.added([old], new))
A = '✱ Run the tests (3 of 5)\n○ Merge it'
assert not adds(A, '✱ Run the tests (4 of 5)\n○ Merge it: now') and not adds(A, '✓ All tests ran\n○ Merge it'), 'a count, news, a ticked step'
assert adds(A, '✱ Run the tests\n○ Search page') == 1 and adds(A, '✱ Test and merge') == 1, 'a swapped step, and new words, are read'
assert adds(A, '✓ All tests ran\n○ Merge it\n○ Search page') == 1 and adds(A, '✱ Run the tests\n○ Search page\n○ Card page') == 2

# a finding stands until he writes again; then the item needs a new reading, and passes on it
p = record(); r = N.check(MT, note, p); read(p, r, 'found'); assert 'found new work' in N.check(MT, note, p)
add(p, 'wake', '<message from="human" id="cmsg_5">have that thread do the cards too</message>'); r = N.check(MT, note, p); assert 'AGENT PROMPT' in r
assert 'EARLIER ITEMS' in brief_of(r); read(p, r, 'none'); assert N.check(MT, note, p) is None
read(p, r, 'found'); assert N.check(MT, note, p) is None, 'a clear reading decides; a later one changes nothing'

p = record(); r = N.check(MT, note, p); read(p, r, 'found'); add(p, 'wake', '<message from="human" id="cmsg_5">that thread does it</message>'); read(p, r, 'none')
add(p, 'wake', '<message from="human" id="cmsg_6">status?</message>'); assert N.check(MT, note, p) is None, 'a pass with his words stands when he writes again'

# a close call that found something takes a second reading; one that let the item through does not
for votes, goes in (('n', True), ('ff', False), ('fn', True)):
    p = record(); r = N.check(MT, note, p)
    for i, v in enumerate(votes):
        assert 'AGENT PROMPT' in N.check(MT, note, p) and ('close call' in N.check(MT, note, p)) == (i > 0)
        read(p, r, {'n': 'none', 'f': 'found'}[v], close='yes')
    x = N.check(MT, note, p); assert x is None if goes else 'found new work' in x, votes
    assert goes or 'EARLIER ITEMS' not in brief_of(r)

# what a thread did, listed or not
p = record(SPAWN, ('call', LIST, {'text': L1}, 'Status updated.')); do(p, N.WINDOW - 1)
r = N.check('Bash', B, p); assert isinstance(r, N.Early) and 'not a refusal' in r and N.check('Bash', B, p) is None, 'offered once, as a note'
q = record(SPAWN); do(q, N.EARLY - 1); assert N.check('Bash', B, q) is None; do(q, 1); r = N.check('Bash', B, q); assert isinstance(r, N.Early); do(q, 5); read(q, r, 'none')
do(q, N.EARLY - 6); assert N.check('Bash', B, q) is None, 'the reading took the acts before it off the count, not those beside it'
do(q, 1); r = N.check('Bash', B, q); assert isinstance(r, N.Early); do(q, N.WINDOW - N.EARLY); r = N.check('Bash', B, q); assert r and not isinstance(r, N.Early) and 'are unread' in r
q = record(SPAWN); do(q, N.EARLY); r = N.check('Bash', B, q); read(q, r, 'found'); assert 'its work is held' in N.check('Bash', B, q), 'an early finding holds as any other'
q = record(SPAWN); do(q, N.EARLY); assert not isinstance(N.check('Bash', G, q), N.Early), 'a commit is refused until it is read'
assert N.check('Bash', G, p), 'a commit is read whatever the number'
do(p, 1, 'Fix the search page'); r = N.check('Bash', B, p); b = brief_of(r); assert 'Fix the search page 0' in b and L1 in b and 'List files' in b
assert N.check('Write', {'file_path': '/x'}, p) and N.check('mcp__Claude_Docs__update', {}, p)
for t in ('Read', 'mcp__hearthbot__post_message', 'mcp__hearthbot__message_coordinator', 'mcp__memory__memory_write', 'mcp__claude-code-remote__send_later'): assert N.check(t, {'text': 'x'}, p) is None, t
assert N.check('Agent', {'prompt': prompt(r)}, p) is None and N.check('Agent', {'prompt': 'Audit key: 1'}, p) is None and N.check('Agent', {'prompt': 'dig'}, p)
assert N.check('Bash', {'command': "python3 /p/hooks/session_log.py wake <<'W'\na; git commit\nW"}, p) is None and N.check('Bash', {'command': 'python3 /p/hooks/x.py; make'}, p)
assert N.check('Bash', B, p[:-6] + '/subagents/agent-1.jsonl') is None, 'a helper cannot call a reader'
assert 'a helper does not commit' in N.check('Bash', G, p[:-6] + '/subagents/agent-1.jsonl') and N.check('Bash', G, record()[:-6] + '/subagents/agent-1.jsonl') is None
do(p, 2, 'late'); read(p, r, 'none'); assert N.check('Bash', B, p) is None and N.check('Bash', G, p) is None, 'a commit of work just read'
add(p, 'wake', '<message from="human" id="cmsg_7">also do the footer</message>'); add(p, 'call', 'mcp__hearthbot__post_message', {'text': 'x'}, 'ok'); r = N.check('Bash', G, p); b = brief_of(r); assert 'late 0' in b and 'Fix the search page' not in b, 'acts done beside the reading are in the next one'
read(p, r, 'found'); x = N.check('Bash', B, p); assert 'because z' in x and 'message_coordinator' in x and 'AGENT PROMPT' not in x and N.check('Read', {}, p) is None
q = open(p).read(); add(p, 'call', 'mcp__hearthbot__message_coordinator', {'text': 'take it'}, 'refused', True); assert N.check('Bash', B, p)
add(p, 'call', 'mcp__hearthbot__message_coordinator', {'text': 'take it'}, 'delivered'); assert N.check('Bash', B, p) is None
r = N.check('Bash', G, p); b = brief_of(r); assert 'EARLIER ITEMS' in b and 'was handed over since' in b and 'git commit' in b, 'the commit after a handover is read, with nothing done between'
h = open(p).read(); add(p, 'wake', '<message from="human" id="cmsg_8">status?</message>'); add(p, 'call', 'mcp__hearthbot__post_message', {'text': 'x'}, 'ok')
assert N.check('Bash', B, p) is None and 'was handed over since' in brief_of(N.check('Bash', G, p)) and 'late 0' not in brief_of(N.check('Bash', G, p)), 'what was handed over stays settled when he writes'
open(p, 'w').write(h); do(p, N.WINDOW); r = N.check('Bash', B, p); read(p, r, 'none'); assert N.check('Bash', B, p) is None and N.check('Bash', G, p), 'a reading of other acts does not stand for the commit'
open(p, 'w').write(h); r = N.check('Bash', G, p); read(p, r, 'none'); assert N.check('Bash', G, p) is None
open(p, 'w').write(q); add(p, 'wake', '<message from="human" id="cmsg_6">why are you doing this</message>'); assert N.check('Bash', B, p) is None and N.check('Bash', G, p), 'a commit answers nobody'
add(p, 'call', 'mcp__hearthbot__post_message', {'text': 'because'}, 'ok'); r = N.check('Bash', G, p); b = brief_of(r); assert 'late 0' in b and 'EARLIER ITEMS' in b, 'what was found is read again with his words'
h = open(p).read(); read(p, r, 'found'); assert 'its work is held' in N.check('Bash', B, p)
open(p, 'w').write(h); read(p, r, 'none'); assert N.check('Bash', G, p) is None
add(p, 'wake', '<message from="human" id="cmsg_9">status?</message>'); add(p, 'call', 'mcp__hearthbot__post_message', {'text': 'x'}, 'ok'); assert N.check('Bash', G, p) is None, 'what he allowed stays allowed when he writes again'
p = record(SPAWN, ('wake', '<relay from="coordinator"><cited author="user">fix it</cited></relay>')); do(p, 40); assert N.check('Bash', B, p), 'a handed-on message defers nothing'
r = N.check('Bash', B, p)
for i in range(N.REFUSED): assert N.check('Bash', B, p); add(p, 'call', 'Agent', {'subagent_type': 'thread-guard:new-work-reader', 'prompt': prompt(r)}, 'PreToolUse:Agent hook error: refused', True)
assert N.check('Bash', B, p) is None, 'other checks that refuse every reader lock no tools'
p = record(SPAWN); os.makedirs(p[:-6] + '/subagents')
def dig(a, z):
    with open(p[:-6] + '/subagents/agent-cd34.jsonl', 'a') as f: f.write(''.join(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'x', 'description': f'Dig {i}'}}]}}) + '\n' for i in range(a, z)))
dig(0, 40); add(p, 'call', 'Agent', {'prompt': 'dig', 'description': 'Dig'}, 'Async agent launched\nagentId: cd34'); r = N.check('Bash', B, p); assert 'its helper ran: Dig 39' in brief_of(r); read(p, r, 'none'); assert N.check('Bash', G, p) is None
dig(40, 42); assert N.check('Bash', B, p) is None and N.check('Bash', G, p) is None; dig(42, 40 + N.WINDOW); b = brief_of(N.check('Bash', G, p)); assert 'Dig 41' in b and 'Dig 39' not in b, 'what it does after a reading is in the next one'
p = record(); do(p, 40); assert N.check('Bash', G, p) is None, 'the project chat has no thread\'s job: it keeps no list'
assert N.act_line('Bash', {'command': 'sed -i s/a/b/ /mnt/project-files/valuation/x.py y.json'}).endswith('[files: valuation/x.py, y.json]')
for c, y in (('git -C /x commit -m a', 1), ('/p/vgit.sh commit -m a', 1), ('python3 /p/safe_commit.py a', 1), ('git log | grep commit', 0), ("echo 'git commit'", 0), ("cat > x <<'E'\ngit commit\nE\nls", 0)):
    assert N.commits('Bash', {'command': c}) == bool(y), c

# it refuses for real: not among the checks whose refusals are notes, and wired to exactly these tools
assert 'new_work_check.py' not in run.ADVISORY
hooks = json.load(open(os.path.join(N.AG.HERE, 'checks.json')))['hooks']['PreToolUse']
m, = [h['matcher'] for h in hooks if any('new_work_check.py' in x['command'] for x in h['hooks'])]
import re
assert all(re.fullmatch(m, x) for x in (MT, SM, LIST, *N.ACTS, 'mcp__Claude_Docs__update')) and not re.fullmatch(m, 'Read')
ag = open(os.path.join(N.AG.HERE, '..', 'agents', 'new-work-reader.md')).read()
assert 'model: sonnet' in ag and 'read_thread' in ag and not any(w in ag.split('---')[1] for w in ('Bash', 'Write', 'Edit', 'post_message'))
# one passed reading covers the later commits of the same work (2026-12-25: 41 readings for commits in one thread)
p = record(SPAWN); do(p, 2, 'First'); r = N.check('Bash', G, p); do(p, 1, 'Beside'); read(p, r, 'none'); assert N.check('Bash', G, p) is None
add(p, 'call', 'Bash', G, 'ok'); do(p, 5, 'Later'); assert N.check('Bash', G, p) is None
h = open(p).read(); add(p, 'wake', '<message from="human" id="cmsg_9">also do the footer</message>'); add(p, 'call', 'mcp__hearthbot__post_message', {'text': 'x'}, 'ok')
b = brief_of(N.check('Bash', G, p)); assert 'Beside 0' in b and 'Later 4' in b and 'First' not in b, 'what he asked for since is read before it is saved'
open(p, 'w').write(h); do(p, N.WINDOW - 8, 'More'); assert N.check('Bash', G, p) is None; do(p, 1); r = N.check('Bash', G, p); assert 'More 0' in brief_of(r), 'and so is work nobody has read for WINDOW acts'
read(p, r, 'found'); assert 'its work is held' in N.check('Bash', G, p)
p = record(SPAWN); do(p, 1); r = N.check('Bash', G, p); do(p, 1); read(p, r, 'found'); assert 'its work is held' in N.check('Bash', G, p)

# only a command that commits is one (2026-12-25: 36 of 209 refused commits were commands that only read the save script)
for c, y in (('cd /p && timeout 9 python3 valuation/safe_commit.py -m "$(cat /m)" a', 1), ('sh valuation/vgit.sh commit -F /m -- a', 1), ("bash -c 'git commit -m a'", 1), ('if true; then git commit -qm x; fi', 1),
             ("git add -A && git commit -q -F - <<'E' && git push\nmsg\nE", 1), ('python3 -c "import subprocess; subprocess.run([\'git\', \'commit\', \'-m\', \'x\'])"', 1),
             ('sed -n 1,30p valuation/safe_commit.py | cut -c1-200', 0), ('grep -n argv valuation/safe_commit.py', 0), ('wc -l valuation/safe_commit.py; ls', 0),
             ('python3 valuation/safe_commit.py --help | head', 0), ('python3 valuation/safe_commit.py --dry-run -m x a', 0)):
    assert N.commits('Bash', {'command': c}) == bool(y), c

# an edited message, and a list whose steps were read before, are not read again
two = dict(note, text='Your pull request merged. Take version 0.3.9 next.')
p = record(SPAWN); r = N.check(MT, two, p); assert N.check(MT, dict(two, text='Take version 0.3.9 next.'), p); read(p, r, 'none')
assert N.check(MT, dict(two, text='Take version 0.3.9 next.'), p) is None and N.check(MT, dict(two, text=two['text'] + ' Then do the cards.'), p) and N.check(MT, dict(two, thread_id='cmsg_U'), p)
add(p, 'call', LIST, {'text': L1}, 'ok'); r = N.check(LIST, {'text': L3 + '\n○ Write its test'}, p); read(p, r, 'none')
assert N.check(LIST, {'text': L3}, p) is None, 'a step that passed on a list another check then refused'
r = N.check(LIST, {'text': L3 + '\n○ Redo the search page'}, p); assert r and '"Redo the search page"' in r and '"Never leave' not in r
print('ok')
