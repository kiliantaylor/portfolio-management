"""One joint mean-variance solve for the whole book (Kilian 2026-09-29: "solve as one portfolio against the factor model").

    maximize   sum_i w_i (mu_i - rf)  -  (gamma / 2) w' Sigma w           (gamma = 4: quarter Kelly)
    subject to lo_i <= w_i <= cap_i      (cap: stop budget; 0 when the entry gate fails;
                                          held names in holdings mode are fixed at their current weight, lo = cap)
               sum_i w_i <= budget        (what the account plus new cash can buy; the rest earns rf in T-bills)

w are shares of total wealth, mu_i the conviction-adjusted 1Y expected return (conviction.py), Sigma_ij = rho_ij s_i s_j
with s_i the s.d. of the name's blended 1Y distribution and rho_ij from the recalibrated factor model (riskcal.py).
Solved by projected gradient ascent (box + budget projection by bisection), in numpy."""
import home_guard; home_guard.check(__file__)  # RULES 37: no sizing run from a copy of the project folder (dry runs: sizing_dry.py)
def solve(mu, rf, C, gamma, lo, hi, budget):
    """mu: list of expected returns; C: covariance (list of lists); returns (w, info). numpy since 2026-10-21 (Kilian 'yes'):
    ~100 names enter the solve and allocate.py's position-limit loop re-solves it ~n^2/2 times."""
    import numpy as np
    A = np.asarray(C, float); ex = np.asarray(mu, float) - rf; lo_ = np.asarray(lo, float); hi_ = np.asarray(hi, float)
    def proj(v):
        w = np.minimum(np.maximum(v, lo_), hi_)
        if w.sum() <= budget + 1e-12: return w
        a, b = float((v - hi_).min()) - 1, float(v.max()) + 1
        for _ in range(100):
            t = (a + b) / 2
            a, b = (t, b) if np.minimum(np.maximum(v - t, lo_), hi_).sum() > budget else (a, t)
        return np.minimum(np.maximum(v - b, lo_), hi_)
    L = float(np.abs(A).sum(axis=1).max()) * gamma; step = 1.0 / L
    w = proj(np.zeros(len(ex)))
    for it in range(20000):
        nw = proj(w + step * (ex - gamma * (A @ w)))
        d = float(np.abs(nw - w).max()); w = nw
        if d < 1e-10: break
    cw = A @ w; tv = float(w @ cw)
    return [float(x) for x in w], dict(iterations=0, penalty=0.0, variance=tv)
