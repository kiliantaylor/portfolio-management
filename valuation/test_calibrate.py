"""Synthetic checks for calibrate.py (no network, nothing written). Run: python3 test_calibrate.py
2026-12-01: our pre-print EPS is lifted by our usual miss (whisper estimator), only from prints before the date, and the pre-print
scorecard compares against the whisper only (Zacks consensus is no longer a comparator)."""
import os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'routines')]
import calibrate as cb
cb.POOL_MIN = 3  # synthetic pools are small; the live gate is checked below

ok = 0
def check(cond, msg):
    global ok
    assert cond, msg; ok += 1; print('ok ', msg)

def row(sym, d, ours, act, **k): return dict(symbol=sym, date=d, ours_eps=ours, actual_eps=act, whisper_eps=k.pop('w', ours), **k)
R = {'A 2026-10-01': row('A', '2026-10-01', 1.00, 1.10), 'B 2026-10-02': row('B', '2026-10-02', 2.00, 2.10),
     'C 2026-10-03': row('C', '2026-10-03', 1.00, 1.20), 'D 2026-10-04': row('D', '2026-10-04', 1.00, 0.50, ours_late=True),
     'E 2026-10-05': row('E', '2026-10-05', 1.00, 3.00, ours_check=True), 'F 2026-12-20': row('F', '2026-12-20', 1.00, 9.00)}
f = cb.factor(R, 'X', '2026-12-01')
check(f['pooled_n'] == 3 and same.float_eq(f['c'], 0.10), 'pooled median of clean prints before D only: late, flagged and later prints left out (+10%)')
check(cb.factor(R, 'X', '2026-10-03')['c'] is None, 'fewer than 3 prints before D: no calibration (refused)')
R2 = dict(R, **{f'A 2026-11-0{i}': row('A', f'2026-11-0{i}', 1.0, 1.0 + 0.3 * i / 3) for i in (1, 2, 3)})
f2 = cb.factor(R2, 'A', '2026-12-01')
check(f2['own_n'] == 4 and same.float_eq(f2['own'], 0.15) and same.float_eq(f2['c'], (0.5 * f2['own'] + 0.5 * f2['pooled'])), '1/2 own median of the last 4 + 1/2 pooled')
check(cb.calibrated(R, 'X', '2026-12-01', 2.0)[0] == 2.2, 'calibrated = ours x (1 + c)')
check(cb.calibrated(R, 'X', '2026-12-01', -0.38)[0] is None, 'a loss is not scaled (would push it further from break-even)')
check(cb.miss(row('G', '2026-10-01', 1.0, 2.0, actual_ex_marks=1.5)) == 0.5, 'equity marks out of the actual')

import preprint_log as pl
L = dict(rows={k: dict(r, w=None) if False else r for k, r in R.items()})
L['rows']['C 2026-10-03']['whisper_eps'] = 1.25
sc = pl.scorecard(L)
check(sc['comparator'] == 'whisper' and all('zacks' not in k for x in sc['rows'] for k in x), 'scorecard compares to the whisper only, no Zacks column')
c = next(x for x in sc['rows'] if x['key'] == 'C 2026-10-03')
check(c['hit'] is True and c['ours_cal'] is None, 'side of the whisper scored; no calibration with only 2 prints before it')
cb.POOL_MIN = 40
f3 = cb.factor(R, 'X', '2026-12-01')
check(f3['c'] is None and same.float_eq(f3['measured'], 0.10) and 'needs 40' in f3['basis'], 'under 40 clean prints: nothing applied, measured miss reported (refused before 40)')
import preprint_log as _pl
check(cb.POOL_MIN == _pl.TARGET_N, 'gate = the pre-print log target')
print(f'{ok} checks passed')
