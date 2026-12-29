"""limits.py: who set each limit, and what each holds back in a run (Kilian 2026-12-25). python3 test_limits.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import factor_check, limits as L, sizing_dry
R = L.rows(); consts = {}
assert len({r['id'] for r in R}) == len(R) and all(r['set_by'] in L.WHO and r['holds'] and r['source'] for r in R)
assert not [r['id'] for r in R if L.live(r, consts) == '__missing__'], 'a row points at a setting that is gone'
x = next(r for r in R if r['id'] == 'ai_cap')
assert L.who(x, x['value']).startswith('Kilian') and 'unknown' in L.who(x, 0.6) and 'gone' in L.who(x, '__missing__')  # a changed value is never still called his
assert all("Claude alone" in t for t in L.show(True)) and len(L.show(True)) == sum(r['set_by'] == 'claude' for r in R)


def run(files):
    d = tempfile.mkdtemp()
    for n, j in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True); json.dump(j, open(os.path.join(d, n), 'w'))
    return d


Z = dict(target_weight=dict(A=0.18, B=0.05), cap_weight=dict(A=0.18, B=0.2), invested_total_target=0.9)
tight = run({'review_summary.json': dict(sizing=Z, ai_cap=dict(cap=0.5, share_now=0.52, held_back=dict(NVDA=3), targets_cut={}, new_buys_cut=[]), vol_target=dict(scales_applied=dict(B=0.8))),
             'sizing_breakdown.json': dict(names=dict(T={})), 'T/review.json': dict(decider=dict(marginal=dict(at_last=dict(without_penalty=dict(price=24, shares=5))))),
             'N/allocation.json': dict(caps=dict(stop_budget=0.2, below_beta_return=0.0, brand_new_gate=0.0))})
g = dict(L.held('1999-01-01', tight))
assert set(g) == {'ai_cap', 'stop_budget', 'vol_target', 'turnover_penalty', 'beta_floor', 'brand_new_gate'}, g
assert g['stop_budget'].count('A') == 1 and 'B' not in g['stop_budget'] and 'NVDA' in g['ai_cap'] and '5 sh' in g['turnover_penalty']
assert 'nobody on record' in L.held_text('1999-01-01', tight)                                            # a limit without a row is shown, not hidden
loose = run({'review_summary.json': dict(sizing=dict(Z, cap_weight=dict(A=0.3, B=0.2), invested_total_target=0.6), ai_cap=dict(cap=0.5, share_now=0.3), vol_target=dict(scales_applied=dict(B=1.0)))})
assert L.held('1999-01-01', loose) == [] and L.held('1999-01-01', tempfile.mkdtemp()) == []
c = {}; sizing_dry._set(c, 'cap', '0.6'); assert c == {'cap': 0.6}
print('test_limits: ok')
