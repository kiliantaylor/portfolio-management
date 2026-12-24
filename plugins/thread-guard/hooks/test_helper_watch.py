#!/usr/bin/env python3
"""Tests for helper_watch.py: a thread waiting on a helper still answers Kilian (RULES 57). Replays Broadcom's wait of
2026-12-23 on its real times. python3 plugins/thread-guard/hooks/test_helper_watch.py"""
import testenv  # first: a test never touches the live thread-guard record
import datetime as dt, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helper_watch as H, session_log as SL, thread_guard as TG

BASH, POST, READ, CK = 'Bash', 'mcp__hearthbot__post_message', H.THREAD, H.CHECKLIST
T = lambda s: dt.datetime.fromisoformat(f'2026-12-23T{s}+00:00').timestamp()
iso = lambda t: SL._iso(dt.datetime.fromtimestamp(t, dt.timezone.utc))
n = 0


def rows(ev, t, name, inp=None, error=False, agent=None, uid=[0]):
    uid[0] += 1
    e = dict(ev, agent_id=agent) if agent else {k: v for k, v in ev.items() if k != 'agent_id'}
    SL._append(SL.log_path(e), [
        {'type': 'assistant', 'timestamp': iso(t), 'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'id': f'u{uid[0]}', 'name': name, 'input': inp or {}}]}},
        {'type': 'user', 'timestamp': iso(t), 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': f'u{uid[0]}', 'content': 'x', 'is_error': error}]}}])


def session(start='16:20:00', wake=True, posted='16:22:14'):
    """A thread he wrote to, that answered, and then started a helper."""
    global n
    n += 1
    ev = {'session_id': f's{n}'}
    if wake:
        SL._append(SL.main_log(ev), [{'type': 'user', 'timestamp': iso(T(start)), 'message': {'role': 'user', 'content':
            '<wake reason="mention"><message trigger="true" from="human" trust="principal" id="cmsg_ok">go</message></wake>'}}])
        if posted: rows(ev, T(posted), CK, {'text': 'Finish the draft\n\n✱ Fix what the checkers found'}); rows(ev, T(posted), POST, {'text': 'Started.'})
    return ev


def h(ev, t, tool=BASH, inp=None, kind='PreToolUse', resp=None, agent='a1', type_='general-purpose'):
    """One hook call of a helper: None, ('note', text) or ('deny', text)."""
    e = dict(ev, agent_id=agent, agent_type=type_, tool_name=tool, tool_input=inp or ({'timeout': 10000} if tool == BASH else {}), hook_event_name=kind)
    if resp is not None: e['tool_response'] = resp
    r = None if H.exempt(e) else H.helper(e, T(t) if isinstance(t, str) else t)
    if not r: return None
    r = r['hookSpecificOutput']
    return ('deny', r['permissionDecisionReason']) if r.get('permissionDecision') == 'deny' else ('note', r['additionalContext'])


def msg(i, at, body, author='user', **k): return dict({'id': i, 'created_at': f'2026-12-23T{at}Z', 'author': author, 'body': body}, **k)
def page(*ms): return 'Untrusted content follows.\n<x>\n    ' + json.dumps({'thread_id': 'cmsg_T', 'messages': list(ms), 'has_more': True}) + '\n</x>'
def look(ev, t, *ms, agent='a1', limit=1):
    """A look at the newest `limit` rows of ms (newest first)."""
    r = h(ev, t, READ, {'limit': limit}, agent=agent)
    if r: return r
    return h(ev, t, READ, {'limit': limit}, 'PostToolUse', page(*ms[:limit]), agent=agent)
STATUS = msg('cmsg_s', '16:22:14', '{"kind":"status","text":"Finish the draft"}', 'agent')
OLD = msg('cmsg_p', '16:22:15', 'Started.', 'agent')
FIRST = msg('cmsg_1', '16:26:13', 'why did it take you 30 minutes to realize the round hadn’t started this is unacceptable')
SECOND = msg('cmsg_2', '16:46:33', 'it has now taken you at least a further 20 minutes to answer me')

# 1. Broadcom's wait: the helper starts at 16:24:00, he writes at 16:26:13
ev = session()
assert h(ev, '16:24:00') is None
assert h(ev, '16:24:05', kind='PostToolUse') is None and h(ev, '16:24:12') is None
r = h(ev, '16:24:15', kind='PostToolUse'); assert r[0] == 'note' and 'LOOK FOR KILIAN' in r[1] and 'limit 1 ' in r[1]   # 15 seconds on
assert h(ev, '16:24:17', 'Read') is None and look(ev, '16:24:17', OLD, STATUS) is None                 # started before the look beside it
for t in ('16:24:20', '16:24:25', '16:24:31'): assert h(ev, t, 'Read') is None and h(ev, t, kind='PostToolUse') is None   # none due for 15 seconds
assert h(ev, '16:24:33', 'Read') is None and h(ev, '16:24:33', kind='PostToolUse')[0] == 'note'
assert h(ev, '16:24:35', 'Read')[0] == 'deny'                                                          # the next step without one is refused
assert look(ev, '16:26:00', OLD, STATUS) is None and h(ev, '16:26:00', 'Read') is None
r = look(ev, '16:26:15', FIRST, OLD, STATUS)                                                           # 2 seconds after he wrote
assert r[0] == 'note' and 'KILIAN IS WAITING' in r[1] and 'why did it take you 30 minutes' in r[1] and 'hand back NOW' in r[1] and 'NO verdict' in r[1], r
for t in ('16:26:15', '16:26:15', '16:26:16', '16:26:40', '16:26:50', '16:30:20'): assert h(ev, t)[0] == 'deny'   # never dropped
assert h(ev, '16:26:18', 'SubagentHandback') is None
# the thread: his words, an answer owed, and no new helper until it went out
r = H.after_agent(dict(ev, hook_event_name='PostToolUse'))['hookSpecificOutput']['additionalContext']
assert 'ANSWER KILIAN FIRST' in r and 'why did it take you 30 minutes' in r
at = lambda s: dt.datetime.fromtimestamp(T(s), dt.timezone.utc)
log = SL.main_log(ev)
NEXT = {'subagent_type': 'general-purpose', 'prompt': 'go on'}
assert 'REPLY FIRST' in (TG.check('Agent', NEXT, log, at('16:26:20')) or '')                           # at once, not after 60 s
assert TG.check('Read', {}, log, at('16:26:50')) is None
assert 'REPLY FIRST' in TG.check('Read', {}, log, at('16:29:40'))
rows(ev, T('16:30:05'), POST, {'text': 'held'}, error=True)
assert H.open_mark(ev)                                                                                 # a held post reached nobody
rows(ev, T('16:30:30'), POST, {'text': 'Fixing what the checkers found.'})
assert H.open_mark(ev) is None and H.after_agent(dict(ev, hook_event_name='PostToolUse')) is None
assert TG.check('Agent', NEXT, log, at('16:30:40')) is None
# the next helper works on, his old message is answered, and a new one is found
assert h(ev, '16:30:45', agent='a2') is None
assert h(ev, '16:31:00', kind='PostToolUse', agent='a2')[0] == 'note'
assert look(ev, '16:31:07', msg('cmsg_r', '16:30:30', 'Fixing what the checkers found.', 'agent'), FIRST, agent='a2') is None

# 2. he writes again while waiting: the clock stays on his first message; helpers side by side all stop
ev = session()
for a in ('a1', 'a2'): h(ev, '16:24:00', agent=a)
B = [msg('cmsg_b1', '16:25:00', 'hey'), msg('cmsg_b2', '16:25:20', 'hellloooo')]
assert '"hey"' in look(ev, '16:25:10', B[0], OLD)[1]
assert 'KILIAN IS WAITING' in h(ev, '16:25:33', kind='PostToolUse', agent='a2')[1]                      # told from the marker
assert h(ev, '16:25:34', kind='PostToolUse', agent='a2') is None                                       # once
look(ev, '16:25:40', msg('cmsg_b3', '16:25:38', 'answer me'), B[1], B[0], OLD)
assert '"hey"' in h(ev, '16:25:41')[1] and h(ev, '16:25:41', agent='a2')[0] == 'deny' and h(ev, '16:25:41', agent='a3')[0] == 'deny'
ev = session(); h(ev, '16:24:00'); h(ev, '16:25:10', kind='PostToolUse')                                # found late: both named by the first
r = look(ev, '16:46:40', SECOND, FIRST, OLD, limit=5); assert 'why did it take' in r[1]
ev = session(); h(ev, '16:24:00'); assert 'hellloooo' in look(ev, '16:25:32', B[1], B[0], OLD)[1]       # both since the last look: he is waiting all the same

# 3. who is not waiting: answered, seen by the thread, reacted to; and who is, behind other rows
W = lambda *ms, seen=(): (H.waiting(list(ms), seen) or {}).get('id')
assert W(FIRST) == 'cmsg_1' and W(FIRST, SECOND) == 'cmsg_1' and W(FIRST, STATUS) == 'cmsg_1'
assert W(FIRST, msg('cmsg_r', '16:27:00', 'Answer.', 'agent')) is None
assert W(FIRST, msg('cmsg_r', '16:27:00', 'Answer.', 'agent'), SECOND) == 'cmsg_2'
assert W(FIRST, msg('cmsg_c', '16:27:00', '{"kind":"decision","question":"q"}', 'agent')) is None      # a card answers
assert W(FIRST, seen=['cmsg_1']) is None and W(FIRST, SECOND, seen=['cmsg_1']) == 'cmsg_2'
assert W(dict(FIRST, reactions=[{'emoji': '👀', 'count': 1, 'agent_reacted': True}])) is None
sent = '{"kind":"activity","tool":"send_message","text":"From coordinator","direction":"received","content":"Kilian wrote ...","relay_message_ids":["cmsg_9"]}'
assert W(FIRST, msg('cmsg_a', '16:34:18', sent.replace(',"relay_message_ids":["cmsg_9"]', ''), 'agent')) == 'cmsg_1'
stop = sent.replace(json.loads(sent)['content'], 'STOP NOW: he wants this thread paused.')
assert stop != sent and W(OLD, msg('cmsg_a', '16:48:29', stop, 'agent')) == 'cmsg_9'                       # an order of his to stop, handed on
assert W(OLD, msg('cmsg_a', '16:48:29', sent, 'agent')) is None and W(FIRST, msg('cmsg_a', '16:34:18', sent, 'agent')) == 'cmsg_1'   # any other note stops nothing (18 reviewer runs lost 12-24); his own row under it does
assert W(OLD, msg('cmsg_a', '16:48:29', stop.replace('received', 'sent'), 'agent')) is None
assert W(OLD, msg('cmsg_a', '16:48:29', stop, 'agent'), seen=['cmsg_9']) is None
# one the thread has in its wake record is not waiting, though no row answers it
ev = session(); h(ev, '16:24:00')
SEEN = msg('cmsg_ok', '16:23:50', 'go'); assert look(ev, '16:24:20', SEEN, OLD) is None and H.open_mark(ev) is None
assert H.ids(ev) == {'cmsg_ok'} and 'KILIAN IS WAITING' in look(ev, '16:26:20', FIRST, SEEN, OLD)[1]
# hand-off rows cover his message: the look is owed until a page reaches past them
ev = session(); h(ev, '16:24:00')
new = [msg(f'cmsg_n{i}', f'16:25:0{9 - i}', '{"kind":"activity","text":"From another thread"}', 'agent') for i in range(6)]
U = msg('cmsg_u', '16:24:30', 'status?')
r = look(ev, '16:25:12', *new, U); assert r[0] == 'note' and 'limit 4 ' in r[1]
assert h(ev, '16:25:12', 'Read') is None                                                               # sent beside it
r = look(ev, '16:25:15', *new, U); assert r[0] == 'deny' and 'limit 4 ' in r[1]                         # back at limit 1: refused, every time
for t in ('16:25:17', '16:25:19', '16:25:21', '16:25:23', '16:25:25'): assert look(ev, t, *new, U)[0] == 'deny'
assert h(ev, '16:25:27', 'Read')[0] == 'deny'
assert 'limit 16 ' in look(ev, '16:25:29', *new, U, limit=4)[1]
r = look(ev, '16:25:31', *new, U, OLD, limit=16); assert 'KILIAN IS WAITING' in r[1] and 'status?' in r[1]
ev = session(); h(ev, '16:24:00'); look(ev, '16:25:12', *new[:2], OLD)                                  # nothing under them: back to limit 1
assert look(ev, '16:25:14', *new[:2], OLD, limit=4) is None and look(ev, '16:25:16', *new[:2], OLD) is None
# written while the thread was starting the helper, and covered: new, though older than the helper's first step
ev = session(); rows(ev, T('16:23:58'), 'Agent', NEXT); h(ev, '16:24:00')
assert 'limit 4 ' in look(ev, '16:24:02', msg('cmsg_n', '16:23:59', '{"kind":"activity","text":"x"}', 'agent'), msg('cmsg_u', '16:23:57', 'hey'))[1]
# another thread read as part of the work is no look
ev = session(); h(ev, '16:24:00'); h(ev, '16:24:15', kind='PostToolUse')
assert h(ev, '16:24:17', READ, {'thread_id': 'cmsg_X'}) is None and h(ev, '16:24:19', READ, {'thread_id': 'cmsg_X'})[0] == 'deny'

# 4. left alone: the auditor, a session he never wrote in
ev = session()
assert all(h(ev, t, type_='thread-guard:pre-send-auditor') is None for t in ('16:24:00', '16:29:00', '16:40:00'))
ev = session(wake=False)
assert all(h(ev, t, kind=k) is None for t in ('02:00:00', '02:20:00', '02:40:00') for k in ('PreToolUse', 'PostToolUse'))
assert not os.path.exists(H.mark_path(ev))

# 5. a helper type without the tools: calls of one batch count once, and after three batches it works on
ev = session(posted='16:23:59'); h(ev, '16:24:00'); h(ev, '16:24:15', kind='PostToolUse'); h(ev, '16:24:17', 'Grep')
for t in ('16:26:02', '16:26:04', '16:26:06'):
    for _ in range(3): assert h(ev, t, 'Grep')[0] == 'deny', t
for t in ('16:26:08', '16:26:10', '16:26:40'): assert h(ev, t, 'Grep') is None and h(ev, t, kind='PostToolUse') is None   # not asked again
ev = session(posted='16:23:59'); h(ev, '16:24:00'); h(ev, '16:24:15', kind='PostToolUse'); h(ev, '16:24:17')
assert h(ev, '16:24:19', 'ToolSearch') is None                                                         # it may be loading the tool
# a look that fails holds nothing up: the next is due 15 seconds later
ev = session(posted='16:23:59'); h(ev, '16:24:00'); h(ev, '16:24:15', kind='PostToolUse'); h(ev, '16:24:17', READ, {'limit': 1})
assert h(ev, '16:24:17', READ, {'limit': 1}, 'PostToolUseFailure') is None and h(ev, '16:24:19') is None and h(ev, '16:24:21') is None
assert h(ev, '16:24:32', kind='PostToolUse')[0] == 'note'

# a command that can outlast the deadline goes in the background
ev = session(posted='16:23:59'); C = {'command': 'python3 build.py'}
assert h(ev, '16:24:00', inp=dict(C, timeout=600000))[0] == 'deny' and h(ev, '16:24:01', inp=dict(C, timeout=600000, run_in_background=True)) is None
for x, s in ((dict(C, timeout=60000), 2), (C, 3)): r = h(ev, f'16:24:0{s}', inp=x); assert r[0] == 'deny' and 'timeout of 15000' in r[1]   # none given: the harness's 120 s
assert h(ev, '16:24:04', inp=dict(C, timeout=15000)) is None

# 6. updates while the helper runs (each step here with a look)
def step(ev, t, *a, **k):
    return look(ev, t, OLD) or h(ev, t, *a, **k)
ev = session(); h(ev, '16:24:00')
r = step(ev, '16:26:20', kind='PostToolUse'); assert r[0] == 'note' and 'UPDATE KILIAN' in r[1] and '✱ Fix what the checkers found' in r[1]
assert step(ev, '16:27:10') is None
look(ev, '16:27:20', OLD); r = h(ev, '16:27:20'); assert r[0] == 'deny' and 'UPDATE KILIAN' in r[1]                               # 5 minutes since his last line
assert h(ev, '16:27:30', CK, {'text': 'b'}) is None and h(ev, '16:27:30') is None                      # beside the change
look(ev, '16:27:40', OLD); assert h(ev, '16:27:40')[0] == 'deny'                                                                  # held by a wording rule: not done
assert h(ev, '16:27:45', CK, {'text': 'c'}) is None and h(ev, '16:27:45', CK, {'text': 'c'}, 'PostToolUse') is None
rows(ev, T('16:27:45'), CK, {'text': 'c'}, agent='a1')
assert step(ev, '16:28:30') is None
assert H.last_status(ev) == (T('16:27:45'), 'c')                                                       # the thread sees the helper's
rows(ev, T('16:29:00'), CK, {'text': 'c'}, agent='a1'); assert H.last_status(ev)[0] == T('16:27:45')   # the same list tells him nothing
rows(ev, T('16:29:30'), CK, {'text': 'd'}, error=True, agent='a1'); assert H.last_status(ev) == (T('16:27:45'), 'c')   # held
look(ev, '16:32:50', OLD); assert h(ev, '16:32:50')[0] == 'deny'                                       # 5 minutes on
h(ev, '16:32:52', CK, {'text': 'c'}); h(ev, '16:32:52', CK, {'text': 'c'}, 'PostToolUse'); rows(ev, T('16:32:52'), CK, {'text': 'c'}, agent='a1')
assert h(ev, '16:32:54')[0] == 'deny'                                                                  # sending the same list clears nothing
h(ev, '16:32:56', CK, {'text': 'e'}); h(ev, '16:32:56', CK, {'text': 'e'}, 'PostToolUse'); rows(ev, T('16:32:56'), CK, {'text': 'e'}, agent='a1')
assert h(ev, '16:32:58') is None
# a type without the checklist tool: three batches 2 seconds apart, then on for 5 minutes
ev = session(); h(ev, '16:24:00')
for t in ('16:27:20', '16:27:22', '16:27:24'): look(ev, t, OLD); assert 'UPDATE KILIAN' in h(ev, t, 'Grep')[1]
look(ev, '16:27:26', OLD); assert h(ev, '16:27:26', 'Grep') is None and h(ev, '16:27:28', 'Grep') is None

# a helper of the project chat has no checklist: it is told to carry on, and is held for three steps and no more (2026-12-23)
ev = session(posted=None); rows(ev, T('16:22:14'), POST, {'text': 'Started.'}); h(ev, '16:24:00')
for t in ('16:27:20', '16:27:22', '16:27:24'): look(ev, t, OLD); r = h(ev, t); assert r[0] == 'deny' and 'If you have no such tool' in r[1] and 'carry on' in r[1]
look(ev, '16:27:26', OLD); assert h(ev, '16:27:26') is None and h(ev, '16:27:28') is None

# 7. as the hook runs: through run.py, a refusal stays a refusal; outside a project session nothing happens
ev = dict(session(), agent_id='z', agent_type='general-purpose', tool_name='Bash', tool_input={'command': 'ls', 'timeout': 10000}, hook_event_name='PreToolUse')
H.save(os.path.join(H.folder(ev), 'agent-z.json'), {'start': 1, 'look': 1, 'batch': 1, 'pauses': 1, 'last': 1, 'seen_to': 1, 'on': True, 'asked_look': True})
def run(project, **k):
    return subprocess.run([sys.executable, os.path.join(H.SL.HERE, 'run.py'), 'thread_guard.py'], input=json.dumps(dict(ev, **k)), text=True,
                          capture_output=True, env=dict(os.environ, CLAUDE_CODE_PROJECTS_SESSION=project)).stdout
assert run('') == ''
assert json.loads(run('1'))['hookSpecificOutput']['permissionDecision'] == 'deny'
assert run('1', agent_type='thread-guard:pre-send-auditor') == ''
r = run('1', agent_id=None, tool_name='Agent', hook_event_name='PostToolUse'); assert r == '' or 'KILIAN' not in r   # nobody waits
H.found(ev, H.waiting([FIRST], []), T('16:26:20'))
assert 'ANSWER KILIAN FIRST' in run('1', agent_id=None, tool_name='Agent', hook_event_name='PostToolUse')
r = run('1', agent_id=None, tool_name='Agent', tool_input={'subagent_type': 'thread-guard:pre-send-auditor'}, hook_event_name='PostToolUse'); assert 'ANSWER KILIAN FIRST' in r, r   # he wrote while it ran
H.save(os.path.join(H.folder(ev), 'agent-z.json'), {'start': 1, 'look': 1, 'batch': 1, 'pauses': 1, 'last': 1, 'seen_to': 1, 'on': True, 'told': 'cmsg_1', 'told_at': 1})
r = json.loads(run('1'))['hookSpecificOutput']; assert r['permissionDecision'] == 'deny' and r['permissionDecisionReason'].startswith('KILIAN IS WAITING')
assert run('1', tool_name='SubagentHandback') == ''
# reviewers of posts: the stand-in looks and hands back like any helper; the plugin's own once its file gives it the tool to look
import audit_gate as AG
ev = session(); B = {'file_path': AG.BRIEF_DIR + '/abc-ready.txt'}
assert h(ev, '16:24:00', 'Read', B) is None and h(ev, '16:24:20', kind='PostToolUse')[0] == 'note'
look(ev, '16:26:20', FIRST); r = h(ev, '16:26:21', 'Read', B); assert r[0] == 'deny' and 'NO verdict' in r[1]
assert h(ev, '16:26:21', 'SubagentHandback') is None
AUD = 'thread-guard:pre-send-auditor'
assert h(ev, '16:26:22', 'Read', B, agent='p1', type_=AUD) is None                                      # no tool to look: not asked
import shutil, tempfile
d = tempfile.mkdtemp(); shutil.copytree(os.path.join(SL.HERE, '..', 'agents'), d + '/agents'); os.makedirs(d + '/hooks')
f = d + '/agents/pre-send-auditor.md'; x = open(f).read(); here, SL.HERE = SL.HERE, d + '/hooks'
assert h(ev, '16:26:23', 'Read', B, agent='p2', type_=AUD) is None
open(f, 'w').write(x.replace('tools: Read, Grep, Glob', f'tools: Read, Grep, Glob, {H.THREAD}', 1))
assert h(ev, '16:26:24', 'Read', B, agent='p3', type_=AUD)[0] == 'deny'
SL.HERE = here
print('test_helper_watch ok')
# side by side: whole threads read one after another draw a note, at the third; a batch, or the pages of one thread, never
def reads(*when_what, agent='r1', cur=None):
    ev = dict(session(), agent_id=agent)
    for i, (t, d, th) in enumerate(when_what):
        SL._append(SL.log_path(ev), [
            {'type': 'assistant', 'timestamp': iso(t), 'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'id': f'k{i}', 'name': H.THREAD, 'input': dict({'thread_id': th[0]}, **({'cursor': 'c'} if th[1:] else {})) if th else {'limit': 1}}]}},
            {'type': 'user', 'timestamp': iso(t + d), 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': f'k{i}', 'content': 'x'}]}}])
    return H.one_by_one(dict(ev, hook_event_name='PostToolUse', tool_name=H.THREAD, tool_input={'thread_id': cur or 'now'}, tool_use_id='k9', duration_ms=1000))
import time as _t
N = _t.time()
assert 'ONE AT A TIME' in reads((N - 60, 2, 'a'), (N - 40, 2, 'b'))
assert 'ONE AT A TIME' in reads((N - 60, 2, 'a'), (N - 50, 2, None), (N - 40, 2, 'b'))          # a look between them is not a read
assert 'ONE AT A TIME' in reads((N - 60, 2, 'a'), (N - 40, 2, 'b'), agent=None)                  # the thread itself too
assert reads((N - 40, 2, 'b')) is None                                                          # two are no row
assert reads((N - 60, 2, 'a'), (N - 40, 3, 'b'), (N - 40, 2, 'c')) is None                       # the last ones ran side by side
assert reads((N - 60, 2, 'a'), (N - 40, 2, 'a'), cur='a') is None                                # pages of one thread
assert reads((N - 60, 2, 'a'), (N - 40, 2, 'b'), (N - .5, .3, 'c'))                              # c is of this call's own batch
assert reads((N - 60, 2, 'a'), (N - 40, 41, 'b')) is None                                        # b still ran when this one began
assert reads((N - 90, 2, 'a'), (N - 80, 2, 'a+'), (N - 60, 2, 'b'), (N - 40, 2, 'b+'))                       # two pages each, still one thread after another
assert reads((N - 90, 2, 'a'), (N - 80, 2, 'a+'), (N - 60, 2, 'a+')) is None
print('side by side ok')
