"""Proper scoring rules used to judge and weight the forecasts (Kilian 2026-09-29: CRPS as the main measure, log score
as a check on the tails).

CRPS(F, x) = integral over y of (F(y) - 1{x <= y})^2 dy. Lower is better, same units as x (we use log price, so it reads
as a return). For a point forecast it is the absolute error; for a spread it rewards mass near the outcome and charges for
spreading too wide. Log score = ln f(x), the log of the density (or bucket probability) the forecast gave to what happened.
Higher is better; it punishes an outcome the forecast called near-impossible without limit, so it is a tail check."""
import math
SQPI = 1 / math.sqrt(math.pi)
Phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
phi = lambda z: math.exp(-z * z / 2) / math.sqrt(2 * math.pi)

def crps_normal(mu, sig, x):
    z = (x - mu) / sig
    return sig * (z * (2 * Phi(z) - 1) + 2 * phi(z) - SQPI)

def log_normal(mu, sig, x):
    z = (x - mu) / sig
    return -0.5 * z * z - math.log(sig) - 0.5 * math.log(2 * math.pi)

def crps_ladder(Ks, p_above, x, lo=None, hi=None):
    """CRPS for a ladder of P(price >= K) at strikes Ks (ascending), in log-price units (x = ln outcome, Ks as prices).
    Between rungs the CDF is linear in ln K; beyond the ends it is 0 / 1 (the ladders span ~0.25x to ~3x spot)."""
    y = [math.log(k) for k in Ks]; F = [1 - p for p in p_above]
    tot = 0.0
    for i in range(len(y) - 1):
        n = 20
        for j in range(n):
            t = (j + 0.5) / n; yy = y[i] + t * (y[i + 1] - y[i]); ff = F[i] + t * (F[i + 1] - F[i])
            tot += (ff - (1.0 if x <= yy else 0.0)) ** 2 * (y[i + 1] - y[i]) / n
    if x < y[0]: tot += (y[0] - x)            # outcome below the ladder: F=0 there, indicator 1
    if x > y[-1]: tot += (x - y[-1])          # above: F=1, indicator 0
    return tot

def log_ladder(Ks, p_above, x_price, floor=1e-4):
    """Log of the probability the ladder gave to the bucket the outcome fell in, per unit of log price (a density)."""
    for i in range(len(Ks) - 1):
        if Ks[i] <= x_price < Ks[i + 1]:
            p = max(p_above[i] - p_above[i + 1], floor)
            return math.log(p / math.log(Ks[i + 1] / Ks[i]))
    return math.log(floor)


def overlap_mean_se(by_date, horizon_days=365):
    """Mean over forecast dates of each date's mean, and a standard error that allows for overlapping horizons (2026-11-30 math
    audit). Daily re-marks of 12-month forecasts share most of their outcome window, so they are not independent: the plain
    s.d. / sqrt(dates) shrank with the number of re-marks. Newey-West (Bartlett) with lag L = the most forecast dates inside any
    horizon window minus 1, the usual fix for overlapping returns (as wrds/code/falling_knife.py, 12 lags on monthly 12m windows).
    Returns (mean, se, n_dates, independent_windows); se is None until the dates span more than one horizon window."""
    import datetime as _dt
    ds = sorted(by_date); dm = [sum(by_date[d]) / len(by_date[d]) for d in ds]
    if not dm: return None, None, 0, 0
    n = len(dm); mu = sum(dm) / n
    t = [_dt.date.fromisoformat(d) for d in ds]
    span = (t[-1] - t[0]).days; windows = span // horizon_days + 1
    L = max(sum(1 for b in t[i:] if (b - a).days < horizon_days) for i, a in enumerate(t)) - 1
    if windows < 2 or n < 2: return mu, None, n, windows
    e = [x - mu for x in dm]
    g = lambda k: sum(e[i] * e[i - k] for i in range(k, n)) / n
    v = g(0) + 2 * sum((1 - k / (L + 1)) * g(k) for k in range(1, min(L, n - 1) + 1))
    return mu, math.sqrt(max(v, 0.0) / n), n, windows
