"""mode_for: an old last full run is a flag, never a stop (Kilian 2026-12-21). Run: python3 test_mode_for.py"""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import name_update as N
fails = 0
def ok(c, m):
    global fails
    print(('ok   ' if c else 'FAIL ') + m); fails += not c
def setup(rs, updates=(), dm=False, leg=True):
    N.rounds = lambda s, before=None: list(rs)
    N.is_update = lambda d, s: d in updates
    N.driver_model = lambda s, rs=None: dm
    sys.modules['combine'] = types.SimpleNamespace(model_leg=lambda d, s, k: ({'kind': 'driver_set'}, '') if leg else (None, 'no model set'))
U = '2026-12-21'
setup(['2026-08-23'])  # 120 days, no driver model
m, why, fl = N.mode_for('X', U, [])
ok(m == 'update' and any('120 days old' in f and 'not a stop' in f for f in fl), f'no driver model, 120 days -> update with the age flag ({m}, {fl})')
setup(['2026-08-23'], leg=False)
m, why, fl = N.mode_for('X', U, [])
ok(m == 'build' and any('120 days old' in f for f in fl), 'no model set, 120 days -> build with the age flag')
setup(['2026-12-01'], updates={'2026-12-01'})  # only update rounds: no full run at all
ok(N.mode_for('X', U, [])[0] == 'full', 'no full run at all, no driver model -> full (unchanged)')
setup(['2026-12-01'])
ok(N.mode_for('X', U, [dict(form='8-K', items='4.02')])[0] == 'full', 'non-reliance notice, no driver model -> full (unchanged)')
setup(['2026-08-23'], dm=True)
m, why, fl = N.mode_for('X', U, [])
ok(m == 'update' and any('120 days old' in f for f in fl), 'driver model, 120 days -> update with the flag (unchanged)')
setup(['2026-12-01'], updates={'2026-12-01'}, dm=True)
m, why, fl = N.mode_for('X', U, [])
ok(m == 'update' and any(f.startswith('no gate-clean full run') for f in fl) and not any('None' in f for f in fl), 'driver model, no full run -> flag says so, no "None days"')
setup(['2026-12-01'])
ok(N.mode_for('X', U, []) [2] == [], 'fresh full run -> no flag')
print('all passed' if not fails else f'{fails} failed'); sys.exit(1 if fails else 0)
