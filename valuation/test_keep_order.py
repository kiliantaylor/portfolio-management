"""Tests for keep_order.py: shared keys keep the saved order, values never change, format_check sees no key-order change."""
import copy, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import format_check as fc, keep_order as ko

dump = lambda x: json.dumps(x, indent=1).encode()
old = {'forward': {'AVGO': {'symbol': 'AVGO', 'spot': 1, 'whisper': 2, 'sbc': 3, 'note': 'x', 'cal': 4, 'reason': 'failed'}},
       'rows': [{'id': 'a', 'p': 1, 'q': 2}, {'id': 'b', 'p': 1, 'q': 2}]}
new = copy.deepcopy(old); e = new['forward']['AVGO']
for k in ('whisper', 'sbc', 'note', 'reason'): e.pop(k)  # forward_whisper: pop, then update back without sbc
e.update(whisper=5, note='y', extra=9)
new['rows'] = [{'q': 3, 'p': 1, 'id': 'b'}, {'id': 'a', 'p': 1, 'q': 2}, {'id': 'c', 'z': 1}]
assert any('key order' in p for p in fc.problems('t.json', dump(old), dump(new)))  # the incident
got = ko.like(old, new)
assert got == new
assert list(got['forward']['AVGO']) == ['symbol', 'spot', 'whisper', 'note', 'cal', 'extra']
assert not any('key order' in p for p in fc.problems('t.json', dump(old), dump(got)))
# a key dropped one night and back the next: HEAD has it in the middle, the disk copy lacks it
head = {'a': 1, 'k': 2, 'b': 3}; back = {'a': 1, 'b': 3, 'k': 4}
assert list(ko.like(head, back)) == ['a', 'k', 'b']
# not in git: the file on disk sets the order; no file: new as it is
d = tempfile.mkdtemp(); p = os.path.join(d, 'x.json')
assert ko.ordered(p, {'b': 1, 'a': 2}) == {'b': 1, 'a': 2}
json.dump({'a': 1, 'b': 1}, open(p, 'w'))
assert list(ko.ordered(p, {'b': 1, 'a': 2})) == ['a', 'b']
# the real log, reversed in every entry, comes back in HEAD's order
real = os.path.join(fc.ROOT, 'valuation', 'data', 'preprint_log.json'); H = ko.committed(real)
if H:
    rev = lambda x: {k: rev(v) for k, v in reversed(list(x.items()))} if isinstance(x, dict) else [rev(v) for v in x] if isinstance(x, list) else x
    assert json.dumps(ko.ordered(real, rev(H))) == json.dumps(H)
print('test_keep_order: all passed')
