#!/usr/bin/env python3
"""Tests for answer_copy.py and its part of helper_watch.py: when Kilian writes, an answerer replies and the helper works on; his order
to stop still ends it. python3 plugins/thread-guard/hooks/test_answer_copy.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answer_copy as C, helper_watch as H, session_log as SL, thread_guard as TG

os.environ['CLAUDE_CODE_PROJECTS_SESSION'] = '1'
HELP, COPY = {'subagent_type': 'thread-guard:approach-reviewer', 'prompt': 'review'}, {'subagent_type': 'thread-guard:answerer', 'prompt': H.COPY_PROMPT.format(me='/x/answer_copy.py')}
WAIT = {'command': 'python3 /x/answer_copy.py wait', 'timeout': 300000}
POST, LOOK = 'mcp__hearthbot__post_message', {'limit': 1}
n = 0


def session(wrote=True):
    global n
    n += 1
    ev = {'session_id': f'c{n}', 'prompt_id': 'p'}
    ev['transcript_path'] = SL.main_log(ev)
    if wrote: SL._append(SL.main_log(ev), [{'type': 'user', 'timestamp': SL._iso(SL._now()), 'promptId': 'p', 'message': {'role': 'user', 'content':
        '<wake reason="mention"><message trigger="true" from="human" trust="principal" id="cmsg_ok">go</message></wake>'}}])
    main(ev, POST, {'text': 'Started.'}, 'u0', 'PostToolUse')
    return ev


def answer(ev, **k):
    r = H.answer(dict(ev, **k))
    if not r: return None
    r = r['hookSpecificOutput']
    return ('deny', r['permissionDecisionReason']) if r.get('permissionDecision') == 'deny' else ('note', r['additionalContext'])


def main(ev, tool, inp, uid, kind='PreToolUse', resp='ok', error=False):
    """A call of the thread itself, through the hook and, once over, into its record."""
    e = dict(ev, tool_name=tool, tool_input=inp, tool_use_id=uid, hook_event_name=kind, tool_response=resp)
    if kind != 'PreToolUse': SL.record_call(e, error=error)
    return answer(e)


def agent(ev, a, tool='Bash', inp=None, kind='PreToolUse', resp='ok', type_='general-purpose'):
    if tool == POST: time.sleep(.003)   # the record keeps milliseconds: an answer never comes in the same one as his message
    e = dict(ev, agent_id=a, agent_type=type_, tool_name=tool, tool_input=inp or {'command': 'ls', 'timeout': 10000}, tool_use_id=f'{a}-{time.time_ns()}', hook_event_name=kind, tool_response=resp)
    return answer(e)


def ended(ev, uid, inp, a): main(ev, 'Agent', inp, uid, 'PostToolUse', json.dumps({'status': 'completed', 'agentId': a}))
def msg(i, body, author='user', **k): return dict({'id': i, 'created_at': SL._iso(SL._now()), 'author': author, 'body': body}, **k)
def look(ev, a, *ms):
    agent(ev, a, H.THREAD, LOOK)
    return agent(ev, a, H.THREAD, LOOK, 'PostToolUse', '<x>\n' + json.dumps({'thread_id': 'cmsg_T', 'messages': list(ms), 'has_more': True}) + '\n</x>')


def pair(ev=None):
    """The thread's batch: the copy, then the helper; both have begun."""
    ev = ev or session()
    assert main(ev, 'Agent', COPY, 'uc') is None and main(ev, 'Agent', HELP, 'uh') is None
    assert agent(ev, 'copy', inp=WAIT, type_='thread-guard:answerer') is None and agent(ev, 'help') is None
    return ev


# 1. a helper with no copy is refused, with the call to send; the copy, the two short reviewers and a session he never wrote in are not
fast, H.copy_first.__defaults__ = H.copy_first.__defaults__, (3, .01)
ev = session(); r = main(ev, 'Agent', HELP, 'u1')
assert r[0] == 'deny' and r[1].startswith('ANSWERER MISSING') and 'answer_copy.py wait' in r[1]
for t in ('thread-guard:answerer', 'general-purpose'): assert t in r[1] and H.is_copy_call({'subagent_type': t, 'prompt': r[1].split('exactly this prompt:\n')[1]})
assert H.WAIT_CMD.fullmatch('python3 ' + r[1].split(': python3 ')[1].split('\n')[0])                  # the command it gives is the one that is known
for t in ('pre-send-auditor', 'new-work-reader'): assert main(ev, 'Agent', {'subagent_type': 'thread-guard:' + t}, 'u2') is None
assert main(session(wrote=False), 'Agent', HELP, 'u1') is None
import run
d = json.dumps(H.out('PreToolUse', deny=r[1])); assert json.loads(run.soften('thread_guard.py', d))['hookSpecificOutput'].get('permissionDecision') == 'deny'
# a copy of an earlier batch is over; one refused beside the helper is none; a helper of the same type as the stand-in is still a helper
ended(ev, 'uc', COPY, 'copy'); assert main(ev, 'Agent', HELP, 'u3')[0] == 'deny'
ev = session(); main(ev, 'Agent', COPY, 'uc'); SL.record_call(dict(ev, tool_name='Agent', tool_input=COPY, tool_use_id='uc'), 'PreToolUse:Agent hook error: REPLY FIRST', True)
assert main(ev, 'Agent', HELP, 'uh')[0] == 'deny'
assert main(session(), 'Agent', {'subagent_type': 'general-purpose', 'prompt': 'go on'}, 'uh')[0] == 'deny'

