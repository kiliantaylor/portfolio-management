import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import relay_choices_check as c
P, MT = 'mcp__hearthbot__post_message', 'mcp__hearthbot__message_thread'
REPORT = ('Merged in PR 9. The check is live.\n\nOn my own: a quote must be whole sentences of his own words instead of four or more '
          'words. Bare acknowledgements like ok do not count.')
ITEMS = 'On my own (from that thread): a quote must be whole sentences of his own words instead of four or more words. Bare acknowledgements like ok do not count.'


def wake(body, tid='cmsg_T1', title='Enforce live-impact check'):
    return {'type': 'user', 'message': {'content': f'<project><thread ts="{tid}" title="{title}"><message from="agent">{body}</message></thread></project>'}}


def answer(body, tid='cmsg_T1'):
    return {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'a', 'content': json.dumps({'messages': [{'thread_id': tid, 'author': 'agent', 'body': body}]})}]}}


def out(text, uid='o1', name=P, refused=False):
    rows = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': name, 'input': {'text': text}}]}}]
    rows.append({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid, 'content': 'denied' if refused else 'ok', 'is_error': refused}]}})
    return rows


def log(*rows):
    f = os.path.join(tempfile.mkdtemp(), 's.jsonl')
    with open(f, 'w') as h:
        for r in rows:
            for x in (r if isinstance(r, list) else [r]): h.write(json.dumps(x) + '\n')
    return f


# REFUSED: a delivered report's own choices dropped from the next post (the 12-17 four-word case), reworded, or partly carried
L = log(wake(REPORT))
assert c.check(P, {'text': 'Both checks are live. A quote now has to be your own words.'}, L)
assert c.check(P, {'text': 'Live. On our own: quotes need full sentences rather than a word count.'}, L)
assert c.check(P, {'text': 'Live. On my own: a quote must be whole sentences of his own words instead of four or more words.'}, L)
# a refused post carried nothing, so the next one still owes the items
assert c.check(P, {'text': 'Live.'}, log(wake(REPORT), out(ITEMS, refused=True)))
# a fetched report owes a post or relay that names its thread
assert c.check(MT, {'text': 'See cmsg_T1 for the result.'}, log(answer(REPORT)))
assert c.check(P, {'text': 'Done in [Enforce live-impact check](#cmsg_T1).'}, log(answer(REPORT)))

# ALLOWED: items carried word for word (case, spacing, curly quotes aside)
assert c.check(P, {'text': 'Both checks are live.\n\n' + ITEMS}, L) is None
assert c.check(P, {'text': 'Live. ' + ITEMS.upper().replace(' ', '  ')}, L) is None
# carried once, settled: later posts are free, and so is a post after a post that went out
assert c.check(P, {'text': 'Anything else?'}, log(wake(REPORT), out(ITEMS))) is None
assert c.check(P, {'text': 'Anything else?'}, log(wake(REPORT), out('Unrelated answer.'))) is None
# no report, or a report with no own choices, owes nothing
assert c.check(P, {'text': 'Live.'}, log(wake('Merged in PR 9. On my own: none'.replace('On my own: none', 'Nothing else.')))) is None
assert c.check(P, {'text': 'Live.'}, log()) is None
assert c.check(P, {'text': 'Live.'}, None) is None
# a thread's own report, already posted by that thread, is carried by its own post
assert c.check(P, {'text': 'Next step done.'}, log(out(REPORT), wake(REPORT))) is None
# a fetched report owes nothing to a post that does not name its thread (reading a thread is not being told its result)
assert c.check(P, {'text': 'Status: replaying other threads.'}, log(answer(REPORT))) is None
# relays from the coordinator are requests, not reports; Kilian's cited words are not report text
assert c.check(P, {'text': 'Working on it.'}, log({'type': 'user', 'message': {'content': '<relay from="coordinator"><note>On my own: x instead of y.</note></relay>'}})) is None
assert c.check(P, {'text': 'Working on it.'}, log({'type': 'user', 'message': {'content': '<relay from="thread" thread="cmsg_T2"><cited author="user">On my own: a b.</cited></relay>'}})) is None
# hand-offs to threads do not owe a delivered report (only the next post to Kilian does)
assert c.check(MT, {'text': 'Please fix the AVGO round.'}, L) is None
# other tools are never checked
assert c.check('Bash', {'command': 'ls'}, L) is None
print('relay_choices_check tests passed')
