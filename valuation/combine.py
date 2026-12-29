"""Combine forecaster runs into NTM price target, take-profit and stop-loss, following the AIA Forecaster recipe:
  1. ensemble: simple mean of the M independent forecasters' ladders (per strike)
  2. supervisor: its ladder replaces the mean only when it reports "high" confidence
  3. statistical correction: Platt scaling p' = sigmoid(a * logit(p)) with the paper's fixed a = sqrt(3), applied to the
     directional question P(close >= spot); the agents' distribution is shifted to match, keeping its width
  4. market blend: convex combination with the option-implied (real-world-shifted) probabilities,
     w_market = 0.50, w_llm = 0.50 since Kilian's 2026-11-13 card "50% share, drop conviction" (was 0.67/0.33, the paper's
     simplex-regression weights on its liquid-market benchmark);
     analyst consensus weight W_ANALYST = 0 since 2026-10-05 (Kilian: analysts dropped, no stock-specific skill)
  5. tilts: the EPS-revision tilt (revisions_sleeve/SPEC.md), the short-interest days-to-cover tilt (2026-10-19,
     short_interest.py), the 12-1 momentum tilt (2026-10-30, momentum.py: bottom-fifth losers -3%) and the call-put IV
     spread tilt for $1-5B names (2026-11-12, cw_spread.py: 0.85% per sd, capped at +/-2 sd), added as one log
     location shift of the whole blended distribution
Then levels:
  target      = median of the blended 12M distribution (also mean, 10/25/75/90th percentiles)
  take-profit = 75th percentile (25% chance of finishing above it)
  stop-loss   = the 10th percentile (11-05 card; q25 tried and not kept 11-24, STOP_Q),
                but never closer to spot than 2 one-month implied standard deviations (noise floor, STOP_FLOOR_SD)
  touch probabilities: chance of trading at the level at any time before the horizon (lognormal first-passage,
                with drift and per-level vol matched to the blended distribution)

Research-leg source (Kilian 2026-10-19 20:31Z): with RESEARCH_FV_SOURCE = 'model' the research leg's fair value is the
engine's reconciled value (runs/RDATE/SYM/model_engine.json `model_fair_value`) and the research distribution is re-centred,
width kept, on the engine's model target (its median), whenever a gate-clean reconciled set exists for that research round
(model_leg() below); since Kilian's 2026-10-26 16:12Z card ("Drop it for all model names") that leg gets no Platt shift
(MODEL_LEG_PLATT = False; True restores the 10-19 harness: Platt-scaled and frozen per research round). Otherwise, and with
RESEARCH_FV_SOURCE = 'supervisor' (rollback), it is exactly as before.
Terms (Kilian 2026-11-14): a DRIVER MODEL is a driver-led reconciled set (model_inputs `drivers`, the default since 2026-10-26)
valued by model_engine.py; the STANDARD MODEL is the deprecated line-item set of the 2026-10-13..10-25 rounds. research_leg.source
says which one a round used ('driver_model' or 'standard_model', model_kind() below); result.json files written before
2026-11-14 say 'standard_model' for both, so readers take either as the model leg (MODEL_SOURCES).

Usage: python3 combine.py DATE SYM [SYM ...] [--research RDATE] [--dry-run]   (--dry-run prints, writes nothing)
Reads priors/DATE/SYM.json and runs/RDATE/SYM/{agent_*.json, supervisor.json?} (RDATE defaults to the newest agent
research on or before DATE, so a daily re-mark reuses the last research on fresh prices and chains);
writes runs/DATE/SYM/result.json,
appends to forecast_log.csv (for scoring later) and prints a summary line per ticker.
Speed (2026-10-21, Kilian approved the Price Targets speedup list; same output): on the shared network folder each file
lookup costs ~0.04s, so the command line runs the names 12 at a time in threads, reads the shared inputs (analyst targets,
IV files, revision snapshot, short interest, the book) once per process, and writes forecast_log.csv once at the end, applying
each name's row changes in the order the names were given."""
import copy, csv, glob, io, json, math, os, sys, threading
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import same, shared_json  # same: RULES 54 exact matches
A_PLATT = math.sqrt(3); W_MKT = 0.50; W_LLM = 0.50; W_ANALYST = 0.0  # Kilian 2026-10-05: analysts dropped (backtest: no stock-specific skill)
STOP_Q, STOP_FLOOR_SD = 'q10', 2.0  # Kilian 2026-11-24 tried q25 with a 1 s.d. floor, then kept q10 (study thread card 'Keep q10 (undo q25)', audit/tp_sl_levels_1124: q25 lower Sharpe per entry and on 10-name books, 0.680 vs 0.687)
# Kilian 2026-11-13 14:37Z card "50% share, drop conviction": spot (market) share 0.67 -> 0.50 for all names (wide replay of 285 random
# 8-name books 2005-25, adhoc/book_replay_wide_1112/README.md: lower share never worse; analysts leg +1.3 pts/3y after tax). Was 0.67/0.33;
# rollback = combine.py.bak-spot50redo_1113. At 50/50 the special-situation low-confidence flip below (weights swapped) is a no-op.
RESEARCH_FV_SOURCE = 'model'  # Kilian 2026-10-19 20:31Z (was 'standard_model' until the 2026-11-14 rename, still accepted); 'supervisor' = rollback (supervisor fair_value, agents' ladder + Platt)
UPDATE_ROUNDS_SET_LEVELS = True  # 2026-10-21: a gate-clean name_update.py round's model is the research leg (False: such rounds fall back to the supervisor fair value)
MODEL_LEG_RECENTRE = True  # the model leg also moves the research distribution's centre (False: fair value field only)
MODEL_LEG_OWN_DIST = True  # Kilian 2026-10-28 01:32Z card 'Model distribution, mean-centred': the research leg is the driver model's own scenario mix (model_engine model_ladder), not the forecasters' ladder
MODEL_LEG_MEAN_CENTRE = 0.0  # Kilian 2026-11-30 05:45Z "do whatever is most mathematically sound": the engine's model target IS the median of its own distribution (base case = P50, Distribution tab), so the leg's median sits on it. The old 0.75 (10-28 card) was the WRDS I/B/E/S slope for Street consensus targets (wrds/code/research_centre_test.py), never tested on our models, and treated a median as a mean
MODEL_LEG_PLATT = False  # Kilian 2026-10-26 16:12Z card "Drop it for all model names": no Platt lift on a model research leg (True: the 10-19 harness)
OWN_MODEL_FROM = '2026-11-30'  # RULES.md 26 (Kilian 2026-11-30): a full run on a new name builds its own driver model and reaches the target with its own distribution; no hand-off, no fallback
TILT_KEYS = ('revision', 'short_interest', 'momentum', 'cw_spread')  # result.json keys of the log location shifts added after the blend; conviction.TILT_KEYS must match (2026-11-30 math audit)
MODEL_SOURCES = ('driver_model', 'standard_model')  # research_leg.source values that mean the engine's model is the leg (2026-11-14 rename)
STD_MODEL_RECENTRE, STD_MODEL_OWN_DIST, STD_MODEL_MEAN_CENTRE, STD_MODEL_PLATT = MODEL_LEG_RECENTRE, MODEL_LEG_OWN_DIST, MODEL_LEG_MEAN_CENTRE, MODEL_LEG_PLATT  # old names, read-only aliases
DRY = False  # --dry-run: compute and print, write nothing (no result.json, forecast_log.csv or platt.json)
N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
_MEMO = {}  # shared read-only inputs, loaded once per process (combine never writes these files)
_FAIL = object()
def _memo(key, fn):
    if key not in _MEMO:
        try: _MEMO[key] = fn()
        except Exception: _MEMO[key] = _FAIL
    v = _MEMO[key]
    if v is _FAIL: raise OSError(f'{key} unreadable')
    return v
_jfile = lambda f: _memo(('json', f), lambda: json.load(open(f)))
_gfiles = lambda pat: _memo(('glob', pat), lambda: glob.glob(pat))
_LOG_OPS = None  # batch mode (command line): {symbol: [(horizon key, fieldnames, new rows), ...]} applied to forecast_log.csv once
def Ninv(p):
    lo, hi = -12.0, 12.0
    for _ in range(90):
        m = (lo + hi) / 2
        if N(m) < p: lo = m
        else: hi = m
    return (lo + hi) / 2
clip = lambda p, e=1e-4: min(max(p, e), 1 - e)
logit = lambda p: math.log(clip(p) / (1 - clip(p)))
sig = lambda x: 1 / (1 + math.exp(-x))
platt = lambda p: sig(A_PLATT * logit(p))