# 2. the incident: he writes while a review runs. The copy wakes and answers, the review goes on to its verdict
ev = pair()
M = msg('cmsg_1', 'Some of the token use was waste')
assert C.wait(ev, seconds=0).startswith('NOTHING YET')
assert look(ev, 'help', M) is None                                                                     # it goes on, nothing to hand back
assert agent(ev, 'help') is None and agent(ev, 'help', kind='PostToolUse') is None
t = C.wait(ev, seconds=5); assert t.startswith('KILIAN WROTE') and 'Some of the token use was waste' in t and ' stop "WHY"' in t
assert agent(ev, 'copy', H.THREAD, {'limit': 3}) is None and agent(ev, 'copy', POST, {'text': 'Yes: 40,000 of it.'}) is None
agent(ev, 'copy', POST, {'text': 'Yes: 40,000 of it.'}, 'PostToolUse', '{"message_id":"cmsg_a"}')
assert H.open_mark(ev) is None and TG.state(SL.main_log(ev))[2]                                        # the thread's own answer in every check's eyes
assert C.wait(ev, seconds=0).startswith('NOTHING YET') and agent(ev, 'help') is None
# he writes again: found and answered the same way
assert look(ev, 'help', msg('cmsg_2', 'why'), msg('cmsg_a', 'Yes: 40,000 of it.', 'agent')) is None and '"why"' in C.wait(ev, seconds=5)
agent(ev, 'copy', POST, {'text': 'Because.'}, 'PostToolUse', 'ok')
# a post that failed answered nobody
look(ev, 'help', msg('cmsg_3', 'hello?')); agent(ev, 'copy', POST, {'text': 'x'}, 'PostToolUseFailure', 'no'); assert 'hello?' in C.wait(ev, seconds=5)
agent(ev, 'copy', POST, {'text': 'Here.'}, 'PostToolUse', 'ok')
assert agent(ev, 'help', 'SubagentHandback', {'message': 'verdict'}) is None
ended(ev, 'uh', HELP, 'help'); assert C.wait(ev, seconds=5).startswith('HELPERS DONE')
assert main(ev, 'Agent', HELP, 'uh', 'PostToolUse') is None                                            # the thread is not told to answer again

# in a turn he did not start, the answerer's post is an answer all the same: no review holds it (a post was held in such a turn, 12-24)
ev = dict(pair(), prompt_id='timer'); log = SL.main_log(ev); agent(ev, 'help')
SL._append(log, [{'type': 'user', 'timestamp': SL._iso(SL._now()), 'promptId': 'timer', 'message': {'role': 'user', 'content': '<wake reason="timer">'}}])
assert not TG.his_turn(log, 'timer'); look(ev, 'help', msg('cmsg_t', 'hey')); assert TG.his_turn(log, 'timer')

# 3. his order to stop ends the helper, answered or not; a helper started later is none of it
def stop(ev, why):
    real, H.SL._sid = H.SL._sid, lambda e: ev['session_id']
    try: return C.main(['stop', why])
    finally: H.SL._sid = real
ev = pair(); assert stop(ev, 'he said stop') == 1                                                      # nothing of his was found: nothing stops
look(ev, 'help', msg('cmsg_1', 'STOP THIS REVIEW')); assert agent(ev, 'help') is None
assert stop(ev, 'he said stop') == 0
agent(ev, 'copy', POST, {'text': 'Stopping it.'}, 'PostToolUse', 'ok')
for _ in range(3): r = agent(ev, 'help'); assert r[0] == 'deny' and 'hand back NOW' in r[1] and 'STOP THIS REVIEW' in r[1]
assert agent(ev, 'help', 'SubagentHandback', {}) is None
assert agent(ev, 'later') is None
# handed on by the coordinator
ev = pair(); b = {'kind': 'activity', 'text': 'From coordinator', 'direction': 'received', 'content': 'STOP NOW: he wants it paused', 'relay_message_ids': ['cmsg_9']}
assert 'KILIAN IS WAITING' in look(ev, 'help', msg('cmsg_x', json.dumps(b), 'agent'))[1] and agent(ev, 'help')[0] == 'deny'

