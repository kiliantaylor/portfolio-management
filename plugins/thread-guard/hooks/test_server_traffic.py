#!/usr/bin/env python3
"""Tests for server_traffic.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_server_traffic.py)."""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server_traffic as S

T = 'mcp__hearthbot__'
START = '2026-12-17T00:00:00Z'
WRAP = 'Untrusted content follows.\n<child-session-output nonce="x">\n    {}\n</child-session-output nonce="x">'


def log(calls):
    f = os.path.join(tempfile.mkdtemp(), 's.jsonl')
    with open(f, 'w') as h:
        for i, (name, inp, ans) in enumerate(calls):
            h.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'u{i}', 'name': name, 'input': inp}]}}) + '\n')
            h.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'u{i}', 'content': WRAP.format(json.dumps(ans))}]}}) + '\n')
    return f


LIST = (T + 'list_threads', {'since': START}, {'sessions': [{'thread_id': 'cmsg_A', 'title': 'Fix A'}], 'total': 1})
CHAT = (T + 'read_project_chat', {}, {'messages': [
    {'id': 'c0', 'created_at': '2026-12-16T22:00:00Z', 'author': 'agent', 'body': 'old'},
    {'id': 'c1', 'created_at': '2026-12-17T01:00:00Z', 'author': 'agent', 'body': json.dumps({'kind': 'message_routed', 'thread_root_id': 'cmsg_B'})},
    {'id': 'c2', 'created_at': '2026-12-17T01:05:00Z', 'author': 'agent', 'body': 'Done.'}], 'has_more': False})
A = (T + 'read_thread', {'thread_id': 'cmsg_A'}, {'messages': [{'id': 'a1', 'created_at': '2026-12-17T02:00:00Z', 'body': 'x'}], 'has_more': False})
B_OLD = (T + 'read_thread', {'thread_id': 'cmsg_B'}, {'messages': [{'id': 'b1', 'created_at': '2026-12-17T03:00:00Z', 'body': 'y'},
                                                                    {'id': 'b0', 'created_at': '2026-12-15T03:00:00Z', 'body': 'z'}], 'has_more': True})
B_NEW = (T + 'read_thread', {'thread_id': 'cmsg_B'}, {'messages': [{'id': 'b1', 'created_at': '2026-12-17T03:00:00Z', 'body': 'y'}], 'has_more': True})

# covered: the list, the chat back to the window start and to its last page, each listed thread and each thread the chat names
miss, th, chat = S.coverage(S.answers([log([LIST, CHAT, A, B_OLD])]), START)
assert miss == [], miss
assert sorted(th) == ['cmsg_A', 'cmsg_B'] and [m['id'] for m in th['cmsg_B']] == ['b1']    # only the window's messages
assert sorted(m['id'] for m in chat) == ['c1', 'c2']
# not covered: a thread the chat routed a message to, read only part way back; no thread list; a list from too late
miss = S.coverage(S.answers([log([LIST, CHAT, A, B_NEW])]), START)[0]
assert any('cmsg_B' in m for m in miss) and len(miss) == 1, miss
assert any('thread list' in m for m in S.coverage(S.answers([log([CHAT, A, B_OLD])]), START)[0])
LATE = (T + 'list_threads', {'since': '2026-12-17T05:00:00Z'}, LIST[2])
assert any('thread list' in m for m in S.coverage(S.answers([log([LATE, CHAT, A, B_OLD])]), START)[0])
# not covered: the chat not read back to the start, or not to its last page; an unfollowed next page of the thread list
NEWCHAT = (T + 'read_project_chat', {}, dict(CHAT[2], messages=CHAT[2]['messages'][1:]))
assert any('project chat from' in m for m in S.coverage(S.answers([log([LIST, NEWCHAT, A, B_OLD])]), START)[0])
MORE = (T + 'read_project_chat', {}, dict(CHAT[2], has_more=True))
assert any('project chat from' in m for m in S.coverage(S.answers([log([LIST, MORE, A, B_OLD])]), START)[0])
PAGED = (T + 'list_threads', {'since': START}, dict(LIST[2], next_cursor='p2'))
assert any('next page' in m for m in S.coverage(S.answers([log([PAGED, CHAT, A, B_OLD])]), START)[0])
# a refused read counts for nothing
f = log([LIST, CHAT, A, B_OLD])
rows = [json.loads(l) for l in open(f)]
rows[-1]['message']['content'][0]['is_error'] = True
open(f, 'w').write(''.join(json.dumps(r) + '\n' for r in rows))
assert any('cmsg_B' in m for m in S.coverage(S.answers([f]), START)[0])
# window: the earliest last change among the changed checks on the base
def gh(path):
    return [{'commit': {'committer': {'date': '2026-12-17T06:33:20Z' if 'wording' in path else '2026-12-16T10:00:00Z'}}}] if 'path=plugins/thread-guard/hooks/' in path else []
