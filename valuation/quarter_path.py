"""Continuous quarter path for a flow driver whose annual totals are built from evidence (2026-12-15, AVGO AI revenue seam; RULES 8,
quarter_seam.py). Spreading each year at fixed quarter shares restarts the path at every year boundary; this keeps every annual total
exactly and spreads it as one continuous path from the last filed (or built) quarter.

Method: proportional Denton benchmarking (Denton 1971, "Adjustment of monthly or quarterly series to annual totals", JASA 66(333);
IMF Quarterly National Accounts Manual 2017, ch. 6): quarter x_q = I_q * r_q, minimising sum (r_q - r_{q-1})^2 from the anchor
quarter on, subject to each year's quarters summing to its annual total. I_q carries the quarter-timed evidence the build already
books (cuts dated by month, a step from a named quarter) relative to the old even shape; with I = 1 it is the Boot-Feibes-Lisman
first-difference spread. No parameter is chosen: the only inputs are the annual totals, the anchor and the dated timing."""
import numpy as np


def denton(anchor, I, years):
    """New builds: use denton_no_reversal below, which leaves out falls no yearly total asks for.
    anchor: the last known quarter (I = 1 there). I: indicator per forecast quarter. years: [(first index, last index excl, total)]
    on the forecast quarters' own indexing. Returns the forecast quarters (floats)."""
    n = len(I); m = len(years)
    # unknowns r_0..r_{n-1}; objective (r_0 - anchor)^2 + sum (r_q - r_{q-1})^2
    D = np.zeros((n, n)); b = np.zeros(n)
    D[0, 0] = 1; b[0] = anchor
    for q in range(1, n): D[q, q] = 1; D[q, q - 1] = -1
    H = 2 * D.T @ D; g = 2 * D.T @ b
    C = np.zeros((m, n)); t = np.zeros(m)
    for k, (a, e, tot) in enumerate(years):
        C[k, a:e] = I[a:e]; t[k] = tot
    K = np.block([[H, C.T], [C, np.zeros((m, m))]])
    sol = np.linalg.solve(K, np.concatenate([g, t]))
    return [float(i * r) for i, r in zip(I, sol[:n])]


def rounded(x, years, nd=1):
    """Round to nd decimals; the last quarter of each year takes the rounding so the annual total stays exact."""
    out = [round(v, nd) for v in x]
    for a, e, tot in years:
        out[e - 1] = round(tot - sum(out[a:e - 1]), nd)
    return out


def denton_no_reversal(anchor, I, years):
    """denton(), without a fall that nothing asks for (2026-12-24, AVGO fiscal 2029: every quarter fell because the path overshot at the end of
    fiscal 2028, while the source had volumes growing). The underlying ratio r may not fall into or within a year whose average is at or above
    the year before's (first year: the anchor quarter); where a year's total is lower, falls stay allowed. Dated timing in I is untouched.
    Same objective and totals; quarters that would fall are tied, worst first. Stops if a year's total is not reproduced. Use this for new builds."""
    x0 = denton(anchor, I, years); n = len(I); r = [v / i for v, i in zip(x0, I)]; avg = [tot / sum(I[a:e]) for a, e, tot in years]
    barred = [q for k, (a, e, _) in enumerate(years) if avg[k] >= (avg[k - 1] if k else anchor) for q in range(a, e)]
    D = np.eye(n) - np.eye(n, k=-1); b = np.zeros(n); b[0] = anchor; T = np.array([[I[q] if a <= q < e else 0. for q in range(n)] for a, e, _ in years]); tied = []
    while True:
        low = [q for q in barred if q not in tied and r[q] < (r[q - 1] if q else anchor) - 1e-9 * abs(anchor)]  # source: floating-point zero
        if not low: break
        tied.append(min(low, key=lambda q: r[q] - (r[q - 1] if q else anchor)))
        A = np.vstack([T] + [D[q:q + 1] for q in tied]); m = len(A); K = np.block([[2 * D.T @ D, A.T], [A, np.zeros((m, m))]])
        rhs = np.concatenate([2 * D.T @ b, [t for *_, t in years], [anchor if q == 0 else 0. for q in tied]]); r = list(np.linalg.lstsq(K, rhs, rcond=None)[0][:n])
    x = [float(i * v) for i, v in zip(I, r)]
    for a, e, tot in years:
        if round(sum(x[a:e]) - tot, 1): raise ValueError(f'quarters {a}-{e - 1} add to {sum(x[a:e]):.1f}, not {tot}')  # source: the sets keep one decimal ($0.1M)
    return x
