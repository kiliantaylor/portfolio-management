"""Tests for backtest_cost_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_backtest_cost_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backtest_cost_check as h
W = lambda p, c: h.check('Write', {'file_path': p, 'content': c})
assert W('/mnt/project-files/x_backtest/run.py', 'def run(fee=6.0):\n    return 1 - fee\n')
assert W('/mnt/project-files/wrds/code/rev_strategy.py', 'pr = v * (1 - half_spread)\n')
assert W('/mnt/project-files/adhoc/a.py', '"""Backtest of momentum."""\ncost_bps = 5\n')
assert h.check('Edit', {'file_path': '/m/sizing_backtest/bt.py', 'old_string': 'a', 'new_string': 'r -= commission'})
assert h.check('Bash', {'command': "cat > /mnt/project-files/adhoc/backtest_x.py <<'E'\nslippage = 0.001\nE"})
T = "cfg = json.load(open('valuation/data/review_settings.json'))['tax']; st = cfg['flat_short_term_rate']\n"
r = W('/mnt/project-files/risk/vol_cap_backtest.py', 'for d in days:\n    sell = w0 - w1\n    cash += sell * px\n'); assert r and 'BACKTEST TAX' in r, r
assert W('/mnt/project-files/risk/vol_cap_backtest.py', T + 'for d in days:\n    sell = w0 - w1\n    tax = max(gain, 0) * st\n    cash += sell * px - tax\n') is None
assert W('/mnt/project-files/risk/vol_cap_backtest.py', 'tax = 0.3\nsell = 1\n')            # a typed rate is not the book's input
assert W('/mnt/project-files/x_backtest/score.py', 'err = (f - a) ** 2\n') is None              # no trades: no tax needed
assert W('/mnt/project-files/x_backtest/run.py', '"""No fees or slippage: Kilian 11-24."""\n# no fee\nr = ret.mean()\n') is None
assert W('/mnt/project-files/valuation/review.py', 'fee_ = 0\n') is None          # not a backtest
assert W('/mnt/project-files/x_backtest/notes.md', 'fee 6') is None
assert h.check('Bash', {'command': 'python3 /mnt/project-files/x_backtest/run.py'}) is None
VT = 'def vt_path(r, T):\n    x = np.minimum(1, T / vol)\n    for t in range(1, 252):\n        x[:, t] = tgt[:, t]\n    return (x * r).sum()\n'
r = W('/mnt/project-files/audit/vol_cap_strength_1130/riskcut.py', VT); assert r and 'BACKTEST TAX' in r, r          # no "sell" word
assert W('/mnt/project-files/audit/vol_cap_strength_1130/riskcut.py', T + VT.replace('return', 'tax = gain * st\n    return')) is None
assert W('/mnt/project-files/audit/vol_cap_strength_1130/analyze_riskcut.py', VT) is None                            # read-only analysis
assert W('/mnt/project-files/valuation/market_dist.py', VT) is None                                                  # not a study
# 2026-12-07: market cap is data, not a position cap; capped-weight and trade studies still need tax.
P = '/mnt/project-files/'
ACC = "cap = P.cap.values\nfor Y in range(2012, 2024):\n    m = np.log(cap / fcf)\n    err = A + k * (m - A) - m_next\n"
assert W(P + 'wrds/code/nonpeer_fcf_leg.py', ACC) is None
r = W(P + 'audit/x/capped.py', 'cap = 0.15\nfor t in range(n):\n    x = min(x, cap)\n'); assert r and 'BACKTEST TAX' in r, r
r = W(P + 'wrds/code/mc_vt.py', 'c = P.cap\nfor t in range(n):\n    w = vt_target / vol[t]\n'); assert r and 'BACKTEST TAX' in r, r
r = W(P + 'adhoc/short_holds/run.py', 'U = Q[Q.cap >= 1000]\nfor d in dates:\n    entry = C[d] - C[d0]\n    cap = 1\n'); assert r and 'BACKTEST TAX' in r, r
# 2026-12-07: module names and trim levels are not exposure paths; real trading books that import a module still need tax.
ACC2 = "import blend_weights as bw\nimport exit_multiple_shrink as ems\nD = bw.build_panel()\nfor Y in range(2010, 2025):\n    e = ems.nw(D.lm12 - D.mkt)\n    out.append(dict(share_trim2_drops_any=(D.n > 0).mean()))\n"
assert W(P + 'wrds/code/pe_peer_outlier.py', ACC2) is None
assert W(P + 'wrds/code/acc.py', 'from blend_weights import (build_panel,\n    MEGA)\nD = blend_weights.x if 0 else build_panel()\nfor Y in range(2010, 2025):\n    e = D.lm12 - D.mkt\n') is None
src = os.path.join('/mnt/project-files/wrds/code/pe_peer_outlier.py')
if os.path.exists(src): assert W(src, open(src).read()) is None
r = W(P + 'wrds/code/bw_vt.py', 'import blend_weights as bw\nfor t in range(n):\n    w = vt_target / vol[t]\n'); assert r and 'BACKTEST TAX' in r, r
r = W(P + 'audit/x/imp.py', 'from sizer import target_weights\nfor t in range(n):\n    x = target_weights(t)\n'); assert r and 'BACKTEST TAX' in r, r
r = W(P + 'adhoc/x/tr.py', 'import blend_weights\nfor d in dates:\n    trim = w - band\n'); assert r and 'BACKTEST TAX' in r, r
r = W(P + 'risk/x/t2.py', 'import numpy as np\nfor t in range(n):\n    position = np.minimum(1, s[t])\n    trim2 = 0\n'); assert r and 'BACKTEST TAX' in r, r
assert W(P + 'wrds/code/bw_vt.py', T + 'import blend_weights as bw\nfor t in range(n):\n    w = vt_target / vol[t]\n    tax = g * st\n') is None
print('backtest_cost_check tests passed')
