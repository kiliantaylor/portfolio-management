"""Checks for explain_pre.py on a scratch run folder (never the live runs/): python3 test_explain_pre.py"""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = T; sys.path.insert(0, HERE)
import explain_pre as E, gate_text_split as G
assert E.RUNS == T
U, s = '2026-11-27', 'ZZZ'; gd = E._gd(U, s); os.makedirs(gd); n = 0
open(os.path.join(T, U, s, 'supervisor.json'), 'w').write('{}')
hits = [dict(id=f'h{i}', path=f'memo.p{i}', figure=f'{10 + i}.0', snippet=f'capex {10 + i}.0B',
             old_of=[dict(path=f'drivers.capex{i}', old=10 + i, new=20 + i)]) for i in range(3)]
json.dump(dict(stale=hits, explained={h['id']: dict(why=f'reason {h["id"]}', utc='2026-11-27T10:00Z') for h in hits}),
          open(gd + '/pregate_diff.json', 'w'))


def ok(c, m):
    global n; n += 1
    assert c, m


P = E.pending(U, s); N = len(P); ok(N == 3, 'explanations pending')
E.refuse(U, s); ok(not os.path.exists(gd + '/brief_explain_pre_1.md'), 'RULES 56: unverified go to the round, no separate checker brief')
ok(len(G.explanations(os.path.join(E.RUNS, U, s))) == 3, 'all three go to the round')
E.brief(U, s, P)  # old round folders: a leftover result file is still applied
ids = [e['id'] for e in P]
json.dump(dict(results=[dict(id=i, result='ok', note='t') for i in ids[2:]] + [dict(id=ids[0], result='stale_explained', note='old capex')]),
          open(gd + '/explain_pre_1.json', 'w'))
try: E.refuse(U, s); ok(False, 'must refuse rejected')
except SystemExit as x: ok('rejected 1' in str(x), 'rejected refuses')
ok(not os.path.exists(gd + '/explain_pre_1.json'), 'result consumed')
pd = json.load(open(gd + '/pregate_diff.json'))
ok(ids[0] not in pd['explained'], 'rejected explanation deleted')
ok(any(h['id'] == ids[0] and not h.get('explained') and h.get('explain_rejected') for h in pd['stale']), 'hit open again')
P2 = E.pending(U, s); ok([e['id'] for e in P2] == [ids[1]], 'only the unanswered one pending: %s' % len(P2))
ok(len(G.explanations(os.path.join(E.RUNS, U, s))) == 1, 'verified ones not sent in-round')
# a changed explanation is asked again
pd['explained'][ids[2]]['why'] = 'new words'; json.dump(pd, open(gd + '/pregate_diff.json', 'w'))
ok(ids[2] in [e['id'] for e in E.pending(U, s)], 'changed explanation pending again')
# a result for an explanation that changed after the brief is ignored
json.dump(dict(results=[dict(id=ids[2], result='ok'), dict(id=ids[1], result='ok')]), open(gd + '/explain_pre_1.json', 'w'))
okd, bad = E.apply(U, s); ok(okd == [ids[1]] and not bad, 'stale answer ignored: %s' % okd)
print('test_explain_pre:', n, 'checks ok')
