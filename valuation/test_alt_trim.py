"""Tests for alt_trim.py (Kilian card 2026-12-17 'Delete them')."""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alt_trim
fails = 0
def check(ok, msg):
    global fails
    print(('ok   ' if ok else 'FAIL ') + msg); fails += 0 if ok else 1

dec = {'item': 'x', 'question': 'Q1', 'decided': {'by': 'Kilian', 'card': 'cmsg_1', 'chose': 'A'}, 'options': [{'label': 'A', 'alt': 'a1'}, {'label': 'B', 'booked': True}]}
opn = {'item': 'y', 'question': 'Q2', 'status': 'open', 'options': [{'label': 'C', 'alt': 'a1'}]}
d = {'judgment_calls_for_kilian': [dec, opn],
     'judgment_alternatives': [
        {'item': 'x', 'alternatives': [{'aid': 'a1', 'build': 'b', 'patch_before_rule': [1]}, {'aid': 'a2', 'build': 'c'}],
         'dropped_alternatives': [{'build': 'old'}], 'dropped_2026_11_18': 'note', 'rejected_alternatives': [{'build': 'r', 'rejected': 'too big', 'source': 'src 1', 'patch': [1]}]},
        {'item': 'y', 'alternatives': [{'aid': 'a1', 'build': 'e', 'rebased_2026_11_24': 'n'}]},
        {'item': 'z', 'alternatives': [{'aid': 'a1', 'build': 'f'}]}]}
r = alt_trim.trim(d, utc='T')
X, Y, Z = d['judgment_alternatives']
check(X['alternatives'] == [] and X['settled']['dropped'] == 2 and X['settled']['cards'] == ['Q1'], 'answered item settled, alternatives removed')
check('dropped_alternatives' not in X and 'dropped_2026_11_18' not in X and 'rejected_alternatives' not in X and X['rejected_notes'] == [{'build': 'r', 'why': 'too big', 'source': 'src 1'}], 'set-aside lists removed, rejected kept as a one-line note')
check(len(Y['alternatives']) == 1 and 'rebased_2026_11_24' not in Y['alternatives'][0] and 'settled' not in Y, 'open-card item kept, old copy removed')
check(len(Z['alternatives']) == 1 and 'settled' not in Z, 'item with no card kept')
check('alt' not in dec['options'][0] and opn['options'][0]['alt'] == 'a1', 'answered card loses its link, open card keeps it')
check(r == dict(settled=1, alternatives=2, set_aside=2, old_fields=2, links=1, rejected=1), f'counts {r}')
X['alternatives'].append({'aid': 'a3', 'build': 'new evidence'})
alt_trim.trim(d, utc='T2')
check(len(X['alternatives']) == 1 and X['settled']['utc'] == 'T', 'an alternative added after settling (new evidence) is kept')
raw = b'{\n "a": [\n  1\n ]\n}'
check(alt_trim.dump(json.loads(raw), raw) == raw, 'file form kept')
print('FAILED' if fails else 'all passed'); sys.exit(1 if fails else 0)
