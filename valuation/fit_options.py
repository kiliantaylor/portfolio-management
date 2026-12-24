"""Fall-through estimates from filed y/y pairs, built one way only (Kilian 2026-12-15, INTC client margin: "i need you to not do
this at all, not just not serve it to me"; "i doubt all these options have the same evidentiary merit").

Card and model builders that size an incremental margin (operating-income change per revenue-dollar change) from filed y/y pairs
call this module instead of writing their own fit, so these can't happen:
  - two estimators on one item (OLS with a drift term vs through the origin): only `slope` exists, through the origin, because a
    cost model with fixed cost held has no drift term;
  - a rounded fit: the rate used is the fitted value itself; labels print it from the same number;
  - a fit applied differently from how it was measured: `yoy_annual` applies each rate to the y/y revenue change of the whole
    fiscal year (the sum of the quarterly pairs the fit measures), so one base quarter's spike is not carried forward as a sawtooth;
  - a rate from one regime applied in another: each forecast quarter takes the rate of its own regime (revenue falling or rising
    y/y), fitted on the filed pairs of that regime;
  - options of unequal merit offered side by side: the estimate is the regime-matched fit; its alternatives are that same fit at
    plus and minus one standard error (its own uncertainty), never a weaker method or an out-of-regime sample.
"""
import math


def slope(pairs):
    """Through-origin slope of dOI on dR over pairs [(label, src, dR, dOI), ...] -> dict(value, se, n, pairs)."""
    x = [p[2] for p in pairs]; y = [p[3] for p in pairs]; n = len(pairs)
    sxx = sum(a * a for a in x); b = sum(a * c for a, c in zip(x, y)) / sxx
    se = math.sqrt(sum((c - b * a) ** 2 for a, c in zip(x, y)) / (n - 1) / sxx) if n > 1 else float('nan')
    return dict(value=b, se=se, n=n, pairs=list(pairs))


def regimes(pairs):
    """Fits by regime: 'decline' (revenue fell y/y) and 'rise' (revenue rose y/y)."""
    dec = [p for p in pairs if p[2] < 0]; up = [p for p in pairs if p[2] > 0]
    return dict(decline=slope(dec), rise=slope(up))


def yoy_path(rev, oi, start, end, rate_decline, rate_rise):
    """Operating income for quarters start..end-1: oi[j-4] + rate x (rev[j] - rev[j-4]), the rate of the quarter's own regime.
    rev: revenue for every quarter 0..end-1; oi: operating income for quarters 0..start-1 (filed or booked). -> full oi list."""
    o = list(oi[:start])
    for j in range(start, end):
        d = rev[j] - rev[j - 4]
        o.append(o[j - 4] + (rate_decline if d < 0 else rate_rise) * d)
    return o


def yoy_annual(rev, oi, start, end, rate_decline, rate_rise):
    """The fit applied to whole fiscal years (quarters start..end-1 in blocks of four from `start`): FY operating income = the year
    before + the rate of the year's own regime x the y/y revenue change (the sum of the four quarterly y/y pairs the fit measures);
    inside the year each quarter = the year's mean + the same rate x (its revenue - the year's mean revenue), so the quarters sum to the
    year and move with their own revenue. Kilian 2026-12-15 (INTC client margin Q2 FY2028 11.7% after Q1 25.1% on the same revenue):
    `yoy_path` carries each base quarter's revenue spike into every later year as a sawtooth; this does not. -> full oi list."""
    o = list(oi[:start])
    for a in range(start, end, 4):
        R, R0, O0 = sum(rev[a:a + 4]), sum(rev[a - 4:a]), sum(o[a - 4:a])
        r = rate_decline if R < R0 else rate_rise; O = O0 + r * (R - R0)
        o += [O / 4 + r * (rev[j] - R / 4) for j in range(a, a + 4)]
    return o


def estimate(pairs, rev, oi, start, end):
    """The regime-matched estimate and its one-standard-error band on the decline rate (the rate a revenue-down forecast rests on).
    -> dict(fits, paths={'est', 'low', 'high'}, rates={...})."""
    F = regimes(pairs); d, r = F['decline'], F['rise']
    rates = dict(est=(d['value'], r['value']), high=(d['value'] - d['se'], r['value']), low=(d['value'] + d['se'], r['value']))
    return dict(fits=F, rates=rates, paths={k: yoy_annual(rev, oi, start, end, *v) for k, v in rates.items()})
