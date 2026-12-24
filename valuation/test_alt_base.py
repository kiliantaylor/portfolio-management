"""Tests for alt_base.py (Kilian 2026-11-25: alternatives follow the booked build). python3 test_alt_base.py"""
import copy, json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = T
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alt_base as AB
AB.RUNS = T
N = [0]


def ok(c, m):
    N[0] += 1
    if not c: sys.exit(f'FAIL {m}')


LAB = [f'Q{q} FY{y}' for y in (2026, 2027, 2028, 2029) for q in (1, 2, 3, 4)]


def mk(booked, alts, extra=None):
    RI = dict(quarters=dict(labels=LAB, actual=7), drivers=[dict(id='x', quarters=list(booked))] + (extra or []))
    return dict(model=dict(reconciled_inputs=RI), judgment_alternatives=[dict(item='x', alternatives=alts)])


def put(D, d):
    os.makedirs(os.path.join(T, D, 'SYM'), exist_ok=True); json.dump(d, open(os.path.join(T, D, 'SYM', 'supervisor.json'), 'w'))


B0 = [10.0 * (i + 1) for i in range(16)]
alt = lambda v, build='FY29 +40', a=8: dict(aid='a1', build=build, patch=[dict(path=f'drivers[id=x].quarters[{a}:16]', value=list(v))])
P = 'drivers[id=x].quarters[8:16]'

# 1. first sight: stamped on today's booked values, nothing to report
v0 = B0[8:12] + [x + 10 for x in B0[12:16]]
d = mk(B0, [alt(v0)]); r = AB.follow(d)
ok(r['stamped'] == 1 and not r['followed'] and not r['moved'], 'first stamp clean')
ok(d['judgment_alternatives'][0]['alternatives'][0]['base_at'][P]['booked'] == B0[8:16], 'stamp holds booked')
ok(AB.follow(d)['stamped'] == 0, 'second run keeps the stamp')

# 2. booked FY28 moves: the copied quarters follow, the alternative's own FY29 quarters are untouched and not flagged
B1 = list(B0); B1[8:12] = [91.0, 101.0, 111.0, 121.0]
d['model']['reconciled_inputs']['drivers'][0]['quarters'] = list(B1)
r = AB.follow(d); a = d['judgment_alternatives'][0]['alternatives'][0]
ok(len(r['followed']) == 1 and r['followed'][0]['quarters'] == LAB[8:12], 'copied quarters followed')
ok(a['patch'][0]['value'][:4] == B1[8:12] and a['patch'][0]['value'][4:] == v0[4:], 'patch rewritten only on the copies')
ok(not r['moved'] and not AB.problems(d), 'no refusal when only copies moved')

# 3. booked FY29 moves under the alternative's own values: cut 3 (Kilian card 2026-12-15) rebases them by their ratio to the
#    booked values they were built on, never a refusal; problems() does not write
B2 = list(B1); B2[12:16] = [x - 5 for x in B1[12:16]]
d['model']['reconciled_inputs']['drivers'][0]['quarters'] = list(B2)
ok(not AB.problems(d), 'own values on moved booked values are rebased, not refused')
ok(a['patch'][0]['value'][4:] == v0[4:], 'problems() does not write')
r = AB.follow(d); ok(not r['moved'] and r['followed'][-1]['quarters'] == LAB[12:16], 'rebased quarters reported as followed')
ok(all(x == v * n / o for x, v, n, o in zip(a['patch'][0]['value'][4:], v0[4:], B2[12:16], B1[12:16])), 'rebased by v x new/old booked')
ok(not AB.follow(d)['moved'] and not AB.follow(d)['followed'], 'settled on the next run')

# 4. multiplied through by one factor with the booked series: clean
# ... and a uniform re-scale that matches the booked move is clean
d5 = mk(B0, [alt(v0)]); AB.follow(d5)
d5['model']['reconciled_inputs']['drivers'][0]['quarters'] = [round(x * 0.978, 4) for x in B0]
d5['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'] = [round(x * 0.978, 4) for x in v0]
r = AB.follow(d5); ok(not r['moved'] and not r['followed'], 're-scale with the booked series is clean')

# 5. rebuilding the patch clears it and re-stamps on today's values
a['patch'][0]['value'] = B2[8:12] + [x + 10 for x in B2[12:16]]
r = AB.follow(d); ok(not r['moved'] and a['base_at'][P]['booked'] == B2[8:16], 'rewritten patch re-stamped')

# 6. typed figures the build text states are source levels: fine on any booked build, never flagged
lv = lambda v, build, a=8: mk(B0, [alt(v, build, a)])
def moved_after(d, booked):
    AB.follow(d); d['model']['reconciled_inputs']['drivers'][0]['quarters'] = list(booked); return AB.problems(d)
