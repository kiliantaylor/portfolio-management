"""Score every logged forecast whose horizon has passed (../forecast_log.csv), by CRPS (main) and log score (tail check),
and fit the market-vs-agents weight on them, 12-month forecasts only (1-month scoring retired 2026-11-30). Runs daily.

Each forecast is a ladder of P(price >= K). Scored versions: options market alone (p_market), agents alone after Platt
(p_llm_platt), analysts alone (p_analyst), the published blend (p_final), and a grid of blends
p(w) = 0.9 (w p_market + (1-w) p_llm_platt) + 0.1 p_analyst (a linear pool of the ladders, close to what combine.py does).
Outcome = first close on or after the horizon date. Standard errors by forecast date, since names on the same date move
together. Writes live_scores.json.

Splits: strikes and spot are in prices as of the forecast date, so the outcome is put on that basis before scoring
(outcome x split factor). The close series may or may not have been split-adjusted after the forecast, so the series' own
close on the forecast date is compared with the logged spot: about equal -> series is on the forecast's basis up to then,
factor = splits after as_of up to the outcome date; about spot / (splits after as_of up to the series end) -> adjusted
series, factor = those splits. Splits come from ../portfolio/prep_v6.py and prep_v3.py SPLITS, ../portfolio/data/
splits_extra.json and the 'Stock Splits' column of analyst_weights/history/px_<SYM>.csv. A forecast whose basis cannot be
explained (spot and series disagree with no known split, or a >40% one-day jump in the series with no known split) is not
scored and is listed under basis_excluded instead."""
import csv, json, math, os, sys, datetime as dt
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, os.path.join(H, '..'))
from scores import crps_ladder, log_ladder
import allocate, step_ok
if __name__ == '__main__': step_ok.watch()
if __name__ == '__main__': sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('[D]')
today = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
groups = {}
for r in csv.DictReader(open(os.path.join(H, '..', 'forecast_log.csv'))):
    groups.setdefault((r['as_of'], r['horizon'], r['symbol']), []).append(r)
V = os.path.join(H, '..'); PORT = os.path.join(V, '..', 'portfolio')
import functools
@functools.lru_cache(maxsize=None)  # 2026-11-30 speedup: one read per symbol (was per forecast group); callers only read it
def closes(s):
    """Daily closes for s from whichever source runs latest: ../portfolio/data (held names, SPY), data/ (the rest), then
    analyst_weights/history/px_<SYM>.csv (fallback, e.g. GLW has no daily file). Raw closes, not dividend-adjusted."""
    best = {}
    for p, col in ((f'{PORT}/data/daily_{s}.csv', 'close'), (f'{V}/data/daily_{s}.csv', 'close'), (f'{V}/analyst_weights/history/px_{s}.csv', 'Close')):
        if not os.path.exists(p): continue
        try: c = {r.get('date') or r.get('Date'): float(r[col]) for r in csv.DictReader(open(p)) if r.get(col) not in ('', None)}
        except Exception as e: step_ok.note(f'price file {p}', e); continue
        if c and (not best or max(c) > max(best)): best = c
    return best
def _known_splits():
    """{SYM: {date: ratio}} from the portfolio scripts' SPLITS dicts (read as literals, not run) and splits_extra.json."""
    import ast
    out = {}
    for f in ('prep_v6.py', 'prep_v3.py'):  # a damaged source raises: without its splits every return here would be suspect
        if not os.path.exists(os.path.join(PORT, f)): continue
        for node in ast.parse(open(os.path.join(PORT, f)).read()).body:
            if isinstance(node, ast.Assign) and any(getattr(t, 'id', '') == 'SPLITS' for t in node.targets):
                for k, v in ast.literal_eval(node.value).items():
                    for d, r in v: out.setdefault(k, {})[d] = float(r)
    for k, v in step_ok.read(os.path.join(PORT, 'data', 'splits_extra.json'), {}).items():
        for d, r in v: out.setdefault(k, {})[d] = float(r)
    return out
SPLITS = _known_splits()
@functools.lru_cache(maxsize=None)
def splits(s):
    sp = dict(SPLITS.get(s, {})); p = f'{V}/analyst_weights/history/px_{s}.csv'
    if os.path.exists(p):
        try:
            for r in csv.DictReader(open(p)):
                if r.get('Stock Splits') not in (None, '', '0', '0.0') and float(r['Stock Splits']) > 0: sp[r['Date']] = float(r['Stock Splits'])
        except Exception as e: step_ok.note(f'{s}: split history {p}, not scored', e); return None
    return sp
def split_factor(sp, a, b):
    """Product of split ratios with ex-date in (a, b]."""
    return math.prod(r for d, r in sp.items() if a < d <= b)
