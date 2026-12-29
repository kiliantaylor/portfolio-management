"""Tests for format_check.py (RULES 58): formatting-only changes are refused, real edits pass."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import format_check as fc

csv_old = b'a,b\r\nXEL,1\r\nABT,2\r\n'
# real row delete keeping CRLF: passes
assert fc.problems('x.csv', csv_old, b'a,b\r\nABT,2\r\n') == []
# same delete but CRLF -> LF: refused
P = fc.problems('x.csv', csv_old, b'a,b\nABT,2\n')
assert any('line endings changed from CRLF to LF' in p for p in P), P
# final newline dropped: refused
assert any('final newline removed' in p for p in fc.problems('x.txt', b'a\nb\n', b'a\nb'))

d = {'b': 1, 'a': {'y': 2, 'x': 3}, 'XEL': 4}
old = json.dumps(d, indent=1).encode()
# key removed, same layout: passes
new_ok = json.dumps({'b': 1, 'a': {'y': 2, 'x': 3}}, indent=1).encode()
assert fc.problems('d.json', old, new_ok) == [], fc.problems('d.json', old, new_ok)
# re-indented: refused
P = fc.problems('d.json', old, json.dumps({'b': 1, 'a': {'y': 2, 'x': 3}}, indent=2).encode())
assert any('JSON indent changed' in p for p in P) and any('whitespace/layout' in p for p in P), P
# key order changed: refused
P = fc.problems('d.json', old, json.dumps({'a': {'x': 3, 'y': 2}, 'b': 1}, indent=1).encode())
assert any('JSON key order changed' in p for p in P), P
# code: a real change passes, a re-spaced line is refused
assert fc.problems('f.py', b'x = 1\ny = 2\n', b'x = 1\ny = 3\n') == []
assert any('whitespace/layout' in p for p in fc.problems('f.py', b'x = 1\ny = 2\n', b'x = 1\ny=2\n'))
# Vistra 2026-12-29: a removed row and an added one hold the same text at another depth: no layout change; a row laid out by hand still is
_d = lambda x: json.dumps(x, indent=1).encode()
_o, _n = _d({'a': {'b': {'why': 'x', 'confidence': 'medium'}}, 'z': 1}), _d({'a': {'why': 'y', 'confidence': 'medium'}, 'z': 1})
assert not fc.problems('f.json', _o, _n), fc.problems('f.json', _o, _n)
assert any('whitespace/layout' in p for p in fc.problems('f.json', _o, _o.replace(b'"z": 1', b'"z":  1')))
# python re-nesting (indent is code) passes
assert fc.problems('f.py', b'x = 1\ny = 2\n', b'if a:\n    x = 1\n    y = 2\n') == []
# new file: nothing to compare
assert fc.problems('n.py', None, b'x\n') == []
print('test_format_check: all passed (format-only changes refused)')

# 2026-12-15: a removed row is not a key-order change; a real reorder inside a kept row still is
o = b'{"d": [{"id": "a", "x": 1}, {"id": "b", "x": 2}, {"id": "c", "x": 3}]}\n'
n = b'{"d": [{"id": "a", "x": 1}, {"id": "c", "x": 3}]}\n'
assert not any('key order' in p for p in fc.problems('t.json', o, n)), fc.problems('t.json', o, n)
n2 = b'{"d": [{"id": "a", "x": 1}, {"x": 3, "id": "c"}]}\n'
assert any('key order' in p for p in fc.problems('t.json', o, n2))

# a nested object appended after a key: its closing '}' at a new depth pairs with the old closer; not layout (INTC 11-24 fix 2026-12-16)
o = b'{\n "a": {\n  "x": 1\n }\n}\n'
n = b'{\n "a": {\n  "x": 1\n },\n "b": {\n  "y": [\n   2\n  ]\n }\n}\n'
assert not any('whitespace' in p for p in fc.problems('t.json', o, n)), fc.problems('t.json', o, n)
o = b'{\n "a": [1, 2]\n}\n'; n = b'{\n  "a": [1, 2]\n}\n'
assert any('whitespace' in p for p in fc.problems('t.json', o, n))

# 2026-12-17 (INTC 12-09 card list): list items match by content, never by position alone
def ko(o, n): return [p for p in fc.problems('t.json', json.dumps(o, indent=1).encode(), json.dumps(n, indent=1).encode()) if 'key order' in p]
A, B, C = {'item': 'a', 'q': 1, 'w': 2}, {'item': 'b', 'r': 1, 's': 2}, {'item': 'c', 't': 1, 'u': 2}
assert not ko({'d': [A, B, C]}, {'d': [C, A, B]})  # a card moved, same length: not a key-order change
assert not ko({'d': [A, B, C]}, {'d': [A, dict(C, t=9), dict(B, r=7)]})  # moved and edited (identity key)
assert ko({'d': [A, B, C]}, {'d': [C, A, {'s': 2, 'r': 1, 'item': 'b'}]})  # moved, and a real key reorder inside a row: caught
X, Y, Z = {'p': 1, 'q': 2}, {'p': 3, 'q': 4}, {'p': 5, 'q': 6}  # no identity key
assert not ko({'d': [X, Y, Z]}, {'d': [Z, X, Y]})  # moved, same length
assert not ko({'d': [X, Y]}, {'d': [{'v': 0, 'k': 1}, X, Y]})  # inserted at the top
assert not ko({'d': [X, Y]}, {'d': [X, {'p': 9, 'q': 4}]})  # edited in place
assert ko({'d': [X, Y]}, {'d': [X, {'q': 9, 'p': 3}]})  # edited in place and keys reordered: caught
assert ko({'d': [X, Y, Z]}, {'d': [{'q': 6, 'p': 5}, X, Y]})  # moved row with reordered keys still equal in content: caught
assert ko({'d': [A, B]}, {'d': [{'q': 1, 'w': 2, 'item': 'a'}, B]})  # whole-row reorder at the same place: caught
# duplicate identity keys fall back to content matching (no false pair)
D1, D2 = {'name': 'x', 'v': 1, 'z': 0}, {'name': 'x', 'v': 2, 'z': 0}
assert not ko({'d': [D1, D2]}, {'d': [D2, D1]})
print('test_format_check: list items match by content (2026-12-17)')

# the saved texts of many files, from one git: the same as asked one by one (a new file, an empty one, a name with a space, one outside git's order)
import subprocess, tempfile
keep, fc.ROOT = fc.ROOT, tempfile.mkdtemp(); g = lambda *a: subprocess.run(['git', '-C', fc.ROOT, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True)
T = {'a.txt': b'one\n', 'b c.txt': b'x blob 3\n\nHEAD:a.txt missing\n', 'empty.txt': b'', 'é.bin': bytes(range(256))}
for n, t in T.items():
    with open(os.path.join(fc.ROOT, n), 'wb') as f: f.write(t)
g('init', '-q'); g('add', '-A'); g('commit', '-qm', 'x')
P = [os.path.join(fc.ROOT, n) for n in ('é.bin', 'new.txt', 'b c.txt', 'empty.txt', 'a.txt')]
assert fc.heads(P) == {p: fc.head_bytes(p) for p in P} == {p: T.get(os.path.basename(p)) for p in P} and fc.heads([]) == {}
with open(P[4], 'wb') as f: f.write(b'one\r\n')
assert fc.check_paths(P) and not fc.check_paths(P[:4]); fc.ROOT = keep
print('test_format_check: many saved texts from one git (2026-12-25)')
