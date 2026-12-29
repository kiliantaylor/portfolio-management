"""Model-target log and score, started as the standard-model trial (Kilian 2026-10-19: "trial standard model for now").

Terms (Kilian 2026-11-14): rows researched in the 2026-10-13..10-25 rounds log the STANDARD MODEL (model_engine.py on the
deprecated line-item set, weight 0 then); rows whose research is a driver-led set (default since 2026-10-26, the research
leg of every current name) log the DRIVER MODEL. std_research_as_of and that round's set tell which; the std_ column names and
the file name are kept from the trial so old rows and the scorecard read on. This file records the 12-month model target beside
the published ones so there is a track record.

Usage (from the valuation folder):
  python3 scoring/std_model_log.py [D]        log run D (default: the newest run folder) into scoring/std_model_log.csv
  python3 scoring/std_model_log.py --backfill log every run date from 2026-10-13 (FIRST_DATE) to the newest run
  python3 scoring/std_model_log.py --score [D] print the scorecard section (scorecard.py puts it under standard_model_trial)

Log: one row per (run date, symbol) that has a model target, read the way build_report.py reads it:
runs/<research_as_of or D>/<SYM>/model_engine.json (model_target = median of the supervisor set's 12-month
distribution, q25/q75, model_fair_value = base-case horizon value; horizon = the research date + 1 year), beside
runs/D/<SYM>/result.json: blended target (published target, q50, horizon D + 1 year), supervisor fair value
(fair_value_median, fair_value_source) and spot. A row is written or refreshed only until the next session's open after D
(13:30 UTC on the next trading day), then frozen, so a later re-run cannot rewrite what the page showed. on_time = 0 marks
a row whose model_engine.json or result.json was last written after that open (backfilled rows only): it may carry
information from after D and is logged but not scored.

Score: outcome = first close on or after D + 1 year (the blended target's horizon; the model target is scored on
the same date, although its own nominal horizon is the research date + 1 year, up to a few weeks earlier on re-mark days).
The outcome is put on the forecast's price basis with score_live.py's split handling (its closes/basis functions, loaded
from that file), and a forecast whose basis cannot be explained is excluded. Per forecast, for each of model
target, blended target and supervisor fair value F: log error ln(F / outcome) (signed: + = too high) and its absolute
value, and direction right (F above spot and the stock rose, or below and it fell). Means are taken per forecast date
first, then across dates (names forecast on the same date move together); the model-minus-blended and
model-minus-fair-value gaps in absolute log error carry a standard error clustered by date. Consecutive dates repeat
mostly the same research, so the error bands are too narrow until the research dates themselves are many."""
import ast, functools, csv, datetime as dt, json, math, os, sys
H = os.path.dirname(os.path.abspath(__file__)); V = os.path.join(H, '..')
sys.path.append(os.path.dirname(os.path.abspath(__file__))); import step_ok
LOG = os.path.join(H, 'std_model_log.csv')
FIRST_DATE = '2026-10-13'  # first full run with an engine model (the standard model then; driver models from 2026-10-26)
COLS = ['run_date', 'symbol', 'as_of', 'spot', 'std_target', 'std_q25', 'std_q75', 'std_fair_value', 'std_horizon',
        'std_research_as_of', 'blended_target', 'blended_horizon', 'supervisor_fv', 'fv_source', 'model_written_utc',
        'result_written_utc', 'cutoff_utc', 'on_time', 'logged_utc']


def _score_live_helpers():
    """closes() and basis() (with the split tables) from score_live.py, without running that script."""
    src = open(os.path.join(H, 'score_live.py')).read()
    keep_f = {'closes', '_known_splits', 'splits', 'split_factor', 'basis'}
    keep_a = {'V', 'PORT', 'SPLITS', 'TOL'}
    body = [n for n in ast.parse(src).body if (isinstance(n, ast.FunctionDef) and n.name in keep_f) or
            (isinstance(n, ast.Assign) and any(getattr(t, 'id', None) in keep_a for t in n.targets))]
    ns = dict(H=H, csv=csv, json=json, math=math, os=os, dt=dt, sys=sys, functools=functools, step_ok=step_ok, __name__='score_live_helpers')
    exec(compile(ast.Module(body=body, type_ignores=[]), os.path.join(H, 'score_live.py'), 'exec'), ns)
    missing = (keep_f | keep_a) - set(ns)
    if missing: raise RuntimeError(f'score_live.py no longer defines {sorted(missing)}')
    return ns


