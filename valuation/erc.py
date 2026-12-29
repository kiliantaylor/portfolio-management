"""Equal risk contribution (risk parity) weights: the held-name target rule since 2026-12-09 (Kilian card 'Risk parity, no
ceiling' in thread 'Rethink the Kelly sizing rules'; evidence audit/kelly_sizing_1209/report.md: ERC, no ceiling, vol target
on +0.65 pt/yr after tax vs the tangency rule, t 1.5, 2016-24 out of sample +0.86).

weights(names, cov) returns w >= 0 summing to 1 with every name's risk contribution w_i (Sigma w)_i equal. Solved as the
convex problem min 1/2 w'Sigma w - (1/n) sum log w_i (Spinu 2013), whose optimum has w_i (Sigma w)_i = 1/n for all i, by
cyclic coordinate descent with the closed-form root per name, then normalised. Expected returns do not enter."""
import math


def weights(names, cov, tol=1e-12, it=10000):
    """names: list of keys; cov(a, b): covariance. Returns {name: weight}, summing to 1 (empty dict for no names)."""
    n = len(names)
    if n == 0: return {}
    C = [[cov(a, b) for b in names] for a in names]
    w = [1 / math.sqrt(C[i][i]) if C[i][i] > 0 else 1.0 for i in range(n)]
    b = 1.0 / n
    for _ in range(it):
        mv = 0.0
        for i in range(n):
            c = sum(C[i][j] * w[j] for j in range(n) if j != i); a = C[i][i]
            nw = (-c + math.sqrt(c * c + 4 * a * b)) / (2 * a)  # root of a w^2 + c w - b = 0 (w > 0)
            mv = max(mv, abs(nw - w[i])); w[i] = nw
        if mv < tol: break  # tol-ok: solver risk-parity iteration stop
    t = sum(w)
    return {names[i]: w[i] / t for i in range(n)}


def risk_contributions(w, cov):
    """{name: w_i (Sigma w)_i / w'Sigma w}: each name's share of the book variance (sums to 1)."""
    ks = list(w); tv = sum(w[a] * w[b] * cov(a, b) for a in ks for b in ks)
    return {a: w[a] * sum(w[b] * cov(a, b) for b in ks) / tv for a in ks} if tv > 0 else {a: 0.0 for a in ks}