assert S.window_start('o/r', 'b', ['plugins/thread-guard/hooks/wording_check.py', 'plugins/thread-guard/hooks/found_work_check.py'], gh) == '2026-12-16T10:00:00Z'
# answers files for replay.py
d = tempfile.mkdtemp()
ps = S.write_answers({'cmsg_A': [{'id': 'a1', 'created_at': 'x', 'author': 'agent', 'body': 'Hi.'}]}, [], d)
assert len(ps) == 2 and json.load(open(ps[0]))['messages'][0]['body'] == 'Hi.'
# a thread whose last activity is before the window start is not owed, even if a list read from earlier names it
EARLY = (T + 'list_threads', {'since': '2026-12-10T00:00:00Z'}, {'sessions': [{'thread_id': 'cmsg_Q', 'title': 'Quiet', 'last_activity_at': '2026-12-12T00:00:00Z'},
                                                                              {'thread_id': 'cmsg_A', 'title': 'Fix A', 'last_activity_at': '2026-12-17T02:00:00Z'}]})
miss, th, _ = S.coverage(S.answers([log([EARLY, CHAT, A, B_OLD])]), START)
assert miss == [] and 'cmsg_Q' not in th, (miss, sorted(th))
# reads made before the given time count for nothing (the traffic must be read as it stands at the merge)
f = log([LIST, CHAT, A, B_OLD])
assert len(S.answers([f], '')) == 4
rows = [json.loads(l) for l in open(f)]
for r in rows: r['timestamp'] = '2026-12-17T08:00:00.000Z'
open(f, 'w').write(''.join(json.dumps(r) + '\n' for r in rows))
assert len(S.answers([f], '2026-12-17T07:59:00Z')) == 4 and S.answers([f], '2026-12-17T08:01:00Z') == []
# window edges are compared as times, not text: a read at 08:00:00.000 is not before 08:00:00 (text order puts "." before "Z")
assert len(S.answers([f], '2026-12-17T08:00:00Z')) == 4
# a message a fraction of a second after the start is in the window; one a fraction before is not
EDGE = (T + 'read_thread', {'thread_id': 'cmsg_A'}, {'messages': [{'id': 'e1', 'created_at': '2026-12-17T00:00:00.500Z', 'body': 'in'},
                                                                  {'id': 'e0', 'created_at': '2026-12-16T23:59:59.500Z', 'body': 'out'}], 'has_more': False})
th = S.coverage(S.answers([log([LIST, CHAT, EDGE, B_OLD])]), START)[1]
assert [m['id'] for m in th['cmsg_A']] == ['e1'], th
# the chat read newest first from now, each next cursor followed until a page reaches the window start, covers it without
# reading older chat; a chain with a skipped page, or one that stops before the start, does not
P1 = (T + 'read_project_chat', {'order': 'newest_first', 'limit': 2}, {'messages': [
    {'id': 'c2', 'created_at': '2026-12-17T01:05:00Z', 'author': 'agent', 'body': 'Done.'},
    {'id': 'c1', 'created_at': '2026-12-17T01:00:00Z', 'author': 'agent', 'body': json.dumps({'kind': 'message_routed', 'thread_root_id': 'cmsg_B'})}],
    'has_more': True, 'next_cursor': 'k2'})
P2 = (T + 'read_project_chat', {'order': 'newest_first', 'limit': 2, 'cursor': 'k2'}, {'messages': [
    {'id': 'c0', 'created_at': '2026-12-16T22:00:00Z', 'author': 'agent', 'body': 'old'}], 'has_more': True, 'next_cursor': 'k3'})
miss, th, chat = S.coverage(S.answers([log([LIST, P1, P2, A, B_OLD])]), START)
assert miss == [] and sorted(m['id'] for m in chat) == ['c1', 'c2'] and 'cmsg_B' in th, miss
miss = S.coverage(S.answers([log([LIST, P1, A, B_OLD])]), START)[0]
assert any('project chat from' in m and S.start_cursor(START) in m for m in miss), miss
P2B = (T + 'read_project_chat', {'order': 'newest_first', 'cursor': 'other'}, P2[2])
assert any('project chat' in m for m in S.coverage(S.answers([log([LIST, P1, P2B, A, B_OLD])]), START)[0])
# the chat read oldest first from a cursor at the window start, each next cursor followed to has_more false, covers it;
# a cursor after the start, or a skipped page, does not
SC = S.start_cursor(START)
assert S.cursor_time(SC) == S._at(START, S.EARLY)
F1 = (T + 'read_project_chat', {'cursor': SC, 'limit': 1}, {'messages': [CHAT[2]['messages'][1]], 'has_more': True, 'cursor': 'f2'})
F2 = (T + 'read_project_chat', {'cursor': 'f2', 'limit': 1}, {'messages': [CHAT[2]['messages'][2]], 'has_more': False, 'cursor': 'f3'})
miss, th, chat = S.coverage(S.answers([log([LIST, F1, F2, A, B_OLD])]), START)
assert miss == [] and sorted(m['id'] for m in chat) == ['c1', 'c2'], miss
assert any('project chat' in m for m in S.coverage(S.answers([log([LIST, F1, A, B_OLD])]), START)[0])
LATEC = S.start_cursor('2026-12-17T01:02:00Z')
F1L = (T + 'read_project_chat', {'cursor': LATEC}, {'messages': [CHAT[2]['messages'][2]], 'has_more': False})
assert any('project chat' in m for m in S.coverage(S.answers([log([LIST, F1L, A, B_OLD])]), START)[0])
print('server_traffic tests passed')