# he writes in bursts: what the copy reads goes on record, one post answers all of it, and the stop carries his newest words
ev = pair(); b1, b2 = msg('cmsg_b1', 'waste'), msg('cmsg_b2', 'WHY'); look(ev, 'help', b1)
def reads(ev, *ms): agent(ev, 'copy', H.THREAD, {'limit': 3}); agent(ev, 'copy', H.THREAD, {'limit': 3}, 'PostToolUse', '<x>\n' + json.dumps({'thread_id': 'cmsg_T', 'messages': list(ms), 'has_more': True}) + '\n</x>')
old = dict(msg('cmsg_old', 'long ago'), created_at='2026-12-01T00:00:00Z')
reads(ev, b2, b1, old); assert '"waste"' in C.wait(ev, seconds=5) and H.ids(ev) >= {'cmsg_b1', 'cmsg_b2'} and 'cmsg_old' not in H.ids(ev)
assert H.load(H.newest_path(ev))['body'] == 'WHY'
agent(ev, 'copy', POST, {'text': 'Both.'}, 'PostToolUse', 'ok'); assert H.open_mark(ev) is None
SL._append(SL.main_log(ev), [{'type': 'user', 'timestamp': SL._iso(SL._now()), 'promptId': 'p2', 'message': {'role': 'user', 'content':
    ''.join(f'<wake reason="mention"><message trigger="true" from="human" trust="principal" id="{i}">x</message></wake>' for i in ('cmsg_b1', 'cmsg_b2'))}}])
assert TG.state(SL.main_log(ev))[2] and TG.check('Read', {}, SL.main_log(ev)) is None                    # delivered to the thread later: no second answer owed
b3 = msg('cmsg_b3', 'STOP IT'); reads(ev, b3, msg('cmsg_a', 'Both.', 'agent')); assert 'STOP IT' in C.wait(ev, seconds=5)   # written while it answered
assert stop(ev, 'he said stop') == 0 and 'STOP IT' in agent(ev, 'help')[1]
# a stop handed on while an earlier message waits: the helper stops, whoever finds it
sm = lambda: msg('cmsg_x', json.dumps(b), 'agent')
ev = pair(); first = msg('cmsg_1', 'hm'); assert 'KILIAN IS WAITING' in look(ev, 'help', sm(), first)[1]
ev = pair(); first = msg('cmsg_1', 'hm'); look(ev, 'help', first); assert agent(ev, 'help') is None; reads(ev, sm(), first); assert agent(ev, 'help')[0] == 'deny'

# 4. he is never left without an answer: no copy, a copy that ended, or one that does not answer: the helper hands back, as before
ev = session(); agent(ev, 'help'); assert 'KILIAN IS WAITING' in look(ev, 'help', M)[1] and agent(ev, 'help')[0] == 'deny'
ev = pair(); agent(ev, 'copy', 'SubagentHandback', {}); look(ev, 'help', M); assert agent(ev, 'help')[0] == 'deny'
ev = pair(); ended(ev, 'uc', COPY, 'copy'); look(ev, 'help', M); assert agent(ev, 'help')[0] == 'deny'
ev = pair(); look(ev, 'help', M); assert agent(ev, 'help') is None
real, H.STATUS_S = H.STATUS_S, H.NUDGE_S - 1; assert 'KILIAN IS WAITING' in agent(ev, 'help')[1]; H.STATUS_S = real   # the wait allowed is over

# 5. the copy only answers, and is asked for no look, no update and no short command
ev = pair()
for t in ('Edit', 'Write', 'Agent', 'mcp__hearthbot__message_coordinator', 'mcp__memory__memory_write', 'mcp__hearthbot__set_thread_resolved'): assert agent(ev, 'copy', t, {'x': 1})[0] == 'deny', t
for t in ('Read', 'Grep', H.CHAT, 'mcp__hearthbot__read_messages_by_id', 'mcp__memory__memory_read', 'mcp__hearthbot__react', 'SubagentHandback'): assert agent(ev, 'copy', t, {'x': 1}) is None, t
# several helpers, one copy: it waits for the last; a call that never began, or was refused, does not keep it
ev = pair(); main(ev, 'Agent', HELP, 'uh2'); agent(ev, 'help2'); ended(ev, 'uh', HELP, 'help')
assert C.wait(ev, seconds=0).startswith('NOTHING YET'); ended(ev, 'uh2', HELP, 'help2'); assert C.wait(ev, seconds=0).startswith('HELPERS DONE')
ev = pair(); main(ev, 'Agent', HELP, 'uh2'); ended(ev, 'uh', HELP, 'help'); assert C.wait(ev, seconds=0).startswith('NOTHING YET')
assert not H.helpers_left(ev, time.time() + H.REPLY_S + 1)
ev = session(); main(ev, 'Agent', COPY, 'uc'); agent(ev, 'copy', inp=WAIT); assert C.wait(ev, seconds=0).startswith('HELPERS DONE')
assert C.WAIT_S < 300
print('test_answer_copy ok')