def leg_means(res):
    """(E_market, E_research, E_analysts, w_analyst, k) of a result.json, untilted, k = e^tilt: the exact parts combine wrote
    (mean_parts, 2026-11-30), else the old ladder integrals calibrated to res['expected'] (older result files)."""
    mp = res.get('mean_parts')
    if mp: return mp['market'], mp['research'], mp.get('analysts') or 0.0, mp.get('w_analyst') or 0.0, math.exp(mp.get('tilt_log') or 0.0)
    S, lad, m = res['spot'], res['ladder'], res['method']; Ks = [l['K'] for l in lad]
    g = [S * math.exp(-4 + 8 * i / 2000) for i in range(2001)]
    def E(col):
        f = survival_fn(Ks, [clip(l[col]) for l in lad]); return g[0] + sum((f(g[i]) + f(g[i - 1])) / 2 * (g[i] - g[i - 1]) for i in range(1, len(g)))
    E_m, E_l = E('market'), E('llm_platt')
    an = res.get('analysts') or {}; w_an = an.get('weight') or 0
    E_a = E_m * an['median'] / res['market_only']['target'] if w_an and an.get('median') else 0.0
    E_now = (1 - w_an) * (m['w_market'] * E_m + m['w_llm'] * E_l) + w_an * E_a
    return E_m, E_l, E_a, w_an, (res['expected'] / E_now if E_now else 1.0)


def monotone(ps):
    """Non-increasing in K (pool-adjacent-violators on the survival curve)."""
    blocks = [[p, 1] for p in ps]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] < blocks[i+1][0]:
            a, b = blocks[i], blocks[i+1]
            blocks[i] = [(a[0]*a[1] + b[0]*b[1]) / (a[1] + b[1]), a[1] + b[1]]; del blocks[i+1]
            i = max(i - 1, 0)
        else:
            i += 1
    out = []
    for p, n in blocks: out += [p] * n
    return out

def read_ladder(obj, Ks):
    """P(close >= K) from an agent's ladder at the prior's strikes. Same strikes (the research day): read as is.
    Otherwise (a daily re-mark after the price moved, or rounded K) interpolate the agent's own curve in log K,
    so its view stays anchored to the same dollar prices."""
    lad = sorted(obj['ladder'], key=lambda x: float(x['K']))
    aK = [float(x['K']) for x in lad]; ap = monotone([float(x['p']) for x in lad])
    if len(aK) == len(Ks) and all(same.same_printed(a, K) for a, K in zip(aK, Ks)): return ap  # same strikes as written (RULES 54)
    f = survival_fn(aK, [clip(p) for p in ap])
    return [f(K) for K in Ks]

def research_date(date, s):
    """Newest run folder on or before DATE with a finished research round for SYM (supervisor.json is written last, so a
    round still in progress is skipped); the agents' research is reused between re-runs."""
    fs = glob.glob(os.path.join(HERE, 'runs', '*', s, 'supervisor.json')) or glob.glob(os.path.join(HERE, 'runs', '*', s, 'agent_1.json'))
    for d in sorted((os.path.basename(os.path.dirname(os.path.dirname(f))) for f in fs), reverse=True):  # newest first: the older rounds were read too and never used (2026-12-25)
        if d <= date and not unfinished_round(d, s, citation_gate(d, s) or 'not clean'): return d  # 2026-11-13
    raise SystemExit(f'{s}: no agent research on or before {date}')

def research_shift(research, s, sf_raw, special, used_sup, S, leg='supervisor'):
    """Platt location shift for the research round, computed at the research day's spot and stored in
    runs/RESEARCH/SYM/platt.json; later re-marks read it back. Special situations stay unscaled (shift 0)."""
    if special: return 0.0, dict(research=research, special_situation=True)
    f = os.path.join(HERE, 'runs', research, s, 'platt.json')
    if os.path.exists(f):
        c = json.load(open(f))
        if c.get('platt_a', 0) == A_PLATT and c.get('supervisor_used') == used_sup \
                and c.get('research_leg', 'supervisor') == leg: return c['log_shift'], c  # 2026-10-19: frozen per research-leg source too
    pf = os.path.join(HERE, 'priors', research, f'{s}.json'); rf = os.path.join(HERE, 'runs', research, s, 'result.json')
    if os.path.exists(pf): S0, src = json.load(open(pf))['spot'], f'priors/{research}/{s}.json spot'
    elif os.path.exists(rf) and json.load(open(rf)).get('as_of') == research: S0, src = json.load(open(rf))['spot'], f'runs/{research}/{s}/result.json spot'
    else: S0, src = S, 'no research-day spot found; used this re-mark spot'
    p0 = sf_raw(S0); target = platt(p0); lo_d, hi_d = -2.0, 2.0
    for _ in range(80):
        d = (lo_d + hi_d) / 2
        if sf_raw(S0 * math.exp(-d)) < target: lo_d = d
        else: hi_d = d
    c = dict(research=research, research_spot=S0, spot_source=src, p_up_raw=round(p0, 4), p_up_platt=round(target, 4),
             log_shift=round((lo_d + hi_d) / 2, 6), platt_a=A_PLATT, supervisor_used=used_sup)
    if leg != 'supervisor': c['research_leg'] = leg  # old files carry no key and read as 'supervisor'
    if src.startswith('no research') or DRY: return c['log_shift'], c  # not stored: retry once the research-day spot exists
    json.dump(c, open(f, 'w'), indent=1)
    return c['log_shift'], c

def iv30(sym, date=None):
    files = sorted(_gfiles(os.path.join(HERE, '..', 'portfolio', 'data', 'iv', '*.json')))
    if date: files = [f for f in files if os.path.basename(f)[:-5] <= date]  # 2026-10-14: no look-ahead on back-dated re-runs
    for f in reversed(files):
        s = _jfile(f)['symbols'].get(sym)
        if s and s.get('atm30'): return s['atm30'], os.path.basename(f)[:-5]  # ATM 30-day IV (Kilian 2026-10-09 "atm vol everywhere")
        if s and s.get('iv30'): return s['iv30'], os.path.basename(f)[:-5]
    return None, None

def survival_fn(Ks, ps):
    """Smooth survival curve: linear interpolation of logit(p) in log K, extrapolated from the end segments."""
    xs = [math.log(K) for K in Ks]; ys = [logit(p) for p in ps]
    def f(K):
        x = math.log(K)
        if x <= xs[0]: i = 1
        elif x >= xs[-1]: i = len(xs) - 1
        else: i = next(j for j in range(1, len(xs)) if xs[j] >= x)
        w = (x - xs[i-1]) / (xs[i] - xs[i-1])
        return sig(ys[i-1] + w * (ys[i] - ys[i-1]))
    return f

def quantile(sf, q, lo, hi):
    for _ in range(100):
        m = math.sqrt(lo * hi)
        if sf(m) > 1 - q: lo = m
        else: hi = m
    return math.sqrt(lo * hi)

def lognormal_sf(mean, vol, T):
    """P(S_T >= K) of a lognormal with this mean and annual vol over T years."""
    sd = vol * math.sqrt(T)
    return lambda K: N((math.log(mean / K) - sd * sd / 2) / sd)

def options_leg(m):
    """The options leg's exact spec (Kilian 2026-12-07 card 'Exact, off the grid'): market_dist.py builds it as the risk-neutral
    lognormal at the ATM IV around the forward, scaled to the real-world measure by (1 + premium)^T, so P(S_T >= K) is closed form
    with mean forward x (1 + premium)^T. A prior with another vol mode (the full smile) is read off its own ladder."""
    if m.get('vol_mode') in ('atm', 'lognormal_max_atm_rv') and m.get('forward') and m.get('premium') is not None and m.get('atm_iv_1y'):
        return dict(kind='lognormal', mean=m['forward'] * (1 + m['premium']) ** m['horizon_years'], vol=m['atm_iv_1y'], T=m['horizon_years'])
    return dict(kind='ladder', K=[l['K'] for l in m['ladder']], p=[l['p_p'] for l in m['ladder']])

def engine_set_spec(st):
    """The parameters of a model_engine.json set that model_engine.set_P rebuilds its distribution from."""
    return dict(median=st.get('median'), side_vol=st.get('side_vol'), shape=st.get('shape'), deal=st.get('deal'),
                base=dict(horizon=(st.get('base') or {}).get('horizon'), horizon_value=(st.get('base') or {}).get('horizon_value')))

_LEG_SF = {}
def leg_sf(spec):
    """P(S_T >= K) of one leg from its exact spec: 'lognormal' (options), 'engine_set' (the driver model's own distribution,
    model_engine.set_P, moved by log_shift), 'ladder' (a leg that only exists as a ladder: forecasters, supervisor, smile priors)."""
    if spec['kind'] == 'lognormal': return lognormal_sf(spec['mean'], spec['vol'], spec['T'])
    if spec['kind'] == 'engine_set':
        key = json.dumps(spec['set'], sort_keys=True, default=str)
        if key not in _LEG_SF:
            import model_engine
            _LEG_SF[key] = model_engine.set_P(spec['set'])
        P0 = _LEG_SF[key]
        if P0 is None: raise ValueError('engine set cannot be rebuilt (model_engine.set_P returned None)')
        e = math.exp(-spec['log_shift']); return lambda K: P0(K * e)
    return survival_fn(spec['K'], [clip(p) for p in spec['p']])

