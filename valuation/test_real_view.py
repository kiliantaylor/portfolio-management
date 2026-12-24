"""Synthetic checks for real_view.py's guided-quarter layer (no network, nothing written). Run: python3 test_real_view.py"""
import os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'routines')]
import real_view as rv, guide_call_log as gl

ok = 0
def check(cond, msg):
    global ok
    assert cond, msg; ok += 1; print('ok ', msg)

def per(i, lo, hi, a, pct): return dict(period=f'Q{i} FY2026', first_guide_low=lo, first_guide_high=hi, actual=a, actual_vs_mid_pct=pct)
REV_FRAC = [per(i, 95, 105, 100 * (1 + b), b) for i, b in enumerate((0.02, 0.04, 0.06, 0.08), 1)]
REV_PCT = [dict(p, actual_vs_mid_pct=p['actual_vs_mid_pct'] * 100) for p in REV_FRAC]
EPS = [per(i, 0.06, 0.10, 0.08 + d, None) for i, d in enumerate((0.10, 0.20, 0.15, 0.30), 1)]  # revenue actuals 102..108
def RI(rev, eps=True):
    g = [dict(metric='Revenue', fy='Q1-2027', guide_low=95, guide_high=105, track_record=dict(granularity='quarterly', periods=rev))]
    if eps: g.append(dict(metric='Non-GAAP EPS', fy='Q1 FY2027', guide_low=0.06, guide_high=0.10, track_record=dict(granularity='quarterly', periods=EPS)))
    return dict(guidance_check=g)
base = dict(q1_rev=100.0, q1_eps=0.20)
g = rv.guided_quarter('X', {}, RI(REV_FRAC), 'Q1 FY2027', base)
check(g and same.float_eq(g['q1_rev'], 105.0), "guided quarter: booked x (1 + median beat of the last 4, +5%); labels 'Q1-2027' and 'Q1 FY2027' match")
import statistics
m = statistics.median(d / (100 * (1 + b)) for d, b in zip((0.10, 0.20, 0.15, 0.30), (0.02, 0.04, 0.06, 0.08)))
check(same.float_eq(g['q1_eps'], (0.20 + round(m * 100, 4))), 'EPS: + median EPS-guide beat per $ of revenue x this quarter revenue, not a % of a small guide')
check(same.float_eq(rv.guided_quarter('X', {}, RI(REV_PCT), 'Q1 FY2027', base)['q1_rev'], 105.0), 'a record written in percent (5 = +5%) reads the same (refused before: +500%)')
g2 = rv.guided_quarter('X', {}, RI(REV_FRAC, eps=False), 'Q1 FY2027', base)
check(same.float_eq(g2['q1_eps'], 0.21) and 'no EPS guide' in g2['eps_how'], 'no EPS guide: EPS moves with revenue')
check(rv.guided_quarter('X', {}, RI(REV_FRAC[:3]), 'Q1 FY2027', base) is None, 'fewer than 4 guided quarters: no guided layer')
check(rv.guided_quarter('X', {}, RI(REV_FRAC), 'Q2 FY2027', base) is None, 'no guide for this quarter: no guided layer')
print(f'{ok} checks passed')