def _jl(p):
    try: return json.load(open(p))
    except Exception as e: step_ok.note(p, e); return None


def _utc(ts): return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def cutoff(D, cal=None):
    """13:30 UTC on the first trading day after D (SPY closes when they reach past D, else the next weekday)."""
    nxt = min((d for d in (cal or ()) if d > D), default=None)
    if not nxt:
        d = dt.date.fromisoformat(D) + dt.timedelta(days=1)
        while d.weekday() >= 5: d += dt.timedelta(days=1)
        nxt = d.isoformat()
    return f'{nxt}T13:30Z'


def run_dates():
    R = os.path.join(V, 'runs')
    return sorted(d for d in os.listdir(R) if len(d) == 10 and d[4] == '-' and os.path.isdir(os.path.join(R, d)))


def rows_for(D, cal=None):
    """Log rows for run D: every symbol with runs/D/<SYM>/result.json whose research has a model target."""
    rd = os.path.join(V, 'runs', D); out = []; cut = cutoff(D, cal)
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    for s in sorted(os.listdir(rd)):
        rp = os.path.join(rd, s, 'result.json')
        if not os.path.isfile(rp): continue
        r = _jl(rp)
        if not isinstance(r, dict) or not r.get('target'): continue
        mp = os.path.join(V, 'runs', r.get('research_as_of') or D, s, 'model_engine.json')  # as build_report.py reads it
        if not os.path.exists(mp): continue
        m = _jl(mp)
        if not isinstance(m, dict) or not m.get('model_target'): continue
        sup = (m.get('sets') or {}).get('supervisor') or {}
        q = m.get('model_quantiles') or {}
        mw, rw = _utc(os.path.getmtime(mp)), _utc(os.path.getmtime(rp))
        out.append(dict(run_date=D, symbol=s, as_of=r.get('as_of') or D, spot=r.get('spot'), std_target=round(m['model_target'], 4),
                        std_q25=q.get('q25') and round(q['q25'], 4), std_q75=q.get('q75') and round(q['q75'], 4),
                        std_fair_value=m.get('model_fair_value') and round(m['model_fair_value'], 4),
                        std_horizon=(sup.get('base') or {}).get('horizon') or '', std_research_as_of=r.get('research_as_of') or D,
                        blended_target=r['target'], blended_horizon=r.get('horizon') or '', supervisor_fv=r.get('fair_value_median'),
                        fv_source=r.get('fair_value_source') or '', model_written_utc=mw, result_written_utc=rw, cutoff_utc=cut,
                        on_time=int(mw <= cut and rw <= cut), logged_utc=now))
    return out


def read_log():
    if not os.path.exists(LOG): return []
    return list(csv.DictReader(open(LOG)))


def log(dates):
    """Add rows for the given run dates; rows of a date are refreshed only before its cutoff, then frozen."""
    bad = []
    try:
        hp = _score_live_helpers(); cal = sorted(hp['closes']('SPY')) or None
        if cal is None: bad.append('no SPY closes on file: cutoffs taken without the session calendar')
    except Exception as e: cal = None; bad.append(f'no SPY calendar ({type(e).__name__}: {str(e)[:80]}): cutoffs taken without it')  # caught: listed in bad, named at the end
    old = read_log(); have = {(r['run_date'], r['symbol']): i for i, r in enumerate(old)}
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'); added = refreshed = frozen = 0
    for D in dates:
        for row in rows_for(D, cal):
            k = (D, row['symbol'])
            if k not in have: old.append(row); have[k] = len(old) - 1; added += 1; continue
            prev = old[have[k]]
            if now > prev.get('cutoff_utc', ''): frozen += 1; continue  # past the next open: what the page showed stays
            same = all(str(prev.get(c)) == str(row[c]) for c in ('std_target', 'blended_target', 'supervisor_fv', 'spot', 'std_research_as_of'))
            if not same: old[have[k]] = row; refreshed += 1
    old.sort(key=lambda r: (r['run_date'], r['symbol']))
    tmp = LOG + '.tmp'
    with open(tmp, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction='ignore'); w.writeheader(); w.writerows(old)
    os.replace(tmp, LOG)
    print(f'std_model_log: {added} added, {refreshed} refreshed, {frozen} already frozen; {len(old)} rows, '
          f'{len({r["run_date"] for r in old})} run dates -> {os.path.relpath(LOG, V)}')
    return bad