def pool_sf(x, tilt=True, analysts=True):
    """The blended 12-month survival curve from result.json's `exact` spec: the linear pool of the exact legs (options, research,
    analysts = the options leg moved to the analysts' median), every price scaled by e^tilt. tilt/analysts False drop those parts."""
    fm, fl = leg_sf(x['market']), leg_sf(x['research'])
    wa = (x.get('w_analyst') or 0.0) if analysts else 0.0
    ea = math.exp(-x['analysts']['log_shift']) if wa else 1.0
    et = math.exp(-(x.get('tilt_log') or 0.0)) if tilt else 1.0
    wm, wl = x['w_market'], x['w_llm']
    def f(K):
        k = K * et; v = wm * fm(k) + wl * fl(k)
        return (1 - wa) * v + wa * fm(k * ea) if wa else v
    return f

def exact_sf(res, leg=None):
    """P(close on the horizon >= K) of a result.json: the exact pool (leg None) or one leg ('market', 'research'); files written
    before 2026-12-07 have no `exact` spec and are read off their 15-strike ladder (logit-linear in log K)."""
    x = res.get('exact')
    if x: return pool_sf(x) if leg is None else leg_sf(x[leg])
    lad = res['ladder']; col = {None: 'final', 'market': 'market', 'research': 'llm_platt'}[leg]
    return survival_fn([l['K'] for l in lad], [clip(l[col]) for l in lad])

def touch_prob(S, L, T, sf, med):
    """P(price touches L before T): GBM first passage with drift from the blended median and a vol matched so the
    GBM's terminal P(S_T beyond L) equals the blended distribution's."""
    nu = math.log(med / S) / T  # log drift
    x = math.log(L / S)
    p_end = (1 - sf(L)) if L < S else sf(L)  # P(end beyond L)
    p_end = clip(p_end, 1e-6)
    z = Ninv(p_end)
    # L < S: P(ln S_T <= x) = N((x - nu T)/(s sqrt T)) = p_end  ->  s = (x - nu T)/(z sqrt T)   (z < 0 typically)
    # L > S: P(ln S_T >= x) = N((nu T - x)/(s sqrt T)) = p_end  ->  s = (nu T - x)/(z sqrt T)
    num = (x - nu*T) if L < S else (nu*T - x)
    if z == 0 or num / z <= 0: return min(1.0, 2 * p_end)
    s = num / (z * math.sqrt(T))
    mu = nu  # drift of ln S
    if L < S:
        a = x
        p = N((a - mu*T) / (s*math.sqrt(T))) + math.exp(2*mu*a/(s*s)) * N((a + mu*T) / (s*math.sqrt(T)))
    else:
        a = x
        p = N((mu*T - a) / (s*math.sqrt(T))) + math.exp(2*mu*a/(s*s)) * N((-a - mu*T) / (s*math.sqrt(T)))
    return min(max(p, p_end), 1.0)

def analyst(sym):
    """Sell-side consensus. Uses the weighted consensus (reputation x track record x freshness, analyst_weights/METHOD.md,
    data/analyst_weighted.json; Kilian 2026-09-29) as the median when it has targets, else stockanalysis.com's flat median."""
    try:
        flat = copy.deepcopy(_jfile(os.path.join(HERE, 'data', 'analyst_targets.json')).get(sym))
    except Exception:
        flat = None
    try:
        wt = copy.deepcopy(_jfile(os.path.join(HERE, 'data', 'analyst_weighted.json')).get(sym))
    except Exception:
        wt = None
    if wt and wt.get('n') and wt.get('weighted_median'):
        top = sorted(wt.get('firms') or [], key=lambda f: -(f.get('weight') or 0))[:5]
        out = dict(flat or {}, median=wt['weighted_median'], mean=wt.get('weighted_mean'), low=wt.get('low'), high=wt.get('high'),
                   n=wt['n'], effective_n=wt.get('effective_n'), flat_median=wt.get('flat_median'), as_of=wt.get('as_of'),
                   stockanalysis_median=(flat or {}).get('median'), method='weighted',
                   top_firms=[dict(firm=f.get('firm'), target=f.get('target'), date=f.get('date'), tier=f.get('tier'),
                                   weight=round(f.get('weight') or 0, 3)) for f in top])
        return out
    return dict(flat, method='flat') if flat else None

def revision_tilt(date, sym):
    """EPS-revision tilt (Kilian 2026-10-08 15:20Z, Backtests thread: fold revisions "into the weighting of the options
    market and the harness ... so that these all feed the same portfolio of up to 10 names"; spec revisions_sleeve/SPEC.md).
    Log location shift for the name's percentile in the newest revisions_sleeve/snapshots/*.csv on or before DATE, from the
    bucket table in revisions_sleeve/tilt.json. 0 when the name is missing, has fewer than min_analysts or is below min_market_cap."""
    rs = os.path.join(os.path.dirname(HERE), 'revisions_sleeve')
    snaps = sorted(f for f in _gfiles(os.path.join(rs, 'snapshots', '*.csv')) if os.path.basename(f)[:10] <= date)
    if not snaps or not _memo(('exists', os.path.join(rs, 'tilt.json')), lambda: os.path.exists(os.path.join(rs, 'tilt.json'))): return None
    cfg = _jfile(os.path.join(rs, 'tilt.json')); snap = os.path.basename(snaps[-1])[:10]
    row = next((r for r in _memo(('csv', snaps[-1]), lambda: list(csv.DictReader(open(snaps[-1])))) if r['symbol'] == sym), None)
    out = dict(snapshot=snap, pct=None, bucket='not in snapshot', log_shift=0.0)
    if not row: return out
    try: pct, n, cap = float(row['pct']), float(row.get('n_analysts') or 0), float(row.get('cap') or 0)
    except ValueError: return out
    out['pct'] = round(pct, 4)
    if n < cfg.get('min_analysts', 2) or cap < float(cfg.get('min_market_cap', 0)):
        out['bucket'] = 'too few analysts or below $10B'; return out
    b = next((b for b in cfg['buckets'] if b['pct_lo'] <= pct < b['pct_hi'] or (pct >= 1 and b['pct_hi'] >= 1)), None)
    if b: out.update(bucket=b['label'], log_shift=b['log_shift_12m'])
    return out


STRICT_FROM = '2026-11-30'  # Kilian 2026-11-30 'fix 5-8' (audit of unapproved method choices): from this date a missing, unreadable or stale tilt file stops combine with a named reason instead of setting the tilt to 0; earlier dates keep the old behaviour (their results are already written)

class TiltDataError(Exception): pass

def _tilt_fail(date, msg, fallback):
    if date >= STRICT_FROM: raise TiltDataError(msg)
    return fallback

SI_MAX_AGE_DAYS = 50  # backtest carried a figure at most about a month past its first use; beyond this the tilt is 0

def short_interest_tilt(date, sym):
    """Short-interest days-to-cover tilt (Kilian 2026-10-19 card "Add short-interest days-to-cover as a 12-month return
    tilt"; METHOD.md). Reads the newest data/short_interest/SETTLE.json (short_interest.py: FINRA consolidated short
    interest, days to cover ranked across the $1B+ US universe) whose estimated publication date is on or before DATE (no
    look-ahead on back-dated runs), falling back to data/short_interest.json. log_shift = ln(1 + 0.048 (0.5 - pct)), about
    +/-2% between the easiest and hardest fifths; 0 when the name has no FINRA data, is outside the universe, or the
    settlement is older than SI_MAX_AGE_DAYS. None when no short-interest file exists at all."""
    files = sorted(_gfiles(os.path.join(HERE, 'data', 'short_interest', '*.json')))
    snap = None
    for f in reversed(files):
        try: d = _jfile(f)
        except Exception: continue
        if (d.get('available_est') or d.get('settle_date') or '9') <= date: snap = d; break
    if snap is None and not files and os.path.exists(os.path.join(HERE, 'data', 'short_interest.json')):
        d = _jfile(os.path.join(HERE, 'data', 'short_interest.json'))
        if (d.get('available_est') or '9') <= date: snap = d
    if snap is None: return _tilt_fail(date, f'short interest: no settlement file published by {date}; run short_interest.py', None if not files else dict(dtc=None, pct=None, quintile=None, log_shift=0.0, settle_date=None, reason=f'no short-interest settlement published by {date}'))
    r = (snap.get('names') or {}).get(sym)
    out = dict(dtc=None, pct=None, quintile=None, log_shift=0.0, settle_date=snap['settle_date'], source=snap.get('source'))
    if not r: return dict(out, reason='no FINRA data')
    out.update(dtc=r.get('dtc'), pct=r.get('pct'), quintile=r.get('quintile'))
    import datetime as _dt
    age = (_dt.date.fromisoformat(date) - _dt.date.fromisoformat(snap['settle_date'])).days
    if age > SI_MAX_AGE_DAYS: return _tilt_fail(date, f'short interest: settlement {age} days old (> {SI_MAX_AGE_DAYS}); run short_interest.py', dict(out, reason=f'settlement {age} days old (> {SI_MAX_AGE_DAYS}); run short_interest.py'))
    if not r.get('in_universe'): return dict(out, pct_vs_universe=r.get('pct_vs_universe'), reason=r.get('reason') or 'outside the universe')
    return dict(out, log_shift=r.get('log_shift') or 0.0, excess_12m=r.get('excess_12m'))


MOM_MAX_AGE_DAYS = 10  # data/momentum.json is rebuilt every nightly; an older file means the step failed, so the tilt is 0

