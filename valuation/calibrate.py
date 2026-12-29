"""Calibrated pre-print number: our moderately conservative model EPS lifted by our own usual miss, so it compares like for like with
the whisper (the buy-side bar) before a print (Kilian 2026-12-01: "how to adjust my moderately conservative projections to be on par
with buyside expectations since we would expect (and in fact hope) for those to be systematically low"; "in future we need to look at
whisper figures only").

Method (the whisper's own estimator, valuation/whisper.py, Kilian card 2026-11-02, applied to OUR misses instead of the Street's):
    miss m of a past print = actual EPS / our filed EPS - 1          (clean rows only: filed before the cutoff, not basis-flagged,
                                                                     both positive; actual without equity marks where marks_pass set it)
    own    = median m over the name's last 4 clean prints before D  (needs 3, else left out)
    pooled = median m over every clean print of every name in the 4 calendar quarters up to D's (this one included), before D only
             (applied only once the pool holds POOL_MIN = 40 clean prints, the pre-print log's target; before that the
             measured median is reported but nothing is calibrated, Kilian 2026-12-01 "we don't have enough data to calibrate well yet")
    c      = 1/2 own + 1/2 pooled  (own only when it exists; else pooled)
    calibrated EPS = ours x (1 + c)
The pre-print call is calibrated ours against the whisper: above -> we expect a beat of the buy-side bar, below -> a miss.
Only prints before D enter, so every scored row is out of sample. Registered in data/method_factors.json (calib_*).

  python3 calibrate.py [D] [SYM ...]   prints c and its parts per name as of D (default today)
Library: factor(rows, sym, D) -> dict(c, own, own_n, pooled, pooled_n, basis); calibrated(rows, sym, D, ours) -> (eps or None, dict)."""
import datetime as dt, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
LOG = os.path.join(HERE, 'data', 'preprint_log.json')
W_OWN, N_OWN, N_MIN, POOL_Q = 0.5, 4, 3, 4  # whisper.py's W_OWN, N_OWN, N_OWN_MIN and its 4-quarter pool window
POOL_MIN = 40  # = preprint_log.TARGET_N, the log's own "enough prints to judge" target (Kilian 2026-12-01 21:35Z "we don't have enough data to calibrate well yet")


def qidx(d):
    d = dt.date.fromisoformat(d); return d.year * 4 + (d.month - 1) // 3


def miss(r):
    """actual / ours - 1 for a clean scored row, else None."""
    a = r.get('actual_ex_marks', r.get('actual_eps')); o = r.get('ours_eps')
    if a is None or o is None or r.get('ours_late') or r.get('ours_check') or o <= 0 or a <= 0: return None
    return a / o - 1


def factor(rows, sym, D):
    rows = list(rows.values()) if isinstance(rows, dict) else list(rows)
    q = qidx(D)
    past = sorted((r for r in rows if r['date'] < D and miss(r) is not None), key=lambda r: r['date'])
    own_r = [r for r in past if r['symbol'] == sym][-N_OWN:]
    pool_r = [r for r in past if q - POOL_Q < qidx(r['date']) <= q]
    own = statistics.median(miss(r) for r in own_r) if len(own_r) >= N_MIN else None
    pooled = statistics.median(miss(r) for r in pool_r) if pool_r else None
    measured = pooled  # reported as information until the pool is big enough to apply
    if len(pool_r) < POOL_MIN:
        own, pooled = None, None
    if own is not None and pooled is not None: c, basis = W_OWN * own + (1 - W_OWN) * pooled, f'1/2 own median of {len(own_r)} + 1/2 pooled median of {len(pool_r)}'
    elif pooled is not None: c, basis = pooled, f'pooled median of {len(pool_r)} prints (own needs {N_MIN}, has {len(own_r)})'
    else: c, basis = None, f'not applied: {len(pool_r)} clean prints in the pool, needs {POOL_MIN} (the log target); measured miss so far ' + ('n/a' if measured is None else f'{measured:+.1%}')
    return dict(c=None if c is None else round(c, 5), own=None if own is None else round(own, 5), own_n=len(own_r),
                pooled=None if pooled is None else round(pooled, 5), pooled_n=len(pool_r), measured=None if measured is None else round(measured, 5), basis=basis)


def calibrated(rows, sym, D, ours):
    f = factor(rows, sym, D)
    if ours is None or f['c'] is None: return None, f
    if ours <= 0: return None, dict(f, basis=f['basis'] + '; not applied: our EPS is not positive (the miss is measured on positive prints only)')
    return round(ours * (1 + f['c']), 4), f


def main(a):
    D = a[0] if a and a[0][:2] == '20' else dt.date.today().isoformat()
    rows = json.load(open(LOG))['rows']
    syms = [x.upper() for x in a if x[:2] != '20'] or sorted({r['symbol'] for r in rows.values()})
    for s in syms: print(s, json.dumps(factor(rows, s, D)))


if __name__ == '__main__':
    main(sys.argv[1:])