TOL = 0.18  # |log| tolerance for 'about equal' (logged spot can be an intraday quote); a 5:4 split is 0.22
def basis(s, a, out_date, spot, c):
    """Factor that puts closes from series c after `a` onto the basis of the forecast made on `a`, or (None, reason)."""
    sp = splits(s)
    if sp is None: return None, 'split history not read'
    prior = [d for d in c if d <= a]
    if not prior: return None, 'no close on or before the forecast date'
    mp = max(prior)  # 2026-11-30 speedup: was recomputed for every close in the sort below
    q = c[mp] / spot; k_out = split_factor(sp, a, out_date); k_end = split_factor(sp, a, max(c))
    if abs(math.log(q)) < TOL:  # tol-ok: threshold classifies a split adjustment (a 5:4 split is 0.22); series not adjusted for anything after `a`
        ds = sorted(d for d in c if mp <= d <= out_date)
        jumps = [d1 for d0, d1 in zip(ds, ds[1:]) if abs(math.log(c[d1] / c[d0])) > math.log(1.4) and split_factor(sp, d0, d1) == 1]
        if jumps: return None, f'>40% one-day move with no known split on {jumps[0]}'
        return k_out, 'unadjusted'
    # tol-ok: threshold classifies a split adjustment (a 5:4 split is 0.22)
    if k_end != 1 and abs(math.log(q * k_end)) < TOL: return k_end, 'split-adjusted series'
    return None, f'series close on forecast date / logged spot = {q:.3f}, no known split explains it'
KINDS = ['p_market', 'p_llm_platt', 'p_analyst', 'p_final']; WS = [i / 10 for i in range(11)]
scored, pending, excluded = [], 0, []
for (a, h, s), rs in sorted(groups.items()):
    if (dt.date.fromisoformat(h) - dt.date.fromisoformat(a)).days <= 60: continue  # 1-month forecasts are no longer scored (Kilian 2026-11-30: "no 1M forecast scores anymore")
    if h > today: pending += 1; continue
    c = closes(s)
    after = [d for d in sorted(c) if d >= h]
    if not after: pending += 1; continue
    rs = sorted(rs, key=lambda r: float(r['K'])); Ks = [float(r['K']) for r in rs]
    f, why = basis(s, a, after[0], float(rs[0]['spot']), c)
    if f is None: excluded.append(dict(as_of=a, horizon=h, symbol=s, reason=why)); continue
    x_raw = c[after[0]]; x = x_raw * f  # outcome on the forecast's price basis
    lad = {k: [float(r[k]) if r[k] not in ('', None) else float(r['p_market']) for r in rs] for k in KINDS}
    for w in WS:
        lad[f'w{w}'] = [w * m + (1 - w) * l for m, l in zip(lad['p_market'], lad['p_llm_platt'])]  # 2026-11-30 math audit: the live pool (analyst weight 0 since 10-05); was 0.9 (w m + (1-w) l) + 0.1 analyst, and a blank analyst column fell back to the market, so 'w' read 0.1 + 0.9 w market
    scored.append(dict(bucket='12m', as_of=a, symbol=s, outcome=x, outcome_date=after[0], spot=float(rs[0]['spot']),
                       split=dict(factor=f, outcome_raw=x_raw) if f != 1 else None,
                       crps={k: crps_ladder(Ks, v, math.log(x)) for k, v in lad.items()},
                       log={k: log_ladder(Ks, v, x) for k, v in lad.items()}))
out = dict(method=__doc__, as_of=today, scored=len(scored), pending=pending, basis_excluded=excluded)
for b in ('12m',):
    rs = [r for r in scored if r['bucket'] == b]
    if not rs: continue
    mean = lambda key, k: sum(r[key][k] for r in rs) / len(rs)
    g = dict(scored=len(rs), crps={k: round(mean('crps', k), 5) for k in rs[0]['crps']}, log={k: round(mean('log', k), 4) for k in rs[0]['log']})
    best = min(WS, key=lambda w: g['crps'][f'w{w}'])
    by = {}  # forecast dates are the independent units: names on one date move together
    for r in rs: by.setdefault(r['as_of'], []).append(r['crps'][f'w{best}'] - r['crps']['p_final'])
    from scores import overlap_mean_se  # 2026-11-30 math audit: re-marks overlap; Newey-West, not s.d. / sqrt(dates)
    mu_, se, _, _ = overlap_mean_se(by)
    g.update(best_market_weight_crps=best, forecast_dates=len(by), best_vs_published=round(mu_, 5), se=se and round(se, 5),
             per_forecast=[dict(as_of=r['as_of'], symbol=r['symbol'], outcome=r['outcome'], crps_final=round(r['crps']['p_final'], 4),
                                crps_market=round(r['crps']['p_market'], 4), crps_agents=round(r['crps']['p_llm_platt'], 4),
                                **(dict(split_factor=r['split']['factor'], outcome_raw=r['split']['outcome_raw']) if r['split'] else {})) for r in rs])
    out[b] = g
out['note'] = 'Daily re-marks of a 12-month forecast overlap, so about one independent cross-section a year; se is Newey-West over the overlap. Treat the best weight as a direction, not a setting, until several 12-month windows are scored. w is the market share of the pool.'
json.dump(out, open(os.path.join(H, 'live_scores.json'), 'w'), indent=1)
print('scored', len(scored), 'pending', pending, *(['basis_excluded', len(excluded)] if excluded else []), {b: {k: out[b][k] for k in ('scored', 'forecast_dates', 'best_market_weight_crps')} for b in ('12m',) if b in out})
step_ok.finish('score_live', out)