def momentum_tilt(date, sym):
    """12-1 momentum tilt (Kilian 2026-10-30 card "Add a momentum tilt for bottom-fifth 12-1 losers?" -> "Add -3% centre
    shift"; backtest wrds/code/falling_knife.py: among names whose view beats the beta line, bottom-fifth 12-1 momentum
    earned 4-6%/yr less above it, $10B+ 2-4%). Reads data/momentum.json (momentum.py D): log_shift = ln(1 - 0.03) when the
    name's 12-1 momentum is in the S&P 500's bottom fifth, else 0. Uses the file only when its as_of is on or before DATE
    (no look-ahead) and at most MOM_MAX_AGE_DAYS old. When the file is missing after a 60s wait: log_shift 0 with reason 'MOMENTUM FILE MISSING' (nightly.py flags it)."""
    f = os.path.join(HERE, 'data', 'momentum.json')
    # 2026-11-04 (Kilian "fix it so that doesn't happen again"): on the shared mount a momentum.py write can land seconds
    # after the step ends; the 11-03 nightly's combine saw no file and silently dropped the -3% tilt for 21 names. Wait up to
    # ~60s for the file (once per process), and when it is still missing say so in the result instead of returning None.
    def _wait_file():
        import time as _t
        for i in range(13):
            if os.path.exists(f):
                try: json.load(open(f)); return True
                except Exception: pass
            if i < 12: _t.sleep(5)
        print(f'WARNING momentum: {f} missing or unreadable after 60s; momentum tilt NOT applied', file=sys.stderr)
        return False
    miss = dict(mom=None, pct=None, bottom_fifth=False, log_shift=0.0, as_of=None, cutoff=None, reason='MOMENTUM FILE MISSING: tilt not applied')
    if not _memo(('momentum_ready', f), _wait_file): return _tilt_fail(date, f'momentum: {f} missing or unreadable; run momentum.py', miss)
    try: d = _jfile(f)
    except OSError: return _tilt_fail(date, f'momentum: {f} unreadable; run momentum.py', miss)
    out = dict(mom=None, pct=None, bottom_fifth=False, log_shift=0.0, as_of=d.get('as_of'), cutoff=d.get('bottom_fifth_cutoff'))
    if (d.get('as_of') or '9') > date: return dict(out, reason=f"momentum file dated {d.get('as_of')} is after {date}")
    import datetime as _dt
    age = (_dt.date.fromisoformat(date) - _dt.date.fromisoformat(d['as_of'])).days
    if age > MOM_MAX_AGE_DAYS: return _tilt_fail(date, f'momentum: file {age} days old (> {MOM_MAX_AGE_DAYS}); run momentum.py', dict(out, reason=f'momentum file {age} days old (> {MOM_MAX_AGE_DAYS}); run momentum.py'))
    r = (d.get('names') or {}).get(sym)
    if not r: return dict(out, reason='not in momentum file')
    return dict(out, mom=r.get('mom'), pct=r.get('pct'), bottom_fifth=bool(r.get('bottom_fifth')), log_shift=r.get('log_shift') or 0.0)

CW_MAX_AGE_DAYS = 10  # cw_spread.py refreshes weekly (every 6 days); a file older than this means the step failed, so the tilt is 0

def cw_tilt(date, sym):
    """Call-put implied-vol spread tilt for $1-5B names (Kilian 2026-11-12 card "Add it for $1-5B"; evidence
    adhoc/skew_vrp_1111/report.md sections 4-5: OptionMetrics 2000-2025, $1-5B FM 0.73%/sd t 3.5, walk-forward OOS R^2
    0.067% t 3.5, t 2.1 since 2015; nothing above $5B). Reads the newest data/cw_spread/D.json (cw_spread.py) dated on or
    before DATE and at most CW_MAX_AGE_DAYS old: spread = 30-day IV of the 50-delta call minus the -50-delta put from the
    Cboe chain, z within that day's $1-5B cross-section (1/99 winsorized, capped at +/-2), log_shift = ln(1 + 0.0085 z).
    0 for names outside $1-5B or without a usable chain. None when no file exists at all."""
    files = sorted(f for f in _gfiles(os.path.join(HERE, 'data', 'cw_spread', '*.json')) if os.path.basename(f)[:10] <= date)
    if not files: return _tilt_fail(date, f'cw_spread: no data/cw_spread file on or before {date}; run cw_spread.py', None)
    try: d = _jfile(files[-1])
    except OSError: return _tilt_fail(date, f'cw_spread: {files[-1]} unreadable; run cw_spread.py', dict(cw=None, z=None, log_shift=0.0, as_of=None, reason='cw_spread file unreadable: tilt not applied'))
    import datetime as _dt
    out = dict(cw=None, z=None, cap=None, log_shift=0.0, as_of=d.get('as_of'))
    age = (_dt.date.fromisoformat(date) - _dt.date.fromisoformat(d['as_of'])).days
    if age > CW_MAX_AGE_DAYS: return _tilt_fail(date, f'cw_spread: file {age} days old (> {CW_MAX_AGE_DAYS}); run cw_spread.py', dict(out, reason=f'cw_spread file {age} days old (> {CW_MAX_AGE_DAYS}); run cw_spread.py'))
    r = (d.get('band_names') or {}).get(sym) or (d.get('names') or {}).get(sym)
    if not r: return dict(out, reason='not in the cw_spread file (not $1-5B US common stock)')
    out.update(cw=r.get('cw'), z=r.get('z'), cap=r.get('cap'))
    if not r.get('in_band'): return dict(out, reason=r.get('reason') or 'outside $1-5B')
    return dict(out, log_shift=r.get('log_shift') or 0.0, excess_12m=r.get('excess_12m'), relaxed=r.get('relaxed'))

def holding(sym):
    try:
        import book
        for p in _memo(('book',), book.load)['positions']:
            if p['symbol'] == sym: return copy.deepcopy(p)
    except Exception:
        pass
    return None

GATE_FROM = '2026-10-06'  # Kilian 2026-10-06 14:39Z: "no unverified claims can make it into the valuation"

def citation_gate(research, s):
    """'clean' when runs/RESEARCH/SYM/citation_audit.json says clean; None (blocked) when it is missing or not clean for a
    round on or after GATE_FROM, or present but not clean for any round; older rounds without an audit pass as 'not audited'."""
    f = os.path.join(HERE, 'runs', research, s, 'citation_audit.json')
    if os.path.exists(f) and json.load(open(f)).get('clean') is True: return 'clean'
    # 2026-10-26 (Kilian 05:18Z "use the round 1 number and flag it", META): data/review_settings.json gate_override
    # {SYM: {research, why}} lets one named round through UNGATED; the status string says so and the page shows it.
    try: ov = (_jfile(os.path.join(HERE, 'data', 'review_settings.json')).get('gate_override') or {}).get(s) or {}
    except Exception: ov = {}
    if ov.get('research') == research: return f"NOT GATED: {ov.get('why', 'override')}"
    if os.path.exists(f): return None
    return None if research >= GATE_FROM else f'not audited (research {research} predates the citation gate)'

def unfinished_round(d, s, gate):
    """Why runs/D/SYM is not a finished research round, or None (2026-11-13, AMAT 693.94 on Price Targets: the live slice
    caught the post-print round mid-update and the research leg fell back to the agents' ladder + Platt). A round is
    unfinished while data/name_updates.json holds SYM pending for that update date, or when it is a model round
    (update.json from name_update.py, or a deep-modeling playbook) whose model set is not usable at this gate.
    Unattended re-marks (nightly, live job) then use the newest finished round; an explicit research= is not checked here."""
    try: e = (shared_json.load(os.path.join(HERE, 'data', 'name_updates.json')).get('names') or {}).get(s) or {}
    except Exception: e = {}
    if e.get('status') == 'pending' and e.get('update_date') == d: return 'pending in data/name_updates.json'
    if RESEARCH_FV_SOURCE == 'supervisor': return None
    rd = os.path.join(HERE, 'runs', d, s); deep = False
    if os.path.exists(f'{rd}/playbook.json'):
        try: deep = json.load(open(f'{rd}/playbook.json')).get('deep_model') is True
        except Exception: deep = False
    if not (deep or os.path.exists(f'{rd}/update.json')): return None
    sm, why = model_leg(d, s, gate)
    return None if sm else f'model round without a usable model set ({why})'

def gated_research(date, s):
    """Newest finished research round on or before DATE that passes the citation gate; blocked rounds are skipped."""
    marker = 'supervisor.json' if glob.glob(os.path.join(HERE, 'runs', '*', s, 'supervisor.json')) else 'agent_1.json'
    ds = sorted({os.path.basename(os.path.dirname(os.path.dirname(f))) for f in glob.glob(os.path.join(HERE, 'runs', '*', s, marker))})
    blocked = []
    for d in reversed([d for d in ds if d <= date]):
        g = citation_gate(d, s)
        u = unfinished_round(d, s, g) if g else None  # 2026-11-13: a round still pending or without its model is not finished
        if g and not u: return d, g, blocked
        blocked.append(f'{d} ({u})' if u else d)
    raise SystemExit(f'{s}: no research on or before {date} passes the citation gate (blocked: {blocked})')

