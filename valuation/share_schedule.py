"""Share count on a set's buyback schedule: one function used by the build that writes a shares.path driver and by the carry
check that reads it, so both compute the same numbers (Kilian 2026-12-14: "stop doing this like matches to within X stuff
ever. Just compute them the same").

count(sh, t): shares.diluted_now at shares.as_of, less each shares.buyback.retired span as it elapses (evenly over its
dates), plus shares.buyback.issuance_per_year for the years since shares.as_of.
path_quarters(RI): count at each quarter's mid-point (agg mean) or end (agg end) for every quarter of RI.quarters.ends.
is_path(RI, did): True when driver `did` is the set's shares.path and its forecast quarters equal path_quarters exactly.
"""
import datetime as dt

D = dt.date.fromisoformat


def count(sh, t):
    bb = sh['buyback']; t0 = D(sh['as_of']); t = D(t) if isinstance(t, str) else t
    n = float(sh['diluted_now'])
    for r in bb['retired']:
        a, b = D(r['from']), D(r['to'])
        n -= float(r['shares']) * min(max((t - a).days / max((b - a).days, 1), 0.0), 1.0)
    return n + float(bb['issuance_per_year']) * max((t - t0).days, 0) / 365.0


def path_quarters(RI, agg='mean'):
    ends = [D(e) for e in RI['quarters']['ends']]; starts = [ends[0] - dt.timedelta(days=91)] + ends[:-1]
    return [count(RI['shares'], e if agg == 'end' else s + (e - s) / 2) for s, e in zip(starts, ends)]


def is_path(RI, did):
    sh = RI.get('shares') or {}; bb = sh.get('buyback')
    if sh.get('path') != did or not isinstance(bb, dict) or 'issuance_per_year' not in bb: return False
    x = next((d for d in RI.get('drivers') or [] if isinstance(d, dict) and d.get('id') == did), None)
    try:
        A = int(RI['quarters']['actual']); q = x['quarters']
        return len(q) == len(RI['quarters']['ends']) > A and list(q[A:]) == path_quarters(RI, x.get('agg', 'mean'))[A:]
    except (KeyError, TypeError, ValueError):
        return False
