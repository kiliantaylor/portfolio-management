"""RULES 21: prep_briefs and revise_briefs refuse forecaster briefs for a name with earlier research, or in an update round,
before writing anything (forecaster_guard.refuse_briefs), unless Kilian's tap is recorded. Runs copies of the three scripts
on a scratch run folder. python3 test_prep_briefs.py"""
import json, os, shutil, subprocess, sys, tempfile
SRC = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp(); V = f'{T}/valuation'; os.makedirs(f'{V}/data')
for f in ('prep_briefs.py', 'revise_briefs.py', 'forecaster_guard.py'): shutil.copy(f'{SRC}/{f}', V)
put = lambda rel, o: (os.makedirs(os.path.dirname(f'{V}/runs/{rel}'), exist_ok=True), json.dump(o, open(f'{V}/runs/{rel}', 'w')))
put('2026-11-20/ZZZ/agent_1.json', {'model_inputs': {}}); put('2026-11-20/ZZZ/supervisor.json', {})   # earlier research
run = lambda *a: subprocess.run([sys.executable, *a], cwd=V, capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=SRC))  # the copies run first; other imports from the project

r = run('prep_briefs.py', '2026-12-01', 'ZZZ')
assert r.returncode != 0 and 'RULES 21' in r.stderr, r.stderr[-400:]                     # rerun: refused
assert not os.path.exists(f'{V}/runs/2026-12-01/ZZZ')                                    # nothing written
put('2026-12-01/YYY/update.json', {'base': '2026-11-20'}); put('2026-12-01/YYY/agent_1.json', {}); put('2026-12-01/YYY/supervisor.json', {})
r = run('revise_briefs.py', '2026-12-01', 'YYY')
assert r.returncode != 0 and 'RULES 21' in r.stderr and 'update round' in r.stderr, r.stderr[-400:]   # revision in an update round
assert not os.path.exists(f'{V}/runs/2026-12-01/YYY/round1')                             # nothing moved
json.dump({'2026-12-01/YYY': {'card': 'cmsg_x', 'option': 'Rerun', 'decided_utc': '2026-12-01T16:00:00Z'}}, open(f'{V}/data/forecaster_rerun_ok.json', 'w'))
sys.path.insert(0, V); import forecaster_guard as fg
assert fg.brief_refusal('2026-12-01', 'YYY', runs=f'{V}/runs', approvals_path=f'{V}/data/forecaster_rerun_ok.json') is None  # Kilian's tap
print('test_prep_briefs: ok (revise_briefs too)')
