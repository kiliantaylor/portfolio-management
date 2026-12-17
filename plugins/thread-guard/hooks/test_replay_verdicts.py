#!/usr/bin/env python3
"""Tests for replay_verdicts.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_replay_verdicts.py)."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import replay_verdicts as V

d = tempfile.mkdtemp()
P, L = os.path.join(d, 'pending'), os.path.join(d, 'ledger.jsonl')
row = lambda t, checks: {'tool': 'mcp__hearthbot__post_message', 'input': {'text': t}, 'text': json.dumps({'text': t}),
                         'refused': checks, 'why': {c: 'refusal text' for c in checks}}
rows = [row('a', ['wording']), row('b', ['wording', 'weak-spot']), row('c', []), row('d', ['relay-choices-error'])]
found = V.refusals(rows)
# every refusal counts, one per (check, attempt); an attempt nothing refuses and a crashed check are not refusals
assert len(found) == 3 and len({k for k, _, _ in found}) == 3
assert V.item_key('wording', 'x', {'text': 'a'}) == V.item_key('wording', 'x', {'text': 'a'}) != V.item_key('weak-spot', 'x', {'text': 'a'})
b, path = V.write_batch(found, P)
assert json.load(open(path))['batch'] == b and len(json.load(open(path))['items']) == 3
keys = [i['key'] for i in json.load(open(path))['items']]


def session(brief, answer):
    f = os.path.join(d, f's{len(os.listdir(d))}.jsonl')
    with open(f, 'w') as h:
        h.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'a', 'name': 'Agent', 'input': {'prompt': brief}}]}}) + '\n')
        h.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'a', 'content': answer}]}}) + '\n')
    return f


# a keyed reviewer's verdicts count, only for its own batch's keys
s = session(f'Replay review key: {b}', f'{keys[0]}: rightful\n{keys[1]} - Wrongful, plain status\n0123456789ab: rightful')
assert V.reviewed([s], P) == {keys[0]: 'rightful', keys[1]: 'wrongful'}
# no key, an unknown batch, or a refused Agent call count for nothing
assert V.reviewed([session('Judge these.', f'{keys[0]}: rightful')], P) == {}
assert V.reviewed([session('Replay review key: ffffffffffff', f'{keys[0]}: rightful')], P) == {}
# the ledger keeps the latest verdict per key
V.record({keys[0]: 'wrongful'}, L); V.record({keys[0]: 'rightful', keys[2]: 'wrongful'}, L)
assert V.ledger(L) == {keys[0]: 'rightful', keys[2]: 'wrongful'}
assert V.ledger(os.path.join(d, 'missing.jsonl')) == {}
print('replay_verdicts tests passed')
