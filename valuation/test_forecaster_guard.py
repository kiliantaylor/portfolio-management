"""Tests for forecaster_guard.py (RULES 21). python3 test_forecaster_guard.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forecaster_guard as fg

T = tempfile.mkdtemp(); RUNS = os.path.join(T, 'runs'); APR = os.path.join(T, 'ok.json')


def put(rel, obj):
    p = os.path.join(RUNS, rel); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(obj, open(p, 'w'))


def chk(d, s): return fg.check(d, s, runs=RUNS, approvals_path=APR)


A = dict(model_inputs=dict(g=0.1), sources=[dict(url='u', published='2026-11-01')])
# first full run on a new name, with a revision round: allowed
put('2026-12-02/NEW/round1/agent_1.json', A); put('2026-12-02/NEW/round1/supervisor.json', {})
put('2026-12-02/NEW/agent_1.json', A); put('2026-12-02/NEW/supervisor.json', {})
assert chk('2026-12-02', 'NEW') == [], chk('2026-12-02', 'NEW')
assert fg.brief_refusal('2026-12-02', 'NEW', runs=RUNS, approvals_path=APR) is None
# an update round copied unchanged: allowed
put('2026-12-03/NEW/update.json', dict(base='2026-12-02')); put('2026-12-03/NEW/agent_1.json', A)
assert chk('2026-12-03', 'NEW') == []
# a figure edit in the update round: refused
put('2026-12-03/NEW/agent_1.json', dict(A, model_inputs=dict(g=0.2)))
assert chk('2026-12-03', 'NEW') and 'differs from base' in chk('2026-12-03', 'NEW')[0]
# a source edit is an edit too
put('2026-12-03/NEW/agent_1.json', dict(A, sources=[dict(url='u', published='2026-11-30')]))
assert chk('2026-12-03', 'NEW')
# a forecaster the base does not have: refused
put('2026-12-03/NEW/agent_1.json', A); put('2026-12-03/NEW/agent_2.json', A)
assert any('has no agent_2.json' in x for x in chk('2026-12-03', 'NEW'))
os.remove(os.path.join(RUNS, '2026-12-03/NEW/agent_2.json'))
# a revision round inside an update round: refused, and so are its briefs
put('2026-12-03/NEW/round1/agent_1.json', A)
assert any('revision round' in x for x in chk('2026-12-03', 'NEW'))
assert fg.brief_refusal('2026-12-03', 'NEW', runs=RUNS, approvals_path=APR)
os.remove(os.path.join(RUNS, '2026-12-03/NEW/round1/agent_1.json'))
# a new research round on a name with earlier research: refused, briefs too
put('2026-12-04/NEW/agent_1.json', A)
assert chk('2026-12-04', 'NEW') and 'rerun' in chk('2026-12-04', 'NEW')[0]
assert fg.brief_refusal('2026-12-04', 'NEW', runs=RUNS, approvals_path=APR)
# an approval without a card id or option does not count
json.dump({'2026-12-04/NEW': dict(card='', option='Rerun', decided_utc='x')}, open(APR, 'w'))
assert chk('2026-12-04', 'NEW')
# Kilian's recorded card answer clears that round only
json.dump({'2026-12-04/NEW': dict(card='cmsg_ABCDEFGHIJKL', option='Rerun', decided_utc='2026-12-04T15:00:00Z')}, open(APR, 'w'))
assert chk('2026-12-04', 'NEW') == [] and fg.brief_refusal('2026-12-04', 'NEW', runs=RUNS, approvals_path=APR) is None
put('2026-12-03/NEW/agent_1.json', dict(A, model_inputs=dict(g=0.3)))
assert chk('2026-12-03', 'NEW')
# rounds before ROLLOUT are not judged
put('2026-11-20/OLD/agent_1.json', A); put('2026-11-20/OLD/supervisor.json', {}); put('2026-11-24/OLD/agent_1.json', A)
assert chk('2026-11-24', 'OLD') == []
# scan finds the refused rounds only
r = fg.scan(runs=RUNS, approvals_path=APR)
assert not r['ok'] and all('2026-12-03/NEW' in x for x in r['problems']), r
print('forecaster_guard tests passed')