def model_kind(set_file):
    """'driver_model' when the reconciled set is driver-led (model_inputs `drivers`), else 'standard_model' (the deprecated
    line-item set of the 2026-10-13..10-25 rounds). Kilian 2026-11-14: name a model by what it is."""
    try: d = json.load(open(set_file))
    except Exception: return 'standard_model'
    m = d.get('model') if isinstance(d.get('model'), dict) else {}
    ri = m.get('reconciled_inputs') or d.get('reconciled_inputs') or d.get('model_inputs') or {}
    return 'driver_model' if isinstance(ri, dict) and ri.get('drivers') else 'standard_model'

def own_model_problem(research, is_update, sm, special, why=None):
    """RULES.md 26 (Kilian 2026-11-30: "when I ask for a full run on a new name that research should include building the model
    and reaching a target with its own implied distribution, not handing that off to a separate agent"). A full (non-update)
    round dated from OWN_MODEL_FROM gets a target only from its own driver model with its own 12-month distribution
    (model_engine model_ladder); never the supervisor fair_value or the forecasters' ladder. Returns the refusal, or None.
    Update rounds (name_update.py) and special situations (target_definition) are outside this check."""
    if is_update or special or research < OWN_MODEL_FROM: return None
    if not sm: return f'no gate-clean driver model of its own ({why or "model_leg found none"})'
    if sm.get('kind') != 'driver_model': return 'its reconciled set is not driver-led (no `drivers`)'
    if not sm.get('model_ladder') or len(sm['model_ladder']) < 5: return 'model_engine.json has no model_ladder (the model\'s own distribution): rerun model_engine.py run'
    return None

def model_leg(research, s, gate):
    """Gate-clean reconciled model set (driver model, or a deprecated standard model on old rounds) for this research round,
    or (None, reason); the dict's `kind` says which (model_kind). Kilian 2026-10-19 20:31Z. Needs:
    runs/RESEARCH/SYM/model_engine.json with a valued supervisor set (model_target, model_fair_value), written after the
    reconciled set it values; and EITHER a round run under the deep-modeling briefs (playbook.json from prep_briefs.py,
    deep_model true) whose citation audit is clean, OR the name listed in data/review_settings.json "model_leg_now"
    (Kilian's override; old key "standard_model_now" still read), whose reconciled set, if it lives in model_backfill/, needs its own clean
    model_backfill/citation_audit.json; OR a model update round (update.json from name_update.py, 2026-10-21) whose citation
    audit is clean. Sets only backfilled from older multiples work do not switch on their own."""
    if RESEARCH_FV_SOURCE == 'supervisor': return None, 'RESEARCH_FV_SOURCE is supervisor (rollback)'
    rd = os.path.join(HERE, 'runs', research, s); mf = f'{rd}/model_engine.json'
    if not os.path.exists(mf): return None, 'no model_engine.json for this research round'
    try: me = json.load(open(mf))
    except Exception as e: return None, f'model_engine.json unreadable ({str(e)[:80]})'
    if 'supervisor' in (me.get('errors') or {}) or not isinstance(me.get('model_target'), (int, float)) \
            or not isinstance(me.get('model_fair_value'), (int, float)) or me['model_target'] <= 0:
        return None, 'model_engine.json has no valued reconciled set'
    try: _rs = _jfile(os.path.join(HERE, 'data', 'review_settings.json')); now = set(_rs.get('model_leg_now', _rs.get('standard_model_now', [])))
    except Exception: now = set()
    pb = f'{rd}/playbook.json'; deep = False
    if os.path.exists(pb):
        try: deep = json.load(open(pb)).get('deep_model') is True
        except Exception: deep = False
    sup_f = f'{rd}/supervisor.json'; bf = f'{rd}/model_backfill/supervisor.json'
    try: sup_has = isinstance(json.load(open(sup_f)).get('model'), dict) and 'reconciled_inputs' in json.load(open(sup_f))['model']
    except Exception: sup_has = False
    set_f = sup_f if sup_has else (bf if os.path.exists(bf) else None)
    if not set_f: return None, 'no reconciled set (supervisor.json model.reconciled_inputs or model_backfill/supervisor.json)'
    import hashlib; _md5 = lambda f: hashlib.md5(open(f, 'rb').read()).hexdigest()
    # 2026-10-19: fresh when the engine recorded this exact set (inputs_md5); 2026-10-30: or the same model inputs (inputs_set_hash),
    # so text-only edits pass. 2026-12-17: the file-time fallback is gone (a guess; no round relied on it): hashes only.
    from model_engine import set_hash
    _rel = os.path.relpath(set_f, rd)
    # Kilian 2026-12-17 "just because i want you to not let it fall back to an older model set doesn't mean i need an engine
    # re-run": a set edited after its engine run stays the live round on the engine's last values (noted), never an older round
    _stale = ((me.get('inputs_md5') or {}).get(_rel) != _md5(set_f) and (me.get('inputs_set_hash') or {}).get(_rel) != set_hash(set_f))
    if deep and sup_has:
        if gate != 'clean' and not str(gate).startswith('NOT GATED'): return None, f'research gate status {gate!r}, not clean'
        how = 'deep-modeling round (playbook.json), ' + ('clean citation audit' if gate == 'clean' else 'UNGATED by gate_override')
    elif sup_has and os.path.exists(f'{rd}/update.json') and UPDATE_ROUNDS_SET_LEVELS:  # name_update.py round (Kilian 2026-10-21 21:10Z): one modeler, gate on changed rows
        if gate != 'clean': return None, f'research gate status {gate!r}, not clean'
        how = 'model update round (update.json, name_update.py), clean citation audit'
    elif s in now:
        if set_f == bf:
            ca = f'{rd}/model_backfill/citation_audit.json'
            try: _ca = json.load(open(ca)); ok = _ca.get('clean') is True and _ca.get('set_md5') == _md5(bf)  # 2026-12-17: hash only, no file-time fallback
            except Exception: ok = False
            if not ok: return None, 'model_leg_now, but model_backfill/supervisor.json has no clean citation audit of this exact set'
        elif gate != 'clean': return None, f'research gate status {gate!r}, not clean'
        how = 'data/review_settings.json model_leg_now override'
    else: return None, 'set predates the deep-modeling briefs (backfilled or older round): switches at its next full run'
    # 2026-12-16 (audit test_math_definitions, AVGO/META/NFLX): engine_md5 = the model_engine.json bytes this leg read, so the audit
    # tells a combine error (same file, different set) from an engine re-run after the nightly (file changed; next nightly reads it)
    if _stale: how += f'; engine values from before the last edit of {_rel} (not re-run)'
    return dict(model_target=me['model_target'], model_fair_value=me['model_fair_value'], quantiles=me.get('model_quantiles'),
                model_mean=((me.get('sets') or {}).get('supervisor') or {}).get('mean'), model_median=((me.get('sets') or {}).get('supervisor') or {}).get('median'),
                model_ladder=(me.get('model_ladder') or {}).get('ladder'), engine_set=((me.get('sets') or {}).get('supervisor')), engine_md5=_md5(mf), file=os.path.relpath(mf, HERE), set_file=os.path.relpath(set_f, HERE), basis=how,
                kind=model_kind(set_f)), None

