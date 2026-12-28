#!/usr/bin/env python3
"""Chat messages to Kilian go out with no review (2026-12-24: "stop reviewing chat messages to me if you lie you lie i guess but any numbers and any work that
relates to a numerical or factual input to portfolio work must still be checked for accuracy"), and their numbers are still checked."""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import os
os.environ['THREAD_GUARD_REVIEW_CHAT'] = ''   # as it runs live
import testenv
import json, tempfile
import audit_gate as A, card_pair, figure_check as F

POST, EDIT, CARD = ('mcp__hearthbot__' + x for x in ('post_message', 'edit_message', 'request_decision'))


def record(*turns):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
    for n, wake in enumerate(turns, 1): f.write(json.dumps({'type': 'user', 'promptId': f't{n}', 'timestamp': f'2026-12-24T21:4{n}:00Z', 'message': {'role': 'user', 'content': wake}}) + '\n')
    f.close(); return f.name


HIS = ('<wake reason="mention" current-time="2026-12-24T21:41:00Z"><message trigger="true" from="human" trust="principal" author="Kilian" author-id="user_01K" id="cmsg_%s">why</message></wake>')
TIMER = '<wake reason="external-event" current-time="2026-12-24T21:43:00Z">A check ended.</wake>'
for name, p in (('he wrote', record(HIS % 'A')), ('he wrote twice', record(HIS % 'A', HIS % 'B')), ('a timer started the turn', record(HIS % 'A', TIMER)), ('nothing logged', record())):
    for text in ('It is stopped.', 'The check read the wrong id. The fix is merged.', 'See [the PR](https://github.com/x/y/pull/1).'):
        for tool in (POST, EDIT): assert A.check(tool, {'text': text}, p, turn='t9') is None, (name, tool, text)
p = record(HIS % 'A', TIMER)
for text in ('**1. Keep it**: holds.\nPick if: you want it kept.', 'Recommended: keep it.', '**Full case: Keep the build?**\nEvidence.'):
    assert A.check(POST, {'text': text}, p), ('a card\'s options and a full case are still read', text)
assert A.check(CARD, {'question': 'Merge it?', 'options': [{'label': 'Yes', 'consequence': 'merged'}, {'label': 'No', 'consequence': 'held'}]}, p) is None, 'a card that chooses no model input goes out (Kilian 2026-12-28)'
assert A.check(CARD, {'question': 'Which peers set the multiple?', 'options': [{'label': 'All', 'consequence': 'the median of all'}, {'label': 'Chips', 'consequence': 'chip makers only'}]}, p), 'a card that chooses a model input is still read'
saved, card_pair.saved = card_pair.saved, lambda path: [{'context': 'The study is done.'}]
assert A.check(POST, {'text': 'The study is done.'}, p) and A.check(POST, {'text': 'The build is done.'}, p) is None, "a card's saved context is still read"
card_pair.saved = saved
assert A.check(POST, {'text': 'Not reviewed yet. It is done.'}, p), 'a line about reviews is still refused'
assert F.check(POST, {'text': 'NVDA earned $4.37 a share.'}, p), 'a figure no source printed is still refused'
print('all passed')
