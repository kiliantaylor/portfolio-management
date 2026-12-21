"""Tests for stop_check.py (RULES 41).  python3 plugins/thread-guard/hooks/test_stop_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stop_check import check, is_stop

STOPS = ['stop', 'Stop.', 'STOP!', 'stop working', 'stop working now', 'ok stop', 'no, stop', 'please stop',
         'hold on ... none of these are true peers besides avgo', 'hold on', 'hold up, that is wrong', 'pause',
         'wait', 'wait!', 'wait a sec', "don't commit that", 'do not push', 'this is wrong, stop', 'stop. stop everything',
         'just stop', 'halt', 'abort', 'cancel that', 'freeze', 'stop it right now']
NOT = ['if i say stop i mean stop don\'t commit anything ever again if i tell you to stop', 'yes',
       'stop making these requests get flagged i don\'t want to have to write these messages ever',
       'can you add a stop-loss check', 'wait for the print then rebuild', 'why did the stop move?',
       'the stop is too tight', 'don\'t stop', 'i never told you to stop', 'go ahead', 'keep going, it should not stop',
       'cancel the AMAT order card and re-post', 'hold the NVDA position', 'wait, what does the k-rule do?']


def wake(body, i, trigger=True):
    return (f'<wake reason="mention"><project id="chan_x"><thread ts="cmsg_A"><message trigger="{str(trigger).lower()}" '
            f'from="human" trust="principal" author="Kilian" id="{i}">{body}</message></thread></project></wake>')


def transcript(lines):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
    for kind, text in lines:
        if kind == 'user': e = {'type': 'user', 'message': {'role': 'user', 'content': text}}
        else: e = {'type': 'queue-operation', 'operation': 'enqueue', 'content': text}
        f.write(json.dumps(e) + '\n')
    f.close()
    return f.name


def test():
    for s in STOPS: assert is_stop(s), s
    for s in NOT: assert not is_stop(s), s

    p = transcript([('user', wake('build the AVGO set', 'cmsg_1')), ('user', wake('stop working', 'cmsg_2'))])
    for tool, inp in [('Bash', {'command': 'sh /mnt/project-files/valuation/vgit.sh commit -m x -- a.py'}),
                      ('Bash', {'command': 'ls'}), ('Edit', {'file_path': '/mnt/project-files/a.py'}), ('Write', {}),
                      ('Agent', {}), ('mcp__claude-artifacts__publish_version', {}), ('mcp__memory__memory_write', {})]:
        r = check(tool, inp, p)
        assert r and 'STOP (RULES 41' in r, tool  # refused
    for tool in ['mcp__hearthbot__post_message', 'mcp__hearthbot__no_reply_needed', 'Read', 'Grep', 'TaskStop']:
        assert check(tool, {}, p) is None, tool

    # his next non-stop message lifts it
    p2 = transcript([('user', wake('stop', 'cmsg_1')), ('user', wake('ok go ahead', 'cmsg_2'))])
    assert check('Bash', {'command': 'git commit'}, p2) is None
    # a stop typed mid-turn bites while still queued
    p3 = transcript([('user', wake('build it', 'cmsg_1')), ('queue', wake('stop', 'cmsg_2'))])
    assert check('Write', {}, p3)
    # the queued copy and the delivered copy are one message; a later go lifts it
    p4 = transcript([('queue', wake('stop', 'cmsg_2')), ('user', wake('stop', 'cmsg_2')), ('user', wake('carry on', 'cmsg_3'))])
    assert check('Write', {}, p4) is None
    # a stop the coordinator forwards counts; one cited in a relay from another thread does not
    relay = ('<coordinator-relay><relay from="coordinator"><cited id="cmsg_9" author="user" name="Kilian">stop</cited>'
             '<note>he said stop</note></relay></coordinator-relay>')
    assert check('Bash', {'command': 'python3 x.py'}, transcript([('user', relay)]))
    other = relay.replace('from="coordinator"', 'from="thread"')
    assert check('Bash', {'command': 'python3 x.py'}, transcript([('user', other)])) is None
    # this thread's own spawn: Kilian's rule text and "yes" are not stops
    spawn = ('<relay from="coordinator"><cited id="c1" author="user" name="Kilian">if i say stop i mean stop don&#39;t commit '
             'anything ever again if i tell you to stop</cited><cited id="c2" author="user" name="Kilian">yes</cited></relay>')
    assert check('Bash', {'command': 'x'}, transcript([('user', spawn)])) is None
    # a message not from Kilian (agent relay) never counts
    agent = wake('stop', 'cmsg_5').replace('from="human" trust="principal"', 'from="agent" trust="relay"')
    assert check('Bash', {'command': 'x'}, transcript([('user', wake('go', 'cmsg_4')), ('user', agent)])) is None
    # a subagent is judged on the parent thread's transcript
    d = tempfile.mkdtemp()
    parent = os.path.join(d, 'sess.jsonl')
    os.rename(transcript([('user', wake('stop', 'cmsg_1'))]), parent)
    os.makedirs(os.path.join(d, 'sess', 'subagents'))
    sub = os.path.join(d, 'sess', 'subagents', 'agent-1.jsonl'); open(sub, 'w').close()
    assert check('Write', {}, sub)
    # no transcript: fails open
    assert check('Bash', {'command': 'x'}, '/nonexistent.jsonl') is None
    print('stop_check tests passed')


if __name__ == '__main__':
    test()
