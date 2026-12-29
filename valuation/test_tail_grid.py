"""tail_grid.json holds what model_engine.py's own solver gives, to the last bit, and a wrong or missing file changes nothing.
Run: python3 valuation/test_tail_grid.py            after a change to the solver or the tail constants: python3 valuation/test_tail_grid.py --write"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_engine as E

KEY = (E.TAIL_DF_DOWN, E.TAIL_DF_UP, E.TAIL_GRID); FILE = E.TAIL_FILE


def grid(path):
    E.TAIL_FILE = path; E._TG.clear()
    try: return E.tail_shape()[2]
    finally: E.TAIL_FILE = FILE; E._TG.clear()


def full_bisection(p, nu):  # the solver as it was before it stopped at the last float (2026-12-28)
    lo, hi = -1e3, 1e3
    for _ in range(120):
        mid = (lo + hi) / 2
        if E.T_(mid, nu) < p: lo = mid
        else: hi = mid
    return (lo + hi) / 2


solved = grid('/nonexistent')
if '--write' in sys.argv:
    with open(FILE, 'w') as f: f.write(json.dumps(dict(made=list(KEY), g=solved)) + '\n')
assert grid(FILE) == solved, 'tail_grid.json is not what the solver gives: run this file with --write'
for k in range(0, len(solved), 97):
    u = (k + 0.5) / len(solved)
    for nu in KEY[:2]: assert E.Tinv_(u, nu) == full_bisection(u, nu), (u, nu)
with tempfile.TemporaryDirectory() as t:
    p = os.path.join(t, 'g.json')
    for bad in ('', '[]', json.dumps(dict(made=list(KEY), g=[x * 1.001 for x in solved])), json.dumps(dict(made=[1, 2, 3], g=solved)), json.dumps(dict(made=list(KEY), g=solved[:9]))):
        with open(p, 'w') as f: f.write(bad)
        assert grid(p) == solved, bad[:40]
print('ok: tail grid')