def combine(date, s, research=None):
    if research:
        gate = citation_gate(research, s); blocked = []
        if not gate: raise SystemExit(f'{s}: research {research} has no clean citation_audit.json; result.json not written')
    else:
        research, gate, blocked = gated_research(date, s)
    if blocked: print(f'{s}: citation gate blocked research {blocked}; using {research}')
    ad = os.path.join(HERE, 'runs', research, s)  # agent + supervisor files
    rd = os.path.join(HERE, 'runs', date, s); os.makedirs(rd, exist_ok=True)  # result for this market date
    m = json.load(open(os.path.join(HERE, 'priors', date, f'{s}.json')))
    S, T = m['spot'], m['horizon_years']
    Ks = [l['K'] for l in m['ladder']]; p_mkt = [l['p_p'] for l in m['ladder']]
    agents = [json.load(open(f)) for f in sorted(glob.glob(f'{ad}/agent_*.json'))]
    if not agents: raise SystemExit(f'{s}: no agent files in {ad}')
    # Kilian 2026-10-30 card "Drop 12-month, keep 1-month": forecasters no longer write a 12-month ladder; older rounds keep theirs
    lads = [monotone(read_ladder(a, Ks)) for a in agents if a.get('ladder')]
    sup = json.load(open(f'{ad}/supervisor.json')) if os.path.exists(f'{ad}/supervisor.json') else None
    used_sup = bool(sup and str(sup.get('confidence', '')).lower() == 'high' and sup.get('ladder'))
    if lads:
        mean = [sum(col) / len(col) for col in zip(*lads)]
        disp = [math.sqrt(sum((x - mu)**2 for x in col) / max(len(col) - 1, 1)) for col, mu in zip(zip(*lads), mean)]
    else:  # a ladderless round: the research distribution can only be the reconciled model's own scenario mix
        _sm, _why = model_leg(research, s, gate)
        _ml = (_sm or {}).get('model_ladder')
        if not _ml or len(_ml) < 5:
            raise SystemExit(f"{s}: research {research} has no 12-month ladders and no usable model distribution "
                             f"({_why or 'model_engine.json has no model_ladder: rerun model_engine.py run'}); result.json not written")
        _f = survival_fn([x['K'] for x in _ml], [clip(x['p']) for x in _ml])
        mean = monotone([_f(K) for K in Ks]); disp = [0.0] * len(Ks)
    llm = monotone(read_ladder(sup, Ks)) if used_sup else mean
    # Platt scaling on the directional call only. Scaling every strike would divide the agents' volatility by sqrt(3)
    # (their spread is anchored on realized vol, not hedged), so instead: Platt-scale P(close >= spot) and shift the
    # agents' whole distribution in log price until it matches, keeping its width.
    # Special situations (a pending merger etc.): the supervisor redefines the target (target_definition). A location
    # shift would move the fixed deal consideration, so Platt is skipped; and when the market prior is only the lognormal
    # fallback (low_confidence), it carries little beyond spot and vol, so the weights flip to 1/3 market, 2/3 agents.
    # Kilian 2026-10-15 06:21Z card "Use 67/33": the flip now applies to special situations only. A name without a usable
    # smile (penny strikes, thin chain) keeps 67/33: its lognormal fallback has the same beta-line centre as every name and
    # its width from max(ATM IV, 1Y realized), and options add width, not direction (options backtest 2026-10-05).
    special = bool(used_sup and sup.get('target_definition'))
    w_mkt, w_llm = (W_LLM, W_MKT) if (m.get('low_confidence') and special) else (W_MKT, W_LLM)
    sf_raw = survival_fn(Ks, [clip(p) for p in llm])
    # Kilian 2026-10-17 19:43Z card "Freeze it" (Backtests thread): the shift is set once per research round, at the
    # research day's spot, and reused on every re-mark until the next research run. Recomputing it at each day's spot
    # read the fixed-dollar ladders further from 0.5 after a price move and sqrt(3) stretched that into a buy-the-dip tilt.
    sm, sm_why = model_leg(research, s, gate) if not special else (None, 'special situation: target_definition rules')
    _om = own_model_problem(research, os.path.exists(f'{ad}/update.json'), sm, special, sm_why)
    if _om: raise SystemExit(f'{s}: full run {research} must build its own driver model and distribution (RULES.md 26, no hand-off to a modeler): {_om}; result.json not written')
    if sm and sm.get('kind') == 'driver_model':  # RULES 27 one EPS (Kilian 2026-11-30): no target from a set that values a typed EPS / FCF per share
        import one_eps
        _oe = one_eps.check_round(research, s)
        if _oe: raise SystemExit(f'{s}: research round {research} carries a second EPS (RULES.md 27, one_eps.py): ' + '; '.join(_oe) + '; result.json not written')
    leg = dict(source='supervisor', fallback_reason=sm_why); own_dist = False; mc = 0.0; P0 = None; rc = 0.0
    if sm:  # Kilian 2026-10-19 20:31Z: the reconciled model set (a driver model on every current round) is the research leg
        mlad = sm.pop('model_ladder', None); kind = sm.pop('kind', 'standard_model'); est = sm.pop('engine_set', None)
        leg = dict(source=kind, **sm)
        if MODEL_LEG_OWN_DIST and mlad and len(mlad) >= 5:  # the model's own 12-month distribution replaces the forecasters' ladder
            # exact (Kilian 2026-12-07 card 'Exact, off the grid'): the engine's own split-t / deal mixture rebuilt from its set
            # (model_engine.set_P), not logit-linear between the research day's model_ladder strikes; the ladder only if it can't be
            import model_engine
            ex_set = engine_set_spec(est) if est else None; P0 = model_engine.set_P(ex_set) if ex_set else None
            sf_raw = P0 or survival_fn([x['K'] for x in mlad], [clip(x['p']) for x in mlad]); own_dist = True
            leg.update(distribution='model base case with downside (P10) and upside (P90)', exact=bool(P0))
        else: leg.update(distribution='forecasters ladder' + (' (no model_ladder in model_engine.json)' if MODEL_LEG_OWN_DIST else ''))
        if MODEL_LEG_RECENTRE:
            med0 = quantile(sf_raw, .5, S * 0.01, S * 20); rc = math.log(sm['model_target'] / med0)
            # mean-centring: a model target behaves like a mean, so the leg's median sits c x half its log variance below it
            sd_l = math.log(quantile(sf_raw, .9, S * 0.01, S * 20) / quantile(sf_raw, .1, S * 0.01, S * 20)) / 2.5631
            mc = MODEL_LEG_MEAN_CENTRE * sd_l ** 2 / 2; rc -= mc
            if P0: sf_raw = (lambda K, e=math.exp(-rc): P0(K * e)); llm = monotone([sf_raw(K) for K in Ks])
            else: llm = monotone([sf_raw(K * math.exp(-rc)) for K in Ks]); sf_raw = survival_fn(Ks, [clip(p) for p in llm])
            leg.update(recentre_log=round(rc, 6), ladder_median_before=round(med0, 4), mean_centre_log=round(-mc, 6), leg_sd_log=round(sd_l, 4))
            # harness kept (Kilian 2026-10-19 20:42Z): Platt still applies, frozen per research round, on the re-centred leg
            if MODEL_LEG_PLATT: shift, ref = research_shift(research, s, sf_raw, special, used_sup, S, leg='standard_model')  # platt.json cache key, kept
            else: shift, ref = 0.0, dict(research=research, research_leg=kind, log_shift=0.0, skipped=f"no Platt on a {kind.replace('_', ' ')} leg (Kilian 2026-10-26 16:12Z)")
        else: shift, ref = research_shift(research, s, sf_raw, special, used_sup, S)
    else: shift, ref = research_shift(research, s, sf_raw, special, used_sup, S)
    p_up = sf_raw(S); p_up_platt = sf_raw(S * math.exp(-shift))
    llm_platt = monotone([sf_raw(K * math.exp(-shift)) for K in Ks])
    lo, hi = S * 0.01, S * 20
    # Exact legs (Kilian 2026-12-07 card 'Exact, off the grid'): target, quantiles, TP/SL, P(gain) and touch odds are read off the
    # pool of each leg's own distribution, not logit-linear interpolation on the 15-strike blended ladder (CRDO 12-04 q75 194.82
    # exact vs 194.44 grid). The ladder rows stay for display and scoring, evaluated from the same exact legs.
    mk = options_leg(m)
    rs = dict(kind='engine_set', set=ex_set, log_shift=rc + shift) if P0 else dict(kind='ladder', K=Ks, p=llm_platt)
    sf_m = leg_sf(mk); sf_l = leg_sf(rs)
    # Analyst consensus as a third, small-weight input: the market distribution re-centred on the analysts' median
    # target (width from the options market, since a target is only a point). Weight W_ANALYST comes pro rata out of
    # the other two. Skipped for special situations and names without published targets.
    an = analyst(s)
    p_an = None; p_an_med = None
    if an and an.get('median') and not special:
        a_shift = math.log(an['median'] / quantile(sf_m, .5, lo, hi)); p_an_med = an['median']
        p_an = [sf_m(K * math.exp(-a_shift)) for K in Ks]
    w_an = W_ANALYST if p_an else 0.0
    # EPS-revision tilt: shift the whole blended distribution in log price (target, mean, TP, stop all move together)
    rev = None if special else revision_tilt(date, s)
    # Short-interest days-to-cover tilt (Kilian 2026-10-19): a second log location shift, added to the EPS one and applied
    # in the same resampling; sized at quarter Kelly and not scaled by conviction (conviction.py), like the EPS tilt.
    si = None if special else short_interest_tilt(date, s)
    # 12-1 momentum tilt (Kilian 2026-10-30): bottom-fifth losers -3%, a third shift in the same resampling, not scaled by conviction
    mo = None if special else momentum_tilt(date, s)
    # Call-put IV spread tilt (Kilian 2026-11-12): $1-5B names only, a fourth shift in the same resampling, not scaled by conviction
    cw = None if special else cw_tilt(date, s)
    tilt_log = sum(((t or {}).get('log_shift') or 0.0) for t in (rev, si, mo, cw))  # the result.json keys in TILT_KEYS; conviction.py splits every one of them out of the options part
    exact = dict(market=mk, research=rs, analysts=dict(log_shift=a_shift) if w_an else None, w_market=w_mkt, w_llm=w_llm, w_analyst=w_an, tilt_log=tilt_log)
    sf = pool_sf(exact)
    final = [sf(K) for K in Ks]
    sf_ex_an = pool_sf(exact, tilt=False, analysts=False)
    qs = {f'q{q}': quantile(sf, q/100, lo, hi) for q in (5, 10, 15, 25, 50, 75, 85, 90, 95)}
    # Mean (2026-11-30 math audit, Kilian "fix the options mean too"): exact per leg, not integrated off the 15-strike ladder,
    # whose logit-linear tail past 2.5x spot overstated the options mean up to 6% on 50-80% vol names (CRDO, BE, COHR).
    # Options leg: market_dist builds it as the risk-neutral lognormal around the forward scaled by (1 + premium)^T, so its mean
    # is forward x (1 + premium)^T. Model leg: the engine's own distribution (split lognormal, deal mixture) moved so its median
    # sits on the target: engine mean x e^(-mean-centre) x e^(Platt shift). A forecasters-ladder leg has no closed form: integral.
    # A linear pool's mean is the weighted mean of the legs; the tilts scale every price by e^tilt.
    grid = [S * math.exp(-4 + 8*i/2000) for i in range(2001)]
    integ = lambda f: grid[0] + sum((f(grid[i]) + f(grid[i-1]))/2 * (grid[i] - grid[i-1]) for i in range(1, len(grid)))
    E_m = m['forward'] * (1 + m['premium']) ** T if m.get('forward') and m.get('premium') is not None else integ(sf_m)
    if sm and own_dist and sm.get('model_mean') and sm.get('model_median'):
        E_l = sm['model_mean'] * (sm['model_target'] / sm['model_median']) * math.exp(-mc + shift); E_l_src = 'engine distribution (exact)'
    else: E_l = integ(sf_l); E_l_src = 'forecasters ladder (integrated)'
    E_a = E_m * p_an_med / quantile(sf_m, .5, lo, hi) if (p_an and w_an) else 0.0
    mean_px = ((1 - w_an) * (w_mkt * E_m + w_llm * E_l) + w_an * E_a) * math.exp(tilt_log)
    mean_parts = dict(market=round(E_m, 4), research=round(E_l, 4), research_source=E_l_src, analysts=round(E_a, 4), w_analyst=w_an,
                      tilt_log=round(tilt_log, 6), ladder_integral=round(integ(survival_fn(Ks, [clip(p) for p in final])), 4))
    # Named fundamental triggers (Kilian 2026-11-05 card 'Downside-case level (q10)'): the agents no longer set a thesis-break
    # price; they name the events that would break the thesis, and the nightly news check treats a verified one as material
    # (agents/news.md), which queues a model update. Older rounds carry only thesis_break_reason: shown as the trigger text.
    trig = (sup or {}).get('thesis_triggers') or ([dict(event=sup['thesis_break_reason'], legacy=True)] if (sup or {}).get('thesis_break_reason') else [])
    v30, v30_date = iv30(s, date)
    v30 = v30 or m['atm_iv_1y']
    floor = S * math.exp(-STOP_FLOOR_SD * v30 * math.sqrt(21/252))
    # Stop: set independently of the agents (11-05 card 'Downside-case level (q10)', test audit/stop_independent), at STOP_Q of the
    # blended distribution, at least STOP_FLOOR_SD one-month implied moves below the price (q25 / 1 s.d. tried 11-24 and not kept,
    # audit/tp_sl_levels_1124). It only sets the 5% stop-out budget; no forced exit since 10-21.
    stop_raw = qs[STOP_Q]
    stop = min(stop_raw, floor)
    tp = qs['q75']; tgt = qs['q50']
    fv = [a['fair_value']['value'] for a in agents if isinstance(a.get('fair_value', {}).get('value'), (int, float))]
    # Fair value: the supervisor's reconciled one when it gives it (it fact-checks the agents' inputs), else the agents' median
    sfv = (sup or {}).get('fair_value') if isinstance((sup or {}).get('fair_value'), dict) else None
    if sm:
        fv_final, fv_src, fv_reason = round(sm['model_fair_value'], 4), leg['source'], f"model_engine reconciled set ({sm['basis']}); supervisor narrative {sfv.get('value') if sfv else None}"
    elif sfv and isinstance(sfv.get('value'), (int, float)):
        fv_final, fv_src, fv_reason = sfv['value'], 'supervisor', sfv.get('reason')
    else:
        fv_final, fv_src, fv_reason = (sorted(fv)[len(fv)//2] if fv else None), 'agents median', None
    res = dict(symbol=s, as_of=m['market_date'], horizon=m['horizon'], spot=S,
               target=round(tgt, 4), expected=round(mean_px, 4), exp_return=round(mean_px/S - 1, 4), mean_parts=mean_parts,
               p_gain=round(sf(S), 4), take_profit=round(tp, 4), stop_loss=round(stop, 4),
               stop_basis=f'noise floor ({STOP_FLOOR_SD:g} x 1M IV)' if stop < stop_raw else ('25th percentile' if STOP_Q == 'q25' else '10th percentile (downside-case level)'),
               p_touch_tp=round(touch_prob(S, tp, T, sf, tgt), 3), p_touch_sl=round(touch_prob(S, stop, T, sf, tgt), 3),
               reward_risk=round((tp - S) / (S - stop), 2) if stop < S else None,
               quantiles={k: round(v, 4) for k, v in qs.items()},
               analysts=dict(an or {}, weight=w_an, target_ex_analysts=round(quantile(sf_ex_an, .5, lo, hi), 4)),
               market_only=dict(target=round(quantile(sf_m, .5, lo, hi), 4), q15=round(quantile(sf_m, .15, lo, hi), 4), q75=round(quantile(sf_m, .75, lo, hi), 4), p_gain=round(sf_m(S), 4)),
               llm_only=dict(target=round(quantile(sf_l, .5, lo, hi), 4), q15=round(quantile(sf_l, .15, lo, hi), 4), q75=round(quantile(sf_l, .75, lo, hi), 4), p_gain=round(sf_l(S), 4)),
               agents=len(agents), agent_targets=[round(quantile(survival_fn(Ks, [clip(p) for p in l]), .5, lo, hi), 2) for l in lads],
               research_as_of=research, agents_horizon=(agents[0].get('horizon') or None),
               fair_values=fv, fair_value_agents=sorted(fv)[len(fv)//2] if fv else None,
               fair_value_median=fv_final, fair_value_source=fv_src, fair_value_reason=fv_reason,
               fair_value_gap=round(fv_final / S - 1, 4) if fv_final else None,
               fair_value_range=[min(fv), max(fv)] if fv else None,
               thesis_triggers=trig, supervisor_used=used_sup,
               supervisor_confidence=sup and sup.get('confidence'), supervisor_summary=sup and sup.get('summary'),
               key_drivers=sup and sup.get('key_drivers'), iv30=v30, iv30_date=v30_date, atm_iv_1y=m['atm_iv_1y'],
               low_confidence=m.get('low_confidence'),
               ladder=[dict(K=K, market=round(pm, 4), llm_mean=round(pmn, 4), llm_sd=round(d, 4), llm_used=round(pl, 4),
                            llm_platt=round(pp, 4), final=round(pf, 4))
                       for K, pm, pmn, d, pl, pp, pf in zip(Ks, p_mkt, mean, disp, llm, llm_platt, final)],
               exact=exact,
               platt=dict(p_up_raw=round(p_up, 4), p_up_platt=round(p_up_platt, 4), log_shift=round(shift, 4), frozen_at=ref),
               revision=rev, short_interest=si, momentum=mo, cw_spread=cw,
               method=dict(ensemble='mean of independent forecasters', supervisor='replaces mean only on high confidence', platt_applied_to='P(close >= research-day spot), as a location shift frozen per research round',
                           platt_a=round(A_PLATT, 4), w_market=w_mkt, w_llm=w_llm, special_situation=special,
                           target_definition=sup.get('target_definition') if special else None))
    h = holding(s)
    if h:
        sh = h['shares']
        res['position'] = dict(shares=sh, cost_basis=h['cost_basis'], market_value=round(sh*S, 2),
                               unrealized=round(sh*S - h['cost_basis'], 2), to_target=round(sh*(tgt - S), 2),
                               to_take_profit=round(sh*(tp - S), 2), to_stop=round(sh*(stop - S), 2))
    res['citation_gate'] = dict(status=gate, research=research, blocked_newer=blocked)
    res['research_leg'] = leg
    if DRY: return res
    json.dump(res, open(f'{rd}/result.json', 'w'), indent=1)
    log = os.path.join(HERE, 'forecast_log.csv')
    cols = ['as_of', 'horizon', 'symbol', 'spot', 'K', 'p_market', 'p_llm_mean', 'p_llm_platt', 'p_analyst', 'p_final', 'supervisor_used']
    new = [dict(as_of=res['as_of'], horizon=res['horizon'], symbol=s, spot=S, K=l['K'], p_market=l['market'],
                p_llm_mean=l['llm_mean'], p_llm_platt=l['llm_platt'], p_analyst=pa and round(pa, 4), p_final=l['final'],
                supervisor_used=used_sup) for l, pa in zip(res['ladder'], p_an or [None]*len(Ks))]
    if _LOG_OPS is not None: _LOG_OPS.setdefault(s, []).append(((res['as_of'], s, res['horizon']), cols, new))
    else: _write_log([((res['as_of'], s, res['horizon']), cols, new)])
    one_month(date, research, s, agents, sup, used_sup, res)
    return res

W1M_MARKET = 0.67  # 1-month forecast (scored only, no effect on targets or trades); kept at 0.67 on 2026-11-13 when the 12-month blend went to 0.50

def one_month(date, research, s, agents, sup, used_sup, res):
    """1-month forecast (Kilian 2026-09-29), logged only on research days so every row is a fresh call: options-implied
    1-month distribution (priors/DATE/1m, market_dist.py --horizon-days 30) pooled 67/33 with the agents' ladder_1m (mean
    of the forecasters, or the supervisor's when it reports high confidence). No Platt shift or analysts. Rows go to
    forecast_log.csv with a horizon about 30 days out; scoring/score_live.py scores them within weeks."""
    p1 = os.path.join(HERE, 'priors', date, '1m', f'{s}.json')
    if research != date or not os.path.exists(p1) or not all(a.get('ladder_1m') for a in agents): return None
    m = json.load(open(p1)); Ks = [l['K'] for l in m['ladder']]; p_mkt = [l['p_p'] for l in m['ladder']]
    lads = [monotone(read_ladder({'ladder': a['ladder_1m']}, Ks)) for a in agents]
    mean = [sum(c) / len(c) for c in zip(*lads)]
    hi1 = bool(sup and str(sup.get('confidence', '')).lower() == 'high')  # 2026-10-30: ladderless rounds keep the high-confidence 1-month override
    llm = monotone(read_ladder({'ladder': sup['ladder_1m']}, Ks)) if (used_sup or hi1) and sup.get('ladder_1m') else mean
    fin = monotone([W1M_MARKET*a + (1 - W1M_MARKET)*b for a, b in zip(p_mkt, llm)])
    res['one_month'] = dict(horizon=m['horizon'], ladder=[dict(K=K, market=round(a, 4), llm=round(b, 4), final=round(c, 4))
                                                          for K, a, b, c in zip(Ks, p_mkt, llm, fin)])
    json.dump(res, open(os.path.join(HERE, 'runs', date, s, 'result.json'), 'w'), indent=1)
    log = os.path.join(HERE, 'forecast_log.csv')
    new = [dict(as_of=res['as_of'], horizon=m['horizon'], symbol=s, spot=m['spot'], K=K, p_market=round(a, 4),
                p_llm_mean=round(mn, 4), p_llm_platt=round(b, 4), p_analyst='', p_final=round(c, 4), supervisor_used=used_sup)
           for K, a, b, mn, c in zip(Ks, p_mkt, llm, mean, fin)]
    if _LOG_OPS is not None: _LOG_OPS.setdefault(s, []).append(((res['as_of'], s, m['horizon']), None, new))
    else: _write_log([((res['as_of'], s, m['horizon']), None, new)])
    return res['one_month']

class _ThreadOut(io.TextIOBase):
    """stdout that each worker thread writes into its own buffer, so every name's lines print together and in order."""
    def __init__(self, real): self.real, self.local = real, threading.local()
    def write(self, t):
        b = getattr(self.local, 'buf', None)
        return (b if b is not None else self.real).write(t)
    def flush(self): self.real.flush()


def _log_cutoff(as_of):
    """When a day's forecasts freeze: the time scoring/std_model_log.py freezes that day's targets at (13:30 UTC on the next session)."""
    sys.path.append(os.path.join(HERE, 'scoring'))
    import std_model_log
    return std_model_log.cutoff(as_of, sorted(std_model_log._score_live_helpers()['closes']('SPY')) or None)


def _keep_revisions(late, cols, now):
    """Add later versions of frozen forecasts to scoring/forecast_log_revisions.csv (never scored), unless the name's newest one there is the same."""
    path = os.path.join(HERE, 'scoring', 'forecast_log_revisions.csv'); last = {}
    if os.path.exists(path):
        for r in csv.DictReader(open(path)):
            k = (r['as_of'], r['symbol'], r['horizon']); g = last.setdefault(k, {}); g.setdefault(r['logged_utc'], []).append(r)
    with open(path, 'a', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols + ['logged_utc', 'why'], extrasaction='ignore')
        if f.tell() == 0: w.writeheader()
        for k, new, why in late:
            if k in last and _log_text(last[k][max(last[k])], cols) == _log_text(new, cols): continue
            w.writerows([dict(r, logged_utc=now, why=why) for r in new])
            print(f'{k[1]}: {k[0]} forecast is frozen for scoring; this run\'s version is in scoring/forecast_log_revisions.csv ({why})')


def _log_text(rows, cols): return [['' if r.get(c) is None else str(r.get(c)) for c in cols] for r in rows]


def _write_log(ops_in_order):
    """Apply each name's forecast_log.csv changes in the given order and write once. A re-run replaces its own rows only until the day's
    freeze (_log_cutoff). After it the logged forecast stays, because it is the one that is scored, and the re-run's version goes to
    scoring/forecast_log_revisions.csv (2026-12-24: finishing or fixing a round, or a late --after-targets run, had replaced past days' rows)."""
    log = os.path.join(HERE, 'forecast_log.csv')
    rows = [r for r in csv.DictReader(open(log))] if os.path.exists(log) else []
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    fields, late, cut, wrote = None, [], {}, False
    for (as_of, s, hz), cols, new in ops_in_order:
        fields = cols or fields or (list(rows[0].keys()) if rows else None)
        if as_of not in cut: cut[as_of] = _log_cutoff(as_of)
        old = [r for r in rows if r['as_of'] == as_of and r['symbol'] == s and r['horizon'] == hz]
        if now > cut[as_of]:
            if not old or _log_text(old, fields) != _log_text(new, fields):
                late.append(((as_of, s, hz), new, 'changed after the freeze' if old else 'first logged after the freeze'))
            continue
        rows = [r for r in rows if not (r['as_of'] == as_of and r['symbol'] == s and r['horizon'] == hz)] + new; wrote = True
    if fields is None: return
    if late: _keep_revisions(late, fields, now)
    if not wrote: return
    with open(log + '.tmp', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    os.replace(log + '.tmp', log)


def _save_log(what, root=None):
    """Save the log files to git as soon as they are written (2026-12-24). nightly.py leaves out of its save any file that already had unsaved
    changes when it started, so one combine run outside the nightly had kept the log out of every nightly save from Dec 22 to 24."""
    import safe_commit
    try:
        r = safe_commit.commit(['valuation/forecast_log.csv', 'valuation/scoring/forecast_log_revisions.csv'], f'data: forecast log after combine {what}', root=root or safe_commit.ROOT)
        why = None if r['ok'] else '; '.join(r['problems'])
    except Exception as e: why = f'{type(e).__name__}: {e}'
    if why is not None: print(f'FORECAST LOG NOT SAVED to git, save it now (nightly saves skip it until then): {why}')
    return why is None

if __name__ == '__main__':
    import cli_words; cli_words.only('D [SYM ...] [--research D] [--dry-run] [--jobs N]')
    args = sys.argv[1:]; research = None
    if '--research' in args: i = args.index('--research'); research = args[i+1]; del args[i:i+2]
    if '--dry-run' in args: args.remove('--dry-run'); DRY = True
    jobs = 12
    if '--jobs' in args: i = args.index('--jobs'); jobs = int(args[i+1]); del args[i:i+2]
    date, syms = args[0], list(dict.fromkeys(x.upper() for x in args[1:]))
    if research:
        import model_freeze
        for _s in syms: model_freeze.check(_s, 'combine.py --research (new target)')
        import forecaster_guard  # RULES 21: no target from a forecaster rerun or edit Kilian did not approve
        for _s in syms: forecaster_guard.refuse(research, _s)
    _LOG_OPS = {}
    out = _ThreadOut(sys.stdout); sys.stdout = out

    def _run(s):
        out.local.buf = io.StringIO()
        try: return s, combine(date, s, research), None, out.local.buf
        except SystemExit as e: return s, None, e, out.local.buf
        except Exception as e: return s, None, e, out.local.buf
        finally: out.local.buf = None

    import concurrent.futures as cf
    failed = None
    with cf.ThreadPoolExecutor(max(1, min(jobs, len(syms) or 1))) as ex:
        done = list(ex.map(_run, syms))
    ops = []
    for s, r, err, buf in done:
        print(buf.getvalue(), end='')
        ops += _LOG_OPS.get(s, []); _LOG_OPS[s] = []  # rows a name logged before failing were written by the old loop too
        if isinstance(err, SystemExit): print('BLOCKED', err); continue
        if err is not None:
            import traceback; print(f'{s}: FAILED', ''.join(traceback.format_exception(err)).strip()); failed = failed or err; continue
        print(f"{s:6} spot {r['spot']:.2f}  target {r['target']:.2f} ({r['target']/r['spot']-1:+.1%})  TP {r['take_profit']:.2f}  "
              f"SL {r['stop_loss']:.2f} [{r['stop_basis']}]  P(gain) {r['p_gain']:.0%}  mkt tgt {r['market_only']['target']:.2f}  "
              f"llm tgt {r['llm_only']['target']:.2f}  agents {r['agent_targets']}  sup={r['supervisor_confidence']}"
              + (f"  research leg: {r['research_leg']['source'].replace('_', ' ')} {r['research_leg']['model_target']:.2f}" if r['research_leg']['source'] in MODEL_SOURCES else '')
              + ('  [dry run: nothing written]' if DRY else ''))
    if not DRY and ops: _write_log(ops); _save_log(f'{date} ' + ' '.join(syms))
    sys.stdout = out.real
    if failed: raise SystemExit(1)
