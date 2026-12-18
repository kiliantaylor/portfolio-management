#!/usr/bin/env python3
"""Tests for cause_check.py: a stated cause must come from the session's own record. Refuse and allow cases alike.
Run: python3 plugins/thread-guard/hooks/test_cause_check.py"""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cause_check as C

KILIAN_WAKE = ('<wake source="thread-guard-log"><message from="human" author="Kilian" id="cmsg_1">can you redo the card</message>'
               '</wake>')


def log(results, wakes=(KILIAN_WAKE,)):
    """A session log: each result is (tool name, text, is_error)."""
    d = tempfile.mkdtemp()
    p = os.path.join(d, 's.jsonl')
    with open(p, 'w') as f:
        for w in wakes: f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': w}}) + '\n')
        for k, (name, text, err) in enumerate(results):
            f.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f't{k}', 'name': name, 'input': {}}]}}) + '\n')
            f.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f't{k}', 'content': text, 'is_error': err}]}}) + '\n')
    return p


CARD_ERR = ('mcp__hearthbot__post_thread_card', 'this names a message that is not a thread\'s decision card', True)
PUSH_ERR = ('Bash', 'remote: Permission to kiliantaylor/x.git denied to bot.\nfatal: unable to access', True)
NEWS = ('WebFetch', 'Dec 17 (Reuters) - NVDA shares fell 4% after a report of a new export ban on advanced chips to China.', False)
GATE = ('Bash', 'REFUSED (merge gate): the replay found 3 refusals not yet judged by an independent reviewer.', True)
OWN_POST = ('mcp__hearthbot__read_project_chat', 'That card was posted from the chat itself, so it can\'t be reshown.', False)

P = log([CARD_ERR, PUSH_ERR, NEWS, GATE, OWN_POST])

REFUSE = [
    # the 12-18 case: a guessed cause for a refusal
    "That card was posted from the chat itself, so it can't be reshown.",
    "The push failed because the token expired.",
    "It probably failed because the server was down.",
    "The repost tool refused: it was posted from the chat.",
    "NVDA fell 4% because of a guidance cut.",
    "The model broke due to a stale cache file.",
    "The merge was refused because Kilian had not approved it.",
    "That's an old card. That's why it can't be reshown.",
]
ALLOW = [
    "The repost tool refused with \"this names a message that is not a thread's decision card\", because I passed the chat copy's id.",
    "The card couldn't be reposted because it names a message that is not a thread's decision card.",
    "NVDA fell 4% because of a report of a new export ban.",
    "The push was refused because permission was denied to the bot.",
    "The merge was refused because the replay found 3 refusals not yet judged.",
    "I'd keep all three because each was added after a real break.",
    "I used the 10-K figure because it is tagged in XBRL.",
    "Since the fix merged, no refusals came up.",
    "The tool refused and the error didn't say why.",
    "I redid the card because you asked.",
    "If the push fails because of auth, I'll say so.",
    "Tests passed, so the PR is ready.",
    "The stock rose because of the guidance raise (https://example.com/story).",
    '<cited author="user">it failed because you guessed</cited>',
    "Why did it fail because of that?",
    "This check refuses an explanation whose cause was not in the error.",
    "It failed because of that.",
    # 12-18 replay of saved posts: reasons for choices and general behaviour, not explanations of an event
    "Only figures from hand-offs are recorded, instead of every post, because posts are already counted when read back.",
    "On my own: only short phrases are exempt, so a real failed-page claim still gets caught.",
    "Starting a new update counts as new work, so a check-in can't carry found work.",
    "Every start comes from the Sheet's timers or a push, so one lost tick or failed dispatch call leaves prices stale.",
    "Repeats are still blocked, because the code's own checks throw out a wrong-source alternative.",
    "It can't just change the fix because the problems it finds are judgment gaps.",
    "Tried: signing entries with a secret failed because the session can read the secret.",
]

bad = []
for s in REFUSE:
    if not C.problems(s, P): bad.append(('should refuse', s))
for s in ALLOW:
    p = C.problems(s, P)
    if p: bad.append(('should allow', s, p))

# no session record (a replayed server answer): nothing is judged
if C.problems(REFUSE[0], None) or C.problems(REFUSE[0], '/nonexistent/x.jsonl'): bad.append(('no record judged',))
# the session's own earlier post, read back from the chat, does not back itself
if not C.problems("That card was posted from the chat itself, so it can't be reshown.", log([OWN_POST])): bad.append(('read-back backed a cause',))
# a quote of the guessed post read back from the chat is not a quote of a tool result
if not C.problems('The card was posted from the chat, so it can\'t be reshown.', log([CARD_ERR])): bad.append(('variant',))

# its own hook: posts, cards, hand-offs and PR descriptions, refused with a deny; the allow cases go through
import subprocess
def run_hook(tool, inp):
    ev = {'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_input': inp, 'transcript_path': P, 'session_id': 't'}
    r = subprocess.run([sys.executable, os.path.join(HERE, 'cause_check.py')], input=json.dumps(ev), capture_output=True, text=True)
    return r.stdout
if 'UNVERIFIED CAUSE' not in run_hook('mcp__hearthbot__post_message', {'text': REFUSE[0]}): bad.append(('post not refused',))
if run_hook('mcp__hearthbot__post_message', {'text': ALLOW[0]}).strip(): bad.append(('post false block',))
if 'UNVERIFIED CAUSE' not in run_hook('mcp__hearthbot__message_coordinator', {'text': REFUSE[0]}): bad.append(('hand-off not refused',))
if run_hook('mcp__hearthbot__message_coordinator', {'text': ALLOW[1]}).strip(): bad.append(('hand-off false block',))
if 'UNVERIFIED CAUSE' not in run_hook('mcp__hearthbot__request_decision', {'question': 'Keep?', 'reason': REFUSE[1]}): bad.append(('card not refused',))
if run_hook('Bash', {'command': 'ls'}).strip(): bad.append(('plain Bash judged',))
hj = json.load(open(os.path.join(HERE, 'hooks.json')))['hooks']['PreToolUse']
m = [e['matcher'] for e in hj if any('cause_check.py' in h['command'] for h in e['hooks'])]
if not m or not all(t in m[0] for t in ('mcp__hearthbot__post_message', 'mcp__hearthbot__message_coordinator', 'Bash')):
    bad.append(('hooks.json entry missing', m))

for b in bad: print('FAIL', b)
print('cause_check:', 'FAILED' if bad else 'all passed', f'({len(REFUSE)} refuse, {len(ALLOW)} allow cases)')
sys.exit(1 if bad else 0)