def _mse(by):
    dm = [sum(v) / len(v) for v in by.values()]
    if not dm: return None, None
    mu = sum(dm) / len(dm)
    return mu, (math.sqrt(sum((x - mu) ** 2 for x in dm) / (len(dm) - 1) / len(dm)) if len(dm) > 1 else None)


def score(today=None):
    """The scorecard section: counts and status before outcomes exist; errors by forecast date once they do."""
    today = today or dt.date.today().isoformat()
    rows = read_log()
    base = dict(weight='0 in fair value and levels (trial, Kilian 2026-10-19)', log=os.path.relpath(LOG, V),
                outcome='first close on or after the forecast date + 1 year (the blended target horizon), split-adjusted to the forecast basis',
                n_logged=len(rows), n_forecast_dates=len({r['run_date'] for r in rows}), n_names=len({r['symbol'] for r in rows}),
                n_research_dates=len({(r['symbol'], r['std_research_as_of']) for r in rows}),
                first_logged=min((r['run_date'] for r in rows), default=None))
    if not rows:
        return dict(base, status='Model-target log: nothing logged yet (run scoring/std_model_log.py).')
    ok = [r for r in rows if r.get('on_time') == '1']; late = len(rows) - len(ok)
    hs = sorted(r['blended_horizon'] for r in ok if r['blended_horizon'])
    base.update(n_not_on_time=late, first_maturity=hs[0] if hs else None)
    if ok:
        last = max(r['run_date'] for r in ok); lr = [r for r in ok if r['run_date'] == last]
        med = lambda xs: sorted(xs)[len(xs) // 2] if xs else None
        base['latest'] = dict(run_date=last, n=len(lr),
                              median_std_vs_blended=med([round(float(r['std_target']) / float(r['blended_target']) - 1, 4) for r in lr]),
                              median_std_vs_spot=med([round(float(r['std_target']) / float(r['spot']) - 1, 4) for r in lr]),
                              median_blended_vs_spot=med([round(float(r['blended_target']) / float(r['spot']) - 1, 4) for r in lr]))
    hp = _score_live_helpers(); cache = {}; scored, excluded, pending = [], [], 0
    for r in ok:
        h = r['blended_horizon']
        if not h or h > today: pending += 1; continue
        s = r['symbol']; c = cache.get(s) or cache.setdefault(s, hp['closes'](s))
        after = [d for d in sorted(c) if d >= h]
        if not after: pending += 1; continue
        spot = float(r['spot']); f, why = hp['basis'](s, r['as_of'], after[0], spot, c)
        if f is None: excluded.append(dict(run_date=r['run_date'], symbol=s, reason=why)); continue
        x = c[after[0]] * f; e = {}
        for k, col in (('model', 'std_target'), ('blended', 'blended_target'), ('supervisor_fv', 'supervisor_fv')):
            if r.get(col) in ('', None): continue
            F = float(r[col]); e[k] = dict(err=math.log(F / x), hit=int((F > spot) == (x > spot)))
        scored.append(dict(run_date=r['run_date'], symbol=s, outcome=round(x, 4), outcome_date=after[0], e=e,
                           split_factor=f if f != 1 else None))
    base.update(n_scored=len(scored), pending=pending, excluded_split_basis=excluded)
    if not scored:
        base['status'] = (f"Model-target log (standard model for 10-13..10-25 rounds, driver models after): pending. {len(ok)} on-time 12-month targets logged from "
                          f"{len({r['run_date'] for r in ok})} forecast dates since {base['first_logged']} "
                          f"({base['n_names']} names, {base['n_research_dates']} distinct research runs); first outcomes "
                          f"{base['first_maturity']}. Scored then against the realized price beside the blended target and the supervisor fair value.")
        return base
    agg = {}
    for k in ('model', 'blended', 'supervisor_fv'):
        by_a, by_s, by_h = {}, {}, {}
        for p in scored:
            if k not in p['e']: continue
            by_a.setdefault(p['run_date'], []).append(abs(p['e'][k]['err'])); by_s.setdefault(p['run_date'], []).append(p['e'][k]['err'])
            by_h.setdefault(p['run_date'], []).append(p['e'][k]['hit'])
        a, _ = _mse(by_a); sg, sse = _mse(by_s); hr, _ = _mse(by_h)
        agg[k] = dict(n=sum(len(v) for v in by_a.values()), mean_abs_log_error=a and round(a, 4), mean_signed_log_error=sg and round(sg, 4),
                      signed_se=sse and round(sse, 4), direction_hit_rate=hr and round(hr, 3))
    gaps = {}
    for other in ('blended', 'supervisor_fv'):
        by = {}
        for p in scored:
            if 'model' in p['e'] and other in p['e']:
                by.setdefault(p['run_date'], []).append(abs(p['e']['model']['err']) - abs(p['e'][other]['err']))
        mu, se = _mse(by)
        if mu is not None: gaps[f'model_minus_{other}'] = dict(mean_abs_log_error_gap=round(mu, 4), se=se and round(se, 4),
                                                                   t=round(mu / se, 2) if se else None, forecast_dates=len(by))
    nd = len({p['run_date'] for p in scored}); g = gaps.get('model_minus_blended') or {}
    base.update(by_source=agg, gaps=gaps, n_scored_forecast_dates=nd,
                per_forecast=[dict(run_date=p['run_date'], symbol=p['symbol'], outcome=p['outcome'], outcome_date=p['outcome_date'],
                                   **{f'{k}_log_err': round(v['err'], 4) for k, v in p['e'].items()},
                                   **({'split_factor': p['split_factor']} if p['split_factor'] else {})) for p in scored])
    sm, bl = agg['model'], agg['blended']
    verdict = 'too few forecast dates to judge (20+ needed)' if nd < 20 else (
        'significant at ~2 s.e.' if g.get('se') and abs(g['mean_abs_log_error_gap']) > 2 * g['se'] else 'not distinguishable from zero')
    base['status'] = (f"Model-target log (standard model for 10-13..10-25 rounds, driver models after): {len(scored)} targets from {nd} forecast dates scored, {pending} pending. "
                      f"Mean absolute log error: model {sm['mean_abs_log_error']}, blended {bl['mean_abs_log_error']}, "
                      f"supervisor fair value {agg['supervisor_fv']['mean_abs_log_error']}; model minus blended "
                      f"{g.get('mean_abs_log_error_gap', 0):+.4f}" + (f" ± {g['se']:.4f}" if g.get('se') else ' (one date, no error band)')
                      + f"; {verdict}.")
    return base


if __name__ == '__main__':
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('[D]', '--backfill', '[D] <--score>')
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import fscache; fscache.install(); step_ok.watch()  # 2026-10-21: read-once cache for the shared network folder (fscache.py; same output)
    a = sys.argv[1:]
    if '--score' in a:
        p = [x for x in a if not x.startswith('--')]
        print(json.dumps(score(p[0] if p else None), indent=1)); sys.exit(0)
    ds = run_dates()
    if '--backfill' in a: dates = [d for d in ds if d >= FIRST_DATE]
    else:
        p = [x for x in a if not x.startswith('--')]
        dates = [p[0]] if p else ds[-1:]
        if p and p[0] not in ds: print(f'std_model_log: no run folder for {p[0]}'); sys.exit(0)
        if p and p[0] < FIRST_DATE: print(f'std_model_log: {p[0]} is before the trial start {FIRST_DATE}; nothing logged'); sys.exit(0)
    bad = log(dates)
    step_ok.finish('std_model_log', extra=bad)
