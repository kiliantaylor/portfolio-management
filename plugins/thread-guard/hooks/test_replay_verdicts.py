#!/usr/bin/env python3
"""Tests for replay_verdicts.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_replay_verdicts.py)."""
import testenv  # first: a test never touches the live thread-guard record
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


def session(brief, answer, in_report=False):
    """A session record with one Agent call; the reviewer writes its answer with the Write tool in its own record, or (in_report)
    only in its final report, which the session record does not hold."""
    n = len(os.listdir(d))
    f = os.path.join(d, f's{n}.jsonl')
    with open(f, 'w') as h:
        h.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'a', 'name': 'Agent', 'input': {'prompt': brief}}]}}) + '\n')
        h.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'a', 'content': ('report: ' + answer if in_report else 'done') + f'\nagentId: ag{n}'}]}}) + '\n')
    sub = os.path.join(d, f's{n}', 'subagents'); os.makedirs(sub)
    with open(os.path.join(sub, f'agent-ag{n}.jsonl'), 'w') as h:
        if not in_report:
            h.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'w', 'name': 'Write', 'input': {'file_path': '/x/v.txt', 'content': answer}}]}}) + '\n')
    return f


# a keyed reviewer's verdicts count, only for its own batch's keys
s = session(f'Replay review key: {b}', f'{keys[0]}: rightful\n{keys[1]} - Wrongful, plain status\n0123456789ab: rightful')
assert V.reviewed([s], P) == {keys[0]: 'rightful', keys[1]: 'wrongful'}
# verdicts only in the final report (not in the reviewer's own record) count for nothing
assert V.reviewed([session(f'Replay review key: {b}', f'{keys[0]}: rightful', in_report=True)], P) == {}
# no key, an unknown batch, or a refused Agent call count for nothing
assert V.reviewed([session('Judge these.', f'{keys[0]}: rightful')], P) == {}
assert V.reviewed([session('Replay review key: ffffffffffff', f'{keys[0]}: rightful')], P) == {}
# a verdict holds only for the check code that made the refusal: changing the check or a hooks module it imports
# (directly or not) changes the key; changing an unrelated module does not
h = os.path.join(d, 'hooks'); os.makedirs(h)
w = lambda n, t: open(os.path.join(h, n), 'w').write(t)
w('wording_check.py', 'import cant_check\nimport os, json\n'); w('cant_check.py', 'from helper import x\n'); w('helper.py', 'x = 1\n')
w('weak_spot_check.py', 'y = 1\n')
v0 = V.check_version('wording', h); k0 = V.refusals([row('a', ['wording'])], h)[0][0]
w('weak_spot_check.py', 'y = 2\n')
assert V.check_version('wording', h) == v0 and V.refusals([row('a', ['wording'])], h)[0][0] == k0
w('helper.py', 'x = 2\n')
assert V.check_version('wording', h) != v0 and V.refusals([row('a', ['wording'])], h)[0][0] != k0
v1 = V.check_version('wording', h); w('wording_check.py', 'import cant_check\n# changed\n')
assert V.check_version('wording', h) != v1
assert V.check_version('relay-choices', h) == V.check_version('relay-choices', h)   # a missing module still has a stable version
# a check named by its own module (a refusal "refused by answer_first.py") hashes that module, so its verdicts follow its code
w('answer_first.py', 'z = 1\n'); a0 = V.check_version('answer_first', h)
assert a0 != V.check_version('missing_module', h)
w('answer_first.py', 'z = 2\n'); assert V.check_version('answer_first', h) != a0
assert V.check_version('wording', h) == V.check_version('wording', h)   # MODULES names unchanged

# reach follows imports but not into a stop module (the merge check's list of checks that judge server traffic)
w('replay.py', 'import figure_check\n'); w('figure_check.py', 'x = 1\n'); w('rule_check.py', 'import replay\n')
assert set(V.reach(['rule_check'], h)) == {'rule_check', 'replay', 'figure_check'}
assert set(V.reach(['rule_check'], h, stop=('replay',))) == {'rule_check', 'replay'}

# the ledger keeps the latest verdict per key
V.record({keys[0]: 'wrongful'}, L); V.record({keys[0]: 'rightful', keys[2]: 'wrongful'}, L)
assert V.ledger(L) == {keys[0]: 'rightful', keys[2]: 'wrongful'}
assert V.ledger(os.path.join(d, 'missing.jsonl')) == {}
print('replay_verdicts tests passed')
