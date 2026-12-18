import os, sys, tempfile
os.environ['THREAD_GUARD_STATE'] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_choices_check as c

OK = '{\n "ok": true,\n "sha": "abc1234",\n "changed": []\n}'
read = lambda sha: 'Old-figure check\n\nOwn choices:\n- read the 6 latest rounds\n- 40-character window\n\nCo-Authored-By: x'
c.post('Bash', {'command': 'sh valuation/vgit.sh commit -m "x" -- a.py'}, OK, 's1', read)
assert c.held('s1') == ['read the 6 latest rounds', '40-character window']
r = c.pre('mcp__hearthbot__post_message', {'text': 'Done, the check is live.'}, 's1')
assert r and '6 latest rounds' in r
assert c.pre('mcp__hearthbot__post_message', {'text': 'Done.\nOn my own: it reads the 6 latest rounds and a 40-character window.'}, 's1') is None
assert c.held('s1') == [] and c.pre('mcp__hearthbot__post_message', {'text': 'next'}, 's1') is None
# "none" and refused commits hold nothing
c.post('Bash', {'command': 'python3 valuation/safe_commit.py -m x -- a.py'}, OK, 's2', lambda s: 'x\n\nOwn choices: none\n')
c.post('Bash', {'command': 'python3 valuation/safe_commit.py -m x -- a.py'}, '{"ok": false}', 's2', read)
assert c.held('s2') == []
# coordinator briefs on something Kilian flagged ask for the whole class
b = {'text': 'Kilian flagged a made-up cutoff in the AVGO old-figure check; fix it.', 'context_message_ids': ['cmsg_1']}
assert c.pre('mcp__hearthbot__message_thread', b, 'k')
assert c.pre('mcp__hearthbot__start_thread', b, 'k')
b2 = dict(b, text=b['text'] + ' Find the general cause across all names and stop every case of it.')
assert c.pre('mcp__hearthbot__message_thread', b2, 'k') is None
# 12-17 false block: "Fix the class in the checks" is the whole-class ask in other words
assert c.pre('mcp__hearthbot__message_thread', dict(b, text=b['text'] + ' Fix the class in the checks: every rounding must pass.'), 'k') is None
assert c.pre('mcp__hearthbot__message_thread', dict(b, text=b['text'] + ' Rename the class.'), 'k')
assert c.pre('mcp__hearthbot__message_thread', {'text': 'Kilian flagged a miss', 'context_message_ids': []}, 'k') is None
assert c.pre('mcp__hearthbot__message_thread', {'text': 'Please publish the deck', 'context_message_ids': ['m']}, 'k') is None
print('own_choices_check tests passed')
# 12-18: a stop order relaying Kilian's stop is never held up as a fix brief (RULES 41)
import own_choices_check as _oc
assert _oc.pre('mcp__hearthbot__message_thread', {'context_message_ids': ['a'], 'text': 'Kilian did not ask for the Intel card; I sent it by mistake. Stop: withdraw your card, take nothing live, and do no more work here.'}, 'stop-s') is None
assert _oc.pre('mcp__hearthbot__message_thread', {'context_message_ids': ['a'], 'text': 'Kilian flagged a wrong figure in AVGO. Fix it.'}, 'stop-s')
print('stop-order own_choices tests passed')