BM = [x + 3 for x in B0]
ok(not moved_after(lv([0.73] * 8, '0.73 every FY28-FY29 quarter (Q3 call)'), BM), 'flat stated level not flagged')
ok(not moved_after(lv([0.5945] * 8, 'Q3 FY26 filed-derived 59.45% held'), BM), 'percent level not flagged')
ok(not moved_after(lv([7.344] * 4 + [8.028] * 4, 'MS bars x 0.60%: FY28 $7.344B, FY29 $8.028B'), BM), 'per-year levels not flagged')
ok(not moved_after(lv([70.0, 75.0, 85.0, 88.0, 100.0, 110.0, 120.0, 131.5], "CY2027 at Morgan Stanley's $318B, CY2028 $461.5B"), BM), 'stated year totals not flagged')
ok(not moved_after(lv([0.42] * 8, 'Google own TPUs with Meta 1.0 GW: 52.6 / 125.05'), BM), 'a written-out quotient states its result')
ok(not moved_after(lv([0.0] * 8, 'ACIE set to 0 as a separate driver'), BM), 'zeros are a level')
ok(not moved_after(lv([0.3461] * 8, 'capex held at the Q4 CY2028 level (the round-1 carry)'), BM), 'flat but not stated: rebased (cut 3)')
ok(not moved_after(lv(v0, 'Australia: 1 GW fitted in FY29 (+$40B)'), BM), 'worked out from the base: rebased (cut 3)')
ok(not moved_after(lv([70.0, 75.0, 85.0, 88.0] + [x + 10 for x in B0[12:16]], 'FY28 at $318B; FY29 +40'), BM), 'unstated year rebased (cut 3)')
ok(not hasattr(AB, 'confirm'), 'no way to explain a flag away')
for k in list(os.listdir(T)): __import__('shutil').rmtree(os.path.join(T, k))

# 7. first sight with history: a copy that went stale in an earlier round is found (the NVDA case), through a x0.978 re-base
put('2026-11-17', mk(B0, [alt(v0, 'FY29 +40 [re-based 2026-11-18 on picks]')]))
put('2026-11-20', mk(B1[:12] + B2[12:], [alt(v0, 'FY29 +40 [re-based 2026-11-18 on picks]')]))          # booked moved, patch not rebuilt
cur = mk([round(x * 0.978, 4) for x in B1[:12] + B2[12:]], [alt([round(x * 0.978, 1) for x in v0], 'FY29 +40 [re-based 2026-11-24 x0.978]')])
r = AB.follow(cur, '2026-11-24', 'SYM')
ok(len(r['followed']) == 1 and r['followed'][0]['quarters'] == LAB[8:16] and r['followed'][0]['since'] == '2026-11-17', 'stale copy and own values follow from history')
ok(not r['moved'], 'own values on the old base rebased from history (cut 3)')
ok(cur['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'][:4] == cur['model']['reconciled_inputs']['drivers'][0]['quarters'][8:12], 'copies now booked')
# without history it would have been stamped clean: the history is what finds it
ok(not AB.follow(mk([round(x * 0.978, 4) for x in B1[:12] + B2[12:]], [alt([round(x * 0.978, 1) for x in v0])]))['moved'], 'no history, no finding')

# 8. scope: scale / add patches and single numbers carry no stamp; a rolled quarter grid re-stamps
d8 = mk(B0, [dict(aid='a1', build='s', patch=[dict(path=P, scale=1.1)]), dict(aid='a2', build='n', patch=[dict(path='drivers[id=x].quarters[9]', value=5.0)])])
ok(AB.follow(d8)['stamped'] == 0 and 'base_at' not in d8['judgment_alternatives'][0]['alternatives'][0], 'scale and scalar patches not stamped')
d9 = mk(B0, [alt(v0)]); AB.follow(d9)
d9['model']['reconciled_inputs']['quarters']['labels'] = LAB[4:] + ['Q1 FY2030', 'Q2 FY2030', 'Q3 FY2030', 'Q4 FY2030']
d9['model']['reconciled_inputs']['drivers'][0]['quarters'] = [x + 3 for x in B0]
r = AB.follow(d9); ok(not r['moved'] and not r['followed'], 'year roll re-stamps')

# 9. rounding: 64282.8 is a copy of 64282.75
ok(AB._eq(64282.8, 64282.75) and not AB._eq(64282.8, 64283.0) and AB._eq(55192, 55192.0), 'written-precision equality')
ok(AB._factor([9.78, 19.56], [10.0, 20.0]) is not None and AB._factor([9.78, 19.0], [10.0, 20.0]) is None, 'uniform factor')
print(f'OK {N[0]} checks')
